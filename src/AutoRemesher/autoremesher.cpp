/*
 *  Copyright (c) 2026 Jeremy HU <jeremy-at-dust3d dot org>. All rights reserved.
 *  Modifications Copyright (C) 2026 Quadami contributors, GPL-3.0-or-later (see LICENSE).
 *
 *  Permission is hereby granted, free of charge, to any person obtaining a copy
 *  of this software and associated documentation files (the "Software"), to deal
 *  in the Software without restriction, including without limitation the rights
 *  to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
 *  copies of the Software, and to permit persons to whom the Software is
 *  furnished to do so, subject to the following conditions:
 *
 *  The above copyright notice and this permission notice shall be included in all
 *  copies or substantial portions of the Software.
 *
 *  THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
 *  IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
 *  FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
 *  AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
 *  LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
 *  OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
 *  SOFTWARE.
 */
#include "envelope.h"
#include "inputsanitizer.h"
#include "measuremesh.h"
#include "qexextraction.h"
#include <AutoRemesher/AutoRemesher>
#include <AutoRemesher/FeatureEdges>
#include <AutoRemesher/FoldRepair>
#include <AutoRemesher/InputCache>
#include <AutoRemesher/IsotropicRemesher>
#include <AutoRemesher/MeshSeparator>
#include <AutoRemesher/Parameterizer>
#include <AutoRemesher/QuadExtractor>
#include <AutoRemesher/SurfaceProjector>
#include <AutoRemesher/ThinParts>
#include <Eigen/Sparse>
#include <Eigen/SparseCholesky>
#include <algorithm>
#include <array>
#include <atomic>
#include <chrono>
#include <cmath>
#include <cstdlib>
#include <cstdio>
#include <iostream>
#include <limits>
#include <map>
#include <memory>
#include <mutex>
#include <queue>
#include <set>
#include <sstream>
// Qt defines `emit` as a macro, which collides with TBB profiling.h's `void emit()`.
// macOS `<mach/mach.h>` also defines `emit`. Undefine before including TBB headers.
#if defined(__APPLE__) || defined(emit)
#undef emit
#endif

// oneAPI TBB (2021+) moved headers under <oneapi/tbb/>. Use __has_include where
// available (clang + GCC) to pick the right path, falling back to the legacy path.
#if defined(__has_include)
#if __has_include(<oneapi/tbb/blocked_range.h>)
#include <oneapi/tbb/blocked_range.h>
#else
#include <tbb/blocked_range.h>
#endif
#if __has_include(<oneapi/tbb/mutex.h>)
#include <oneapi/tbb/mutex.h>
#else
#include <tbb/mutex.h>
#endif
#if __has_include(<oneapi/tbb/parallel_for.h>)
#include <oneapi/tbb/parallel_for.h>
#include <oneapi/tbb/parallel_sort.h>
#else
#include <tbb/parallel_for.h>
#include <tbb/parallel_sort.h>
#endif
#else
#include <tbb/blocked_range.h>
#include <tbb/mutex.h>
#include <tbb/parallel_for.h>
#include <tbb/parallel_sort.h>
#endif
#include <cfloat>
#include <meshoptimizer.h>
#include <numeric>
#include <samemath.h>
#include <unordered_map>
#include <unordered_set>

namespace AutoRemesher {

// C++14 needs the definition of a static constexpr member that is bound to a
// reference (std::vector::assign takes one); clang links without inlining it.
constexpr uint32_t AutoRemesher::NoPlanIsland;

namespace {
    const float parallelPhaseBegin = 0.03f;
    const float parallelPhaseEnd = 0.95f;

    // How an island's own 0..1 progress splits across its three stages, from the
    // measured cost of each on a typical model.  The phase report prints the
    // real accumulated times, so these can be re-checked against a run.
    const float islandResampleEnd = 0.17f;
    const float islandParameterizeEnd = 0.50f;
    // Quad extraction runs from islandParameterizeEnd to 1.0.

    // Where an island's stages end on its 0..1 bar.  A plan made inside a
    // run (setPlanReadyHandler) solves each island once more up to its
    // continuous cover, which costs about what the parameterize stage does,
    // so it gets that much of the bar between decimation and parameterize.
    struct IslandStages {
        float resampleEnd;
        float planEnd;
        float parameterizeEnd;
    };

    IslandStages islandStages(bool planInRun)
    {
        const float planShare = planInRun ? islandParameterizeEnd - islandResampleEnd : 0.0f;
        const float scale = 1.0f / (1.0f + planShare);
        return { islandResampleEnd * scale, (islandResampleEnd + planShare) * scale,
            (islandParameterizeEnd + planShare) * scale };
    }

    const double decimateTriggerRatio = 8.0;
    const double decimateTargetRatio = 4.0;

    const double triangleAreaPerSquaredEdge = 0.86602540378 * 0.5;

    // A conical tip asks the quads for round(deficit / 90 degrees) quarter
    // turns at its apex; from 135 degrees on that is two, a valence-2 vertex
    // (Blender's default cone: 199 degrees). Below, a single valence-3 cone
    // (a box corner, 90 degrees) does not need the apex kept to look right.
    // The threshold stays off 135 and 150 degrees, which CAD corners hit
    // exactly (45 and 30 degree prisms), so float noise does not decide.
    // The deficit is gathered within half a target edge of T, so a tip
    // rounded off below that scale in a dense input still counts.
    const double conicalTipDegrees = 140.0;
    // From 225 degrees on a tip asks for three or more quarter turns, more
    // than a valence-2 vertex gives: a needle (TODO 2.19). Kept there, a
    // brush's one-vertex spike split off as its own piece of quads
    // (brush_box_relief, brush_pits), so needles are left as they were.
    const double needleTipDegrees = 225.0;
    const double conicalTipRadius = 0.5;
    // How far the deficit gathered out to eight edges of T may stray from
    // the one at half an edge before the tip counts as rounded or ringed
    // rather than a cone: real cones stay within 1 degree, the false tips
    // found on the bench sets moved 16 degrees or more (2026-11-01); a
    // sculpted horn that is a cone for only three quads costs folds and
    // libQEx fallbacks when pinned (realsculpt cube).
    const double conicalTipHoldDegrees = 10.0;
    const double conicalTipHoldShare = 0.05;

    // Rounds of tangential smoothing after the surface projection (TODO 2.8),
    // the extractor's own count.
    const size_t surfaceRelaxIterations = 5;
    // Rounds of SurfaceProjector::fit(), each matching the input samples
    // to the moved quads again.
    const size_t surfaceFitIterations = 3;

    // The area share of a small island (an eye, a button) can be a handful of
    // triangles. The isotropic remesher then shrinks it to a few triangles and
    // the parameterizer finds no quads on it, so the island vanished from the
    // output. Such an island is remeshed as if it had asked for this many
    // triangles instead, but never more than its input has, so that specks of
    // scan noise do not each grow to this size.
    const double minimumIslandTriangleCount = 64.0;

    // An island that still fails is run again with its triangle and quad
    // targets raised by this factor, up to this many times, if it asked for at
    // most this many triangles. The factor is small because a repaired island
    // keeps its raised count, which the total then overshoots by. Larger
    // islands are not retried, since a run costs as much as the island is
    // large, and neither are islands with fewer input triangles than the
    // minimum above, so that a triangle soup is not retried triangle by
    // triangle.
    const double islandRetryGrowth = 1.25;
    // Marked length per quad-edge length above which an island's marks are
    // not used (applyMarkedEdgeDensity).
    const double maximumMarkedEdgeDensity = 0.25;
    // How far from a chain of marks (a guide, a mark line), in quad widths,
    // the marked-edge fallback counts bad faces as that chain's.
    const double markedChainFoldRadius = 3.0;
    // How many more bad faces than the run without marks, per planned quad
    // and at least 2, a run that keeps its marks may have away from them.
    const double markedFoldBudgetPerQuad = 0.001;
    const size_t maximumIslandRetries = 4;
    const double maximumRetriedIslandTriangleCount = 1024.0;

    // A closed quad mesh of Euler characteristic chi < 0 whose vertices have
    // valence 6 or less has at least 3|chi| faces: the valences exceed 4 by
    // 4|chi| in all, so at least 2|chi| vertices are irregular, and such a
    // mesh has |chi| more faces than vertices.  An island asked for fewer
    // quads than that (chain mail, strung beads or feathers of crossing
    // strands at a few dozen quads) cannot keep its holes and handles: its
    // map breaks and the extraction comes out as spikes at several times the
    // island's count, or nearly empty (ext_nemetona 3000: research/nemetona-spikes-2026-11-05.md).
    // Such an island is remeshed on its envelope instead (envelope.h), which
    // closes gaps narrower than about two quads.  Distances in quad widths
    // sqrt(area / target quads): the closing radius, how far the envelope lies
    // outside the input, and the grid cell.  At an offset of half a quad, 16 %
    // of the output of ext_nemetona 3000 lay more than half a quad off the
    // input (the back of a single-sided sheet's slab); a quarter gave 1.2-1.6 %
    // at the same spikes and folds within 5 % (6 replicates, 3000 and 10000).
    const double minimumQuadsPerNegativeEuler = 3.0;
    const double envelopeClosingRadius = 1.0;
    const double envelopeOffset = 0.25;
    const double envelopeCellSize = 0.25;
    const size_t maximumEnvelopeGridNodes = (size_t)1 << 22;
    // On round strands (a net of rods, a lattice of bars) closing by one
    // quad can leave necks thinner than a cell, and the envelope keeps most
    // handles.  The closing radius grows by this factor, up to this many
    // quad widths: for the bound until its envelope's handles fit the
    // island's quads, for the check below while results stay unfaithful.
    const double envelopeClosingGrowth = 1.5;
    const double maximumEnvelopeClosingRadius = 2.25;
    // A lace finer than the quads (a weave of strands or a perforated
    // plate thinner than a quad) can stay broken at every radius up to
    // that: closing a hole of width s in a sheet takes a radius of about
    // s^2 / (8 offset), so in quad widths it grows with the target.  An island
    // whose kept result is still unfaithful by brokenUnfaithfulShare or more
    // then grows the radius on, up to this many quad widths, while its
    // envelope keeps holes or handles: a slab with the lace filled in beats
    // an island that is torn, empty or a quarter lost.
    const double maximumBrokenEnvelopeClosingRadius = 17.1;
    // The bound is necessary, not sufficient: above it the map of a
    // perforated plate or a net still breaks, up to about 6|chi|, and its
    // output can be a handful of quads (research/envelope-disprover-2026-11-05.md).
    // So every other island with chi < 0 is checked after remeshing: the
    // share of its input area farther than one quad from the output, plus
    // the share of the output more than half a quad off the input.  If that
    // passes maximumUnfaithfulShare, it is remeshed on its envelope at each
    // closing radius in turn, and a result replaces the kept one if its
    // share is lower by envelopeShareMargin (a tie keeps the holes), until
    // the kept one is below the share (the check says which radii run).  An
    // island the bound enveloped is checked too, and tried without the
    // envelope and at the other radii if its result is broken.  A
    // torn result (several pieces, non-manifold edges, a boundary on a
    // closed input), one with more than maximumUnfaithfulQuadRatio times
    // its quads (spikes) or one with fewer than minimumFaithfulQuadRatio
    // times them (collapsed) counts brokenUnfaithfulShare more.  The choice
    // follows the results, so no target makes the output jump to a broken
    // one where an envelope would hold.  The share is measured for every
    // island with chi < 0 except a closed one that came out closed with its
    // own Euler characteristic.
    // The check samples at most this many input or output triangles, or
    // this many per target quad if more (a strided subset of a dense input).
    const size_t maximumUnfaithfulSamples = 20000;
    const double unfaithfulSamplesPerQuad = 8.0;
    const double maximumUnfaithfulShare = 0.05;
    const double brokenUnfaithfulShare = 0.25;
    const double maximumUnfaithfulQuadRatio = 2.0;
    const double minimumFaithfulQuadRatio = 0.5;
    const double envelopeShareMargin = 0.01;
    // Keep parts (TODO G18).  A map can lose a part a few quads across (an
    // ear, an eye socket, a knuckle) although T has it: the singularity
    // simplifier cancels cone pairs the part's curvature needs, and the
    // solve then squeezes the part flat.  Which parts go is chance (a head
    // loses an eye socket at 2000 quads and keeps it at 1750 and 2250; over
    // rotated copies both happen at every target), so nothing before the
    // run predicts it (research/keep-parts-2026-11-27.md).  After the other
    // checks, an island with at least keepPartsTriggerQuads quads of input
    // farther than a quad from its output is parameterized once more on the
    // same T, with no cone pair cancelled within keepPartsRadius quad widths
    // of the lost input (at most keepPartsMaximumPoints of its samples).
    // The second result replaces the first only if it loses at most
    // keepPartsGain times as much, is as faithful and recovers at least as
    // many quads of input as it adds bad faces, counted in quads of the size
    // the run was asked for (a small island raised to the floor has finer
    // ones); so the pass changes nothing where nothing is lost, and what it
    // changes is measured to be better.
    // Thin parts (a leaf, a wire) are not what it helps: no map keeps a part
    // thinner than a quad.
    const double keepPartsTriggerQuads = 1.0;
    const double keepPartsRadius = 3.0;
    const double keepPartsGain = 0.75;
    const size_t keepPartsMaximumPoints = 2000;
    // Island raise (TODO G18, the small-island half).  A part thinner than a
    // quad (a leaf, an insect leg, a twig) is lost by any map at its
    // island's share of the quads, and keep parts above cannot bring it
    // back.  When the part is a separate island of at most
    // maximumRaisedIslandShare of the area, the island is run again from its
    // input at islandRaiseGrowth times its quads per attempt, up to
    // maximumIslandRaise times; a global raise of Target Quads is the poor
    // lever there (it relapses or never clears, and costs 1.8-4.4 times the
    // quads where the island alone needs 1.01-1.41;
    // research/target-guidance-2026-10-28.md).  Loss is input farther than
    // a quad of the request from the output, in quads of the request, as
    // the report's uncovered share measures it.  An attempt is kept on the
    // rule close to keep parts' (at most keepPartsGain times the loss, as
    // faithful, and at most islandRaiseBadFacesPerQuad added bad faces per
    // quad recovered).  The ladder does
    // not stop when an attempt gains nothing: a thin leaf stays a 2-quad
    // pillow up to about 4-6 times its quads and then comes out whole
    // (ext_plant at 3000), so it runs until the island keeps all but a quad,
    // reaches its cap, or has used its share of islandRaiseWork times the
    // request in attempted quads (shared in proportion to the islands'
    // quads, so a model of many crumbs pays about one more run at most;
    // every island gets its first attempt).  Over
    // maximumRaisedQuadShare of the request in added quads, the raises that
    // bought least per quad go back.
    // Larger islands that lose a part are only counted for the report:
    // there the loss is a ribbon inside the island, which a raise of the
    // whole island buys back at several times its quads, if at all.
    const double maximumRaisedIslandShare = 0.25;
    const double islandRaiseGrowth = 1.25;
    const double maximumIslandRaise = 8.0;
    const double maximumRaisedQuadShare = 0.25;
    // At most one bad face (folded, non-quad, degenerate) added per this
    // many quads of input recovered: at one per quad, as keep parts allows,
    // raised leaves and straps came back folded (ext_plant at 10000: folded
    // faces 49 -> 84, twisted quads 33 -> 78); at 0.1 the folds stay at the
    // level without the pass and almost all of the recovery stays
    // (uncovered 2.9 % -> 0.84 % instead of 0.71 %; single runs).
    const double islandRaiseBadFacesPerQuad = 0.1;
    const double islandRaiseWork = 2.0;
    // Output up to filledNearDistance quad widths off the input counts at
    // filledNearWeight in the share, farther output in full: that is the
    // fill of a hole up to about three quads wide in a lace the envelope
    // closed, which costs less than the torn result it replaces.  Weighed
    // in full, a weave of strands thinner than a quad kept its torn result
    // at 25-41 % lost from 1100 to 2000 quads; at one half woven_r05 1100
    // and wov_r03 2000 come out filled, and no run lost more input
    // (19 lace cases, 6 replicates; research/lace-cliffs-2026-11-13.md).
    const double filledNearWeight = 0.5;
    const double filledNearDistance = 1.5;

    // A sliver is a strip-shaped island (area below 1e-3 of its bounding
    // diagonal squared) whose mean width, area over diagonal, is under half
    // the edge length T asks of it: there is no quad to put across it, and
    // the isotropic remesh cannot shape it.  Such islands come from a bmesh
    // bisect at zero threshold plus Mirror (area 3e-7 to 1e-3 of the diagonal
    // squared); sized by area their T edge came out far shorter than the
    // island and the run took minutes and gigabytes or crashed, sized by
    // extent T still grew until the parametrization ran out of memory
    // (research/input-sanitizer-2026-10-26.md).  They are left out and
    // counted.  The width bound comes from lone flat ribbons of length 1 at
    // 2,000 and 8,000 quads, Quality (width over T edge in brackets):
    // 5e-4 (1.4, 2.8) and 1e-4 at 8,000 (1.25) remesh well, 5e-5 at 8,000
    // (0.88) nearly; 1e-4 at 2,000 (0.62) gives a broken strip in a minute,
    // 2e-5 at 8,000 (0.56) takes over ten; below 0.5 every ribbon came out
    // broken, or not at all with 2-13 GB.  A sliver beside a larger body gets
    // the small-island floor, so its T edge is long against its width (under
    // 0.25 for the bisect slivers).  Ribbons between 0.5 and about 1 stay in
    // and are the thin-part warning's business.
    const double maximumSliverAreaPerSquaredDiagonal = 1e-3;
    const double maximumSliverWidthPerEdge = 0.5;

    using SurfaceTopology = AutoRemesher::SurfaceTopology;

    // Faces is indexable, and so is each face; their corners index vertices
    // 0..vertexCount-1.  Vertices no face uses are not counted.
    template <typename Faces>
    SurfaceTopology surfaceTopology(const Faces& faces, size_t vertexCount)
    {
        SurfaceTopology topology;
        const size_t unused = std::numeric_limits<size_t>::max();
        std::vector<size_t> parent(vertexCount, unused);
        const auto root = [&](size_t v) {
            while (parent[v] != v)
                v = parent[v] = parent[parent[v]];
            return v;
        };
        size_t usedVertices = 0;
        std::vector<std::pair<size_t, size_t>> edges;
        for (size_t f = 0; f < faces.size(); ++f) {
            const auto& face = faces[f];
            for (size_t i = 0; i < face.size(); ++i) {
                if (unused == parent[face[i]]) {
                    parent[face[i]] = face[i];
                    ++usedVertices;
                }
            }
            const size_t first = root(face[0]);
            for (size_t i = 0; i < face.size(); ++i) {
                parent[root(face[i])] = first;
                const size_t a = face[i], b = face[(i + 1) % face.size()];
                edges.push_back({ std::min(a, b), std::max(a, b) });
            }
        }
        for (size_t v = 0; v < vertexCount; ++v) {
            if (parent[v] == v)
                ++topology.components;
        }
        tbb::parallel_sort(edges.begin(), edges.end());
        size_t edgeCount = 0;
        for (size_t i = 0; i < edges.size();) {
            size_t j = i;
            while (j < edges.size() && edges[j] == edges[i])
                ++j;
            ++edgeCount;
            if (1 == j - i)
                ++topology.boundaryEdges;
            else if (j - i > 2)
                ++topology.nonManifoldEdges;
            i = j;
        }
        topology.eulerCharacteristic = (long long)usedVertices - (long long)edgeCount + (long long)faces.size();
        return topology;
    }

    // A flat triangle index buffer as surfaceTopology() reads faces.
    struct FlatTriangles {
        struct Triangle {
            const unsigned int* corners;
            size_t size() const { return 3; }
            size_t operator[](size_t i) const { return corners[i]; }
        };
        const std::vector<unsigned int>& indices;
        size_t size() const { return indices.size() / 3; }
        Triangle operator[](size_t f) const { return { indices.data() + 3 * f }; }
    };

    // Whether decimating a surface of topology `input` to `output` kept it:
    // one piece, no new non-manifold edge, and a closed surface stays closed.
    // On a manifold input the Euler characteristic, so the genus, is kept too
    // (a valid edge collapse keeps it, also on a border).
    bool keepsTopology(const SurfaceTopology& input, const SurfaceTopology& output)
    {
        return output.components == input.components
            && output.nonManifoldEdges <= input.nonManifoldEdges
            && (0 != input.boundaryEdges || 0 == output.boundaryEdges)
            && (0 != input.nonManifoldEdges || output.eulerCharacteristic == input.eulerCharacteristic);
    }

    // Whether a run gave the island a usable surface: one piece with some
    // faces, every edge on at most two of them, and, if the input island is
    // closed, a closed result of the same Euler characteristic (so the same
    // genus). Open islands are not held to their boundary: extraction still
    // caps short boundary loops (REFERENCE M15).
    bool isHealthyIslandResult(const SurfaceTopology& input, const std::vector<Vector3>& vertices,
        const std::vector<std::vector<size_t>>& quads)
    {
        if (quads.empty())
            return false;
        const SurfaceTopology output = surfaceTopology(quads, vertices.size());
        if (1 != output.components || 0 != output.nonManifoldEdges)
            return false;
        if (0 == input.boundaryEdges && 0 == input.nonManifoldEdges) {
            return 0 == output.boundaryEdges
                && output.eulerCharacteristic == input.eulerCharacteristic;
        }
        return true;
    }

    // The connected sets of marked edges (one guide, one mark line), each a
    // list of indices into `edges`, in the order of their first edge.
    std::vector<std::vector<size_t>> markedEdgeChains(const std::vector<std::pair<size_t, size_t>>& edges)
    {
        std::unordered_map<size_t, size_t> parents;
        const auto find = [&parents](size_t vertex) {
            auto it = parents.find(vertex);
            if (it == parents.end())
                it = parents.emplace(vertex, vertex).first;
            size_t root = vertex;
            while (parents[root] != root)
                root = parents[root];
            while (parents[vertex] != root) {
                const size_t next = parents[vertex];
                parents[vertex] = root;
                vertex = next;
            }
            return root;
        };
        for (const auto& edge : edges) {
            const size_t a = find(edge.first);
            const size_t b = find(edge.second);
            if (a != b)
                parents[std::max(a, b)] = std::min(a, b);
        }
        std::unordered_map<size_t, size_t> chainOfRoot;
        std::vector<std::vector<size_t>> chains;
        for (size_t i = 0; i < edges.size(); ++i) {
            const size_t root = find(edges[i].first);
            auto it = chainOfRoot.find(root);
            if (it == chainOfRoot.end()) {
                it = chainOfRoot.emplace(root, chains.size()).first;
                chains.emplace_back();
            }
            chains[it->second].push_back(i);
        }
        return chains;
    }

    // Per chain of segments, how many of the faces flagged in `bad` have
    // their centroid within `radius` of one of the chain's segments.
    std::vector<size_t> badFacesNearChains(const std::vector<Vector3>& vertices,
        const std::vector<std::vector<size_t>>& faces, const std::vector<char>& bad,
        const std::vector<std::vector<std::pair<Vector3, Vector3>>>& chains, double radius)
    {
        std::vector<size_t> counts(chains.size(), 0);
        const double radiusSquared = radius * radius;
        for (size_t face = 0; face < faces.size() && face < bad.size(); ++face) {
            if (!bad[face] || faces[face].empty())
                continue;
            Vector3 centroid;
            for (size_t vertex : faces[face])
                centroid += vertices[vertex];
            centroid /= (double)faces[face].size();
            for (size_t c = 0; c < chains.size(); ++c) {
                for (const auto& segment : chains[c]) {
                    const Vector3 direction = segment.second - segment.first;
                    const double lengthSquared = direction.lengthSquared();
                    double t = lengthSquared > 0.0
                        ? Vector3::dotProduct(centroid - segment.first, direction) / lengthSquared
                        : 0.0;
                    t = std::max(0.0, std::min(1.0, t));
                    if ((segment.first + direction * t - centroid).lengthSquared() <= radiusSquared) {
                        ++counts[c];
                        break;
                    }
                }
            }
        }
        return counts;
    }

    // Calls visit(point, area) for points spread over `faces` (triangles or
    // polygons, fanned): the centroids of each triangle cut into n x n, n
    // from its longest edge over `spacing` (at most 64), each with its share
    // of the triangle's area.  Of more than `maximumFaces` faces only every
    // k-th is visited.  The order is fixed, so a count of the calls numbers
    // the samples.
    template <class Visit>
    void visitAreaSamples(const std::vector<Vector3>& vertices, const std::vector<std::vector<size_t>>& faces,
        double spacing, size_t maximumFaces, Visit&& visit)
    {
        const auto sample = [&](const Vector3& a, const Vector3& b, const Vector3& c) {
            const double area = 0.5 * Vector3::crossProduct(b - a, c - a).length();
            if (!(area > 0.0))
                return;
            const double longest = std::max({ (b - a).length(), (c - b).length(), (a - c).length() });
            const size_t n = std::max<size_t>(1, std::min<size_t>(64, (size_t)std::ceil(longest / spacing)));
            const double weight = area / (double)(n * n);
            const Vector3 u = (b - a) * (1.0 / (double)n), v = (c - a) * (1.0 / (double)n);
            for (size_t i = 0; i < n; ++i) {
                for (size_t j = 0; i + j < n; ++j) {
                    // The upright sub-triangle at (i, j), and the inverted one after it.
                    for (int inverted = 0; inverted < 2; ++inverted) {
                        if (inverted && i + j + 2 > n)
                            break;
                        const double k = inverted ? 2.0 / 3.0 : 1.0 / 3.0;
                        visit(a + u * ((double)i + k) + v * ((double)j + k), weight);
                    }
                }
            }
        };
        const size_t stride = std::max<size_t>(1, (faces.size() + maximumFaces - 1) / std::max<size_t>(1, maximumFaces));
        for (size_t f = 0; f < faces.size(); f += stride) {
            const auto& face = faces[f];
            for (size_t k = 2; k < face.size(); ++k)
                sample(vertices[face[0]], vertices[face[k - 1]], vertices[face[k]]);
        }
    }

    // Share of the area of `faces` farther than `distance` from the surface
    // of `to`, over the samples of visitAreaSamples.
    double fartherAreaShare(const std::vector<Vector3>& vertices, const std::vector<std::vector<size_t>>& faces,
        const SurfaceProjector& to, double distance, double spacing, size_t maximumFaces)
    {
        double total = 0.0, farther = 0.0;
        visitAreaSamples(vertices, faces, spacing, maximumFaces, [&](const Vector3& p, double weight) {
            total += weight;
            if (!(to.distance(p, distance * 1.0001) < distance))
                farther += weight;
        });
        return total > 0.0 ? farther / total : 0.0;
    }

    // Thrown from a cancellation point and caught in remesh().  Deliberately not
    // a std::exception, so the per-island error handling doesn't take it for a
    // failed island.
    struct RemeshCancelled {
    };

    // Crease length of one stage's triangle mesh around the sharp-edge angle, for the
    // `features` record (diagnostics only; research/crease-preservation-2026-10-26.md).
    // Measured on each stage's geometry, apart from the island's FeatureEdgeSet:
    // nearTheta counts the edges within 1 deg of theta (where a test without
    // tolerance is a coin flip), geThetaMinus1 the length the set's test keeps.
    struct CreaseLengths {
        double geTheta = 0.0;
        double gtTheta = 0.0;
        double geThetaMinus1 = 0.0;
        size_t nearTheta = 0;
    };

    CreaseLengths creaseLengths(const std::vector<Vector3>& vertices,
        const std::vector<std::vector<size_t>>& triangles, double thetaDegrees)
    {
        CreaseLengths lengths;
        if (vertices.size() > (size_t)std::numeric_limits<unsigned int>::max())
            return lengths;
        // (edge key, face) pairs, sorted: never more memory than the
        // decimation that follows.
        std::vector<std::pair<uint64_t, unsigned int>> edges;
        edges.reserve(triangles.size() * 3);
        for (size_t i = 0; i < triangles.size(); ++i) {
            const auto& t = triangles[i];
            if (3 != t.size())
                continue;
            for (size_t j = 0; j < 3; ++j) {
                const auto ends = std::minmax(t[j], t[(j + 1) % 3]);
                edges.push_back({ ((uint64_t)ends.first << 32) | ends.second, (unsigned int)i });
            }
        }
        tbb::parallel_sort(edges.begin(), edges.end());
        const auto normal = [&](unsigned int f) {
            const auto& t = triangles[f];
            return Vector3::normal(vertices[t[0]], vertices[t[1]], vertices[t[2]]);
        };
        for (size_t i = 0; i + 1 < edges.size(); ++i) {
            // Only manifold edges: two faces, no third.
            if (edges[i].first != edges[i + 1].first
                || (i > 0 && edges[i - 1].first == edges[i].first)
                || (i + 2 < edges.size() && edges[i + 2].first == edges[i].first))
                continue;
            const Vector3 first = normal(edges[i].second);
            const Vector3 second = normal(edges[i + 1].second);
            if (first.isZero() || second.isZero()) // a zero-area triangle has no dihedral
                continue;
            const double degrees = Vector3::angle(first, second) * (180.0 / M_PI);
            const double length = (vertices[(size_t)(edges[i].first >> 32)]
                - vertices[(size_t)(edges[i].first & 0xffffffffu)])
                                      .length();
            if (degrees >= thetaDegrees)
                lengths.geTheta += length;
            if (degrees > thetaDegrees)
                lengths.gtTheta += length;
            if (degrees >= thetaDegrees - 1.0)
                lengths.geThetaMinus1 += length;
            if (std::fabs(degrees - thetaDegrees) < 1.0)
                ++lengths.nearTheta;
        }
        return lengths;
    }

    // The index of the nearest site to each query, by a uniform grid of about
    // two sites per cell (the sites lie on a surface).  `sites` must not be
    // empty.
    std::vector<size_t> nearestSites(const std::vector<Vector3>& sites, const std::vector<Vector3>& queries)
    {
        Vector3 low = sites[0];
        Vector3 high = sites[0];
        for (const Vector3& p : sites) {
            for (size_t k = 0; k < 3; ++k) {
                low[k] = std::min(low[k], p[k]);
                high[k] = std::max(high[k], p[k]);
            }
        }
        const double diagonal = (high - low).length();
        double cell = diagonal * std::sqrt(2.0 / (double)sites.size());
        if (!(cell > 0.0))
            cell = 1.0;
        const auto cellOf = [&](const Vector3& p, int64_t* c) {
            for (size_t k = 0; k < 3; ++k)
                c[k] = (int64_t)std::floor((p[k] - low[k]) / cell);
        };
        // 21 bits per axis, enough for the cell counts this grid makes.
        const auto keyOf = [](int64_t x, int64_t y, int64_t z) {
            return ((uint64_t)(x & 0x1fffff) << 42) | ((uint64_t)(y & 0x1fffff) << 21) | (uint64_t)(z & 0x1fffff);
        };
        std::vector<std::pair<uint64_t, size_t>> keyed(sites.size());
        for (size_t i = 0; i < sites.size(); ++i) {
            int64_t c[3];
            cellOf(sites[i], c);
            keyed[i] = { keyOf(c[0], c[1], c[2]), i };
        }
        std::sort(keyed.begin(), keyed.end());
        std::unordered_map<uint64_t, std::pair<size_t, size_t>> cells;
        cells.reserve(keyed.size());
        for (size_t i = 0; i < keyed.size();) {
            size_t j = i;
            while (j < keyed.size() && keyed[j].first == keyed[i].first)
                ++j;
            cells[keyed[i].first] = { i, j };
            i = j;
        }
        const int64_t maximumRing = (int64_t)std::ceil(diagonal / cell) + 2;
        std::vector<size_t> nearest(queries.size(), 0);
        tbb::parallel_for(tbb::blocked_range<size_t>(0, queries.size()),
            [&](const tbb::blocked_range<size_t>& range) {
                for (size_t q = range.begin(); q != range.end(); ++q) {
                    const Vector3& p = queries[q];
                    int64_t c[3];
                    cellOf(p, c);
                    double best = std::numeric_limits<double>::max();
                    size_t bestSite = 0;
                    const auto visit = [&](int64_t x, int64_t y, int64_t z) {
                        const auto found = cells.find(keyOf(x, y, z));
                        if (found == cells.end())
                            return;
                        for (size_t k = found->second.first; k < found->second.second; ++k) {
                            const double d = (sites[keyed[k].second] - p).lengthSquared();
                            if (d < best || (d == best && keyed[k].second < bestSite)) {
                                best = d;
                                bestSite = keyed[k].second;
                            }
                        }
                    };
                    // Ring r holds the cells r steps away; the next ring is at
                    // least r cells from the query.
                    for (int64_t r = 0; r <= maximumRing; ++r) {
                        for (int64_t dx = -r; dx <= r; ++dx) {
                            for (int64_t dy = -r; dy <= r; ++dy) {
                                const bool shell = std::abs(dx) == r || std::abs(dy) == r;
                                for (int64_t dz = -r; dz <= r; dz += (shell ? 1 : std::max<int64_t>(1, 2 * r)))
                                    visit(c[0] + dx, c[1] + dy, c[2] + dz);
                            }
                        }
                        if (best <= (double)(r * r) * cell * cell)
                            break;
                    }
                    if (best == std::numeric_limits<double>::max()) {
                        for (size_t i = 0; i < sites.size(); ++i) {
                            const double d = (sites[i] - p).lengthSquared();
                            if (d < best) {
                                best = d;
                                bestSite = i;
                            }
                        }
                    }
                    nearest[q] = bestSite;
                }
            });
        return nearest;
    }

    // The plan's sizes come from the continuous cover on T, which already
    // averages them over a few quads; a light average of the log edge over
    // T removes the face-to-face noise of the map (8 steps reach about one
    // quad edge at Quality's 4.5 triangles per quad; 0, 4, 16 and 32 steps
    // fit the runs' regions worse or the same, docs/PREVIEW.md §4.5).  The
    // count is kept: sum(area / edge^2) stays as before.  sum and weight hold,
    // per vertex, the area-weighted sum of its faces' edges and their area;
    // a vertex with no weight (only degenerate faces) takes no part.
    const int plannedEdgeSmoothing = 8;

    void smoothPlannedEdges(const std::vector<Vector3>& vertices, const std::vector<std::vector<size_t>>& triangles,
        const std::vector<double>& faceEdges, std::vector<double>* sum, const std::vector<double>* weight)
    {
        std::vector<double> x(vertices.size(), 0.0);
        for (size_t v = 0; v < x.size(); ++v)
            x[v] = (*weight)[v] > 0.0 ? qm_log((*sum)[v] / (*weight)[v]) : 0.0;
        std::vector<std::vector<size_t>> ring(vertices.size());
        for (const auto& t : triangles) {
            for (size_t k = 0; k < 3; ++k) {
                ring[t[k]].push_back(t[(k + 1) % 3]);
                ring[t[k]].push_back(t[(k + 2) % 3]);
            }
        }
        std::vector<double> next(x.size());
        for (int iteration = 0; iteration < plannedEdgeSmoothing; ++iteration) {
            for (size_t v = 0; v < x.size(); ++v) {
                double total = (*weight)[v] > 0.0 ? x[v] : 0.0;
                double count = (*weight)[v] > 0.0 ? 1.0 : 0.0;
                for (const size_t u : ring[v]) {
                    if ((*weight)[u] > 0.0) {
                        total += x[u];
                        count += 1.0;
                    }
                }
                next[v] = count > 0.0 ? total / count : x[v];
            }
            x.swap(next);
        }
        double before = 0.0;
        double after = 0.0;
        for (size_t f = 0; f < triangles.size(); ++f) {
            const auto& t = triangles[f];
            const double area = Vector3::area(vertices[t[0]], vertices[t[1]], vertices[t[2]]);
            if (!(faceEdges[f] > 0.0))
                continue;
            before += area / (faceEdges[f] * faceEdges[f]);
            const double edge = qm_exp((x[t[0]] + x[t[1]] + x[t[2]]) / 3.0);
            after += area / (edge * edge);
        }
        const double factor = before > 0.0 ? std::sqrt(after / before) : 1.0;
        for (size_t v = 0; v < x.size(); ++v) {
            if ((*weight)[v] > 0.0)
                (*sum)[v] = factor * qm_exp(x[v]) * (*weight)[v];
        }
    }
    // The plan's edge at the vertices of one input island, from the edges at
    // the sites (vertices of T).  Where the input is as fine as T, a vertex
    // takes its nearest site.  An input triangle wider than T's mean edge
    // covers many sites, and its corners alone see only the field there (a
    // box's eight corners, where the run makes its smallest quads, so the
    // corner value painted every face 2-3x too fine; docs/PREVIEW.md §4.6).
    // The vertices of such triangles are fitted instead: the overlay
    // interpolates vertex edges linearly over each triangle, so their values
    // are the least-squares fit of that interpolation to the plan sampled at
    // the centres of k x k equal sub-triangles (k = longest side over T's
    // mean edge, at most 32; 1 = the centre) of every triangle around them,
    // with the other vertices held at their nearest site.  A cone's fan
    // keeps its gradient to the tip; a box face shows its mean.  A small
    // pull to each vertex's area mean keeps the fit unique, a vertex stays
    // within the range of its samples, and a last scale keeps the quad
    // count the samples give.  Returns the edge per entry of
    // `vertexIds`, the island's vertices in first use.
    std::vector<double> transferPlannedEdges(const std::vector<Vector3>& sites, const std::vector<double>& siteEdges,
        double tEdge, const std::vector<Vector3>& vertices, const std::vector<std::vector<size_t>>& triangles,
        std::vector<size_t>* vertexIds)
    {
        const int maximumSplit = 32;
        const double pull = 1e-3;
        std::unordered_map<size_t, size_t> local;
        std::vector<std::array<size_t, 3>> corners;
        corners.reserve(triangles.size());
        for (const auto& triangle : triangles) {
            if (triangle.size() != 3)
                continue;
            std::array<size_t, 3> c;
            for (size_t k = 0; k < 3; ++k) {
                const auto inserted = local.emplace(triangle[k], vertexIds->size());
                if (inserted.second)
                    vertexIds->push_back(triangle[k]);
                c[k] = inserted.first->second;
            }
            corners.push_back(c);
        }
        const size_t vertexCount = vertexIds->size();
        const auto position = [&](size_t localVertex) -> const Vector3& { return vertices[(*vertexIds)[localVertex]]; };
        std::vector<int> split(corners.size(), 1);
        std::vector<size_t> fitted(vertexCount, std::numeric_limits<size_t>::max());
        size_t fittedCount = 0;
        for (size_t t = 0; t < corners.size(); ++t) {
            const Vector3& a = position(corners[t][0]);
            const Vector3& b = position(corners[t][1]);
            const Vector3& c = position(corners[t][2]);
            const double longest = std::max({ (b - a).length(), (c - b).length(), (a - c).length() });
            const double ratio = tEdge > 0.0 ? longest / tEdge : 1.0;
            const int k = std::isfinite(ratio) ? (int)std::min<double>(maximumSplit, std::ceil(ratio)) : 1;
            if (k < 2)
                continue;
            split[t] = k;
            for (const size_t v : corners[t]) {
                if (std::numeric_limits<size_t>::max() == fitted[v])
                    fitted[v] = fittedCount++;
            }
        }
        // Samples: the vertices, then each triangle around a fitted vertex
        // (barycentric weights of corners 1 and 2 kept for the fit).
        std::vector<Vector3> queries;
        queries.reserve(vertexCount);
        for (size_t v = 0; v < vertexCount; ++v)
            queries.push_back(position(v));
        std::vector<size_t> firstSample(corners.size(), 0);
        std::vector<std::pair<double, double>> weights;
        for (size_t t = 0; t < corners.size(); ++t) {
            const auto& c = corners[t];
            if (std::numeric_limits<size_t>::max() == fitted[c[0]] && std::numeric_limits<size_t>::max() == fitted[c[1]]
                && std::numeric_limits<size_t>::max() == fitted[c[2]])
                continue;
            firstSample[t] = queries.size();
            const int k = split[t];
            const Vector3& a = position(c[0]);
            const Vector3& b = position(c[1]);
            const Vector3& d = position(c[2]);
            // Centres of the k x k sub-triangles: k(k+1)/2 upright, k(k-1)/2 upside down.
            for (int i = 0; i < k; ++i) {
                for (int j = 0; i + j < k; ++j) {
                    weights.emplace_back((i + 1.0 / 3.0) / k, (j + 1.0 / 3.0) / k);
                    if (i + j + 1 < k)
                        weights.emplace_back((i + 2.0 / 3.0) / k, (j + 2.0 / 3.0) / k);
                }
            }
            for (size_t q = queries.size() - vertexCount; q < weights.size(); ++q)
                queries.push_back(a + (b - a) * weights[q].first + (d - a) * weights[q].second);
        }
        const std::vector<size_t> nearest = nearestSites(sites, queries);
        std::vector<double> edges(vertexCount);
        for (size_t v = 0; v < vertexCount; ++v)
            edges[v] = siteEdges[nearest[v]];
        if (0 == fittedCount)
            return edges;

        std::vector<Eigen::Triplet<double>> entries;
        Eigen::VectorXd rhs = Eigen::VectorXd::Zero((Eigen::Index)fittedCount);
        std::vector<double> mass(fittedCount, 0.0);
        std::vector<double> massEdge(fittedCount, 0.0);
        std::vector<double> lowest(fittedCount, std::numeric_limits<double>::max());
        std::vector<double> highest(fittedCount, 0.0);
        for (size_t t = 0; t < corners.size(); ++t) {
            const auto& c = corners[t];
            if (std::numeric_limits<size_t>::max() == fitted[c[0]] && std::numeric_limits<size_t>::max() == fitted[c[1]]
                && std::numeric_limits<size_t>::max() == fitted[c[2]])
                continue;
            const size_t count = (size_t)split[t] * (size_t)split[t];
            const double area = Vector3::area(position(c[0]), position(c[1]), position(c[2])) / (double)count;
            if (!(area > 0.0) || !std::isfinite(area))
                continue;
            for (size_t q = firstSample[t]; q < firstSample[t] + count; ++q) {
                const auto& w = weights[q - vertexCount];
                const double phi[3] = { 1.0 - w.first - w.second, w.first, w.second };
                const double sample = siteEdges[nearest[q]];
                double target = sample;
                for (size_t m = 0; m < 3; ++m) {
                    if (std::numeric_limits<size_t>::max() == fitted[c[m]])
                        target -= phi[m] * edges[c[m]];
                }
                for (size_t m = 0; m < 3; ++m) {
                    const size_t row = fitted[c[m]];
                    if (std::numeric_limits<size_t>::max() == row)
                        continue;
                    rhs[(Eigen::Index)row] += area * phi[m] * target;
                    mass[row] += area * phi[m];
                    massEdge[row] += area * phi[m] * sample;
                    lowest[row] = std::min(lowest[row], sample);
                    highest[row] = std::max(highest[row], sample);
                    for (size_t n = 0; n < 3; ++n) {
                        const size_t column = fitted[c[n]];
                        if (std::numeric_limits<size_t>::max() != column)
                            entries.emplace_back((Eigen::Index)row, (Eigen::Index)column, area * phi[m] * phi[n]);
                    }
                }
            }
        }
        for (size_t row = 0; row < fittedCount; ++row) {
            if (!(mass[row] > 0.0)) {
                entries.emplace_back((Eigen::Index)row, (Eigen::Index)row, 1.0);
                continue;
            }
            entries.emplace_back((Eigen::Index)row, (Eigen::Index)row, pull * mass[row]);
            rhs[(Eigen::Index)row] += pull * massEdge[row];
        }
        Eigen::SparseMatrix<double> system((Eigen::Index)fittedCount, (Eigen::Index)fittedCount);
        system.setFromTriplets(entries.begin(), entries.end());
        Eigen::SimplicialLDLT<Eigen::SparseMatrix<double>> solver(system);
        Eigen::VectorXd solution;
        const bool solved = Eigen::Success == solver.info() && (solution = solver.solve(rhs), Eigen::Success == solver.info());
        for (size_t v = 0; v < vertexCount; ++v) {
            const size_t row = fitted[v];
            if (std::numeric_limits<size_t>::max() == row || !(mass[row] > 0.0))
                continue;
            double value = solved ? solution[(Eigen::Index)row] : massEdge[row] / mass[row];
            if (!std::isfinite(value))
                value = massEdge[row] / mass[row];
            edges[v] = std::min(highest[row], std::max(lowest[row], value));
        }
        // An edge fit shows the mean edge, which is larger than the size of
        // the same quad count (sqrt(area / quads)) where the size varies: scale
        // the fitted vertices until the interpolation holds the samples' quads.
        for (int iteration = 0; iteration < 3; ++iteration) {
            double wanted = 0.0;
            double shown = 0.0;
            for (size_t t = 0; t < corners.size(); ++t) {
                const auto& c = corners[t];
                if (std::numeric_limits<size_t>::max() == fitted[c[0]] && std::numeric_limits<size_t>::max() == fitted[c[1]]
                    && std::numeric_limits<size_t>::max() == fitted[c[2]])
                    continue;
                const size_t count = (size_t)split[t] * (size_t)split[t];
                const double area = Vector3::area(position(c[0]), position(c[1]), position(c[2])) / (double)count;
                if (!(area > 0.0) || !std::isfinite(area))
                    continue;
                for (size_t q = firstSample[t]; q < firstSample[t] + count; ++q) {
                    const auto& w = weights[q - vertexCount];
                    const double edge = (1.0 - w.first - w.second) * edges[c[0]] + w.first * edges[c[1]] + w.second * edges[c[2]];
                    const double sample = siteEdges[nearest[q]];
                    wanted += area / (sample * sample);
                    if (edge > 0.0)
                        shown += area / (edge * edge);
                }
            }
            if (!(wanted > 0.0) || !(shown > 0.0))
                break;
            const double factor = std::sqrt(shown / wanted);
            for (size_t v = 0; v < vertexCount; ++v) {
                if (std::numeric_limits<size_t>::max() != fitted[v])
                    edges[v] *= factor;
            }
        }
        return edges;
    }

    // Conical tips (TODO 2.23): interior vertices where the angle deficit
    // (2 pi minus the angle sum) gathered within `radius` is at least
    // `minimumDeficit` and below `maximumDeficit`, the apex of a cone. Each
    // tip is the vertex with the largest own deficit of its cluster, and it
    // must hold at least half of the gathered deficit: a point, not a rounded
    // cap smaller than a quad (the fingertips of human_neutral at 10k hold 5
    // to 27 %, a subdivided cone's apex 75 %). A cluster touching a boundary
    // is left out, and so is one whose triangles do not form a cap (some
    // faces away from their mean normal): a corner of sharp edges, which the
    // feature edges hold, or folded brush input, whose angle sums mean
    // nothing (brush_box_relief had 18 such "tips"); so is one whose deficit
    // does not hold out to one and two T edges. The isotropic remesh
    // keeps tips where they are: it used to collapse and relax the apex away,
    // so the quads were laid out on a cut cone and their cap sat about one
    // quad below the tip.
    std::vector<size_t> conicalTips(const std::vector<Vector3>& vertices,
        const std::vector<std::vector<size_t>>& triangles, double radius, double minimumDeficit,
        double maximumDeficit)
    {
        const size_t n = vertices.size();
        std::vector<double> angleSum(n, 0.0);
        std::vector<std::vector<size_t>> neighbours(n);
        std::vector<std::vector<size_t>> vertexTriangles(n);
        std::unordered_map<unsigned long long, int> edgeFaces;
        const auto key = [](size_t a, size_t b) {
            return ((unsigned long long)std::min(a, b) << 32) | (unsigned long long)std::max(a, b);
        };
        for (size_t i = 0; i < triangles.size(); ++i) {
            const auto& t = triangles[i];
            if (t.size() != 3)
                continue;
            for (size_t k = 0; k < 3; ++k) {
                const size_t a = t[k], b = t[(k + 1) % 3], c = t[(k + 2) % 3];
                const Vector3 u = vertices[b] - vertices[a], w = vertices[c] - vertices[a];
                angleSum[a] += qm_atan2(Vector3::crossProduct(u, w).length(), Vector3::dotProduct(u, w));
                ++edgeFaces[key(a, b)];
                neighbours[a].push_back(b);
                vertexTriangles[a].push_back(i);
            }
        }
        const auto isCap = [&](const std::vector<size_t>& vertexSet) {
            std::vector<Vector3> normals;
            Vector3 mean;
            for (const size_t u : vertexSet)
                for (const size_t i : vertexTriangles[u]) {
                    const auto& t = triangles[i];
                    normals.push_back(Vector3::crossProduct(vertices[t[1]] - vertices[t[0]], vertices[t[2]] - vertices[t[0]]));
                    mean += normals.back();
                }
            for (const Vector3& normal : normals)
                if (Vector3::dotProduct(normal, mean) <= 0.0)
                    return false;
            return true;
        };
        std::vector<char> interior(n, 1);
        for (const auto& it : edgeFaces)
            if (it.second != 2)
                interior[(size_t)(it.first >> 32)] = interior[(size_t)(it.first & 0xffffffffu)] = 0;
        std::vector<double> deficit(n, 0.0);
        std::vector<size_t> candidates;
        const double seedDeficit = 5.0 * M_PI / 180.0;
        for (size_t v = 0; v < n; ++v) {
            if (!interior[v] || neighbours[v].empty())
                continue;
            deficit[v] = 2.0 * M_PI - angleSum[v];
            if (deficit[v] >= seedDeficit)
                candidates.push_back(v);
        }
        std::sort(candidates.begin(), candidates.end(), [&](size_t a, size_t b) {
            return deficit[a] != deficit[b] ? deficit[a] > deficit[b] : a < b;
        });
        std::vector<char> taken(n, 0);
        std::vector<size_t> tips, region;
        std::vector<char> seen(n, 0);
        // The vertices within `distance` of v, connected through the mesh,
        // into `region`; returns their deficit, `open` if one is on a boundary.
        const auto gather = [&](size_t v, double distance, bool* open) {
            region.assign(1, v);
            seen[v] = 1;
            double gathered = 0.0;
            for (size_t i = 0; i < region.size(); ++i) {
                const size_t u = region[i];
                if (!interior[u] && nullptr != open)
                    *open = true;
                gathered += deficit[u];
                for (const size_t w : neighbours[u])
                    if (!seen[w] && (vertices[w] - vertices[v]).length() <= distance) {
                        seen[w] = 1;
                        region.push_back(w);
                    }
            }
            for (const size_t u : region)
                seen[u] = 0;
            return gathered;
        };
        for (const size_t v : candidates) {
            if (taken[v])
                continue;
            bool open = false;
            const double gathered = gather(v, radius, &open);
            if (open || gathered < minimumDeficit || gathered >= maximumDeficit
                || deficit[v] < 0.5 * gathered || !isCap(region))
                continue;
            const std::vector<size_t> cluster = region;
            // A cone's flanks are developable, so the deficit gathered stays
            // that of the apex out to eight edges of T (about five quads).
            // A noise spike or a bump is ringed by negative curvature that
            // cancels it (spot_noisy, plane), and a rounded end keeps
            // gathering more (an ellipsoid's end, the sword's guard tips,
            // a sculpted horn); pinned, both cost folds around them.
            const double holdTolerance = std::max(conicalTipHoldDegrees * M_PI / 180.0, conicalTipHoldShare * gathered);
            bool holds = true;
            for (const double scale : { 2.0, 4.0, 8.0, 16.0 }) {
                if (std::abs(gather(v, scale * radius, nullptr) - gathered) > holdTolerance) {
                    holds = false;
                    break;
                }
            }
            if (!holds)
                continue;
            tips.push_back(v);
            for (const size_t u : cluster)
                taken[u] = 1;
        }
        return tips;
    }
}

const double AutoRemesher::m_defaultSharpEdgeDegrees = 90;

namespace {
    // Renumbers the marked pairs after a step that changed only triangle
    // corners (the seam weld, the pinch split): a marked edge takes the
    // corners of the first triangle side that was it.  Pairs that were no
    // edge stay as they are, for keepMarkedMeshEdges() to drop.
    void followCornerChanges(const std::vector<std::vector<size_t>>& before,
        const std::vector<std::vector<size_t>>& after,
        std::vector<std::pair<size_t, size_t>>* marked)
    {
        std::map<std::pair<size_t, size_t>, std::pair<size_t, size_t>> renamed;
        for (const auto& edge : *marked)
            renamed.emplace(std::pair<size_t, size_t>(std::minmax(edge.first, edge.second)), edge);
        std::set<std::pair<size_t, size_t>> done;
        for (size_t t = 0; t < before.size(); ++t) {
            for (size_t i = 0; i < 3; ++i) {
                const std::pair<size_t, size_t> edge = std::minmax(before[t][i], before[t][(i + 1) % 3]);
                auto found = renamed.find(edge);
                if (found != renamed.end() && done.insert(edge).second)
                    found->second = std::make_pair(after[t][i], after[t][(i + 1) % 3]);
            }
        }
        marked->clear();
        for (const auto& it : renamed)
            marked->push_back(it.second);
    }
    // Sorts the marked pairs low index first, drops repeats, and keeps those
    // that are an edge of the triangles.  Returns how many distinct pairs
    // were dropped.
    size_t keepMarkedMeshEdges(const std::vector<std::vector<size_t>>& triangles,
        std::vector<std::pair<size_t, size_t>>* marked)
    {
        for (auto& edge : *marked) {
            if (edge.first > edge.second)
                std::swap(edge.first, edge.second);
        }
        std::sort(marked->begin(), marked->end());
        marked->erase(std::unique(marked->begin(), marked->end()), marked->end());
        std::vector<std::pair<size_t, size_t>> meshEdges;
        meshEdges.reserve(triangles.size() * 3);
        for (const auto& triangle : triangles) {
            for (size_t i = 0; i < 3; ++i) {
                const size_t a = triangle[i], b = triangle[(i + 1) % 3];
                meshEdges.emplace_back(std::min(a, b), std::max(a, b));
            }
        }
        std::sort(meshEdges.begin(), meshEdges.end());
        const size_t given = marked->size();
        marked->erase(std::remove_if(marked->begin(), marked->end(),
                          [&](const std::pair<size_t, size_t>& edge) {
                              return !std::binary_search(meshEdges.begin(), meshEdges.end(), edge);
                          }),
            marked->end());
        return given - marked->size();
    }

    // The marked edges (sorted, as keepMarkedMeshEdges leaves them) of one
    // island, in the island's own vertex numbering.
    std::vector<std::pair<size_t, size_t>> islandMarkedEdges(const std::vector<std::vector<size_t>>& islandTriangles,
        const std::unordered_map<size_t, size_t>& islandIndexOfVertex,
        const std::vector<std::pair<size_t, size_t>>& marked)
    {
        std::vector<std::pair<size_t, size_t>> edges;
        if (marked.empty())
            return edges;
        for (const auto& triangle : islandTriangles) {
            for (size_t i = 0; i < 3; ++i) {
                const std::pair<size_t, size_t> edge(std::min(triangle[i], triangle[(i + 1) % 3]),
                    std::max(triangle[i], triangle[(i + 1) % 3]));
                if (!std::binary_search(marked.begin(), marked.end(), edge))
                    continue;
                const size_t a = islandIndexOfVertex.at(edge.first), b = islandIndexOfVertex.at(edge.second);
                edges.emplace_back(std::min(a, b), std::max(a, b));
            }
        }
        std::sort(edges.begin(), edges.end());
        edges.erase(std::unique(edges.begin(), edges.end()), edges.end());
        return edges;
    }
}

double AutoRemesher::calculateAverageEdgeLength(const std::vector<Vector3>& vertices,
    const std::vector<std::vector<size_t>>& faces)
{
    double sumOfLength = 0.0;
    size_t edgeCount = 0;
    for (const auto& face : faces) {
        for (size_t i = 0; i < face.size(); ++i) {
            size_t j = (i + 1) % face.size();
            sumOfLength += (vertices[face[i]] - vertices[face[j]]).length();
            ++edgeCount;
        }
    }
    if (0 == edgeCount)
        return 0.0;
    return sumOfLength / edgeCount;
}

void AutoRemesher::initializeVoxelSize()
{
    double area = calculateMeshArea(m_vertices, m_triangles);
    // m_targetTriangleCount is two per quad; T gets m_trianglesPerQuad.
    double triangleArea = area / (0.5 * m_targetTriangleCount * m_trianglesPerQuad);
    m_voxelSize = std::sqrt(triangleArea / triangleAreaPerSquaredEdge);
#if AUTO_REMESHER_DEBUG
    std::cerr << "Area: " << area << " voxelSize: " << m_voxelSize << std::endl;
#endif
}

double AutoRemesher::calculateMeshArea(const std::vector<Vector3>& vertices,
    const std::vector<std::vector<size_t>>& triangles)
{
    double area = 0.0;
    for (const auto& it : triangles) {
        area += Vector3::area(vertices[it[0]], vertices[it[1]], vertices[it[2]]);
    }
    return area;
}

double AutoRemesher::inputCleanupTolerance(const std::vector<Vector3>& vertices)
{
    if (vertices.empty())
        return 0.0;
    Vector3 lowerBound = vertices.front();
    Vector3 upperBound = vertices.front();
    for (const auto& position : vertices) {
        for (size_t i = 0; i < 3; ++i) {
            lowerBound[i] = std::min(lowerBound[i], position[i]);
            upperBound[i] = std::max(upperBound[i], position[i]);
        }
    }
    return 4.0 * FLT_EPSILON * (upperBound - lowerBound).length();
}

// Marching cubes on a binary volume puts vertices exactly on grid corners, so
// its output has zero-length edges between coincident vertices: 21 % of the
// triangles of sculpt_degenerate, 134 on blob_sym.  The cross field and the
// parametrization take such a triangle for a flip (sculpt_degenerate: 500-777
// non-quads, wrong genus), and meshopt refuses every collapse next to one.
// Only edges are collapsed: welding every coincident pair also merged the
// cat's 50 pairs where the surface touches itself, into 100 non-manifold
// edges.  A part whose topology the merge would change (an edge whose ends
// are joined some other way too) is left as it is, whole: per-edge link
// checks are not worth their cost until an input needs them.
AutoRemesher::InputCleanupStats AutoRemesher::cleanInput(const std::vector<Vector3>& vertices,
    std::vector<std::vector<size_t>>& triangles,
    double tolerance)
{
    InputCleanupStats stats;
    const size_t vertexCount = vertices.size();
    std::vector<size_t> parent(vertexCount);
    std::iota(parent.begin(), parent.end(), (size_t)0);
    const auto root = [&](size_t v) {
        while (parent[v] != v)
            v = parent[v] = parent[parent[v]];
        return v;
    };
    const double toleranceSquared = tolerance * tolerance;
    for (const auto& triangle : triangles) {
        for (size_t i = 0; i < 3; ++i) {
            const size_t a = triangle[i], b = triangle[(i + 1) % 3];
            if (a == b || (vertices[a] - vertices[b]).lengthSquared() > toleranceSquared)
                continue;
            const size_t ra = root(a), rb = root(b);
            if (ra != rb) {
                parent[std::max(ra, rb)] = std::min(ra, rb);
                ++stats.mergedVertices;
            }
        }
    }

    const auto countZeroArea = [&]() {
        for (const auto& triangle : triangles) {
            if (triangle[0] == triangle[1] || triangle[1] == triangle[2] || triangle[2] == triangle[0])
                continue;
            const Vector3 normal = Vector3::crossProduct(vertices[triangle[1]] - vertices[triangle[0]],
                vertices[triangle[2]] - vertices[triangle[0]]);
            if (0.0 == normal.x() && 0.0 == normal.y() && 0.0 == normal.z())
                ++stats.zeroAreaTriangles;
        }
    };
    if (0 == stats.mergedVertices) {
        countZeroArea();
        return stats;
    }

    // Connected parts of the input, by shared corners.
    std::vector<size_t> part(vertexCount);
    std::iota(part.begin(), part.end(), (size_t)0);
    const auto partOf = [&](size_t v) {
        while (part[v] != v)
            v = part[v] = part[part[v]];
        return v;
    };
    for (const auto& triangle : triangles) {
        for (size_t i = 1; i < 3; ++i) {
            const size_t a = partOf(triangle[0]), b = partOf(triangle[i]);
            if (a != b)
                part[std::max(a, b)] = std::min(a, b);
        }
    }

    // Each part that has a collapsed edge, before and after.  A merge stays
    // inside one part, since the merged ends share a triangle.
    std::unordered_map<size_t, std::pair<std::vector<std::vector<size_t>>, std::vector<std::vector<size_t>>>> changedParts;
    for (size_t v = 0; v < vertexCount; ++v) {
        if (root(v) != v)
            changedParts[partOf(v)];
    }
    for (const auto& triangle : triangles) {
        auto found = changedParts.find(partOf(triangle[0]));
        if (found == changedParts.end())
            continue;
        found->second.first.push_back(triangle);
        const size_t a = root(triangle[0]), b = root(triangle[1]), c = root(triangle[2]);
        if (a != b && b != c && c != a)
            found->second.second.push_back({ a, b, c });
    }
    std::unordered_map<size_t, bool> partKept;
    for (const auto& it : changedParts) {
        const bool keeps = keepsTopology(surfaceTopology(it.second.first, vertexCount),
            surfaceTopology(it.second.second, vertexCount));
        partKept[it.first] = !keeps;
        if (!keeps)
            ++stats.keptParts;
    }

    stats.mergedVertices = 0;
    for (size_t v = 0; v < vertexCount; ++v) {
        if (root(v) != v && !partKept[partOf(v)])
            ++stats.mergedVertices;
    }
    size_t kept = 0;
    for (size_t t = 0; t < triangles.size(); ++t) {
        std::vector<size_t> triangle = std::move(triangles[t]);
        const auto foundPart = partKept.find(partOf(triangle[0]));
        if (foundPart != partKept.end() && !foundPart->second) {
            for (auto& corner : triangle)
                corner = root(corner);
            if (triangle[0] == triangle[1] || triangle[1] == triangle[2] || triangle[2] == triangle[0]) {
                ++stats.droppedTriangles;
                continue;
            }
        }
        triangles[kept++] = std::move(triangle);
    }
    triangles.resize(kept);
    countZeroArea();
    return stats;
}

void AutoRemesher::orientInput(const std::vector<Vector3>& vertices,
    std::vector<std::vector<size_t>>& triangles,
    InputCleanupStats* stats)
{
    // Each triangle side as (low, high, triangle, forward), sorted, so the
    // two sides of a manifold edge sit next to each other.
    struct Side {
        size_t low;
        size_t high;
        size_t triangle;
        bool forward;
        bool operator<(const Side& other) const
        {
            return low != other.low ? low < other.low : (high != other.high ? high < other.high : triangle < other.triangle);
        }
    };
    std::vector<Side> sides;
    sides.reserve(triangles.size() * 3);
    for (size_t t = 0; t < triangles.size(); ++t) {
        for (size_t i = 0; i < 3; ++i) {
            const size_t a = triangles[t][i], b = triangles[t][(i + 1) % 3];
            if (a != b)
                sides.push_back({ std::min(a, b), std::max(a, b), t, a < b });
        }
    }
    tbb::parallel_sort(sides.begin(), sides.end());

    // Neighbours across manifold edges, and whether the two walk the edge
    // the same way (then one of them is turned against the other).
    std::vector<std::vector<std::pair<size_t, bool>>> neighbours(triangles.size());
    bool anyMismatch = false;
    for (size_t i = 0; i < sides.size();) {
        size_t j = i + 1;
        while (j < sides.size() && sides[j].low == sides[i].low && sides[j].high == sides[i].high)
            ++j;
        if (2 == j - i && sides[i].triangle != sides[i + 1].triangle) {
            const bool mismatch = sides[i].forward == sides[i + 1].forward;
            anyMismatch = anyMismatch || mismatch;
            neighbours[sides[i].triangle].push_back({ sides[i + 1].triangle, mismatch });
            neighbours[sides[i + 1].triangle].push_back({ sides[i].triangle, mismatch });
        }
        i = j;
    }
    if (!anyMismatch)
        return;

    // Breadth first over each piece: flip[t] says whether t disagrees with
    // the piece's first triangle.
    std::vector<int8_t> flip(triangles.size(), -1);
    std::vector<size_t> piece;
    for (size_t seed = 0; seed < triangles.size(); ++seed) {
        if (-1 != flip[seed])
            continue;
        piece.clear();
        piece.push_back(seed);
        flip[seed] = 0;
        bool orientable = true;
        double area[2] = { 0.0, 0.0 };
        for (size_t k = 0; k < piece.size(); ++k) {
            const size_t t = piece[k];
            area[flip[t]] += Vector3::area(vertices[triangles[t][0]], vertices[triangles[t][1]], vertices[triangles[t][2]]);
            for (const auto& neighbour : neighbours[t]) {
                const int8_t wanted = (int8_t)(flip[t] ^ (neighbour.second ? 1 : 0));
                if (-1 == flip[neighbour.first]) {
                    flip[neighbour.first] = wanted;
                    piece.push_back(neighbour.first);
                } else if (flip[neighbour.first] != wanted) {
                    orientable = false;
                }
            }
        }
        if (!orientable) {
            ++stats->nonOrientablePieces;
            continue;
        }
        // Ties keep the first triangle's side, so the result does not hang
        // on rounding of equal areas.
        const int8_t turned = area[1] > area[0] ? 0 : 1;
        for (const size_t t : piece) {
            if (turned == flip[t]) {
                std::swap(triangles[t][1], triangles[t][2]);
                ++stats->flippedTriangles;
            }
        }
    }
}

bool AutoRemesher::decimateIfTooDense(std::vector<Vector3>& vertices,
    std::vector<std::vector<size_t>>& triangles,
    const SurfaceTopology& topology,
    double voxelSize,
    double sharpEdgeDegrees,
    FeatureEdgeSet& featureEdges,
    size_t* droppedFeatureEdges,
    size_t islandIndex,
    DecimationStats* stats)
{
    if (nullptr != stats)
        ++stats->islandsConsidered;

    if (vertices.empty() || triangles.empty() || voxelSize <= 0.0)
        return false;

    if (vertices.size() > (size_t)std::numeric_limits<unsigned int>::max())
        return false;

    const double targetTriangleArea = voxelSize * voxelSize * triangleAreaPerSquaredEdge;
    if (targetTriangleArea <= 0.0)
        return false;
    const double islandTargetTriangleCount = calculateMeshArea(vertices, triangles) / targetTriangleArea;
    if (islandTargetTriangleCount < 1.0)
        return false;

    if ((double)triangles.size() < islandTargetTriangleCount * decimateTriggerRatio)
        return false;

    const size_t decimateTriangleCount = (size_t)(islandTargetTriangleCount * decimateTargetRatio);

    std::vector<unsigned int> indices;
    indices.reserve(triangles.size() * 3);
    for (const auto& triangle : triangles) {
        if (3 != triangle.size())
            return false;
        for (size_t i = 0; i < 3; ++i)
            indices.push_back((unsigned int)triangle[i]);
    }

    Vector3 lowerBound = vertices.front();
    Vector3 upperBound = vertices.front();
    for (const auto& position : vertices) {
        for (size_t i = 0; i < 3; ++i) {
            lowerBound[i] = std::min(lowerBound[i], position[i]);
            upperBound[i] = std::max(upperBound[i], position[i]);
        }
    }
    const Vector3 center = (lowerBound + upperBound) * 0.5;

    std::vector<float> positions;
    positions.reserve(vertices.size() * 3);
    for (const auto& position : vertices) {
        positions.push_back((float)(position.x() - center.x()));
        positions.push_back((float)(position.y() - center.y()));
        positions.push_back((float)(position.z() - center.z()));
    }

    std::vector<unsigned char> vertexLock;
    if (!featureEdges.empty())
        vertexLock = featureVertexLock(featureEdges, vertices.size());

    // T must keep the input's topology: a non-manifold edge in it becomes a
    // hole or a wrong genus in the output.  Plain meshopt merges vertices by
    // position (on the cat 50 coincident pairs made 100 non-manifold edges)
    // and checks collapses for flipped triangles but not for the link
    // condition, so on a thin shell or a noisy scan a collapse could join two
    // sheets into a non-manifold edge, which the isotropic remesher then
    // opened into a hole.  meshopt_SimplifyKeepTopology, our addition to the
    // vendored copy (thirdparty/meshoptimizer/README.md), does neither.
    std::vector<unsigned int> decimated(indices.size());
    float resultError = 0.0f;
    decimated.resize(meshopt_simplifyWithAttributes(decimated.data(),
        indices.data(), indices.size(),
        positions.data(), vertices.size(), sizeof(float) * 3,
        nullptr, 0, nullptr, 0,
        vertexLock.empty() ? nullptr : vertexLock.data(),
        decimateTriangleCount * 3, FLT_MAX,
        meshopt_SimplifyRegularize | meshopt_SimplifyKeepTopology, &resultError));

    if (decimated.size() < 3 || decimated.size() >= indices.size())
        return false;

    // The link condition keeps the topology of a manifold input.  If it
    // changed all the same (a non-manifold input), the island goes to the
    // isotropic remesher as it is: slower, but T keeps the input's topology.
    if (!keepsTopology(topology, surfaceTopology(FlatTriangles { decimated }, vertices.size()))) {
        if (nullptr != stats)
            ++stats->islandsKeptUndecimated;
        return false;
    }

    std::vector<size_t> outputIndexOfInput(vertices.size(), std::numeric_limits<size_t>::max());
    std::vector<Vector3> decimatedVertices;
    std::vector<std::vector<size_t>> decimatedTriangles;
    decimatedTriangles.reserve(decimated.size() / 3);
    for (size_t i = 0; i + 2 < decimated.size(); i += 3) {
        std::vector<size_t> triangle(3);
        for (size_t j = 0; j < 3; ++j) {
            const unsigned int inputIndex = decimated[i + j];
            if (std::numeric_limits<size_t>::max() == outputIndexOfInput[inputIndex]) {
                outputIndexOfInput[inputIndex] = decimatedVertices.size();
                decimatedVertices.push_back(vertices[inputIndex]);
            }
            triangle[j] = outputIndexOfInput[inputIndex];
        }
        decimatedTriangles.push_back(triangle);
    }

    if (nullptr != stats) {
        ++stats->islandsDecimated;
        stats->trianglesBefore += triangles.size();
        stats->trianglesAfter += decimatedTriangles.size();
    }
#if AUTO_REMESHER_DEBUG
    std::cerr << "Island[" << islandIndex << "]: Decimated " << triangles.size()
              << " triangles to " << decimatedTriangles.size()
              << " (target " << decimateTriangleCount
              << ", island target " << (size_t)islandTargetTriangleCount
              << "), normalized error: " << resultError << std::endl;
#else
    (void)islandIndex;
    (void)resultError;
#endif

    featureEdges = remapFeatureEdges(featureEdges, outputIndexOfInput,
        decimatedVertices, decimatedTriangles, sharpEdgeDegrees, droppedFeatureEdges);
    vertices = std::move(decimatedVertices);
    triangles = std::move(decimatedTriangles);
    return true;
}

void AutoRemesher::resample(std::vector<Vector3>& vertices,
    std::vector<std::vector<size_t>>& triangles,
    const SurfaceTopology& topology,
    double voxelSize,
    double adaptivity,
    double sharpEdgeDegrees,
    FeatureEdgeSet& featureEdges,
    SharpEdgeStats* sharpEdgeStats,
    double smoothNormalDegrees,
    size_t islandIndex,
    DecimationStats* decimationStats,
    std::atomic<long long>* adaptiveFieldTimeUs,
    const ProgressHandler* progressHandler,
    std::vector<Vector3>* decimatedVerticesOut,
    std::vector<std::vector<size_t>>* decimatedTrianglesOut,
    std::vector<Vector3>* conicalTipsOut)
{
    auto t_decimateStart = std::chrono::high_resolution_clock::now();
    decimateIfTooDense(vertices, triangles, topology, voxelSize, sharpEdgeDegrees, featureEdges,
        nullptr != sharpEdgeStats ? &sharpEdgeStats->decimationDropped : nullptr, islandIndex, decimationStats);
    if (nullptr != sharpEdgeStats)
        sharpEdgeStats->decimatedEdges = featureEdges.size();
    if (nullptr != decimationStats) {
        decimationStats->timeUs += std::chrono::duration_cast<std::chrono::microseconds>(
            std::chrono::high_resolution_clock::now() - t_decimateStart)
                                       .count();
    }

    if (nullptr != decimatedVerticesOut)
        *decimatedVerticesOut = vertices;
    if (nullptr != decimatedTrianglesOut)
        *decimatedTrianglesOut = triangles;

    auto t_fieldStart = std::chrono::high_resolution_clock::now();
    std::vector<double> vertexTargetLengths;
    if (adaptivity > 0.0 && !vertices.empty()) {
        // A target-length field redistributes the uniform triangle budget.  The
        // field is deliberately computed on the input mesh: IsotropicRemesher
        // propagates it to vertices created by edge splits.
        const double minRatio = 0.35;
        const double maxRatio = 3.0;
        const double epsilon = 1e-12;

        // Do not add face normals directly from parallel workers: adjacent
        // faces write to the same vertex.  Compute faces in parallel, then do
        // the small accumulation pass serially.
        std::vector<Vector3> faceNormals(triangles.size());
        std::vector<double> faceAreas(triangles.size(), 0.0);
        tbb::parallel_for(tbb::blocked_range<size_t>(0, triangles.size()),
            [&](const tbb::blocked_range<size_t>& range) {
                for (size_t i = range.begin(); i != range.end(); ++i) {
                    const auto& tri = triangles[i];
                    faceAreas[i] = Vector3::area(
                        vertices[tri[0]], vertices[tri[1]], vertices[tri[2]]);
                    if (faceAreas[i] > epsilon)
                        faceNormals[i] = Vector3::normal(
                            vertices[tri[0]], vertices[tri[1]], vertices[tri[2]]);
                }
            });

        std::vector<Vector3> normals(vertices.size());
        std::vector<std::vector<size_t>> neighbors(vertices.size());
        for (size_t i = 0; i < triangles.size(); ++i) {
            const auto& tri = triangles[i];
            if (faceAreas[i] <= epsilon)
                continue;
            const Vector3 weightedNormal = faceNormals[i] * faceAreas[i];
            for (size_t j = 0; j < 3; ++j) {
                normals[tri[j]] += weightedNormal;
                neighbors[tri[j]].push_back(tri[(j + 1) % 3]);
                neighbors[tri[j]].push_back(tri[(j + 2) % 3]);
            }
        }
        tbb::parallel_for(tbb::blocked_range<size_t>(0, normals.size()),
            [&](const tbb::blocked_range<size_t>& range) {
                for (size_t i = range.begin(); i != range.end(); ++i) {
                    normals[i].normalize();
                    auto& ring = neighbors[i];
                    std::sort(ring.begin(), ring.end());
                    ring.erase(std::unique(ring.begin(), ring.end()), ring.end());
                }
            });

        // Mean normal variation per unit length is less sensitive to a single
        // bad triangle than the previous maximum-one-ring estimate.
        std::vector<double> vertexCurvature(vertices.size(), 0.0);
        tbb::parallel_for(tbb::blocked_range<size_t>(0, vertices.size()),
            [&](const tbb::blocked_range<size_t>& range) {
                for (size_t v = range.begin(); v != range.end(); ++v) {
                    const auto& ring = neighbors[v];
                    if (ring.empty() || normals[v].lengthSquared() <= epsilon)
                        continue;
                    double weightedCurvature = 0.0;
                    double totalWeight = 0.0;
                    for (const auto& u : ring) {
                        const double length = (vertices[u] - vertices[v]).length();
                        if (length <= epsilon || normals[u].lengthSquared() <= epsilon)
                            continue;
                        double cosine = Vector3::dotProduct(normals[v], normals[u]);
                        cosine = std::max(-1.0, std::min(1.0, cosine));
                        weightedCurvature += qm_acos(cosine);
                        totalWeight += length;
                    }
                    if (totalWeight > epsilon)
                        vertexCurvature[v] = weightedCurvature / totalWeight;
                }
            });

        // A percentile reference prevents a few very sharp/noisy vertices from
        // making the rest of the surface appear flat.
        std::vector<double> nonZeroCurvatures;
        nonZeroCurvatures.reserve(vertexCurvature.size());
        for (double curvature : vertexCurvature) {
            if (curvature > epsilon)
                nonZeroCurvatures.push_back(curvature);
        }
        if (!nonZeroCurvatures.empty()) {
            const size_t referenceIndex = (nonZeroCurvatures.size() - 1) * 3 / 4;
            std::nth_element(nonZeroCurvatures.begin(),
                nonZeroCurvatures.begin() + referenceIndex, nonZeroCurvatures.end());
            const double curvatureReference = nonZeroCurvatures[referenceIndex];
            vertexTargetLengths.resize(vertices.size());
            std::vector<double> importance(vertices.size(), 1.0);
            const double strength = std::min(adaptivity, 2.0) * 7.0;
            tbb::parallel_for(tbb::blocked_range<size_t>(0, vertices.size()),
                [&](const tbb::blocked_range<size_t>& range) {
                    for (size_t v = range.begin(); v != range.end(); ++v) {
                        const double normalized = std::min(4.0,
                            vertexCurvature[v] / std::max(curvatureReference, epsilon));
                        importance[v] += strength * normalized * normalized;
                    }
                });

            // Keep integral(area / h^2) equal to the uniform field, which
            // preserves the budget implied by voxelSize while moving triangles
            // from flat regions to detailed ones.
            double totalArea = 0.0;
            double weightedImportance = 0.0;
            for (size_t i = 0; i < triangles.size(); ++i) {
                const auto& tri = triangles[i];
                totalArea += faceAreas[i];
                weightedImportance += faceAreas[i] * (importance[tri[0]] + importance[tri[1]] + importance[tri[2]]) / 3.0;
            }
            if (totalArea > epsilon) {
                const double averageImportance = weightedImportance / totalArea;
                for (size_t v = 0; v < vertices.size(); ++v) {
                    double multiplier = std::sqrt(averageImportance / importance[v]);
                    multiplier = std::max(minRatio, std::min(maxRatio, multiplier));
                    vertexTargetLengths[v] = voxelSize * multiplier;
                }
            } else {
                vertexTargetLengths.clear();
            }
        }
    }
    if (nullptr != adaptiveFieldTimeUs) {
        *adaptiveFieldTimeUs += std::chrono::duration_cast<std::chrono::microseconds>(
            std::chrono::high_resolution_clock::now() - t_fieldStart)
                                    .count();
    }

#if AUTO_REMESHER_DEBUG
    std::cerr << "Island[" << islandIndex << "]: Uniformly remeshing on target edge length: " << voxelSize << std::endl;
#endif
    IsotropicRemesher isotropicRemesher(vertices, triangles);
    if (nullptr != progressHandler && *progressHandler)
        isotropicRemesher.setProgressHandler(*progressHandler);
    const std::vector<size_t> tips = conicalTips(vertices, triangles,
        conicalTipRadius * voxelSize, conicalTipDegrees * M_PI / 180.0, needleTipDegrees * M_PI / 180.0);
    if (nullptr != decimationStats)
        decimationStats->conicalTips += tips.size();
    if (nullptr != conicalTipsOut) {
        conicalTipsOut->clear();
        for (const size_t v : tips)
            conicalTipsOut->push_back(vertices[v]);
    }
    if (!tips.empty())
        isotropicRemesher.setPinnedVertices(&tips);
    isotropicRemesher.setTargetEdgeLength(voxelSize);
    if (!vertexTargetLengths.empty())
        isotropicRemesher.setVertexTargetEdgeLengths(&vertexTargetLengths);
    featureEdges = filterDetectedChains(featureEdges, vertices, triangles, voxelSize,
        nullptr != sharpEdgeStats ? &sharpEdgeStats->filtered : nullptr);
    // Perforations (TODO 2.34): the rims of small holes in a crowd are
    // creases a few T edges around, and a crease the field must follow that
    // tightly breaks it (a plate with 8 x 8 holes at 2500 quads: one hole in
    // six of the output closed, 4 % of the surface lost).  Dropped before the
    // remesh, the rims stay where they are as surface; on T's set alone the
    // remesh has already bent the surface around them and nothing changes.
    // A lone small hole keeps its rims: without them it closes (a plate with
    // one 0.6 hole at 2500 quads), and so may a pair (two 0.6 holes 1.5
    // apart at 1000 quads lost the genus in 4 of 6 replicates instead of 2).
    // So a loop goes only when at least five such loops lie within its own
    // length: three holes through a thin plate, two rims each, with room
    // for a hole at the edge of a perforation to see fewer neighbours.
    constexpr double kSmallLoopEdges = 13.0;
    constexpr size_t kCrowdedLoops = 5;
    constexpr double kCrowdRadiusPerLoopLength = 1.0;
    featureEdges = dropSmallClosedLoops(featureEdges, vertices, kSmallLoopEdges * voxelSize, kCrowdedLoops,
        kCrowdRadiusPerLoopLength, nullptr != sharpEdgeStats ? &sharpEdgeStats->smallLoops : nullptr);
    isotropicRemesher.setFeatureEdges(featureEdges);
    isotropicRemesher.setSmoothNormalDegrees(smoothNormalDegrees);
    isotropicRemesher.remesh();
    vertices = isotropicRemesher.remeshedVertices();
    triangles = isotropicRemesher.remeshedTriangles();
    featureEdges = reclassifyFeatureEdges(isotropicRemesher.featureEdges(), vertices, triangles,
        sharpEdgeDegrees, nullptr != sharpEdgeStats ? &sharpEdgeStats->classified : nullptr);
    // Three edges, not one: on the sculpt set pieces of one to three edges
    // still cost the map (sculpt_decimated 2k Hausdorff x2.8 at one edge,
    // x1.3 at three) and no cad or primitives crease is that short.
    constexpr double kMinFeatureComponentEdges = 3.0;
    featureEdges = dropShortFeatureComponents(featureEdges, vertices, kMinFeatureComponentEdges * voxelSize,
        nullptr != sharpEdgeStats ? &sharpEdgeStats->tShort : nullptr);
    if (nullptr != sharpEdgeStats) {
        sharpEdgeStats->carried = isotropicRemesher.featureEdges().size();
    }
#if AUTO_REMESHER_DEBUG
    std::cerr << "Island[" << islandIndex << "]: Uniformly remesh done, vertex count: " << vertices.size() << " triangle count: " << triangles.size() << std::endl;
#endif
}

void AutoRemesher::updateProgress(size_t threadIndex, float progress, const char* status)
{
    if (nullptr == m_progressHandler)
        return;

    std::lock_guard<std::mutex> lock(m_progressMutex);
    if (threadIndex >= m_threadProgress.size())
        return;
    if (nullptr != status && '\0' != status[0])
        m_threadStatus[threadIndex] = status;
    if (progress > m_threadProgress[threadIndex]) {
        m_progressSum += (double)(progress - m_threadProgress[threadIndex])
            * m_threadProgressWeights[threadIndex];
        m_threadProgress[threadIndex] = progress;
    }

    const double overall = parallelPhaseBegin
        + (parallelPhaseEnd - parallelPhaseBegin) * std::min(1.0, std::max(0.0, m_progressSum));

    // Steps now report many times per island, so only wake the UI when the bar
    // would actually move or the status line would change.
    const int permille = (int)(overall * 1000.0);
    const char* islandStatus = m_threadStatus[threadIndex];
    if (permille == m_reportedPermille && islandStatus == m_reportedStatus)
        return;
    m_reportedPermille = permille;
    m_reportedStatus = islandStatus;

    // With several islands in flight, the run as a whole is only as far along as
    // its slowest island, so that is the step worth naming.
    size_t slowest = threadIndex;
    for (size_t i = 0; i < m_threadProgress.size(); ++i) {
        if (m_threadProgress[i] < m_threadProgress[slowest])
            slowest = i;
    }
    const char* name = m_threadStatus[slowest];
    m_progressHandler(m_tag, (float)overall, nullptr != name ? name : "");
}

float AutoRemesher::planReadyProgress() const
{
    if (!m_planReadyHandler || m_planOnly)
        return 0.0f;
    return parallelPhaseBegin + (parallelPhaseEnd - parallelPhaseBegin) * islandStages(true).planEnd;
}

void AutoRemesher::throwIfCancelled() const
{
    if (m_cancelCheck && m_cancelCheck())
        throw RemeshCancelled();
}

ProgressHandler AutoRemesher::makeStageProgress(size_t islandIndex, float begin, float end, float stageOrder)
{
    return [this, islandIndex, begin, end, stageOrder,
               lastTime = std::chrono::high_resolution_clock::now(),
               lastName = (const char*)nullptr,
               lastOrder = 0.0f](float fraction, const char* name) mutable {
        // Every stage reports between its steps, so this is where a running
        // island notices a cancellation.  The stages only hold memory through
        // RAII here, which the unwinding frees.
        throwIfCancelled();
        const auto now = std::chrono::high_resolution_clock::now();
        if (nullptr != lastName) {
            accumulateStageTime(lastName, lastOrder,
                std::chrono::duration_cast<std::chrono::microseconds>(now - lastTime).count());
        }
        lastTime = now;
        lastName = name;
        lastOrder = stageOrder + fraction;
        updateProgress(islandIndex, begin + (end - begin) * fraction, name);
    };
}

void AutoRemesher::accumulateStageTime(const char* name, float order, long long microseconds)
{
    if (nullptr == name || '\0' == name[0])
        return;
    std::lock_guard<std::mutex> lock(m_stageTimingMutex);
    for (auto& it : m_stageTimes) {
        if (it.name == name) {
            it.microseconds += microseconds;
            return;
        }
    }
    m_stageTimes.push_back({ name, order, microseconds });
}

bool AutoRemesher::remesh()
{
    m_cancelled = false;
    m_planWaitUs = 0;
    m_diagnostics.clear();
    try {
        return remeshIslands();
    } catch (const RemeshCancelled&) {
        m_cancelled = true;
    } catch (...) {
        // TBB without exact exception propagation rethrows a cancellation from
        // a worker thread as a different type, so go by the check instead.
        if (!(m_cancelCheck && m_cancelCheck()))
            throw;
        m_cancelled = true;
    }
    std::cerr << "Remesh cancelled" << std::endl;
    return false;
}

bool AutoRemesher::remeshIslands()
{
    // Validate inputs before any sizing math. In particular a zero target
    // triangle count would divide by zero in initializeVoxelSize().
    const char* invalidInputReason = nullptr;
    // A prepared input from other fold settings would be another input.
    if (nullptr != m_preparedInput
        && (m_preparedInput->repairFolds != m_repairInputFolds
            || m_preparedInput->flattenSpikes != (m_repairInputFolds && m_flattenSpikes)))
        m_preparedInput.reset();
    // A prepared input was checked when it was made.
    const bool prepared = nullptr != m_preparedInput;
    m_usedPreparedInput = prepared;
    if (!prepared && m_vertices.empty())
        invalidInputReason = "input mesh has no vertices";
    else if (!prepared && m_triangles.empty())
        invalidInputReason = "input mesh has no triangles";
    else if (0 == m_targetTriangleCount)
        invalidInputReason = "target triangle count must be greater than zero";
    else if (!(m_trianglesPerQuad > 0.0) || !std::isfinite(m_trianglesPerQuad))
        invalidInputReason = "triangles per quad must be a positive number";
    if (nullptr != invalidInputReason) {
        std::cerr << "Invalid remesh input: " << invalidInputReason << std::endl;
        if (nullptr != m_progressHandler)
            m_progressHandler(m_tag, 1.0, invalidInputReason);
        return false;
    }
    throwIfCancelled();
    auto t_start = std::chrono::high_resolution_clock::now();
    const double cpuStart = processCpuSeconds();
    // The plan reports on these; the pinch split appends vertices after them.
    size_t givenVertexCount = m_vertices.size();
    size_t markedEdgesGiven = m_markedEdges.size();
    InputCleanupStats cleanup;
    FoldRepair::Stats folds;
    bool foldsSurveyed = false;
    std::vector<std::vector<std::vector<size_t>>> trianglesIslands;
    if (prepared) {
        PreparedInput& input = *m_preparedInput;
        m_vertices = std::move(input.vertices);
        m_triangles = std::move(input.triangles);
        m_markedEdges = std::move(input.markedEdges);
        trianglesIslands = std::move(input.islands);
        givenVertexCount = input.givenVertexCount;
        markedEdgesGiven = input.markedEdgesGiven;
        m_ignoredMarkedEdgeCount = input.ignoredMarkedEdgeCount;
        cleanup = input.cleanup;
        folds = input.folds;
        foldsSurveyed = input.foldsSurveyed;
        m_preparedInput.reset();
    } else {
        // Triangles that use a vertex twice go before anything reads edges: they
        // have no third edge, and every later step assumes three.
        const size_t repeatedCornerTriangles = removeRepeatedCornerTriangles(m_triangles);
        if (0 != repeatedCornerTriangles)
            std::cerr << "Input cleanup: removed " << repeatedCornerTriangles
                      << " faces that use a vertex twice" << std::endl;

        // Open seams first: welding can leave zero-length edges and duplicate
        // triangles, which the next two steps remove.  Pinched vertices are split
        // last, once no merge can make new ones.
        // The marked edges follow the weld and the split; a copy of the
        // triangles is kept only when there are marks.
        std::vector<std::vector<size_t>> trianglesBefore;
        if (!m_markedEdges.empty())
            trianglesBefore = m_triangles;
        const SeamWeldStats seams = weldSeams(m_vertices, m_triangles,
            seamWeldRelativeTolerance * usedBoundingDiagonal(m_vertices, m_triangles));
        if (!m_markedEdges.empty() && 0 != seams.weldedVertices)
            followCornerChanges(trianglesBefore, m_triangles, &m_markedEdges);
        cleanup = cleanInput(m_vertices, m_triangles, inputCleanupTolerance(m_vertices));
        cleanup.repeatedCornerTriangles = repeatedCornerTriangles;
        cleanup.weldedEdges = seams.weldedEdges;
        cleanup.weldedVertices = seams.weldedVertices;
        cleanup.weldKeptParts = seams.keptParts;
        // A duplicate triangle makes its edges non-manifold, so a mesh without
        // such an edge skips the sort.
        if (0 != seams.nonManifoldEdges)
            cleanup.duplicateTriangles = removeDuplicateTriangles(m_triangles);
        if (!m_markedEdges.empty())
            trianglesBefore = m_triangles;
        cleanup.splitVertices = splitPinchedVertices(m_vertices, m_triangles);
        if (!m_markedEdges.empty() && 0 != cleanup.splitVertices)
            followCornerChanges(trianglesBefore, m_triangles, &m_markedEdges);
        trianglesBefore = std::vector<std::vector<size_t>>();
        orientInput(m_vertices, m_triangles, &cleanup);
        // A marked edge between two vertices the cleanup merged is gone with it.
        m_ignoredMarkedEdgeCount = m_markedEdges.empty() ? 0 : keepMarkedMeshEdges(m_triangles, &m_markedEdges);
        if (m_triangles.empty()) {
            std::cerr << "Input mesh has only degenerate triangles" << std::endl;
            if (nullptr != m_progressHandler)
                m_progressHandler(m_tag, 1.0, "Input mesh has only degenerate triangles");
            return false;
        }
    }

    // After orientation: the fold test is a sign test.  Moves vertices only.
    // Always detected, so the report can say where the input folds; only
    // repaired when asked for.
    // A prepared input has had its repair, and its survey unless a plan
    // made it.
    bool foldsSurveyAdded = false;
    if (!prepared || (!foldsSurveyed && !m_planOnly)) {
        if (nullptr != m_progressHandler)
            m_progressHandler(m_tag, 0.0f, m_repairInputFolds ? "Repairing folded input" : "Checking for folded input");
        FoldRepair::Options foldOptions;
        foldOptions.flattenSpikes = m_flattenSpikes;
        // A plan has no report to put the survey in (5.6 s of a 2M-triangle plan).
        folds = m_repairInputFolds
            ? FoldRepair::repair(&m_vertices, m_triangles, foldOptions)
            : (m_planOnly ? FoldRepair::Stats() : FoldRepair::survey(m_vertices, m_triangles, foldOptions));
        foldsSurveyed = m_repairInputFolds || !m_planOnly;
        foldsSurveyAdded = prepared;
    }
    // The spikes' largest drop in quad edges: sqrt(area per target quad).
    double spikeDropQuads = 0.0;
    if (folds.flattenedSpikes > 0 && m_targetTriangleCount > 0) {
        double area = 0.0;
        for (const std::vector<size_t>& t : m_triangles)
            area += 0.5 * Vector3::crossProduct(m_vertices[t[1]] - m_vertices[t[0]], m_vertices[t[2]] - m_vertices[t[0]]).length();
        const double quadEdge = std::sqrt(area / (0.5 * m_targetTriangleCount));
        if (quadEdge > 0.0)
            spikeDropQuads = folds.maximumSpikeDrop / quadEdge;
    }
    throwIfCancelled();

    // Each label names the step that is about to run, not the one that just
    // finished, so the status line matches what the process is actually doing.
    if (nullptr != m_progressHandler)
        m_progressHandler(m_tag, 0.0f, "Computing voxel size");
    auto t_voxelStart = std::chrono::high_resolution_clock::now();
    initializeVoxelSize();
    auto t_voxelEnd = std::chrono::high_resolution_clock::now();

    if (nullptr != m_progressHandler)
        m_progressHandler(m_tag, 0.01f, "Splitting mesh into islands");
    auto t_splitStart = std::chrono::high_resolution_clock::now();
    if (!prepared)
        MeshSeparator::splitToIslands(m_triangles, trianglesIslands);
    if (m_preparedInputSink && (!prepared || foldsSurveyAdded)) {
        // Lent to the sink and taken back, so nothing is copied.
        PreparedInput state;
        state.repairFolds = m_repairInputFolds;
        state.flattenSpikes = m_repairInputFolds && m_flattenSpikes;
        state.vertices = std::move(m_vertices);
        state.triangles = std::move(m_triangles);
        state.markedEdges = std::move(m_markedEdges);
        state.islands = std::move(trianglesIslands);
        state.givenVertexCount = givenVertexCount;
        state.markedEdgesGiven = markedEdgesGiven;
        state.ignoredMarkedEdgeCount = m_ignoredMarkedEdgeCount;
        state.cleanup = cleanup;
        state.foldsSurveyed = foldsSurveyed;
        state.folds = folds;
        const auto takeBack = [&]() {
            m_vertices = std::move(state.vertices);
            m_triangles = std::move(state.triangles);
            m_markedEdges = std::move(state.markedEdges);
            trianglesIslands = std::move(state.islands);
        };
        try {
            m_preparedInputSink(state);
        } catch (...) {
            takeBack();
            throw;
        }
        takeBack();
    }
    auto t_afterSplit = std::chrono::high_resolution_clock::now();

    if (trianglesIslands.empty()) {
        std::cerr << "Input mesh is empty" << std::endl;
        if (nullptr != m_progressHandler)
            m_progressHandler(m_tag, 1.0, "Input mesh is empty");
        return false;
    }

#if AUTO_REMESHER_DEBUG
    std::cerr << "Split to islands: " << trianglesIslands.size() << std::endl;
#endif

    struct IslandContext {
        std::vector<Vector3> vertices;
        std::vector<std::vector<size_t>> triangles;
        // Taken before resampling replaces vertices and triangles.
        QuadExtractor::Boundary inputBoundary;
        // Of the surface the island is remeshed from: its input, or its
        // envelope (enveloped below).
        SurfaceTopology inputTopology;
        long long inputTwiceHandles = -1;
        // Of the input itself, which the report compares the output with.
        SurfaceTopology originalTopology;
        long long originalTwiceHandles = -1;
        // Remeshed on its envelope, which the quads are then projected onto
        // instead of the input.
        bool enveloped = false;
        std::vector<Vector3> envelopeVertices;
        std::vector<std::vector<size_t>> envelopeTriangles;
        double envelopeCellSize = 0.0;
        // Closing radius used, in quad widths.
        double envelopeRadius = 0.0;
        size_t envelopeDroppedTriangles = 0;
        // Shares checked after remeshing (maximumUnfaithfulShare): of the
        // first result, and of the envelope's if it was tried; -1 if not.
        double firstUnfaithfulShare = -1.0;
        double envelopeUnfaithfulShare = -1.0;
        double voxelSize;
        double area;
        // Of the island's bounding box.
        double diagonal = 0.0;
        // A sliver: not remeshed, comes out empty.
        bool leftOut = false;
        // The quads of its area share, before the small-island floor.
        double shareQuadCount = 0.0;
        double targetQuadCount;
        double scaling;
        double adaptivity;
        double anisotropy;
        double sharpEdgeDegrees;
        double smoothNormalDegrees;
        // The island's sharp edges, in its own vertex numbering: classified
        // once here, on the input, and carried to T by resampleIsland.
        FeatureEdgeSet featureEdges;
        // Input vertex of each island vertex.
        std::vector<size_t> inputVertices;
        // The user's marked edges in the island's input vertex numbering
        // (they join featureEdges as hard edges, islandFeatureEdges), and
        // how many hard edges T has.
        std::vector<std::pair<size_t, size_t>> markedEdges;
        size_t inputMarkedEdgeCount = 0;
        size_t isotropicMarkedEdgeCount = 0;
        // Keep parts: no cone pair is cancelled within protectedRadius of
        // these points (the input an earlier run of the island lost).
        std::vector<Vector3> protectedPoints;
        double protectedRadius = 0.0;
        // Cleared for the run without marks (marked-edge fallback below).
        bool followMarks = true;
        // Marked length over the length of all edges of the planned quads,
        // 2 area / h for a quad width h (applyMarkedEdgeDensity).
        double markedEdgeDensity = 0.0;
        bool markedEdgesTooDense = false;
    };

    // Copies one island out of the input, with its own vertex numbering.
    const auto buildIslandContext = [&](size_t islandIndex, IslandContext& context) {
        const auto& island = trianglesIslands[islandIndex];
        context.vertices.clear();
        context.inputVertices.clear();
        context.triangles.clear();
        context.triangles.reserve(island.size());
        std::unordered_map<size_t, size_t> oldToNewVertexMap;
        oldToNewVertexMap.reserve(island.size() * 2);
        for (const auto& face : island) {
            std::vector<size_t> triangle;
            triangle.reserve(3);
            for (size_t i = 0; i < 3; ++i) {
                auto insertResult = oldToNewVertexMap.insert({ face[i], context.vertices.size() });
                if (insertResult.second) {
                    context.vertices.push_back(m_vertices[face[i]]);
                    context.inputVertices.push_back(face[i]);
                }
                triangle.push_back(insertResult.first->second);
            }
            context.triangles.push_back(std::move(triangle));
        }
        context.area = calculateMeshArea(context.vertices, context.triangles);
        context.diagonal = usedBoundingDiagonal(context.vertices, context.triangles);
        context.inputTopology = surfaceTopology(context.triangles, context.vertices.size());
        context.inputTwiceHandles = 0 == context.inputTopology.nonManifoldEdges
            ? twiceHandleCount(context.vertices.size(), context.triangles)
            : -1;
        context.originalTopology = context.inputTopology;
        context.originalTwiceHandles = context.inputTwiceHandles;
        context.inputBoundary = QuadExtractor::findBoundary(context.vertices, context.triangles);
        context.markedEdges = islandMarkedEdges(island, oldToNewVertexMap, m_markedEdges);
        context.inputMarkedEdgeCount = context.markedEdges.size();

        context.scaling = m_scaling;
        context.voxelSize = m_voxelSize;
        context.adaptivity = m_adaptivity;
        context.anisotropy = m_anisotropy;
        context.sharpEdgeDegrees = m_sharpEdgeDegrees;
        context.smoothNormalDegrees = m_smoothNormalDegrees;
        context.featureEdges = classifySharpEdges(context.vertices, context.triangles, context.sharpEdgeDegrees);
    };

    // Marks the quads cannot follow as a whole: an FBX import marks most edges
    // Sharp, and following them all costs minutes and folds the result.
    // Above a quarter of the quad edges the island's marks are not used.
    const auto applyMarkedEdgeDensity = [](IslandContext& context) {
        if (context.markedEdges.empty() || context.targetQuadCount <= 0.0 || context.area <= 0.0)
            return;
        double length = 0.0;
        for (const auto& edge : context.markedEdges)
            length += (context.vertices[edge.first] - context.vertices[edge.second]).length();
        const double quadWidth = std::sqrt(context.area / context.targetQuadCount);
        context.markedEdgeDensity = length * quadWidth / (2.0 * context.area);
        if (context.markedEdgeDensity > maximumMarkedEdgeDensity) {
            context.markedEdges.clear();
            context.followMarks = false;
            context.markedEdgesTooDense = true;
        }
    };

    // Whether the island's holes and handles need more quads than it is
    // asked for (minimumQuadsPerNegativeEuler).
    const auto needsEnvelope = [&](const IslandContext& context) {
        return !context.leftOut && context.targetQuadCount > 0.0 && context.area > 0.0
            && context.originalTopology.eulerCharacteristic < 0
            && context.targetQuadCount < minimumQuadsPerNegativeEuler * (double)(-context.originalTopology.eulerCharacteristic);
    };

    // Replaces the island's surface by its envelope at the island's quad
    // width.  The envelope has no sharp edges (its cell steps are not
    // creases) and no marks (they lie on the input), and the report still
    // compares the output with the input.  Left as it was if no envelope
    // comes out.
    // The island's envelope at a closing radius of `radius` quad widths;
    // false if the grid cannot hold it (a grid capped at
    // maximumEnvelopeGridNodes may be too coarse for one radius and fine for
    // a larger one).
    const auto envelopeAt = [&](const IslandContext& context, double radius, EnvelopeResult* envelope) {
        const double quadWidth = std::sqrt(context.area / context.targetQuadCount);
        return buildEnvelope(context.vertices, context.triangles, radius * quadWidth,
            envelopeOffset * quadWidth, envelopeCellSize * quadWidth, maximumEnvelopeGridNodes, envelope);
    };
    const auto useEnvelope = [&](IslandContext& context, EnvelopeResult&& envelope, double radius) {
        context.enveloped = true;
        context.envelopeRadius = radius;
        context.envelopeCellSize = envelope.cellSize;
        context.envelopeDroppedTriangles = envelope.droppedTriangles;
        context.vertices = envelope.vertices;
        context.triangles = envelope.triangles;
        context.envelopeVertices = std::move(envelope.vertices);
        context.envelopeTriangles = std::move(envelope.triangles);
        context.inputVertices.clear();
        context.inputTopology = surfaceTopology(context.triangles, context.vertices.size());
        context.inputTwiceHandles = 0 == context.inputTopology.nonManifoldEdges
            ? twiceHandleCount(context.vertices.size(), context.triangles)
            : -1;
        context.inputBoundary = QuadExtractor::findBoundary(context.vertices, context.triangles);
        context.featureEdges = FeatureEdgeSet();
        context.markedEdges.clear();
        context.followMarks = false;
    };
    const auto envelopeEuler = [&](const EnvelopeResult& envelope) {
        return surfaceTopology(envelope.triangles, envelope.vertices.size()).eulerCharacteristic;
    };
    // The bound's envelope: the smallest closing radius whose envelope the
    // island's quads can hold, else the largest that builds.
    const auto applyEnvelope = [&](IslandContext& context) {
        EnvelopeResult envelope;
        double used = 0.0;
        for (double radius = envelopeClosingRadius; radius <= maximumEnvelopeClosingRadius * 1.0001; radius *= envelopeClosingGrowth) {
            EnvelopeResult attempt;
            if (!envelopeAt(context, radius, &attempt))
                continue;
            envelope = std::move(attempt);
            used = radius;
            const long long euler = envelopeEuler(envelope);
            if (euler >= 0 || context.targetQuadCount >= minimumQuadsPerNegativeEuler * (double)(-euler))
                break;
        }
        if (!(used > 0.0))
            return false;
        useEnvelope(context, std::move(envelope), used);
        return true;
    };

    // The island's sharp edges with its followed marks as hard edges
    // (FeatureEdgeSet::Hard), in its input vertex numbering.
    const auto islandFeatureEdges = [](const IslandContext& context) {
        FeatureEdgeSet set = context.featureEdges;
        if (!context.followMarks || context.markedEdges.empty())
            return set;
        // RESEARCH: AR_SNAP_REACH (in quad widths) switches the crease snap on.
        const char* reachEnv = std::getenv("AR_SNAP_REACH");
        const double quadWidth = context.targetQuadCount > 0.0 && context.area > 0.0
            ? std::sqrt(context.area / context.targetQuadCount) : 0.0;
        const double reach = nullptr != reachEnv ? std::atof(reachEnv) * quadWidth : 0.0;
        CreaseSnapStats snapStats;
        set = snapMarksToCreases(context.featureEdges, context.markedEdges, context.vertices, context.triangles,
            reach, &snapStats);
        if (std::getenv("AR_FS_DEBUG"))
            fprintf(stderr, "FSDBG8 snap reach=%g marks=%zu dropped=%zu hardened=%zu bridges=%zu unbridged=%zu\n",
                reach, context.markedEdges.size(), snapStats.marksDropped, snapStats.creaseEdgesHardened,
                snapStats.bridgeEdges, snapStats.unbridgedEnds);
        return set;
    };

    if (nullptr != m_progressHandler)
        m_progressHandler(m_tag, 0.02f, "Building island contexts");
    // Islands are compacted independently of each other, and writing into a
    // pre-sized vector by index keeps them in the original order.
    std::vector<IslandContext> islandContexes(trianglesIslands.size());
    tbb::parallel_for(tbb::blocked_range<size_t>(0, trianglesIslands.size()),
        [&](const tbb::blocked_range<size_t>& range) {
            for (size_t islandIndex = range.begin(); islandIndex != range.end(); ++islandIndex)
                buildIslandContext(islandIndex, islandContexes[islandIndex]);
        });
    // Callers ask for two triangles per quad. Each island is asked for its
    // input area's share of the quads, rather than for a density over its
    // remeshed area, so the counts add up to the request even where
    // remeshing smooths noise away or decimation loses area. A small island
    // is raised to minimumIslandTriangleCount, which also shortens its edges.
    double totalIslandArea = 0.0;
    for (const auto& context : islandContexes)
        totalIslandArea += context.area;
    for (auto& context : islandContexes) {
        const double shareTriangleCount = totalIslandArea > 0.0
            ? m_targetTriangleCount * context.area / totalIslandArea
            : 0.0;
        context.shareQuadCount = 0.5 * shareTriangleCount;
        const double floorTriangleCount = std::min(minimumIslandTriangleCount, (double)context.triangles.size());
        if (shareTriangleCount >= floorTriangleCount || context.area <= 0.0) {
            context.targetQuadCount = 0.5 * shareTriangleCount;
            continue;
        }
        // T keeps the resolution's triangles per quad, as on every other island.
        context.targetQuadCount = 0.5 * floorTriangleCount;
        context.voxelSize = std::sqrt(context.area
            / (context.targetQuadCount * m_trianglesPerQuad * triangleAreaPerSquaredEdge));
    }
    size_t sliverIslands = 0;
    m_leftOutVertices.clear();
    for (size_t i = 0; i < islandContexes.size(); ++i) {
        auto& context = islandContexes[i];
        if (!(context.area < maximumSliverAreaPerSquaredDiagonal * context.diagonal * context.diagonal)
            || !(context.area < maximumSliverWidthPerEdge * context.voxelSize * context.diagonal))
            continue;
        for (const auto& triangle : trianglesIslands[i])
            m_leftOutVertices.insert(m_leftOutVertices.end(), triangle.begin(), triangle.end());
        context.leftOut = true;
        context.vertices.clear();
        context.triangles.clear();
        context.targetQuadCount = 0.0;
        context.markedEdges.clear();
        context.followMarks = false;
        ++sliverIslands;
    }
    // What the floor adds: on a model of many tiny parts (chain mail, a cloud
    // of crumbs) it is several times the target, and Target Quads does not
    // change it, so the report says so (TODO G13).
    m_floorRaisedIslandCount = 0;
    m_floorExtraQuadShare = 0.0;
    {
        double extraQuads = 0.0;
        for (const auto& context : islandContexes) {
            if (context.leftOut || !(context.targetQuadCount > context.shareQuadCount))
                continue;
            ++m_floorRaisedIslandCount;
            extraQuads += context.targetQuadCount - context.shareQuadCount;
        }
        if (m_targetTriangleCount > 0.0)
            m_floorExtraQuadShare = extraQuads / (0.5 * m_targetTriangleCount);
    }
    tbb::parallel_for(tbb::blocked_range<size_t>(0, islandContexes.size()),
        [&](const tbb::blocked_range<size_t>& range) {
            for (size_t i = range.begin(); i != range.end(); ++i) {
                if (needsEnvelope(islandContexes[i]))
                    applyEnvelope(islandContexes[i]);
            }
        });
    for (auto& context : islandContexes)
        applyMarkedEdgeDensity(context);
    auto t_buildEnd = std::chrono::high_resolution_clock::now();
    throwIfCancelled();
    if (nullptr != m_progressHandler)
        m_progressHandler(m_tag, parallelPhaseBegin, "Remeshing uniformly");

    std::atomic<long long> resampleTime(0);
    std::atomic<long long> adaptiveFieldTime(0);
    std::atomic<long long> parameterizeTimeAccumulated(0);
    std::atomic<long long> extractTimeAccumulated(0);
    DecimationStats decimationStats;
    DecimationStats retryDecimationStats;

    m_threadProgressWeights.assign(islandContexes.size(), 1.0f);
    for (size_t i = 0; i < islandContexes.size(); ++i) {
        if (!m_triangles.empty())
            m_threadProgressWeights[i] = (float)(((double)islandContexes[i].triangles.size() / m_triangles.size()));
    }
    m_threadProgress.assign(islandContexes.size(), 0.0f);
    m_threadStatus.assign(islandContexes.size(), nullptr);
    m_progressSum = 0.0;

    // Everything one island's run produces: its quads, and the intermediate
    // meshes and maps the Qt app previews (kept only with m_keepPreviewData).
    // The isotropic mesh is the island context's own vertices and triangles.
    struct IslandRun {
        std::vector<Vector3> decimatedVertices;
        std::vector<std::vector<size_t>> decimatedTriangles;
        // Where the isotropic remesh kept conical tips (TODO 2.23).
        std::vector<Vector3> conicalTips;
        std::vector<std::vector<Vector2>> capturedUvs;
        std::vector<std::vector<Vector2>> capturedOriginalUvs;
        std::vector<uint8_t> capturedExtractedConnectionMoved;
        std::vector<Vector3> capturedSingularVertices;
        std::vector<size_t> capturedSingularVertexIndices;
        std::vector<std::pair<Vector3, Vector3>> capturedExtractedConnections;
        std::vector<Vector3> remeshedVertices;
        std::vector<std::vector<size_t>> remeshedQuads;
        std::vector<DiagnosticRecord> diagnostics;
        DiagnosticRecord features; // crease length per stage, set by resampleIsland
        // Of the island after decimation and after isotropic remeshing.
        SurfaceTopology decimatedTopology;
        SurfaceTopology isotropicTopology;
        // T's sharp edges (FeatureEdgeSet).
        FeatureEdgeSet isotropicFeatureEdges;
        // The island's sharp and hard edges in its input numbering, as
        // resampleIsland handed them to the remesh (islandFeatureEdges).
        FeatureEdgeSet inputFeatureEdges;
        bool parameterized = false;
        bool extracted = false;
        long long resampleUs = 0;
        long long parameterizeUs = 0;
        long long extractUs = 0;
    };
    std::vector<IslandRun> islandRuns(islandContexes.size());

    // A plan-only run plans from the end of decimation to the end of the bar.
    const bool planInRun = m_planReadyHandler && !m_planOnly;
    const IslandStages stages = islandStages(planInRun);

    // Decimates and isotropically remeshes the island in place.
    // The quad vertices on T's hard edges (guides, marks): relax() and
    // fit() keep them (TODO 5.7).
    const auto pinnedOnHardEdges = [&](const IslandContext& ctx, const IslandRun& run,
                                       const std::vector<Vector3>& positions) {
        std::vector<char> pinned;
        if (!run.isotropicFeatureEdges.empty()) {
            const double meanLength = featureEdgeLength(run.isotropicFeatureEdges, ctx.vertices)
                / run.isotropicFeatureEdges.size();
            pinned = pointsOnFeatureEdges(positions, run.isotropicFeatureEdges, ctx.vertices,
                FeatureEdgeSet::Hard, QuadExtractor::kPinnedToleranceOfEdge * meanLength);
        }
        return pinned;
    };
    // The island's sharp edges, numbered as the input.
    const auto inputCreases = [&](const IslandContext& ctx, const IslandRun& run) {
        FeatureEdgeSet creases;
        const FeatureEdgeSet& islandCreases = run.inputFeatureEdges;
        for (const auto& edge : islandCreases.edges)
            creases.edges.emplace_back(ctx.inputVertices[edge.first], ctx.inputVertices[edge.second]);
        creases.flags = islandCreases.flags;
        creases.normalize();
        return creases;
    };

    const auto resampleIsland = [&](size_t islandIndex, IslandContext& ctx, IslandRun& run,
                                    DecimationStats* stats) {
        throwIfCancelled();
        updateProgress(islandIndex, 0.0f, "Remeshing uniformly");
        const ProgressHandler isotropicProgress = makeStageProgress(islandIndex,
            0.0f, stages.resampleEnd, -1.0f);

        const CreaseLengths inputCreases = creaseLengths(ctx.vertices, ctx.triangles, ctx.sharpEdgeDegrees);
        auto t0 = std::chrono::high_resolution_clock::now();
        run.isotropicFeatureEdges = islandFeatureEdges(ctx);
        run.inputFeatureEdges = run.isotropicFeatureEdges;
        if (const char* dumpDir = std::getenv("AR_SNAP_DUMP")) {
            // RESEARCH: the island's hard edges as OBJ lines in the input's
            // vertex numbering (a --guide-edges file of the borders followed).
            if (ctx.followMarks && !ctx.markedEdges.empty()) {
                FILE* f = fopen((std::string(dumpDir) + "/hard-" + std::to_string(islandIndex) + ".obj").c_str(), "w");
                if (f) {
                    for (size_t e = 0; e < run.inputFeatureEdges.edges.size(); ++e) {
                        if (0 != (run.inputFeatureEdges.flags[e] & FeatureEdgeSet::Hard))
                            fprintf(f, "l %zu %zu\n", ctx.inputVertices[run.inputFeatureEdges.edges[e].first] + 1,
                                ctx.inputVertices[run.inputFeatureEdges.edges[e].second] + 1);
                    }
                    fclose(f);
                }
            }
        }
        SharpEdgeStats sharpEdgeStats;
        resample(ctx.vertices, ctx.triangles, ctx.inputTopology, ctx.voxelSize, ctx.adaptivity,
            ctx.sharpEdgeDegrees, run.isotropicFeatureEdges, &sharpEdgeStats, ctx.smoothNormalDegrees, islandIndex, stats,
            &adaptiveFieldTime, &isotropicProgress,
            &run.decimatedVertices, &run.decimatedTriangles, &run.conicalTips);
        auto t1 = std::chrono::high_resolution_clock::now();
        run.resampleUs = std::chrono::duration_cast<std::chrono::microseconds>(t1 - t0).count();
        resampleTime += run.resampleUs;

        run.decimatedTopology = surfaceTopology(run.decimatedTriangles, run.decimatedVertices.size());
        run.isotropicTopology = surfaceTopology(ctx.triangles, ctx.vertices.size());

        // Crease length (relative to the target edge) that each stage still has.
        const double h = ctx.voxelSize > 0.0 ? ctx.voxelSize : 1.0;
        const CreaseLengths decimatedCreases = creaseLengths(run.decimatedVertices, run.decimatedTriangles, ctx.sharpEdgeDegrees);
        const CreaseLengths isotropicCreases = creaseLengths(ctx.vertices, ctx.triangles, ctx.sharpEdgeDegrees);
        if (!m_keepPreviewData) {
            std::vector<Vector3>().swap(run.decimatedVertices);
            std::vector<std::vector<size_t>>().swap(run.decimatedTriangles);
        }
        run.features = DiagnosticRecord("features");
        run.features.set("sharp_edge_degrees", ctx.sharpEdgeDegrees);
        run.features.set("input_ge_theta_rel_h", inputCreases.geTheta / h);
        run.features.set("input_gt_theta_rel_h", inputCreases.gtTheta / h);
        run.features.set("input_ge_theta_minus1_rel_h", inputCreases.geThetaMinus1 / h);
        run.features.set("input_near_theta_edges", (double)inputCreases.nearTheta);
        run.features.set("decimated_ge_theta_rel_h", decimatedCreases.geTheta / h);
        run.features.set("isotropic_ge_theta_rel_h", isotropicCreases.geTheta / h);
        run.features.set("isotropic_gt_theta_rel_h", isotropicCreases.gtTheta / h);
        run.features.set("isotropic_ge_theta_minus1_rel_h", isotropicCreases.geThetaMinus1 / h);
        run.features.set("isotropic_near_theta_edges", (double)isotropicCreases.nearTheta);
        // The island's FeatureEdgeSet (TODO 2.6): on the input, after the
        // decimation, what the remesh carried, and T's own set, which the
        // field, the singularity freeze and the constraints use.
        run.features.set("set_input_edges", (double)ctx.featureEdges.size());
        run.features.set("set_decimated_edges", (double)sharpEdgeStats.decimatedEdges);
        run.features.set("set_decimation_dropped", (double)sharpEdgeStats.decimationDropped);
        run.features.set("set_filtered", (double)sharpEdgeStats.filtered);
        run.features.set("set_small_loops", (double)sharpEdgeStats.smallLoops);
        run.features.set("set_t_carried", (double)sharpEdgeStats.carried);
        run.features.set("set_t_classified", (double)sharpEdgeStats.classified);
        run.features.set("set_t_short", (double)sharpEdgeStats.tShort);
        run.features.set("set_t_edges", (double)run.isotropicFeatureEdges.size());
        run.features.set("set_t_length_rel_h", featureEdgeLength(run.isotropicFeatureEdges, ctx.vertices) / h);
        ctx.isotropicMarkedEdgeCount = (size_t)std::count_if(run.isotropicFeatureEdges.flags.begin(),
            run.isotropicFeatureEdges.flags.end(), [](unsigned char flags) { return 0 != (flags & FeatureEdgeSet::Hard); });

        updateProgress(islandIndex, stages.resampleEnd);
    };

    // Parameterizes the remeshed island and extracts its quads.
    const auto parameterizeIsland = [&](size_t islandIndex, const IslandContext& ctx, IslandRun& run) {
        throwIfCancelled();
        auto t0 = std::chrono::high_resolution_clock::now();

        const auto& vertices = ctx.vertices;
        const auto& triangles = ctx.triangles;

        if (vertices.empty() || triangles.empty()) {
            // Still retire the island, otherwise its share of the bar
            // is never filled in and the total stalls short of the end.
            updateProgress(islandIndex, 1.0f);
            return;
        }

        updateProgress(islandIndex, stages.planEnd);
        Parameterizer parameterizer(&vertices, &triangles, nullptr);
        parameterizer.setProgressHandler(
            makeStageProgress(islandIndex, stages.planEnd, stages.parameterizeEnd, 0.0f));
        if (ctx.scaling > 0.0)
            parameterizer.setScaling(ctx.scaling);
        parameterizer.setTargetQuadCount(ctx.targetQuadCount);
        parameterizer.setGradientAdaptivity(ctx.adaptivity);
        parameterizer.setAnisotropy(ctx.anisotropy);
        parameterizer.setSharpEdgeDegrees(ctx.sharpEdgeDegrees);
        parameterizer.setConicalTips(&run.conicalTips);
        parameterizer.setFeatureEdges(&run.isotropicFeatureEdges);
        if (!ctx.protectedPoints.empty()) {
            parameterizer.setProtectedPoints(&ctx.protectedPoints, ctx.protectedRadius);
            // A keep-parts retry that protects no cone pair would repeat
            // the first run exactly: stop it after the simplifier.
            parameterizer.setStopIfUnprotected(true);
        }
        bool parameterizeSucceeded = true;
        try {
            parameterizeSucceeded = parameterizer.parameterize();
        } catch (const RemeshCancelled&) {
            throw;
        } catch (const std::exception& e) {
            // A pathological island must not abort the whole remesh,
            // so log the parameterizer failure and skip its quads.
            parameterizeSucceeded = false;
            std::cerr << "Island " << (islandIndex + 1)
                      << ": parameterization failed (" << e.what()
                      << "), skipping this island." << std::endl;
        } catch (...) {
            parameterizeSucceeded = false;
            std::cerr << "Island " << (islandIndex + 1)
                      << ": parameterization failed (unknown error), skipping this island." << std::endl;
        }

        auto t1 = std::chrono::high_resolution_clock::now();
        run.parameterizeUs = std::chrono::duration_cast<std::chrono::microseconds>(t1 - t0).count();
        parameterizeTimeAccumulated += run.parameterizeUs;
        run.parameterized = parameterizeSucceeded;
        run.diagnostics = parameterizer.takeDiagnostics();

        if (parameterizeSucceeded) {
            throwIfCancelled();
            updateProgress(islandIndex, stages.parameterizeEnd);
            std::unique_ptr<std::vector<std::vector<Vector2>>> uvs = parameterizer.takeTriangleUvs();
            if (uvs) {
                // Save a copy of UVs for the [param] preview overlay
                if (m_keepPreviewData)
                    run.capturedUvs = *uvs;
                run.capturedOriginalUvs = parameterizer.originalTriangleUvs();
            }
            // Capture singular vertex positions for the [param] preview
            if (m_keepPreviewData)
                run.capturedSingularVertices = parameterizer.singularVertexPositions();
            run.capturedSingularVertexIndices = parameterizer.singularVertexIndices();
            QuadExtractor extractor(&vertices, &triangles, uvs.get());
            extractor.setOriginalTriangleUvs(&run.capturedOriginalUvs);
            extractor.setSingularVertices(&run.capturedSingularVertexIndices);
            extractor.setFeatureEdges(&run.isotropicFeatureEdges);
            extractor.setConicalTips(&run.conicalTips);
            extractor.setInputBoundary(&ctx.inputBoundary);
            extractor.setUseQex(m_useQex);
            extractor.setTangentialSmoothing(m_tangentialQuadSmoothing);
            extractor.setTargetQuadCount((size_t)std::max(0.0, ctx.targetQuadCount));
            extractor.setProgressHandler(
                makeStageProgress(islandIndex, stages.parameterizeEnd, 1.0f, 1.0f));
            const bool extracted = extractor.extract();
            if (!m_keepPreviewData) {
                // Only the extraction read them.
                std::vector<std::vector<Vector2>>().swap(run.capturedOriginalUvs);
                std::vector<size_t>().swap(run.capturedSingularVertexIndices);
            }
            const QexOutcome& qex = extractor.qexOutcome();
            if (qex.attempted) {
                DiagnosticRecord record("extractor");
                record.label("used", qex.used ? "qex" : "trace");
                record.label("fallback_reason", qex.reason);
                record.set("qex_steps", (double)qex.steps);
                record.set("qex_steps_per_triangle", triangles.empty() ? 0.0 : (double)qex.steps / (double)triangles.size());
                record.set("qex_faces", (double)qex.faces);
                // 1 when the island kept the crease slides of TODO 2.8, 0 when it
                // had creases and finished without them, -1 without creases
                record.set("crease_slides", (double)extractor.creaseSlides());
                record.set("qex_non_quads", (double)qex.nonQuads);
                record.set("qex_dropped_faces", (double)qex.droppedFaces);
                record.set("qex_cut_vertices", (double)qex.cutVertices);
                record.set("trace_uv_area", qex.traceUvArea);
                record.set("trace_cross_points", (double)qex.traceCrossPoints);
                record.set("trace_faces", (double)qex.traceFaces);
                record.set("trace_capped", qex.traceCapped ? 1.0 : 0.0);
                run.diagnostics.push_back(std::move(record));
            }
            if (extracted) {
                run.extracted = true;
                if (m_keepPreviewData) {
                    run.capturedExtractedConnections = extractor.extractedConnections();
                    run.capturedExtractedConnectionMoved = extractor.extractedConnectionMoved();
                }
                run.remeshedVertices = extractor.remeshedVertices();
                run.remeshedQuads = extractor.remeshedQuads();
                // Puts an extracted island onto its input: projection, relax
                // and, for an enveloped island, back onto the input itself.
                const auto finishOnInput = [&](std::vector<Vector3>* positions,
                                               const std::vector<std::vector<size_t>>& quads,
                                               std::vector<DiagnosticRecord>* records) {
                    const std::vector<char> pinned = pinnedOnHardEdges(ctx, run, *positions);
                    // The extractor leaves the output on T; this puts it on the
                    // island's own input faces (TODO 2.8).
                    const auto projectStart = std::chrono::high_resolution_clock::now();
                    const FeatureEdgeSet creases = inputCreases(ctx, run);
                    SurfaceProjector projector(ctx.enveloped ? &ctx.envelopeVertices : &m_vertices,
                        ctx.enveloped ? &ctx.envelopeTriangles : &trianglesIslands[islandIndex], &creases);
                    const auto projection = projector.project(positions, quads);
                    DiagnosticRecord record("surface_projection");
                    record.set("vertices", (double)projection.vertices);
                    record.set("projected", (double)projection.projected);
                    record.set("kept_unmatched", (double)projection.keptUnmatched);
                    record.set("kept_far", (double)projection.keptFar);
                    record.set("kept_folding", (double)projection.keptFolding);
                    record.set("mean_move_edges", projection.meanMove);
                    record.set("max_move_edges", projection.maxMove);
                    record.set("seconds", std::chrono::duration<double>(std::chrono::high_resolution_clock::now() - projectStart).count());
                    records->push_back(std::move(record));
                    // Projection pulls vertices apart where T's chords were
                    // uneven; even the quads out again along M, with the
                    // vertices next to creases put onto them.
                    const auto relaxStart = std::chrono::high_resolution_clock::now();
                    const auto relaxation = projector.relax(positions, quads, surfaceRelaxIterations,
                        &pinned);
                    DiagnosticRecord relaxRecord("surface_relax");
                    relaxRecord.set("snapped", (double)relaxation.snapped);
                    relaxRecord.set("snap_folding", (double)relaxation.snapFolding);
                    relaxRecord.set("free", (double)relaxation.free);
                    relaxRecord.set("moves", (double)relaxation.moves);
                    relaxRecord.set("kept_folding", (double)relaxation.keptFolding);
                    relaxRecord.set("seconds", std::chrono::duration<double>(std::chrono::high_resolution_clock::now() - relaxStart).count());
                    records->push_back(std::move(relaxRecord));
                    if (ctx.enveloped) {
                        // The envelope lies a quarter quad outside the input;
                        // where the input faces the same way within reach (not
                        // the back of a single-sided sheet's slab, not a closed
                        // gap) the vertices go back onto it.
                        const SurfaceProjector input(&m_vertices, &trianglesIslands[islandIndex]);
                        const auto onInput = input.project(positions, quads);
                        DiagnosticRecord inputRecord("input_projection");
                        inputRecord.set("projected", (double)onInput.projected);
                        inputRecord.set("kept_unmatched", (double)onInput.keptUnmatched);
                        inputRecord.set("kept_far", (double)onInput.keptFar);
                        inputRecord.set("kept_folding", (double)onInput.keptFolding);
                        records->push_back(std::move(inputRecord));
                    }
                };
                std::vector<DiagnosticRecord> finishRecords;
                finishOnInput(&run.remeshedVertices, run.remeshedQuads, &finishRecords);
                if (extractor.hasCreaseSlideAlternative()) {
                    // The extractor kept the finish with or without crease
                    // slides by its folded and twisted faces on T; the
                    // projection and relax can still untangle one and not the
                    // other (spot_noisy 10k: one fold left with slides, none
                    // without, TODO 2.35), so both go onto the input and the
                    // one with fewer folded faces there is kept, then fewer
                    // folded or twisted ones. When both have the same faces,
                    // a third candidate keeps the slides except around the
                    // faces they leave folded or twisted (one bad face cost
                    // the corset's slides on a whole island). Ties keep the
                    // most slides.
                    std::vector<Vector3> otherVertices = extractor.alternativeVertices();
                    const auto& otherQuads = extractor.alternativeQuads();
                    std::vector<DiagnosticRecord> otherRecords;
                    finishOnInput(&otherVertices, otherQuads, &otherRecords);
                    const bool slid = 1 == extractor.creaseSlides();
                    const auto badFaces = [](const std::vector<Vector3>& positions,
                                              const std::vector<std::vector<size_t>>& quads) {
                        return std::make_pair(QuadExtractor::foldedFaceCount(positions, quads),
                            QuadExtractor::foldedOrTwistedFaceCount(positions, quads));
                    };
                    const auto bad = badFaces(run.remeshedVertices, run.remeshedQuads);
                    const auto otherBad = badFaces(otherVertices, otherQuads);
                    const auto& slidBad = slid ? bad : otherBad;
                    const auto& plainBad = slid ? otherBad : bad;
                    // 1 slides, 0 none, 2 slides except around bad faces
                    int kept = plainBad < slidBad ? 0 : 1;
                    std::vector<Vector3> merged;
                    size_t reverted = 0;
                    if (otherQuads == run.remeshedQuads && slidBad.second > 0) {
                        merged = slid ? run.remeshedVertices : otherVertices;
                        reverted = QuadExtractor::revertAtBadFaces(&merged,
                            slid ? otherVertices : run.remeshedVertices, run.remeshedQuads, 3);
                        const auto mergedBad = badFaces(merged, run.remeshedQuads);
                        if (reverted > 0 && mergedBad < slidBad && !(plainBad < mergedBad))
                            kept = 2;
                    }
                    if (2 == kept) {
                        run.remeshedVertices = std::move(merged);
                        if (!slid)
                            finishRecords.swap(otherRecords);
                    } else if ((1 == kept) != slid) {
                        run.remeshedVertices = std::move(otherVertices);
                        run.remeshedQuads = otherQuads;
                        finishRecords.swap(otherRecords);
                    }
                    for (auto it = run.diagnostics.rbegin(); it != run.diagnostics.rend(); ++it) {
                        if ("extractor" == it->stage) {
                            it->set("crease_slides", 0 == kept ? 0.0 : 1.0);
                            it->set("crease_slides_on_t", slid ? 1.0 : 0.0);
                            it->set("crease_slides_reverted", 2 == kept ? (double)reverted : 0.0);
                            break;
                        }
                    }
                }
                for (auto& record : finishRecords)
                    run.diagnostics.push_back(std::move(record));
            }
        }
        updateProgress(islandIndex, 1.0f);
        auto t2 = std::chrono::high_resolution_clock::now();
        run.extractUs = std::chrono::duration_cast<std::chrono::microseconds>(t2 - t1).count();
        extractTimeAccumulated += run.extractUs;
    };

    tbb::parallel_for(tbb::blocked_range<size_t>(0, islandContexes.size()),
        [&](const tbb::blocked_range<size_t>& range) {
            for (size_t i = range.begin(); i != range.end(); ++i) {
                if (!islandContexes[i].leftOut)
                    resampleIsland(i, islandContexes[i], islandRuns[i], &decimationStats);
            }
        });
    const auto t_isotropicEnd = std::chrono::high_resolution_clock::now();
    // After a plan made in the run, where the run's own parameterize starts.
    auto t_parameterizeStart = t_isotropicEnd;
    throwIfCancelled();

    // The plan: each island is parameterized as in a run up to the
    // continuous cover solve, whose map gives the quad edge of every face of
    // T (the cover realises only part of the size field it is asked for, so
    // the field alone mispredicts, docs/PREVIEW.md §4.5).  Smoothed, and
    // carried to the input vertices by the nearest vertex of T (which lies on
    // the input within its own edge length), or fitted where the input is
    // coarser than T (transferPlannedEdges()).
    if (m_planOnly || m_planReadyHandler) {
        m_planIslands.assign(islandContexes.size(), PlanIsland());
        m_planCovers.assign(islandContexes.size(), PlanCover());
        m_planVertexEdgeLengths.assign(givenVertexCount, 0.0f);
        m_planVertexIslands.assign(givenVertexCount, NoPlanIsland);
        for (size_t i = 0; i < islandContexes.size(); ++i) {
            const auto& ctx = islandContexes[i];
            auto& island = m_planIslands[i];
            island.areaShare = totalIslandArea > 0.0 ? ctx.area / totalIslandArea : 0.0;
            island.plannedQuads = ctx.targetQuadCount;
            island.floorQuads = 0.5 * std::min(minimumIslandTriangleCount, (double)trianglesIslands[i].size());
            island.leftOut = ctx.leftOut;
        }
        tbb::parallel_for(tbb::blocked_range<size_t>(0, islandContexes.size()),
            [&](const tbb::blocked_range<size_t>& range) {
                for (size_t i = range.begin(); i != range.end(); ++i) {
                    const auto& ctx = islandContexes[i];
                    const auto& island = trianglesIslands[i];
                    if (ctx.leftOut || ctx.vertices.empty() || ctx.triangles.empty()) {
                        for (const auto& triangle : island) {
                            for (const size_t v : triangle) {
                                if (v < givenVertexCount)
                                    m_planVertexIslands[v] = (uint32_t)i;
                            }
                        }
                        continue;
                    }
                    Parameterizer parameterizer(&ctx.vertices, &ctx.triangles, nullptr);
                    if (ctx.scaling > 0.0)
                        parameterizer.setScaling(ctx.scaling);
                    parameterizer.setTargetQuadCount(ctx.targetQuadCount);
                    parameterizer.setGradientAdaptivity(ctx.adaptivity);
                    parameterizer.setAnisotropy(ctx.anisotropy);
                    parameterizer.setSharpEdgeDegrees(ctx.sharpEdgeDegrees);
                    parameterizer.setFeatureEdges(&islandRuns[i].isotropicFeatureEdges);
                    // A plan has no extraction: the solve fills the rest of the bar.
                    parameterizer.setProgressHandler(makeStageProgress(i, stages.resampleEnd, planInRun ? stages.planEnd : 1.0f, 0.0f));
                    QuadParameterizer::Plan cover;
                    parameterizer.setPlan(&cover);
                    bool solved = false;
                    try {
                        solved = parameterizer.parameterize();
                    } catch (const RemeshCancelled&) {
                        throw;
                    } catch (const std::exception&) {
                        // As in a run: the island falls back, the plan goes on.
                    }
                    std::vector<double> faceEdges = std::move(cover.faceEdges);
                    if (solved && faceEdges.size() == ctx.triangles.size() && cover.cornerUvs.size() == 3 * ctx.triangles.size()) {
                        auto& planCover = m_planCovers[i];
                        planCover.vertices = ctx.vertices;
                        planCover.triangles = ctx.triangles;
                        planCover.cornerUvs = std::move(cover.cornerUvs);
                    } else {
                        // Without a cover, what the cover is asked for.
                        faceEdges = parameterizer.plannedFaceEdgeLengths();
                    }
                    for (auto& edge : faceEdges) {
                        // Faces the map degenerates on take their neighbours' value.
                        if (!(edge > 0.0) || !std::isfinite(edge))
                            edge = 0.0;
                    }
                    // Area-weighted mean of the faces around each vertex of T.
                    std::vector<double> sum(ctx.vertices.size(), 0.0);
                    std::vector<double> weight(ctx.vertices.size(), 0.0);
                    for (size_t f = 0; f < ctx.triangles.size(); ++f) {
                        const auto& t = ctx.triangles[f];
                        const double area = Vector3::area(ctx.vertices[t[0]], ctx.vertices[t[1]], ctx.vertices[t[2]]);
                        if (!(faceEdges[f] > 0.0))
                            continue;
                        for (const size_t v : t) {
                            sum[v] += area * faceEdges[f];
                            weight[v] += area;
                        }
                    }
                    smoothPlannedEdges(ctx.vertices, ctx.triangles, faceEdges, &sum, &weight);
                    std::vector<Vector3> sites;
                    std::vector<double> siteEdges;
                    sites.reserve(ctx.vertices.size());
                    siteEdges.reserve(ctx.vertices.size());
                    for (size_t v = 0; v < ctx.vertices.size(); ++v) {
                        if (weight[v] > 0.0) {
                            sites.push_back(ctx.vertices[v]);
                            siteEdges.push_back(sum[v] / weight[v]);
                        }
                    }
                    if (sites.empty()) {
                        for (const auto& triangle : island) {
                            for (const size_t v : triangle) {
                                if (v < givenVertexCount && NoPlanIsland == m_planVertexIslands[v])
                                    m_planVertexIslands[v] = (uint32_t)i;
                            }
                        }
                        continue;
                    }
                    double tEdgeSum = 0.0;
                    for (const auto& t : ctx.triangles) {
                        for (size_t k = 0; k < 3; ++k)
                            tEdgeSum += (ctx.vertices[t[k]] - ctx.vertices[t[(k + 1) % 3]]).length();
                    }
                    const double tEdge = tEdgeSum / (3.0 * (double)ctx.triangles.size());
                    std::vector<size_t> vertexIds;
                    const std::vector<double> edges = transferPlannedEdges(sites, siteEdges, tEdge, m_vertices, island, &vertexIds);
                    for (size_t k = 0; k < vertexIds.size(); ++k) {
                        const size_t v = vertexIds[k];
                        if (v < givenVertexCount && NoPlanIsland == m_planVertexIslands[v]) {
                            m_planVertexIslands[v] = (uint32_t)i;
                            m_planVertexEdgeLengths[v] = (float)edges[k];
                        }
                    }
                }
            });
        // Vertices no face uses any more (the cleanup merged them, or they
        // never had one) take the values of the nearest planned vertex.
        std::vector<Vector3> sites;
        std::vector<size_t> siteIndices;
        std::vector<Vector3> queries;
        std::vector<size_t> queryIndices;
        for (size_t v = 0; v < givenVertexCount; ++v) {
            if (NoPlanIsland != m_planVertexIslands[v]) {
                sites.push_back(m_vertices[v]);
                siteIndices.push_back(v);
            } else {
                queries.push_back(m_vertices[v]);
                queryIndices.push_back(v);
            }
        }
        if (!sites.empty() && !queries.empty()) {
            const std::vector<size_t> nearest = nearestSites(sites, queries);
            for (size_t k = 0; k < queries.size(); ++k) {
                m_planVertexEdgeLengths[queryIndices[k]] = m_planVertexEdgeLengths[siteIndices[nearest[k]]];
                m_planVertexIslands[queryIndices[k]] = m_planVertexIslands[siteIndices[nearest[k]]];
            }
        }
        DiagnosticRecord record("plan");
        double plannedQuads = 0.0;
        for (const auto& island : m_planIslands)
            plannedQuads += island.plannedQuads;
        record.set("islands", (double)islandContexes.size());
        record.set("sliver_islands", (double)sliverIslands);
        record.set("floor_raised_islands", (double)m_floorRaisedIslandCount);
        record.set("floor_extra_quad_share", m_floorExtraQuadShare);
        record.set("planned_quads", plannedQuads);
        record.set("input_ms", 1e-3 * (double)std::chrono::duration_cast<std::chrono::microseconds>(t_voxelStart - t_start).count());
        record.set("islands_ms", 1e-3 * (double)std::chrono::duration_cast<std::chrono::microseconds>(t_buildEnd - t_voxelStart).count());
        record.set("transfer_ms", 1e-3 * (double)std::chrono::duration_cast<std::chrono::microseconds>(std::chrono::high_resolution_clock::now() - t_isotropicEnd).count());
        record.set("resample_ms", 1e-3 * (double)std::chrono::duration_cast<std::chrono::microseconds>(t_isotropicEnd - t_buildEnd).count());
        record.set("total_ms", 1e-3 * (double)std::chrono::duration_cast<std::chrono::microseconds>(std::chrono::high_resolution_clock::now() - t_start).count());
        m_diagnostics.push_back(std::move(record));
        if (m_planOnly) {
            m_islandCount = islandContexes.size();
            if (nullptr != m_progressHandler)
                m_progressHandler(m_tag, 1.0f, "");
            return true;
        }
        // The plan only read the islands, so the run goes on from the same
        // state.  The host's wait counts in no time of the run; the plan's
        // own time is in its record, not in the parameterize phase.
        const auto t_waitStart = std::chrono::high_resolution_clock::now();
        if (!m_planReadyHandler())
            throw RemeshCancelled();
        const auto t_waitEnd = std::chrono::high_resolution_clock::now();
        m_planWaitUs = std::chrono::duration_cast<std::chrono::microseconds>(t_waitEnd - t_waitStart).count();
        t_parameterizeStart = t_waitEnd;
        throwIfCancelled();
    }
    const size_t isotropicPeakRss = peakResidentSetBytes();

    // Parts thinner than one quad at the requested count, on each island's
    // first T (a retried island's T is finer, the request is not).  Report only.
    std::vector<ThinParts> thinParts(islandContexes.size());
    tbb::parallel_for(tbb::blocked_range<size_t>(0, islandContexes.size()),
        [&](const tbb::blocked_range<size_t>& range) {
            for (size_t i = range.begin(); i != range.end(); ++i) {
                const auto& vertices = islandContexes[i].vertices;
                const auto& triangles = islandContexes[i].triangles;
                double area = 0.0;
                for (const auto& triangle : triangles) {
                    if (3 == triangle.size())
                        area += 0.5 * Vector3::crossProduct(vertices[triangle[1]] - vertices[triangle[0]], vertices[triangle[2]] - vertices[triangle[0]]).length();
                }
                if (islandContexes[i].targetQuadCount > 0.0 && area > 0.0)
                    thinParts[i] = measureThinParts(vertices, triangles, std::sqrt(area / islandContexes[i].targetQuadCount));
            }
        });
    auto t_thinPartsEnd = std::chrono::high_resolution_clock::now();

    tbb::parallel_for(tbb::blocked_range<size_t>(0, islandContexes.size()),
        [&](const tbb::blocked_range<size_t>& range) {
            for (size_t i = range.begin(); i != range.end(); ++i)
                parameterizeIsland(i, islandContexes[i], islandRuns[i]);
        });

    // On a coarse triangle mesh the rounded parametrization can fold over
    // (REFERENCE M1, M2), and a small island then comes out empty or torn
    // even at the minimum size above. Such an island is run again at a
    // slightly higher count, a few times; it is small, so this costs little.
    auto t_retryStart = std::chrono::high_resolution_clock::now();
    // The check below measures at the quad width the island was planned
    // with, not at the finer one a retry grew it to.
    std::vector<double> plannedQuadCounts(islandContexes.size());
    for (size_t i = 0; i < islandContexes.size(); ++i)
        plannedQuadCounts[i] = islandContexes[i].targetQuadCount;
    std::vector<size_t> islandsToRetry;
    for (size_t i = 0; i < islandContexes.size(); ++i) {
        const auto& ctx = islandContexes[i];
        if (ctx.leftOut || (double)trianglesIslands[i].size() < minimumIslandTriangleCount
            || 2.0 * ctx.targetQuadCount > maximumRetriedIslandTriangleCount)
            continue;
        if (!isHealthyIslandResult(ctx.inputTopology, islandRuns[i].remeshedVertices, islandRuns[i].remeshedQuads))
            islandsToRetry.push_back(i);
    }
    std::vector<size_t> islandRetryAttemptCounts(islandContexes.size(), 0);
    std::atomic<size_t> islandRetryAttempts(0);
    std::atomic<size_t> islandsRepaired(0);
    tbb::parallel_for(tbb::blocked_range<size_t>(0, islandsToRetry.size()),
        [&](const tbb::blocked_range<size_t>& range) {
            for (size_t k = range.begin(); k != range.end(); ++k) {
                const size_t i = islandsToRetry[k];
                double voxelSize = islandContexes[i].voxelSize;
                double targetQuadCount = islandContexes[i].targetQuadCount;
                for (size_t attempt = 0; attempt < maximumIslandRetries; ++attempt) {
                    ++islandRetryAttempts;
                    ++islandRetryAttemptCounts[i];
                    voxelSize /= std::sqrt(islandRetryGrowth);
                    targetQuadCount *= islandRetryGrowth;
                    IslandContext ctx;
                    buildIslandContext(i, ctx);
                    ctx.voxelSize = voxelSize;
                    ctx.targetQuadCount = targetQuadCount;
                    if (islandContexes[i].enveloped) {
                        EnvelopeResult envelope;
                        if (envelopeAt(ctx, islandContexes[i].envelopeRadius, &envelope))
                            useEnvelope(ctx, std::move(envelope), islandContexes[i].envelopeRadius);
                    }
                    applyMarkedEdgeDensity(ctx);
                    IslandRun run;
                    resampleIsland(i, ctx, run, &retryDecimationStats);
                    parameterizeIsland(i, ctx, run);
                    const bool healthy = isHealthyIslandResult(ctx.inputTopology, run.remeshedVertices, run.remeshedQuads);
                    // Prefer a torn island to a missing one.
                    const bool replace = healthy || (islandRuns[i].remeshedQuads.empty() && !run.remeshedQuads.empty());
                    // The extractor records of the attempt that is dropped stay, marked
                    // superseded, so libQEx fallbacks are counted per attempt (TODO 6.1b).
                    IslandRun& dropped = replace ? islandRuns[i] : run;
                    IslandRun& kept = replace ? run : islandRuns[i];
                    for (auto& record : dropped.diagnostics) {
                        if (record.stage == "extractor")
                            kept.diagnostics.push_back(std::move(record.label("superseded", "yes")));
                    }
                    if (replace) {
                        islandContexes[i] = std::move(ctx);
                        islandRuns[i] = std::move(run);
                    }
                    if (healthy) {
                        ++islandsRepaired;
                        break;
                    }
                }
            }
        });

    // A run is faithful if it is healthy, keeps the island's Euler
    // characteristic (no hole closed or cut) and has at least half the
    // planned quads (a collapsed island leaves a 2-quad pillow).
    const auto isFaithful = [](const IslandRun& run, const IslandContext& ctx) {
        const size_t quads = (size_t)std::count_if(run.remeshedQuads.begin(), run.remeshedQuads.end(),
            [](const std::vector<size_t>& face) { return 4 == face.size(); });
        return isHealthyIslandResult(ctx.inputTopology, run.remeshedVertices, run.remeshedQuads)
            && surfaceTopology(run.remeshedQuads, run.remeshedVertices.size()).eulerCharacteristic == ctx.inputTopology.eulerCharacteristic
            && (double)quads >= 0.5 * ctx.targetQuadCount;
    };
    const auto badFaces = [&isFaithful](const IslandRun& run, bool* faithful, const IslandContext& ctx,
                              std::vector<char>* flags) {
        RemeshMesh mesh;
        for (const auto& v : run.remeshedVertices) {
            mesh.positions.push_back(v.x());
            mesh.positions.push_back(v.y());
            mesh.positions.push_back(v.z());
        }
        for (const auto& face : run.remeshedQuads) {
            mesh.faceSizes.push_back((uint32_t)face.size());
            for (size_t v : face)
                mesh.faceIndices.push_back((uint32_t)v);
        }
        QualityReport report;
        measureMesh(mesh, &report);
        *faithful = isFaithful(run, ctx);
        if (nullptr != flags)
            *flags = badFaceFlags(mesh);
        return report.foldedFaceCount + report.nonQuadCount + report.degenerateFaceCount;
    };
    const auto keepSupersededRecords = [](IslandRun& dropped, IslandRun& kept) {
        for (auto& record : dropped.diagnostics) {
            if (record.stage == "extractor")
                kept.diagnostics.push_back(std::move(record.label("superseded", "yes")));
        }
    };
    // Marked edges the quads cannot follow (a mark across the field that
    // creases set, many short lines that cross; TODO 5.2) fold the result.
    // Such an island is run again without its marks.  A faithful run beats
    // one that is not; between two alike the one with fewer folded faces and
    // non-quads is kept, and a tie, or 2 faces more, keeps the marks.  Only
    // islands with marks and such a defect pay for the second run.
    //
    // Where both runs are faithful and the marked one has the more bad
    // faces, the faces are counted per chain of marks (a guide, a mark
    // line) within markedChainFoldRadius quad widths of it.  A marked run
    // has its own map, so its folds elsewhere differ from the plain run's by
    // chance (head with three guide rings, 6 replicates: at 10k 66 of the
    // marked runs' 69 bad faces sat 3 to 16 quads off the guides, as the
    // plain runs' did; at 3k 28 of 29 sat within 3 of a guide).  A chain is
    // dropped only if more than 2 more bad faces sit next to it than next to
    // the same line in the plain run.  The far ones may still come from the
    // marks (cones they move), so a run keeping marks may have at most
    // max(2, markedFoldBudgetPerQuad x planned quads) more bad faces in all.
    // No failing chain keeps every mark (within that budget, else none),
    // every chain failing drops them all, and otherwise the island is run a
    // third time with the passing chains, kept if it is faithful, within the
    // budget and its chains pass again (markedEdgesDropped 2), else the
    // plain run is.
    std::vector<char> markedEdgesDropped(islandContexes.size(), 0);
    std::vector<size_t> markedChainCounts(islandContexes.size(), 0);
    std::vector<size_t> markedChainsDropped(islandContexes.size(), 0);
    if (!m_markedEdges.empty()) {
        tbb::parallel_for(tbb::blocked_range<size_t>(0, islandContexes.size()),
            [&](const tbb::blocked_range<size_t>& range) {
                for (size_t i = range.begin(); i != range.end(); ++i) {
                    if (!islandContexes[i].followMarks || islandContexes[i].markedEdges.empty())
                        continue;
                    const std::vector<std::vector<size_t>> chains = markedEdgeChains(islandContexes[i].markedEdges);
                    markedChainCounts[i] = chains.size();
                    bool markedFaithful = false;
                    std::vector<char> markedFlags;
                    const size_t markedBad = badFaces(islandRuns[i], &markedFaithful, islandContexes[i], &markedFlags);
                    if (markedFaithful && 0 == markedBad)
                        continue;
                    IslandContext ctx;
                    buildIslandContext(i, ctx);
                    ctx.voxelSize = islandContexes[i].voxelSize;
                    ctx.targetQuadCount = islandContexes[i].targetQuadCount;
                    // The marks' positions, taken before resampling replaces the vertices.
                    std::vector<std::vector<std::pair<Vector3, Vector3>>> chainSegments(chains.size());
                    for (size_t c = 0; c < chains.size(); ++c) {
                        for (size_t e : chains[c]) {
                            const auto& edge = islandContexes[i].markedEdges[e];
                            chainSegments[c].emplace_back(ctx.vertices[edge.first], ctx.vertices[edge.second]);
                        }
                    }
                    IslandContext markedSubsetCtx;
                    if (chains.size() > 1)
                        markedSubsetCtx = ctx;
                    ctx.markedEdges.clear();
                    ctx.followMarks = false;
                    IslandRun run;
                    resampleIsland(i, ctx, run, &retryDecimationStats);
                    parameterizeIsland(i, ctx, run);
                    bool plainFaithful = false;
                    std::vector<char> plainFlags;
                    const size_t plainBad = badFaces(run, &plainFaithful, ctx, &plainFlags);
                    bool drop = (plainFaithful && !markedFaithful) || (plainFaithful == markedFaithful && markedBad > plainBad + 2);
                    if (drop && markedFaithful) {
                        const double quadWidth = islandContexes[i].targetQuadCount > 0.0
                            ? std::sqrt(islandContexes[i].area / islandContexes[i].targetQuadCount)
                            : 0.0;
                        const double radius = markedChainFoldRadius * quadWidth;
                        const std::vector<size_t> markedNear = badFacesNearChains(islandRuns[i].remeshedVertices,
                            islandRuns[i].remeshedQuads, markedFlags, chainSegments, radius);
                        const std::vector<size_t> plainNear = badFacesNearChains(run.remeshedVertices,
                            run.remeshedQuads, plainFlags, chainSegments, radius);
                        std::vector<size_t> keptChains;
                        for (size_t c = 0; c < chains.size(); ++c) {
                            if (markedNear[c] <= plainNear[c] + 2)
                                keptChains.push_back(c);
                        }
                        // Folds away from the marks are let through only up to
                        // markedFoldBudgetPerQuad of the planned quads.
                        const double budget = std::max(2.0, markedFoldBudgetPerQuad * islandContexes[i].targetQuadCount);
                        if (keptChains.size() == chains.size()) {
                            drop = (double)markedBad > (double)plainBad + budget;
                        } else if (!keptChains.empty()) {
                            IslandContext& subsetCtx = markedSubsetCtx;
                            std::vector<std::pair<size_t, size_t>> keptEdges;
                            std::vector<std::vector<std::pair<Vector3, Vector3>>> keptSegments;
                            for (size_t c : keptChains) {
                                for (size_t e : chains[c])
                                    keptEdges.push_back(islandContexes[i].markedEdges[e]);
                                keptSegments.push_back(chainSegments[c]);
                            }
                            subsetCtx.markedEdges = std::move(keptEdges);
                            subsetCtx.followMarks = true;
                            IslandRun subsetRun;
                            resampleIsland(i, subsetCtx, subsetRun, &retryDecimationStats);
                            parameterizeIsland(i, subsetCtx, subsetRun);
                            bool subsetFaithful = false;
                            std::vector<char> subsetFlags;
                            const size_t subsetBad = badFaces(subsetRun, &subsetFaithful, subsetCtx, &subsetFlags);
                            const std::vector<size_t> subsetNear = badFacesNearChains(subsetRun.remeshedVertices,
                                subsetRun.remeshedQuads, subsetFlags, keptSegments, radius);
                            bool subsetPasses = subsetFaithful && (double)subsetBad <= (double)plainBad + budget;
                            for (size_t k = 0; k < keptChains.size() && subsetPasses; ++k)
                                subsetPasses = subsetNear[k] <= plainNear[keptChains[k]] + 2;
                            if (subsetPasses) {
                                keepSupersededRecords(islandRuns[i], subsetRun);
                                keepSupersededRecords(run, subsetRun);
                                subsetCtx.inputMarkedEdgeCount = islandContexes[i].inputMarkedEdgeCount;
                                subsetCtx.markedEdgeDensity = islandContexes[i].markedEdgeDensity;
                                islandContexes[i] = std::move(subsetCtx);
                                islandRuns[i] = std::move(subsetRun);
                                markedEdgesDropped[i] = 2;
                                markedChainsDropped[i] = chains.size() - keptChains.size();
                                continue;
                            }
                            keepSupersededRecords(subsetRun, run);
                        }
                    }
                    keepSupersededRecords(drop ? islandRuns[i] : run, drop ? run : islandRuns[i]);
                    if (drop) {
                        ctx.inputMarkedEdgeCount = islandContexes[i].inputMarkedEdgeCount;
                        islandContexes[i] = std::move(ctx);
                        islandRuns[i] = std::move(run);
                        markedEdgesDropped[i] = 1;
                        markedChainsDropped[i] = chains.size();
                    }
                }
            });
    }
    m_markedEdgesDroppedIslandCount = (size_t)std::count(markedEdgesDropped.begin(), markedEdgesDropped.end(), 1);
    m_markedEdgesPartlyDroppedIslandCount = (size_t)std::count(markedEdgesDropped.begin(), markedEdgesDropped.end(), 2);

    // Sharp edges classified on T lock the cross field to their direction.
    // Where T bevels a crease into a zigzag, the locked directions disagree a
    // little with each other, every disagreement is a cone pair, and on a
    // coarse island the map can collapse a handle or the whole island
    // (csg_bracket at 1k quads: handles lost in 7 of 10 runs, none without
    // the locks; research/why-behind-2026-10-31.md section 3).  An island
    // whose run is not faithful (as for marks above) is run again without
    // its sharp edges; its marks, if still followed, stay hard edges.  The
    // run without them is kept only if it is faithful, so a guard that
    // does not help changes nothing.  Islands without sharp edges on T, or
    // with a faithful run, pay nothing; nor do islands with a non-manifold
    // input (below).
    std::vector<char> sharpEdgesDropped(islandContexes.size(), 0);
    tbb::parallel_for(tbb::blocked_range<size_t>(0, islandContexes.size()),
        [&](const tbb::blocked_range<size_t>& range) {
            for (size_t i = range.begin(); i != range.end(); ++i) {
                // On a non-manifold input the Euler characteristic says nothing
                // about the output's holes or handles (isHealthyIslandResult
                // skips it too), so the test would trade creases for nothing
                // (sculpt_dirty: crease coverage 0.58 -> 0.06, no topology gain).
                // An enveloped island is remeshed from its envelope, which has
                // no sharp edges, and its holes and handles are the
                // envelope's, not the input's.
                if (islandContexes[i].leftOut || islandContexes[i].enveloped
                    || !sharpEdgesEnabled(islandContexes[i].sharpEdgeDegrees)
                    || 0 != islandContexes[i].inputTopology.nonManifoldEdges)
                    continue;
                const auto& flags = islandRuns[i].isotropicFeatureEdges.flags;
                if (std::none_of(flags.begin(), flags.end(),
                        [](unsigned char f) { return 0 == (f & FeatureEdgeSet::Hard); }))
                    continue;
                if (isFaithful(islandRuns[i], islandContexes[i]))
                    continue;
                IslandContext ctx;
                buildIslandContext(i, ctx);
                ctx.voxelSize = islandContexes[i].voxelSize;
                ctx.targetQuadCount = islandContexes[i].targetQuadCount;
                ctx.markedEdges = islandContexes[i].markedEdges;
                ctx.followMarks = islandContexes[i].followMarks;
                ctx.markedEdgeDensity = islandContexes[i].markedEdgeDensity;
                ctx.markedEdgesTooDense = islandContexes[i].markedEdgesTooDense;
                ctx.sharpEdgeDegrees = 180.0;
                ctx.featureEdges = FeatureEdgeSet();
                IslandRun run;
                resampleIsland(i, ctx, run, &retryDecimationStats);
                parameterizeIsland(i, ctx, run);
                const bool drop = isFaithful(run, ctx);
                IslandRun& dropped = drop ? islandRuns[i] : run;
                IslandRun& kept = drop ? run : islandRuns[i];
                for (auto& record : dropped.diagnostics) {
                    if (record.stage == "extractor")
                        kept.diagnostics.push_back(std::move(record.label("superseded", "yes")));
                }
                if (drop) {
                    ctx.inputMarkedEdgeCount = islandContexes[i].inputMarkedEdgeCount;
                    islandContexes[i] = std::move(ctx);
                    islandRuns[i] = std::move(run);
                    sharpEdgesDropped[i] = 1;
                } else {
                    sharpEdgesDropped[i] = 2;
                }
            }
        });
    // Runs after the passes without marks and without sharp edges: those
    // remesh the input itself, so an island they make faithful keeps its
    // exact surface and skips the check below (a closed input that comes
    // out closed with its own Euler characteristic), and one they leave
    // unfaithful is still checked here.  The envelope costs up to three
    // runs and moves output off the input (slab backs, closed gaps).
    // Islands with holes or handles that came out unfaithful are tried on
    // their envelope (maximumUnfaithfulShare).  A result's share is the
    // input farther than a quad from it plus its area more than half a quad
    // off the input (at filledNearWeight up to filledNearDistance); a torn
    // result (several pieces, non-manifold edges, a boundary on a closed
    // input) or one with more than
    // maximumUnfaithfulQuadRatio or fewer than minimumFaithfulQuadRatio times
    // its quads counts brokenUnfaithfulShare more, and an empty one counts 1.
    // The quad width the checks below measure with: of the island's target,
    // or of its planned quads if those are fewer.
    const auto checkedQuadWidth = [&](size_t i, const IslandContext& ctx) {
        return std::sqrt(ctx.area / std::min(ctx.targetQuadCount, plannedQuadCounts[i]));
    };
    const auto unfaithfulShare = [&](size_t i, const IslandContext& ctx, const IslandRun& run, bool* broken, double* lost) {
        *broken = true;
        *lost = 1.0;
        if (run.remeshedQuads.empty())
            return 1.0;
        *broken = false;
        const double quadWidth = checkedQuadWidth(i, ctx);
        std::vector<std::vector<size_t>> outputTriangles;
        outputTriangles.reserve(2 * run.remeshedQuads.size());
        size_t quads = 0;
        for (const auto& face : run.remeshedQuads) {
            quads += 4 == face.size() ? 1 : 0;
            for (size_t k = 2; k < face.size(); ++k)
                outputTriangles.push_back({ face[0], face[k - 1], face[k] });
        }
        const size_t maximumSamples = std::max<size_t>(maximumUnfaithfulSamples,
            (size_t)(unfaithfulSamplesPerQuad * ctx.targetQuadCount));
        const SurfaceProjector output(&run.remeshedVertices, &outputTriangles);
        const SurfaceProjector input(&m_vertices, &trianglesIslands[i]);
        *lost = fartherAreaShare(m_vertices, trianglesIslands[i], output, quadWidth, 0.5 * quadWidth, maximumSamples);
        const double offHalf = fartherAreaShare(run.remeshedVertices, outputTriangles, input, 0.5 * quadWidth, 0.5 * quadWidth, maximumSamples);
        const double offFar = fartherAreaShare(run.remeshedVertices, outputTriangles, input, filledNearDistance * quadWidth, 0.5 * quadWidth, maximumSamples);
        double share = *lost + filledNearWeight * offHalf + (1.0 - filledNearWeight) * offFar;
        const SurfaceTopology topology = surfaceTopology(run.remeshedQuads, run.remeshedVertices.size());
        const bool closedInput = 0 == ctx.originalTopology.boundaryEdges && 0 == ctx.originalTopology.nonManifoldEdges;
        if (1 != topology.components || 0 != topology.nonManifoldEdges || (closedInput && 0 != topology.boundaryEdges)) {
            share += brokenUnfaithfulShare;
            *broken = true;
        }
        if ((double)quads > maximumUnfaithfulQuadRatio * ctx.targetQuadCount
            || (double)quads < minimumFaithfulQuadRatio * ctx.targetQuadCount) {
            share += brokenUnfaithfulShare;
            *broken = true;
        }
        return share;
    };
    std::atomic<size_t> islandsEnvelopedAfterCheck(0);
    std::atomic<long long> envelopeCheckUs(0);
    std::atomic<size_t> envelopeCheckRuns(0);
    tbb::parallel_for(tbb::blocked_range<size_t>(0, islandContexes.size()),
        [&](const tbb::blocked_range<size_t>& range) {
            for (size_t i = range.begin(); i != range.end(); ++i) {
                if (islandContexes[i].leftOut || !(islandContexes[i].targetQuadCount > 0.0) || !(islandContexes[i].area > 0.0)
                    || islandContexes[i].originalTopology.eulerCharacteristic >= 0)
                    continue;
                throwIfCancelled();
                const auto checkStart = std::chrono::high_resolution_clock::now();
                // A closed input whose result is one closed piece of the same
                // Euler characteristic, at no more than twice its quads, kept
                // its holes and handles; measuring it would only cost time.
                const SurfaceTopology original = islandContexes[i].originalTopology;
                if (!islandContexes[i].enveloped && 0 == original.boundaryEdges && 0 == original.nonManifoldEdges
                    && isHealthyIslandResult(original, islandRuns[i].remeshedVertices, islandRuns[i].remeshedQuads)) {
                    size_t quads = 0;
                    for (const auto& face : islandRuns[i].remeshedQuads)
                        quads += 4 == face.size() ? 1 : 0;
                    if ((double)quads <= maximumUnfaithfulQuadRatio * islandContexes[i].targetQuadCount)
                        continue;
                }
                bool broken = false;
                double firstLost = 0.0;
                const double first = unfaithfulShare(i, islandContexes[i], islandRuns[i], &broken, &firstLost);
                islandContexes[i].firstUnfaithfulShare = first;
                double lastEnvelopeShare = -1.0;
                // Other ways to remesh the island are tried while the kept
                // result is unfaithful, and the most faithful one is kept:
                // its envelope at each closing radius and, for an island the
                // bound enveloped, the island itself.  On a closed input an
                // envelope that closes nothing still helps (it thickens
                // strands thinner than a quad), so every radius is tried
                // except one whose envelope has the topology of the last one
                // tried.  On an open input an envelope that closes nothing
                // is a slab over the sheet (twice its Euler characteristic)
                // and breaks as the input did, so only radii that close more
                // than the last one tried are run.  Closing grows with the
                // radius: if the largest closes nothing on an open input, no
                // radius is tried.  An open input whose result is whole and
                // loses at most maximumUnfaithfulShare of the input (its
                // share is mostly output off the input) is not tried at all:
                // a slab's run there can cost 20-30 times the input's and
                // only moves output around (an open tube with 128 holes:
                // 45-60 s against 1-3 s, 0.2-0.8 % lost either way;
                // research/handle-heavy-check-disprover-4-2026-11-07.md).
                // An island the bound enveloped is tried other ways only if
                // its result is broken: the bound already says its own quads
                // cannot hold its handles.
                const bool openInput = 0 != original.boundaryEdges || 0 != original.nonManifoldEdges;
                if (first > maximumUnfaithfulShare && (!islandContexes[i].enveloped || broken)
                    && !(openInput && !broken && firstLost <= maximumUnfaithfulShare)) {
                    const bool closedInput = 0 == original.boundaryEdges && 0 == original.nonManifoldEdges;
                    const bool boundEnveloped = islandContexes[i].enveloped;
                    const double boundRadius = boundEnveloped ? islandContexes[i].envelopeRadius : 0.0;
                    IslandContext base;
                    buildIslandContext(i, base);
                    base.voxelSize = islandContexes[i].voxelSize;
                    base.targetQuadCount = islandContexes[i].targetQuadCount;
                    std::vector<double> radii;
                    for (double radius = envelopeClosingRadius; radius <= maximumEnvelopeClosingRadius * 1.0001; radius *= envelopeClosingGrowth)
                        radii.push_back(radius);
                    EnvelopeResult largest;
                    const bool haveLargest = envelopeAt(base, radii.back(), &largest);
                    long long lastRunEuler = closedInput ? std::numeric_limits<long long>::min() : 2 * original.eulerCharacteristic;
                    double best = first;
                    // Runs one way (radius 0: the island itself) and keeps
                    // it if it is more faithful by envelopeShareMargin.
                    const auto tryRun = [&](IslandContext&& ctx) {
                        applyMarkedEdgeDensity(ctx);
                        IslandRun run;
                        resampleIsland(i, ctx, run, &retryDecimationStats);
                        parameterizeIsland(i, ctx, run);
                        ++envelopeCheckRuns;
                        bool runBroken = false;
                        double runLost = 0.0;
                        const double share = unfaithfulShare(i, ctx, run, &runBroken, &runLost);
                        if (ctx.enveloped)
                            lastEnvelopeShare = share;
                        const bool replace = share + envelopeShareMargin < best;
                        IslandRun& dropped = replace ? islandRuns[i] : run;
                        IslandRun& kept = replace ? run : islandRuns[i];
                        for (auto& record : dropped.diagnostics) {
                            if (record.stage == "extractor")
                                kept.diagnostics.push_back(std::move(record.label("superseded", "yes")));
                        }
                        if (!replace)
                            return;
                        if (ctx.enveloped && !islandContexes[i].enveloped)
                            ++islandsEnvelopedAfterCheck;
                        // The run without sharp edges kept above is replaced.
                        if (1 == sharpEdgesDropped[i])
                            sharpEdgesDropped[i] = 2;
                        ctx.inputMarkedEdgeCount = islandContexes[i].inputMarkedEdgeCount;
                        ctx.firstUnfaithfulShare = first;
                        islandContexes[i] = std::move(ctx);
                        islandRuns[i] = std::move(run);
                        best = share;
                    };
                    if (boundEnveloped) {
                        IslandContext ctx;
                        buildIslandContext(i, ctx);
                        ctx.voxelSize = base.voxelSize;
                        ctx.targetQuadCount = base.targetQuadCount;
                        tryRun(std::move(ctx));
                    }
                    const bool anyClosed = closedInput || (haveLargest && envelopeEuler(largest) > lastRunEuler);
                    for (size_t k = 0; k < radii.size() && anyClosed && best > maximumUnfaithfulShare; ++k) {
                        EnvelopeResult envelope;
                        if (k + 1 == radii.size()) {
                            if (!haveLargest)
                                break;
                            envelope = std::move(largest);
                        } else if (!envelopeAt(base, radii[k], &envelope)) {
                            continue;
                        }
                        const long long euler = envelopeEuler(envelope);
                        const bool alreadyRun = boundEnveloped && std::abs(radii[k] - boundRadius) < 1e-6 * boundRadius;
                        if (alreadyRun || !(euler > lastRunEuler)) {
                            lastRunEuler = std::max(lastRunEuler, euler);
                            continue;
                        }
                        lastRunEuler = euler;
                        IslandContext ctx;
                        buildIslandContext(i, ctx);
                        ctx.voxelSize = base.voxelSize;
                        ctx.targetQuadCount = base.targetQuadCount;
                        useEnvelope(ctx, std::move(envelope), radii[k]);
                        tryRun(std::move(ctx));
                    }
                    // Still as bad as a broken result: close more, until the envelope is one
                    // closed piece without handles (Euler characteristic 2).
                    for (double radius = radii.back() * envelopeClosingGrowth;
                        best >= brokenUnfaithfulShare && lastRunEuler < 2 && radius <= maximumBrokenEnvelopeClosingRadius * 1.0001;
                        radius *= envelopeClosingGrowth) {
                        EnvelopeResult envelope;
                        if (!envelopeAt(base, radius, &envelope))
                            continue;
                        const long long euler = envelopeEuler(envelope);
                        if (!(euler > lastRunEuler))
                            continue;
                        lastRunEuler = euler;
                        IslandContext ctx;
                        buildIslandContext(i, ctx);
                        ctx.voxelSize = base.voxelSize;
                        ctx.targetQuadCount = base.targetQuadCount;
                        useEnvelope(ctx, std::move(envelope), radius);
                        tryRun(std::move(ctx));
                    }
                }
                islandContexes[i].envelopeUnfaithfulShare = lastEnvelopeShare;
                envelopeCheckUs += std::chrono::duration_cast<std::chrono::microseconds>(
                    std::chrono::high_resolution_clock::now() - checkStart)
                                       .count();
            }
        });
    // Keep parts (keepPartsTriggerQuads above).  Runs last: it measures the
    // result the other passes kept, on the same samples and at the same
    // distance as the envelope check's lost share.  Islands remeshed on an
    // envelope are skipped (their output follows the envelope, not the
    // input).  0: not retried, 1: retried, first result kept, 2: retry kept.
    std::vector<char> keepPartsState(islandContexes.size(), 0);
    // Quads of input lost by the first result and by the kept one; -1: not measured.
    std::vector<double> keepPartsLostBefore(islandContexes.size(), -1.0), keepPartsLostAfter(islandContexes.size(), -1.0);
    std::atomic<long long> keepPartsUs(0);
    if (m_keepParts) {
        const auto fan = [](const std::vector<std::vector<size_t>>& faces, size_t offset, std::vector<std::vector<size_t>>* out) {
            for (const auto& face : faces)
                for (size_t k = 2; k < face.size(); ++k)
                    out->push_back({ face[0] + offset, face[k - 1] + offset, face[k] + offset });
        };
        // Input next to another island's output is not this island's to
        // keep (a part inside another, two shells a quad apart).  Taken
        // before any retry, so the result does not depend on their order.
        std::vector<Vector3> allVertices;
        std::vector<std::vector<size_t>> allTriangles;
        std::unique_ptr<SurfaceProjector> everything;
        if (std::count_if(islandRuns.begin(), islandRuns.end(), [](const IslandRun& run) { return !run.remeshedQuads.empty(); }) > 1) {
            for (const auto& run : islandRuns) {
                const size_t offset = allVertices.size();
                allVertices.insert(allVertices.end(), run.remeshedVertices.begin(), run.remeshedVertices.end());
                fan(run.remeshedQuads, offset, &allTriangles);
            }
            everything.reset(new SurfaceProjector(&allVertices, &allTriangles));
        }
        struct LostSample {
            size_t index;
            Vector3 position;
            double area;
        };
        tbb::parallel_for(tbb::blocked_range<size_t>(0, islandContexes.size()),
            [&](const tbb::blocked_range<size_t>& range) {
                for (size_t i = range.begin(); i != range.end(); ++i) {
                    if (islandContexes[i].leftOut || islandContexes[i].enveloped || islandRuns[i].remeshedQuads.empty()
                        || !(islandContexes[i].targetQuadCount > 0.0) || !(islandContexes[i].area > 0.0))
                        continue;
                    throwIfCancelled();
                    const auto keepStart = std::chrono::high_resolution_clock::now();
                    const double quadWidth = checkedQuadWidth(i, islandContexes[i]);
                    const size_t maximumSamples = std::max<size_t>(maximumUnfaithfulSamples,
                        (size_t)(unfaithfulSamplesPerQuad * islandContexes[i].targetQuadCount));
                    // The samples of the island's input farther than a quad
                    // from a run's output, without those in `skipped` (sorted
                    // sample numbers), and the area of all samples.
                    const auto lostSamples = [&](const IslandRun& run, const std::vector<size_t>& skipped, std::vector<LostSample>* lost) {
                        std::vector<std::vector<size_t>> triangles;
                        fan(run.remeshedQuads, 0, &triangles);
                        std::unique_ptr<SurfaceProjector> output;
                        if (!triangles.empty())
                            output.reset(new SurfaceProjector(&run.remeshedVertices, &triangles));
                        size_t index = 0;
                        double sampledArea = 0.0;
                        lost->clear();
                        visitAreaSamples(m_vertices, trianglesIslands[i], 0.5 * quadWidth, maximumSamples, [&](const Vector3& p, double area) {
                            const size_t current = index++;
                            sampledArea += area;
                            if (output && output->distance(p, quadWidth * 1.0001) < quadWidth)
                                return;
                            if (!std::binary_search(skipped.begin(), skipped.end(), current))
                                lost->push_back({ current, p, area });
                        });
                        return sampledArea;
                    };
                    const auto elapsed = [&]() {
                        keepPartsUs += std::chrono::duration_cast<std::chrono::microseconds>(
                            std::chrono::high_resolution_clock::now() - keepStart)
                                           .count();
                    };
                    std::vector<LostSample> lost;
                    const double sampledArea = lostSamples(islandRuns[i], {}, &lost);
                    std::vector<size_t> coveredByOthers;
                    if (everything) {
                        std::vector<LostSample> own;
                        for (const auto& sample : lost) {
                            if (everything->distance(sample.position, quadWidth * 1.0001) < quadWidth)
                                coveredByOthers.push_back(sample.index);
                            else
                                own.push_back(sample);
                        }
                        lost = std::move(own);
                    }
                    // Sampled area to quads of the island (a strided sample stands for all of it).
                    const double islandQuads = std::min(islandContexes[i].targetQuadCount, plannedQuadCounts[i]);
                    const double quadsPerArea = sampledArea > 0.0 ? islandQuads / sampledArea : 0.0;
                    // An island the small-island floor raised has finer
                    // quads than the run was asked for: what it recovers is
                    // weighed against bad faces in quads of the request, so
                    // a crumb does not buy a corner back with a fold.
                    const double requestedPerIslandQuad = islandQuads > 0.0
                        ? std::min(1.0, islandContexes[i].shareQuadCount / islandQuads)
                        : 0.0;
                    const auto quads = [&](const std::vector<LostSample>& samples) {
                        double area = 0.0;
                        for (const auto& sample : samples)
                            area += sample.area;
                        return area * quadsPerArea;
                    };
                    const double lostBefore = quads(lost);
                    keepPartsLostBefore[i] = keepPartsLostAfter[i] = lostBefore;
                    if (lostBefore < keepPartsTriggerQuads) {
                        elapsed();
                        continue;
                    }
                    keepPartsState[i] = 1;
                    bool faithful = false;
                    const size_t bad = badFaces(islandRuns[i], &faithful, islandContexes[i], nullptr);
                    IslandContext ctx = islandContexes[i];
                    const size_t stride = std::max<size_t>(1, (lost.size() + keepPartsMaximumPoints - 1) / keepPartsMaximumPoints);
                    for (size_t k = 0; k < lost.size(); k += stride)
                        ctx.protectedPoints.push_back(lost[k].position);
                    ctx.protectedRadius = keepPartsRadius * quadWidth;
                    // The same T: what resampleIsland left in the run is carried over.
                    IslandRun run;
                    run.conicalTips = islandRuns[i].conicalTips;
                    run.features = islandRuns[i].features;
                    run.decimatedTopology = islandRuns[i].decimatedTopology;
                    run.isotropicTopology = islandRuns[i].isotropicTopology;
                    run.isotropicFeatureEdges = islandRuns[i].isotropicFeatureEdges;
                    run.inputFeatureEdges = islandRuns[i].inputFeatureEdges;
                    run.resampleUs = islandRuns[i].resampleUs;
                    parameterizeIsland(i, ctx, run);
                    std::vector<LostSample> runLost;
                    lostSamples(run, coveredByOthers, &runLost);
                    const double lostAfter = quads(runLost);
                    bool runFaithful = false;
                    const size_t runBad = badFaces(run, &runFaithful, ctx, nullptr);
                    const bool replace = !run.remeshedQuads.empty() && lostAfter <= keepPartsGain * lostBefore
                        && (runFaithful || !faithful)
                        && (double)runBad - (double)bad <= (lostBefore - lostAfter) * requestedPerIslandQuad;
                    keepSupersededRecords(replace ? islandRuns[i] : run, replace ? run : islandRuns[i]);
                    if (replace) {
                        run.decimatedVertices = std::move(islandRuns[i].decimatedVertices);
                        run.decimatedTriangles = std::move(islandRuns[i].decimatedTriangles);
                        std::vector<Vector3>().swap(ctx.protectedPoints);
                        islandContexes[i] = std::move(ctx);
                        islandRuns[i] = std::move(run);
                        keepPartsState[i] = 2;
                        keepPartsLostAfter[i] = lostAfter;
                    }
                    elapsed();
                }
            });
    }
    // Island raise (maximumRaisedIslandShare above).  Runs after keep parts,
    // on the results it kept.  0: not raised, 1: raised, first result kept,
    // 2: a raised result kept.
    std::vector<char> islandRaiseState(islandContexes.size(), 0);
    std::vector<double> islandRaiseLostBefore(islandContexes.size(), -1.0), islandRaiseLostAfter(islandContexes.size(), -1.0);
    std::vector<double> islandRaiseFactor(islandContexes.size(), 1.0);
    std::atomic<size_t> islandRaiseAttempts(0);
    std::atomic<long long> islandRaiseUs(0);
    size_t islandRaiseAddedQuads = 0;
    size_t lostLargeIslandCount = 0;
    double lostLargeIslandQuads = 0.0;
    if (m_raiseIslands) {
        const auto raiseStart = std::chrono::high_resolution_clock::now();
        const auto fan = [](const std::vector<std::vector<size_t>>& faces, size_t offset, std::vector<std::vector<size_t>>* out) {
            for (const auto& face : faces)
                for (size_t k = 2; k < face.size(); ++k)
                    out->push_back({ face[0] + offset, face[k - 1] + offset, face[k] + offset });
        };
        const auto countQuads = [](const IslandRun& run) {
            return (size_t)std::count_if(run.remeshedQuads.begin(), run.remeshedQuads.end(),
                [](const std::vector<size_t>& face) { return 4 == face.size(); });
        };
        // The request: every island's share of Target Quads, before the
        // small-island floor.  Caps and budgets below are parts of it.
        double totalArea = 0.0;
        double requestedQuads = 0.0;
        for (size_t i = 0; i < islandContexes.size(); ++i) {
            if (islandContexes[i].leftOut)
                continue;
            totalArea += islandContexes[i].area;
            requestedQuads += islandContexes[i].shareQuadCount;
        }
        // Loss is measured at the quad width of the request, as the report's
        // uncovered share is, not at an island's own: a small island the
        // floor raised has finer quads, and a dent of one of those is not a
        // lost part.  It counts in quads of the request.
        const double requestedQuadWidth = requestedQuads > 0.0 ? std::sqrt(totalArea / requestedQuads) : 0.0;
        // Input next to another island's output is not this island's to
        // keep; taken once, before any raise, so the result does not depend
        // on their order.
        std::vector<Vector3> allVertices;
        std::vector<std::vector<size_t>> allTriangles;
        for (const auto& run : islandRuns) {
            const size_t offset = allVertices.size();
            allVertices.insert(allVertices.end(), run.remeshedVertices.begin(), run.remeshedVertices.end());
            fan(run.remeshedQuads, offset, &allTriangles);
        }
        std::unique_ptr<SurfaceProjector> everything;
        if (!allTriangles.empty())
            everything.reset(new SurfaceProjector(&allVertices, &allTriangles));
        // Quads of the request in island i's input farther than a quad of
        // the request from a run's output, on samples spaced at half the
        // island's own first quad width (`spacing`), so every raise of the
        // island measures the same samples; samples near another island's
        // output are left out (collected into `covered` when `collect`,
        // skipped when listed in it).
        const auto lostQuads = [&](size_t i, const IslandRun& run, double spacing, std::vector<size_t>* covered, bool collect) {
            const double quadWidth = requestedQuadWidth;
            std::vector<std::vector<size_t>> triangles;
            fan(run.remeshedQuads, 0, &triangles);
            std::unique_ptr<SurfaceProjector> output;
            if (!triangles.empty())
                output.reset(new SurfaceProjector(&run.remeshedVertices, &triangles));
            // The island's first target: a raised run keeps the samples.
            const double islandQuads = plannedQuadCounts[i];
            const size_t maximumSamples = std::max<size_t>(maximumUnfaithfulSamples,
                (size_t)(unfaithfulSamplesPerQuad * islandQuads));
            size_t index = 0;
            double sampledArea = 0.0;
            double lostArea = 0.0;
            visitAreaSamples(m_vertices, trianglesIslands[i], 0.5 * spacing, maximumSamples, [&](const Vector3& p, double area) {
                const size_t current = index++;
                sampledArea += area;
                if (output && output->distance(p, quadWidth * 1.0001) < quadWidth)
                    return;
                if (collect) {
                    if (everything && everything->distance(p, quadWidth * 1.0001) < quadWidth) {
                        covered->push_back(current);
                        return;
                    }
                } else if (std::binary_search(covered->begin(), covered->end(), current)) {
                    return;
                }
                lostArea += area;
            });
            // A strided sample stands for all of the island's area.
            return sampledArea > 0.0 ? islandContexes[i].area * lostArea / sampledArea / (quadWidth * quadWidth) : 0.0;
        };
        std::vector<double> quadWidths(islandContexes.size(), 0.0);
        std::vector<std::vector<size_t>> covered(islandContexes.size());
        std::vector<char> large(islandContexes.size(), 0);
        tbb::parallel_for(tbb::blocked_range<size_t>(0, islandContexes.size()),
            [&](const tbb::blocked_range<size_t>& range) {
                for (size_t i = range.begin(); i != range.end(); ++i) {
                    const auto& ctx = islandContexes[i];
                    if (ctx.leftOut || ctx.enveloped || !(ctx.targetQuadCount > 0.0) || !(ctx.area > 0.0) || !(requestedQuadWidth > 0.0))
                        continue;
                    throwIfCancelled();
                    quadWidths[i] = checkedQuadWidth(i, ctx);
                    islandRaiseLostBefore[i] = lostQuads(i, islandRuns[i], quadWidths[i], &covered[i], true);
                    large[i] = ctx.area > maximumRaisedIslandShare * totalArea ? 1 : 0;
                }
            });
        std::vector<size_t> candidates;
        double candidateQuads = 0.0;
        for (size_t i = 0; i < islandContexes.size(); ++i) {
            // A quad of the request.  Not less: an island smaller than a
            // quad (a speck, a hair of an insect) came back as about one
            // face, which covers it by the measure but keeps none of its
            // shape, and added sharp folds (ext_mosquito: 350-560 such
            // islands, about 500 quads).
            if (!(islandRaiseLostBefore[i] >= keepPartsTriggerQuads))
                continue;
            if (large[i]) {
                ++lostLargeIslandCount;
                lostLargeIslandQuads += islandRaiseLostBefore[i];
                continue;
            }
            candidates.push_back(i);
            candidateQuads += islandContexes[i].targetQuadCount;
        }
        // The first results of raised islands, for the cap below.
        std::vector<IslandRun> firstRuns(islandContexes.size());
        std::vector<IslandContext> firstContexts(islandContexes.size());
        tbb::parallel_for(tbb::blocked_range<size_t>(0, candidates.size()),
            [&](const tbb::blocked_range<size_t>& range) {
                for (size_t k = range.begin(); k != range.end(); ++k) {
                    const size_t i = candidates[k];
                    throwIfCancelled();
                    islandRaiseState[i] = 1;
                    std::sort(covered[i].begin(), covered[i].end());
                    const double baseTarget = islandContexes[i].targetQuadCount;
                    const double baseVoxel = islandContexes[i].voxelSize;
                    const double baseLost = islandRaiseLostBefore[i];
                    bool baseFaithful = false;
                    const size_t baseBad = islandRuns[i].remeshedQuads.empty() ? 0 : badFaces(islandRuns[i], &baseFaithful, islandContexes[i], nullptr);
                    const double maximumFactor = std::min(maximumIslandRaise,
                        1.0 + maximumRaisedQuadShare * requestedQuads / baseTarget);
                    const double work = std::max(islandRaiseGrowth * baseTarget,
                        candidateQuads > 0.0 ? islandRaiseWork * requestedQuads * baseTarget / candidateQuads : 0.0);
                    double attempted = 0.0;
                    double bestLost = baseLost;
                    bool bestFaithful = baseFaithful;
                    for (double factor = islandRaiseGrowth; factor <= maximumFactor * (1.0 + 1e-9); factor *= islandRaiseGrowth) {
                        if (attempted > 0.0 && attempted + factor * baseTarget > work)
                            break;
                        attempted += factor * baseTarget;
                        ++islandRaiseAttempts;
                        IslandContext ctx;
                        buildIslandContext(i, ctx);
                        ctx.voxelSize = baseVoxel / std::sqrt(factor);
                        ctx.targetQuadCount = baseTarget * factor;
                        applyMarkedEdgeDensity(ctx);
                        IslandRun run;
                        resampleIsland(i, ctx, run, &retryDecimationStats);
                        parameterizeIsland(i, ctx, run);
                        const double lost = run.remeshedQuads.empty() ? baseLost
                                                                      : lostQuads(i, run, quadWidths[i], &covered[i], false);
                        bool faithful = false;
                        const size_t bad = run.remeshedQuads.empty() ? 0 : badFaces(run, &faithful, ctx, nullptr);
                        const bool replace = !run.remeshedQuads.empty() && lost <= keepPartsGain * bestLost
                            && (faithful || !bestFaithful)
                            && (double)bad - (double)baseBad <= islandRaiseBadFacesPerQuad * (baseLost - lost);

                        keepSupersededRecords(replace ? islandRuns[i] : run, replace ? run : islandRuns[i]);
                        if (replace) {
                            if (2 != islandRaiseState[i]) {
                                firstRuns[i] = std::move(islandRuns[i]);
                                firstContexts[i] = std::move(islandContexes[i]);
                            }
                            islandContexes[i] = std::move(ctx);
                            islandRuns[i] = std::move(run);
                            islandRaiseState[i] = 2;
                            islandRaiseFactor[i] = factor;
                            bestLost = lost;
                            bestFaithful = faithful;
                        }
                        if (bestLost < keepPartsTriggerQuads)
                            break;
                    }
                    islandRaiseLostAfter[i] = bestLost;
                }
            });
        // The cap on added quads: over it, the raises that bought the least
        // per quad added go back to their first results, in a fixed order.
        std::vector<size_t> raised;
        double added = 0.0;
        std::vector<double> addedQuads(islandContexes.size(), 0.0);
        for (const size_t i : candidates) {
            if (2 != islandRaiseState[i])
                continue;
            raised.push_back(i);
            addedQuads[i] = (double)countQuads(islandRuns[i]) - (double)countQuads(firstRuns[i]);
            added += std::max(0.0, addedQuads[i]);
        }
        std::sort(raised.begin(), raised.end(), [&](size_t a, size_t b) {
            const double costA = std::max(0.0, addedQuads[a]) * std::max(1e-9, islandRaiseLostBefore[b] - islandRaiseLostAfter[b]);
            const double costB = std::max(0.0, addedQuads[b]) * std::max(1e-9, islandRaiseLostBefore[a] - islandRaiseLostAfter[a]);
            return costA != costB ? costA > costB : a < b;
        });
        for (size_t k = 0; k < raised.size() && added > maximumRaisedQuadShare * requestedQuads; ++k) {
            const size_t i = raised[k];
            added -= std::max(0.0, addedQuads[i]);
            addedQuads[i] = 0.0;
            keepSupersededRecords(islandRuns[i], firstRuns[i]);
            islandRuns[i] = std::move(firstRuns[i]);
            islandContexes[i] = std::move(firstContexts[i]);
            islandRaiseState[i] = 1;
            islandRaiseFactor[i] = 1.0;
            islandRaiseLostAfter[i] = islandRaiseLostBefore[i];
        }
        islandRaiseAddedQuads = (size_t)std::max(0.0, std::round(added));
        islandRaiseUs = std::chrono::duration_cast<std::chrono::microseconds>(
            std::chrono::high_resolution_clock::now() - raiseStart)
                            .count();
    }
    m_islandRaiseTriedIslandCount = (size_t)std::count_if(islandRaiseState.begin(), islandRaiseState.end(), [](char state) { return 0 != state; });
    m_islandRaiseKeptIslandCount = (size_t)std::count(islandRaiseState.begin(), islandRaiseState.end(), 2);
    m_islandRaiseAddedQuads = islandRaiseAddedQuads;
    m_lostLargeIslandCount = lostLargeIslandCount;
    m_lostLargeIslandQuads = lostLargeIslandQuads;
    m_keepPartsRetriedIslandCount = (size_t)std::count_if(keepPartsState.begin(), keepPartsState.end(), [](char state) { return 0 != state; });
    m_keepPartsKeptIslandCount = (size_t)std::count(keepPartsState.begin(), keepPartsState.end(), 2);
    m_sharpEdgesDroppedIslandCount = (size_t)std::count(sharpEdgesDropped.begin(), sharpEdgesDropped.end(), 1);
    m_envelopedIslandCount = 0;
    for (const auto& ctx : islandContexes)
        m_envelopedIslandCount += ctx.enveloped ? 1 : 0;
    m_markedEdgesTooDenseIslandCount = 0;
    for (const auto& ctx : islandContexes)
        m_markedEdgesTooDenseIslandCount += ctx.markedEdgesTooDense ? 1 : 0;
    auto t_parallelEnd = std::chrono::high_resolution_clock::now();

    m_islandCount = islandRuns.size();
    m_islandsWithoutOutput = 0;
    for (size_t i = 0; i < islandRuns.size(); ++i) {
        if (islandRuns[i].remeshedQuads.empty() && !islandContexes[i].leftOut)
            ++m_islandsWithoutOutput;
    }

    if (nullptr != m_progressHandler)
        m_progressHandler(m_tag, parallelPhaseEnd, "Merging mesh islands");

    {
        // Merges either the decimated or the isotropic mesh of every island.
        auto mergeIslands = [&](bool decimated,
                                std::vector<Vector3>& mergedVertices,
                                std::vector<std::vector<size_t>>& mergedTriangles) {
            for (size_t i = 0; i < islandRuns.size(); ++i) {
                const auto& islandVertices = decimated ? islandRuns[i].decimatedVertices : islandContexes[i].vertices;
                const auto& islandTriangles = decimated ? islandRuns[i].decimatedTriangles : islandContexes[i].triangles;
                const size_t vertexOffset = mergedVertices.size();
                mergedVertices.insert(mergedVertices.end(),
                    islandVertices.begin(), islandVertices.end());
                for (const auto& triangle : islandTriangles) {
                    std::vector<size_t> offsetTriangle;
                    offsetTriangle.reserve(triangle.size());
                    for (const size_t index : triangle)
                        offsetTriangle.push_back(index + vertexOffset);
                    mergedTriangles.push_back(std::move(offsetTriangle));
                }
            }
        };

        m_isotropicVertices.clear();
        m_isotropicTriangles.clear();
        m_decimatedVertices.clear();
        m_decimatedTriangles.clear();
        m_decimated = decimationStats.islandsDecimated.load() + retryDecimationStats.islandsDecimated.load() > 0;
        if (m_keepPreviewData) {
            mergeIslands(false, m_isotropicVertices, m_isotropicTriangles);
            if (m_decimated)
                mergeIslands(true, m_decimatedVertices, m_decimatedTriangles);
        }
    }

    // Merge isotropic UVs from all islands (for [param] preview)
    m_isotropicTriangleUvs.clear();
    m_isotropicOriginalTriangleUvs.clear();
    for (const auto& run : islandRuns) {
        if (run.capturedUvs.empty())
            continue;
        m_isotropicTriangleUvs.insert(m_isotropicTriangleUvs.end(),
            run.capturedUvs.begin(), run.capturedUvs.end());
        m_isotropicOriginalTriangleUvs.insert(m_isotropicOriginalTriangleUvs.end(),
            run.capturedOriginalUvs.begin(), run.capturedOriginalUvs.end());
    }

    // Merge singular vertex positions from all islands (for [param] preview)
    m_isotropicSingularVertices.clear();
    for (const auto& run : islandRuns) {
        m_isotropicSingularVertices.insert(m_isotropicSingularVertices.end(),
            run.capturedSingularVertices.begin(), run.capturedSingularVertices.end());
    }

    // Merge the raw quad-extraction connections for the [param] preview.
    m_isotropicExtractedConnections.clear();
    m_isotropicExtractedConnectionMoved.clear();
    for (const auto& run : islandRuns) {
        m_isotropicExtractedConnections.insert(m_isotropicExtractedConnections.end(),
            run.capturedExtractedConnections.begin(), run.capturedExtractedConnections.end());
        m_isotropicExtractedConnectionMoved.resize(m_isotropicExtractedConnections.size()
                - run.capturedExtractedConnections.size(),
            0);
        m_isotropicExtractedConnectionMoved.insert(m_isotropicExtractedConnectionMoved.end(),
            run.capturedExtractedConnectionMoved.begin(),
            run.capturedExtractedConnectionMoved.end());
        m_isotropicExtractedConnectionMoved.resize(m_isotropicExtractedConnections.size(), 0);
    }
    // Off the input onto the best fit of the quads to it
    // (RemeshParameters::surfaceFit, TODO 2.8), once every island's result is
    // chosen, so no choice above (crease slides, retries, fallbacks) measures
    // fitted positions.  Not on an enveloped island, whose quads may span
    // gaps of the input.
    if (m_surfaceFit) {
        // Every part of the input, so that no part's offsets run into another.
        std::vector<std::vector<size_t>> allInputTriangles;
        for (const auto& islandTriangles : trianglesIslands)
            allInputTriangles.insert(allInputTriangles.end(), islandTriangles.begin(), islandTriangles.end());
        const SurfaceProjector wholeInput(&m_vertices, &allInputTriangles);
        tbb::parallel_for(tbb::blocked_range<size_t>(0, islandRuns.size()), [&](const tbb::blocked_range<size_t>& range) {
            for (size_t i = range.begin(); i != range.end(); ++i) {
                auto& run = islandRuns[i];
                const auto& ctx = islandContexes[i];
                if (!run.extracted || run.remeshedQuads.empty() || ctx.enveloped || ctx.leftOut)
                    continue;
                const auto fitStart = std::chrono::high_resolution_clock::now();
                const std::vector<char> pinned = pinnedOnHardEdges(ctx, run, run.remeshedVertices);
                const FeatureEdgeSet creases = inputCreases(ctx, run);
                const SurfaceProjector projector(&m_vertices, &trianglesIslands[i], &creases);
                const auto fitted = projector.fit(&run.remeshedVertices, run.remeshedQuads, surfaceFitIterations, &pinned,
                    trianglesIslands.size() > 1 ? &wholeInput : nullptr);
                DiagnosticRecord record("surface_fit");
                record.set("free", (double)fitted.free);
                record.set("samples", (double)fitted.samples);
                record.set("matched", (double)fitted.matched);
                record.set("thickness_capped", (double)fitted.thicknessCapped);
                record.set("fold_reverted", (double)fitted.foldReverted);
                record.set("crossing_reverted", (double)fitted.crossingReverted);
                record.set("moved", (double)fitted.moved);
                record.set("mean_offset_edges", fitted.meanOffset);
                record.set("max_offset_edges", fitted.maxOffset);
                record.set("seconds", std::chrono::duration<double>(std::chrono::high_resolution_clock::now() - fitStart).count());
                run.diagnostics.push_back(std::move(record));
            }
        });
    }
    m_remeshedIslands.clear();
    m_remeshedIslands.reserve(islandRuns.size());
    for (size_t i = 0; i < islandRuns.size(); ++i) {
        const auto& run = islandRuns[i];
        const auto& input = islandContexes[i].originalTopology;
        RemeshedIsland island;
        island.closedInput = 0 == input.boundaryEdges && 0 == input.nonManifoldEdges;
        island.targetQuads = islandContexes[i].targetQuadCount;
        if (!run.remeshedQuads.empty()) {
            island.vertexCount = run.remeshedVertices.size();
            island.faceCount = run.remeshedQuads.size();
            island.inputTwiceHandles = islandContexes[i].originalTwiceHandles;
            if (island.inputTwiceHandles >= 0)
                island.outputTwiceHandles = twiceHandleCount(run.remeshedVertices.size(), run.remeshedQuads);
        }
        m_remeshedIslands.push_back(island);
    }
    for (const auto& run : islandRuns) {
        if (run.remeshedQuads.empty())
            continue;
        size_t vertexStartIndex = m_remeshedVertices.size();
        m_remeshedVertices.insert(m_remeshedVertices.end(),
            run.remeshedVertices.begin(), run.remeshedVertices.end());
        for (const auto& it : run.remeshedQuads) {
            std::vector<size_t> quad;
            quad.reserve(it.size());
            for (const auto& v : it)
                quad.push_back(vertexStartIndex + v);
            m_remeshedQuads.push_back(quad);
        }
    }

    auto t_mergeEnd = std::chrono::high_resolution_clock::now();

    const auto elapsedUs = [](const std::chrono::high_resolution_clock::time_point& from,
                               const std::chrono::high_resolution_clock::time_point& to) {
        return std::chrono::duration_cast<std::chrono::microseconds>(to - from).count();
    };
    const long long t_voxelUs = elapsedUs(t_voxelStart, t_voxelEnd);
    const long long t_splitUs = elapsedUs(t_splitStart, t_afterSplit);
    const long long t_buildUs = elapsedUs(t_afterSplit, t_buildEnd);
    const long long t_isotropicWallUs = elapsedUs(t_buildEnd, t_isotropicEnd);
    const long long t_parameterizeWallUs = elapsedUs(t_parameterizeStart, t_retryStart);
    const long long t_retryWallUs = elapsedUs(t_retryStart, t_parallelEnd);
    const long long t_parallelWallUs = elapsedUs(t_buildEnd, t_parallelEnd) - m_planWaitUs;
    const long long t_mergeUs = elapsedUs(t_parallelEnd, t_mergeEnd);
    const long long t_totalUs = elapsedUs(t_start, t_mergeEnd) - m_planWaitUs;

    // Includes the retried islands, so the isotropic remesh time below is net
    // of all decimation.
    const long long t_decimateUs = decimationStats.timeUs.load() + retryDecimationStats.timeUs.load();
    const long long t_adaptiveFieldUs = adaptiveFieldTime.load();
    const size_t decimatedIslands = decimationStats.islandsDecimated.load();

    m_phaseReport.clear();
    {
        std::ostringstream line;
        // Whole milliseconds hide the per-island steps on a mesh split into many
        // small islands, so keep one decimal place.
        const auto milliseconds = [](long long microseconds) {
            std::ostringstream value;
            value.setf(std::ios::fixed);
            value.precision(1);
            value << (double)microseconds / 1000.0 << " ms";
            return value.str();
        };
        auto phase = [&](const char* name, long long microseconds) {
            line.str(std::string());
            line << name << ": " << milliseconds(microseconds);
            m_phaseReport.push_back(line.str());
        };

        line.str(std::string());
        line << "Islands: " << islandContexes.size()
             << ", input triangles: " << m_triangles.size();
        m_phaseReport.push_back(line.str());

        phase("Compute voxel size", t_voxelUs);
        phase("Split into islands", t_splitUs);
        phase("Build island contexts", t_buildUs);

        line.str(std::string());
        const size_t undecimatedIslands = decimationStats.islandsKeptUndecimated.load();
        if (decimatedIslands > 0 || undecimatedIslands > 0) {
            line << "Mesh simplifier: RAN on " << decimatedIslands << " of "
                 << decimationStats.islandsConsidered.load() << " islands, "
                 << decimationStats.trianglesBefore.load() << " -> "
                 << decimationStats.trianglesAfter.load() << " triangles, ";
            if (undecimatedIslands > 0)
                line << undecimatedIslands << " kept undecimated (decimating changed their topology), ";
            line << milliseconds(t_decimateUs);
        } else {
            line << "Mesh simplifier: SKIPPED (no island above "
                 << (long long)decimateTriggerRatio << "x target triangle count), "
                 << milliseconds(t_decimateUs);
        }
        m_phaseReport.push_back(line.str());

        // The accumulated figures sum the islands, so on a multi-island mesh they
        // add up to more than the wall clock next to them.  That gap is the point:
        // accumulated / wall is how many cores the phase actually kept busy.
        phase("Adaptive target length field (accumulated)", t_adaptiveFieldUs);
        phase("Isotropic remesh (accumulated)",
            resampleTime.load() - t_decimateUs - t_adaptiveFieldUs);
        phase("Parameterize (accumulated)", parameterizeTimeAccumulated.load());
        phase("Quad extract (accumulated)", extractTimeAccumulated.load());

        {
            std::lock_guard<std::mutex> lock(m_stageTimingMutex);
            std::sort(m_stageTimes.begin(), m_stageTimes.end(),
                [](const StageTime& first, const StageTime& second) {
                    return first.order < second.order;
                });
            for (const auto& it : m_stageTimes) {
                line.str(std::string());
                line << "    " << it.name << ": " << milliseconds(it.microseconds);
                m_phaseReport.push_back(line.str());
            }
        }

        phase("Isotropic phase wall clock", t_isotropicWallUs);
        phase("Parameterize phase wall clock", t_parameterizeWallUs);

        line.str(std::string());
        line << "Small islands retried: " << islandsToRetry.size()
             << ", attempts: " << islandRetryAttempts.load()
             << ", repaired: " << islandsRepaired.load()
             << ", " << milliseconds(t_retryWallUs);
        m_phaseReport.push_back(line.str());
        phase("Parallel phase wall clock", t_parallelWallUs);

        {
            const long long accumulated = resampleTime.load()
                + parameterizeTimeAccumulated.load() + extractTimeAccumulated.load();
            line.str(std::string());
            line.setf(std::ios::fixed);
            line.precision(2);
            line << "Cores kept busy across the parallel phase: "
                 << (t_parallelWallUs > 0 ? (double)accumulated / t_parallelWallUs : 0.0)
                 << " (islands are the unit of parallelism)";
            m_phaseReport.push_back(line.str());
        }

        phase("Merge islands", t_mergeUs);
        phase("Total", t_totalUs);
    }

    for (const auto& line : m_phaseReport)
        std::cerr << line << std::endl;

    {
        const auto milliseconds = [](long long microseconds) {
            return (double)microseconds / 1000.0;
        };
        size_t nonQuadFaces = 0;
        for (const auto& face : m_remeshedQuads)
            if (4 != face.size())
                ++nonQuadFaces;
        DiagnosticRecord run("run");
        run.set("input_vertices", (double)m_vertices.size());
        run.set("input_triangles", (double)m_triangles.size());
        run.set("target_triangles", (double)m_targetTriangleCount);
        run.set("islands", (double)islandContexes.size());
        run.set("adaptivity", m_adaptivity);
        run.set("anisotropy", m_anisotropy);
        run.label("extractor", m_useQex ? "qex" : "trace");
        run.set("output_vertices", (double)m_remeshedVertices.size());
        run.set("output_faces", (double)m_remeshedQuads.size());
        run.set("output_non_quads", (double)nonQuadFaces);
        run.set("voxel_ms", milliseconds(t_voxelUs));
        run.set("split_ms", milliseconds(t_splitUs));
        run.set("build_ms", milliseconds(t_buildUs));
        run.set("isotropic_wall_ms", milliseconds(t_isotropicWallUs));
        run.set("parameterize_wall_ms", milliseconds(t_parameterizeWallUs));
        run.set("retry_wall_ms", milliseconds(t_retryWallUs));
        run.set("merge_ms", milliseconds(t_mergeUs));
        run.set("total_ms", milliseconds(t_totalUs));
        if (m_planReadyHandler)
            run.set("plan_wait_ms", 1e-3 * (double)m_planWaitUs);
        run.set("cpu_seconds", processCpuSeconds() - cpuStart);
        run.set("isotropic_peak_rss_bytes", (double)isotropicPeakRss);
        run.set("peak_rss_bytes", (double)peakResidentSetBytes());
        run.set("decimated_islands", (double)decimatedIslands);
        run.set("decimated_triangles_before", (double)decimationStats.trianglesBefore.load());
        run.set("decimated_triangles_after", (double)decimationStats.trianglesAfter.load());
        run.set("undecimated_islands", (double)decimationStats.islandsKeptUndecimated.load());
        run.set("conical_tips", (double)decimationStats.conicalTips.load());
        run.set("input_merged_vertices", (double)cleanup.mergedVertices);
        run.set("input_dropped_triangles", (double)cleanup.droppedTriangles);
        run.set("input_cleanup_kept_parts", (double)cleanup.keptParts);
        run.set("input_zero_area_triangles", (double)cleanup.zeroAreaTriangles);
        run.set("input_flipped_triangles", (double)cleanup.flippedTriangles);
        run.set("input_non_orientable_pieces", (double)cleanup.nonOrientablePieces);
        run.set("input_welded_edges", (double)cleanup.weldedEdges);
        run.set("input_welded_vertices", (double)cleanup.weldedVertices);
        run.set("input_weld_kept_parts", (double)cleanup.weldKeptParts);
        run.set("input_repeated_corner_triangles", (double)cleanup.repeatedCornerTriangles);
        run.set("input_duplicate_triangles", (double)cleanup.duplicateTriangles);
        run.set("input_split_vertices", (double)cleanup.splitVertices);
        run.set("input_sliver_islands", (double)sliverIslands);
        if (markedEdgesGiven > 0) {
            run.set("input_marked_edges", (double)markedEdgesGiven);
            run.set("input_marked_edges_ignored", (double)m_ignoredMarkedEdgeCount);
        }
        {
            run.set("input_fold_repair", m_repairInputFolds ? 1.0 : 0.0);
            run.set("input_folded_triangles", (double)folds.foldedTriangles);
            run.set("input_fold_clusters", (double)folds.clusters);
            run.set("input_fold_patches_repaired", (double)folds.repairedPatches);
            run.set("input_folded_triangles_after", (double)folds.foldedTrianglesAfter);
            run.set("input_fold_clusters_after", (double)folds.clustersAfter);
            run.set("input_fold_moved_vertices", (double)folds.movedVertices);
            run.set("input_fold_max_offset", folds.maximumOffset);
            run.set("input_fold_max_move", folds.maximumMove);
            run.set("input_fold_spikes", (double)folds.flattenedSpikes);
            run.set("input_fold_spike_drop_quads", spikeDropQuads);
            run.set("fold_repair_ms", folds.seconds * 1000.0);
        }
        {
            // T's defects beyond the input's: a non-manifold edge or a hole in
            // T becomes a hole or a wrong genus in the output.
            size_t decimatedNonManifoldEdges = 0;
            size_t isotropicNonManifoldEdges = 0;
            size_t openedClosedIslands = 0;
            for (size_t i = 0; i < islandRuns.size(); ++i) {
                decimatedNonManifoldEdges += islandRuns[i].decimatedTopology.nonManifoldEdges;
                isotropicNonManifoldEdges += islandRuns[i].isotropicTopology.nonManifoldEdges;
                const auto& input = islandContexes[i].inputTopology;
                const auto& isotropic = islandRuns[i].isotropicTopology;
                if (0 == input.boundaryEdges && 0 == input.nonManifoldEdges
                    && (0 != isotropic.boundaryEdges || 0 != isotropic.nonManifoldEdges))
                    ++openedClosedIslands;
            }
            run.set("decimated_non_manifold_edges", (double)decimatedNonManifoldEdges);
            run.set("isotropic_non_manifold_edges", (double)isotropicNonManifoldEdges);
            run.set("isotropic_opened_closed_islands", (double)openedClosedIslands);
        }
        {
            double area = 0.0, thinArea = 0.0;
            size_t spots = 0;
            std::vector<std::pair<double, double>> growth;
            for (const auto& thin : thinParts) {
                area += thin.area;
                thinArea += thin.thinArea;
                spots += thin.spots;
                growth.insert(growth.end(), thin.growth.begin(), thin.growth.end());
            }
            run.set("thin_area_share", area > 0.0 ? thinArea / area : 0.0);
            run.set("thin_spots", (double)spots);
            run.set("thin_growth_p50", medianThinGrowth(std::move(growth)));
            run.set("thin_parts_ms", milliseconds(std::chrono::duration_cast<std::chrono::microseconds>(t_thinPartsEnd - t_parameterizeStart).count()));
        }
        run.set("retried_islands", (double)islandsToRetry.size());
        run.set("floor_raised_islands", (double)m_floorRaisedIslandCount);
        run.set("floor_extra_quad_share", m_floorExtraQuadShare);
        run.set("enveloped_islands", (double)m_envelopedIslandCount);
        run.set("enveloped_after_check_islands", (double)islandsEnvelopedAfterCheck.load());
        run.set("envelope_check_runs", (double)envelopeCheckRuns.load());
        run.set("envelope_check_ms", milliseconds(envelopeCheckUs.load()));
        run.set("keep_parts_retried_islands", (double)m_keepPartsRetriedIslandCount);
        run.set("island_raise_islands", (double)m_islandRaiseTriedIslandCount);
        run.set("island_raise_kept_islands", (double)m_islandRaiseKeptIslandCount);
        run.set("island_raise_attempts", (double)islandRaiseAttempts.load());
        run.set("island_raise_added_quads", (double)m_islandRaiseAddedQuads);
        run.set("island_raise_ms", milliseconds(islandRaiseUs.load()));
        run.set("lost_large_islands", (double)m_lostLargeIslandCount);
        run.set("lost_large_island_quads", m_lostLargeIslandQuads);
        run.set("keep_parts_kept_islands", (double)m_keepPartsKeptIslandCount);
        run.set("keep_parts_ms", milliseconds(keepPartsUs.load()));
        run.set("repaired_islands", (double)islandsRepaired.load());
        m_diagnostics.push_back(std::move(run));

        {
            std::lock_guard<std::mutex> lock(m_stageTimingMutex);
            for (const auto& it : m_stageTimes) {
                {
                    DiagnosticRecord record("step");
                    record.label("name", it.name);
                    record.set("order", it.order);
                    record.set("accumulated_ms", milliseconds(it.microseconds));
                    m_diagnostics.push_back(std::move(record));
                }
            }
        }

        // A retried island reports the run it kept.
        for (size_t i = 0; i < islandRuns.size(); ++i) {
            const auto& islandRun = islandRuns[i];
            size_t quads = 0;
            for (const auto& face : islandRun.remeshedQuads)
                if (4 == face.size())
                    ++quads;
            DiagnosticRecord record("island", i);
            record.set("input_triangles", (double)trianglesIslands[i].size());
            record.set("target_quads", islandContexes[i].targetQuadCount);
            record.set("isotropic_triangles", (double)islandContexes[i].triangles.size());
            record.set("input_boundary_edges", (double)islandContexes[i].originalTopology.boundaryEdges);
            record.set("input_non_manifold_edges", (double)islandContexes[i].originalTopology.nonManifoldEdges);
            record.set("input_euler_characteristic", (double)islandContexes[i].originalTopology.eulerCharacteristic);
            record.set("enveloped", islandContexes[i].enveloped ? 1.0 : 0.0);
            if (islandContexes[i].firstUnfaithfulShare >= 0.0)
                record.set("unfaithful_share", islandContexes[i].firstUnfaithfulShare);
            if (islandContexes[i].envelopeUnfaithfulShare >= 0.0)
                record.set("envelope_unfaithful_share", islandContexes[i].envelopeUnfaithfulShare);
            if (islandContexes[i].enveloped) {
                record.set("envelope_closing_radius", islandContexes[i].envelopeRadius);
                record.set("envelope_cell_size", islandContexes[i].envelopeCellSize);
                record.set("envelope_triangles", (double)islandContexes[i].envelopeTriangles.size());
                record.set("envelope_dropped_triangles", (double)islandContexes[i].envelopeDroppedTriangles);
            }
            record.set("decimated_boundary_edges", (double)islandRun.decimatedTopology.boundaryEdges);
            record.set("decimated_non_manifold_edges", (double)islandRun.decimatedTopology.nonManifoldEdges);
            record.set("isotropic_boundary_edges", (double)islandRun.isotropicTopology.boundaryEdges);
            record.set("isotropic_non_manifold_edges", (double)islandRun.isotropicTopology.nonManifoldEdges);
            record.set("isotropic_euler_characteristic", (double)islandRun.isotropicTopology.eulerCharacteristic);
            record.set("resample_ms", milliseconds(islandRun.resampleUs));
            record.set("parameterize_ms", milliseconds(islandRun.parameterizeUs));
            record.set("extract_ms", milliseconds(islandRun.extractUs));
            record.set("parameterized", islandRun.parameterized ? 1.0 : 0.0);
            record.set("extracted", islandRun.extracted ? 1.0 : 0.0);
            record.set("retry_attempts", (double)islandRetryAttemptCounts[i]);
            record.set("output_faces", (double)islandRun.remeshedQuads.size());
            record.set("output_quads", (double)quads);
            record.set("thin_area_share", thinParts[i].area > 0.0 ? thinParts[i].thinArea / thinParts[i].area : 0.0);
            record.set("thin_spots", (double)thinParts[i].spots);
            // 0: not tried, 1: run without sharp edges kept, 2: tried, not faithful either.
            record.set("sharp_edges_dropped", (double)sharpEdgesDropped[i]);
            // 0: not retried, 1: retried, first result kept, 2: retry kept;
            // the quads of input farther than a quad from the first result
            // and from the kept one.
            record.set("keep_parts", (double)keepPartsState[i]);
            if (keepPartsLostBefore[i] >= 0.0)
                record.set("keep_parts_lost_quads", keepPartsLostBefore[i]);
            if (0 != keepPartsState[i])
                record.set("keep_parts_lost_quads_after", keepPartsLostAfter[i]);
            // 0: not raised, 1: raised, first result kept, 2: a raised result
            // kept (at island_raise_factor times the island's quads); the
            // quads of input lost before and by the kept result.
            record.set("island_raise", (double)islandRaiseState[i]);
            if (islandRaiseLostBefore[i] >= 0.0)
                record.set("island_raise_lost_quads", islandRaiseLostBefore[i]);
            if (0 != islandRaiseState[i]) {
                record.set("island_raise_lost_quads_after", islandRaiseLostAfter[i]);
                record.set("island_raise_factor", islandRaiseFactor[i]);
            }
            if (!m_markedEdges.empty()) {
                record.set("marked_edges", (double)islandContexes[i].inputMarkedEdgeCount);
                record.set("isotropic_marked_edges", (double)islandContexes[i].isotropicMarkedEdgeCount);
                // 0: kept, 1: all dropped, 2: some chains dropped.
                record.set("marked_edges_dropped", (double)markedEdgesDropped[i]);
                record.set("marked_chains", (double)markedChainCounts[i]);
                record.set("marked_chains_dropped", (double)markedChainsDropped[i]);
                record.set("marked_edge_density", islandContexes[i].markedEdgeDensity);
                record.set("marked_edges_too_dense", islandContexes[i].markedEdgesTooDense ? 1.0 : 0.0);
            }
            m_diagnostics.push_back(std::move(record));
        }
        // Moved, not copied: on inputs with thousands of islands the records
        // take hundreds of MB, and a copy doubled them at the peak.
        for (size_t i = 0; i < islandRuns.size(); ++i) {
            if (!islandRuns[i].features.values.empty()) {
                m_diagnostics.push_back(std::move(islandRuns[i].features));
                m_diagnostics.back().island = i;
            }
            for (auto& record : islandRuns[i].diagnostics) {
                m_diagnostics.push_back(std::move(record));
                m_diagnostics.back().island = i;
            }
            std::vector<DiagnosticRecord>().swap(islandRuns[i].diagnostics);
        }
    }

#if AUTO_REMESHER_DEBUG
    std::cerr << "Remesh done" << std::endl;
#endif

    if (nullptr != m_progressHandler)
        m_progressHandler(m_tag, 1.0, "Done");

    return true;
}

}
