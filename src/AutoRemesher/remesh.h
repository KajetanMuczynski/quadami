/*
 *  Copyright (C) 2026 Quadami contributors
 *
 *  This program is free software: you can redistribute it and/or modify
 *  it under the terms of the GNU General Public License as published by
 *  the Free Software Foundation, either version 3 of the License, or
 *  (at your option) any later version.
 *
 *  This program is distributed in the hope that it will be useful,
 *  but WITHOUT ANY WARRANTY; without even the implied warranty of
 *  MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
 *  GNU General Public License for more details.
 *
 *  You should have received a copy of the GNU General Public License
 *  along with this program.  If not, see <https://www.gnu.org/licenses/>.
 *
 *  SPDX-License-Identifier: GPL-3.0-or-later
 */
#ifndef AUTO_REMESHER_REMESH_H
#define AUTO_REMESHER_REMESH_H
#include <AutoRemesher/Diagnostics>
#include <array>
#include <atomic>
#include <cstddef>
#include <cstdint>
#include <functional>
#include <string>
#include <utility>
#include <vector>

// The stable interface between the remeshing core and its hosts (the Qt app,
// the Blender add-on's worker process, benchmarks and tests).  Everything in
// this header is versioned: adding an optional field is a minor version,
// anything that breaks a caller is a major version.  The engine class in
// <AutoRemesher/AutoRemesher> and the stage classes are not part of it.

namespace AutoRemesher {

const int InterfaceVersionMajor = 1;
const int InterfaceVersionMinor = 24;

// Since 1.3.  Peak memory grows linearly with the target, by about this much
// per quad at Quality resolution (21 KB measured on spot at 25k-100k quads;
// Fast needs about 9 KB).  Hosts use it to warn before a large run.
constexpr double ApproximatePeakBytesPerQuad = 22e3;
// Since 1.3.  Targets above this are rejected as InvalidInput: they would
// need about 44 GB and hours of run time (100k quads took 2.4 minutes, and
// time grows faster than the count).  One is usually a typo, an extra zero.
constexpr uint32_t MaximumTargetQuadCount = 2000000;

// How fine the triangle mesh is that the cross field and the
// parametrization are solved on.  The quad count is the same either way.
// Quality gives cleaner quads and takes about 1.5 times as long as Fast.
enum class MeshResolution {
    Fast,
    Quality
};

// Which code turns the integer-grid map into faces.  Qex: libQEx (Ebke et al.
// 2013) with the fork's guards; an island it can't take falls back to Trace,
// our own graph tracing (TODO 6.1b).  Trace alone is for comparisons.
enum class Extractor {
    Qex,
    Trace
};

// Since 1.9.  How the extracted quads are smoothed before they are projected
// onto the surface.  Laplacian: the 3D step; it rounds ridges and creases off,
// and on sculpts most of the shape the output loses is lost there
// (research/few-triangles-2026-10-26.md).  Tangential: the same step without
// its part along the vertex normal, so vertices slide over the surface; it
// keeps thin parts but twists more quads (research/thin-zremesher-2026-12-07.md).
// Since 1.24, ThinPart, the default: Laplacian, but Tangential near vertices
// where the surface is thinner than about one quad edge (material or a gap)
// or where a Laplacian step lands on the far side; most of Tangential's
// thin-part gain at a small part of its extra twisted quads
// (research/keep-ridges-local-2026-12-08.md).
enum class QuadSmoothing {
    Laplacian,
    Tangential,
    ThinPart
};

// Defaults are those of the command line.
struct RemeshParameters {
    uint32_t targetQuadCount = 50000;
    // Curvature-adaptive density, 0 = uniform quads.  The quad edge goes as
    // curvature^-adaptivity, so the default 0.5 is the chord-error law.  1 is
    // twice as steep; on the corpus it has about twice the UV flips and 1.4
    // times the non-quads at the same mean distance to the input (REFERENCE
    // M7, TODO 4.1).
    double adaptivity = 0.5;
    // Curvature-adaptive elongation, 0 = square quads.
    double anisotropy = 1.0;
    // Multiplies the quad edge length; <= 0 leaves the core default.
    double edgeScaling = 1.0;
    // Dihedral angle above which an edge counts as sharp.
    double sharpEdgeDegrees = 90.0;
    // > 0 projects onto a PN-triangle smoothed input instead of the facets.
    double smoothNormalDegrees = 0.0;
    // Since 1.2.
    MeshResolution resolution = MeshResolution::Quality;
    // Since 1.5.  Untangle folded-over input triangles (brush leftovers)
    // before remeshing; moves input vertices only, along the input surface.
    // Off: the folds are only counted (diagnostics input_fold_*).
    bool repairFolds = false;
    // Since 1.6.
    Extractor extractor = Extractor::Qex;
    // Since 1.7.  With repairFolds: where a fold cannot be untangled, also
    // lower the tips of needle spikes near it (a shape change, so off by
    // default; diagnostics input_fold_spikes and input_fold_spike_drop_quads).
    bool flattenSpikes = false;
    // Since 1.9.
    QuadSmoothing quadSmoothing = QuadSmoothing::ThinPart;
    // Since 1.12.  > 0: also count lost parts at the quad width of this
    // target (QualityReport::referenceLostParts), so a host can tell whether
    // the parts an earlier run at this target lost came back.  Changes no
    // output geometry.
    uint32_t lostPartsReferenceTarget = 0;
    // Since 1.17.  Mirror symmetry (symmetry.h): bit 0 X, bit 1 Y, bit 2 Z.
    // Each plane axis = symmetryCenter[axis] cuts the input; the positive
    // side is remeshed (the negative where symmetryKeepNegative has the bit)
    // at targetQuadCount / 2 per plane, and the result is that part with its
    // mirror images, welded along the planes.  0: no symmetry.
    uint32_t symmetryAxes = 0;
    uint32_t symmetryKeepNegative = 0;
    std::array<double, 3> symmetryCenter { { 0.0, 0.0, 0.0 } };
    // Since 1.19.  An island whose result lost a part a quad or more in area
    // (an ear, an eye socket; input farther than a quad from the output) is
    // parameterized a second time with the cones near the part kept, and
    // the result that loses less is kept.  Costs most of a second solve of
    // such an island, nothing where nothing is lost.  Off: one run each.
    bool keepParts = true;
    // Since 1.21.  A separate island of at most a quarter of the area whose
    // result lost a part a quad or more in area (a leaf, a strap, a letter's
    // dot; an island smaller than a quad is not raised) is run again at
    // 1.25, 1.56, ... times its quads, up to 8 times, and a result that
    // loses less is kept.  The raises add at most a quarter of Target
    // Quads.  Off: no island gets more than its share (and the small-island
    // floor).
    bool raiseIslands = true;
    // Since 1.23.  After the projection onto the input, move each vertex
    // along its normal so the quads fit the input in least squares instead
    // of passing through it (SurfaceProjector::fit()): a flat quad then sits
    // across a curve or crease instead of cutting its inside.  The faces do
    // not change; vertices end up to half a mean edge off the input.  Off:
    // every vertex lies on the input, as before.
    bool surfaceFit = false;
};

struct RemeshRequest {
    // x0 y0 z0 x1 y1 z1 ..., in any units; the result is in the same space.
    std::vector<double> positions;
    // a0 b0 c0 a1 b1 c1 ..., indices into positions.  Triangles only.
    std::vector<uint32_t> triangles;
    RemeshParameters parameters;
    // Since 1.10.  Edges the user marked (Blender's Sharp marks), as vertex
    // pairs a0 b0 a1 b1 ..., indices into positions.  The output keeps a row
    // of edges along them whatever their angle.  A pair that is not an edge
    // of the triangles is ignored and counted (report warning).  Empty: only
    // the dihedral test of sharpEdgeDegrees finds creases, as before.
    std::vector<uint32_t> featureEdges;
    // Since 1.16.  A file that keeps the prepared input between runs: the
    // steps before the target matters (cleanup, orientation, fold survey or
    // repair, island split; docs/PREVIEW.md §4.2), which a re-run or plan of
    // the same mesh then skips, with the same output to the bit.  Read when
    // it holds this request's arrays and fold settings and was written with
    // inputCacheTag, else (re)written.  It also holds positions, triangles
    // and featureEdges, so a host may leave all three empty: a file that
    // cannot give them makes the request InvalidInput with a message that
    // starts with InputCacheUnusableMessage, and the host then sends the
    // arrays.  Empty: no cache, as before.
    std::string inputCachePath;
    // Since 1.16.  The host's build id: a file written with another tag is
    // unusable, so one core never reads what another prepared.
    std::string inputCacheTag;
    // Since 1.20.  The edges of the user's guides (the add-on's Draw Guide),
    // as vertex pairs into positions like featureEdges.  Measured only, for
    // QualityReport::guides: to make the output follow a guide, the host
    // also sends its edges in featureEdges.
    std::vector<uint32_t> guideEdges;
    // Planned optional inputs, each empty by default so that leaving it out
    // keeps today's behaviour: vertexDensity, faceGroups, guideCurves,
    // symmetry (see INTERFACE.md in the project docs).
};

// Lets another thread stop a running remesh().  The core checks it at every
// progress point; remesh() then returns RemeshStatus::Cancelled without a mesh.
class CancelToken {
public:
    void requestCancel() noexcept
    {
        m_requested.store(true, std::memory_order_relaxed);
    }

    bool cancelRequested() const noexcept
    {
        return m_requested.load(std::memory_order_relaxed);
    }

private:
    std::atomic<bool> m_requested { false };
};

// `fraction` is how far the whole run has got, 0..1 and never decreasing;
// `step` names the step that is starting and is only valid during the call.
// Called from the calling thread or from worker threads, but never from two
// at once.  It should return quickly and must not call back into the core.
typedef std::function<void(float fraction, const char* step)> RemeshProgressHandler;

struct RemeshResult;

// Since 1.18.  See RemeshCallbacks::planReady.
typedef std::function<bool(const RemeshResult& plan)> RemeshPlanHandler;

// Since 1.18.  With RemeshCallbacks::planReady, the run's progress is
// mapped so that it reaches this fraction when the plan is ready.
constexpr float PlanReadyProgress = 0.5f;

struct RemeshCallbacks {
    RemeshProgressHandler progress;
    const CancelToken* cancel = nullptr;
    // Since 1.18.  remesh() without symmetry only (a symmetric run ignores
    // it: its parts are cut halves, not the planned mesh): when set, the run also plans itself as
    // planRemesh() does, once every island is decimated and before any is
    // parameterized, and calls this on the calling thread with what
    // planRemesh() would return for the same request (status Ok, the plan,
    // the input counts and the diagnostics so far).  Returning true goes on
    // with the run, false ends it as Cancelled.  The run's mesh is the same
    // with or without it; planning costs about as much again as the run's
    // own solve of each island.  This is how a host shows a density preview
    // and then lets the same run continue instead of starting over
    // (docs/PREVIEW.md §4.8).
    RemeshPlanHandler planReady;
};

enum class RemeshStatus {
    Ok, // mesh present
    InvalidInput, // rejected before any work; message says why
    Cancelled, // stopped through the CancelToken; no mesh
    Failed // ran to the end but produced no faces
};

// Since 1.16.  How the message of an InvalidInput result starts when the
// request left its arrays to an input cache that could not give them.
constexpr const char* InputCacheUnusableMessage = "input cache unusable";

struct RemeshMesh {
    // x0 y0 z0 x1 y1 z1 ...
    std::vector<double> positions;
    // Corner count of each face, mostly 4.
    std::vector<uint32_t> faceSizes;
    // The corners of all faces, one face after the other.
    std::vector<uint32_t> faceIndices;
};

// An input vertex farther than this many planned quad widths from the
// output is in a lost part (QualityReport::farInputVertexCount).
const double LostPartQuadWidths = 3.0;
// Since 1.10.  A far input vertex is in a thin part if the other side of the
// part (a vertex whose normal faces it) lies within this many quad widths
// (QualityReport::thinLostVertexCount).
const double ThinLostPartQuadWidths = 2.0;
// Since 1.14.  Share of the input surface farther than one planned quad
// width from the output at or above which the core warns that a large part
// of the surface is missing (QualityReport::uncoveredAreaShare).
const double LargeSurfaceLossShare = 0.1;

// Since 1.12.  Lost input vertices by cause at one quad width; the fields of
// QualityReport with the same names.
struct LostPartCounts {
    size_t farInputVertexCount = 0;
    size_t pieceLostVertexCount = 0;
    size_t lostPieceCount = 0;
    size_t thinLostVertexCount = 0;
    size_t openEdgeLostVertexCount = 0;
    size_t otherLostVertexCount = 0;
};

// Since 1.20.  How the output follows one guide of RemeshRequest::guideEdges
// (measureGuides(), guidereport.h).  A guide is a chain of guide edges
// between ends or crossings, or a closed loop; it is averaged over arc length
// h (a path of input edges zigzags), with h the median length of the output
// edges along it (both ends and the middle within h / 2, within 45 degrees of
// its direction).  An edge loop is what Blender's Alt+click selects: it goes
// straight on through valence-4 vertices and stops at any other vertex.
// From each edge along the guide the loop is traced both ways for as long as
// its next vertex stays within 3/4 h of the guide.
struct GuideBreak {
    enum class Kind {
        Pole, // the loop stops at a vertex of valence other than 4
        Turn, // the loop goes on at a valence-4 vertex, but away from the guide
        Gap // no traced loop comes within 3/4 h of this stretch of the guide
    };
    double position[3] = { 0.0, 0.0, 0.0 };
    Kind kind = Kind::Pole;
};

struct GuideResult {
    // Closed: every vertex of the guide is on two guide edges.
    bool loop = false;
    size_t inputEdgeCount = 0;
    // The guide's length in h.
    double lengthQuads = 0.0;
    // Share of the guide within h / 2 of an output edge along it.  Under
    // GuideNotFollowedShare (the add-on says "not followed") the guide lies
    // on a part the output lost, or the quads cross it.
    double followedShare = 0.0;
    // Output vertices of valence other than 4 within h / 2 of the guide.
    size_t poleCount = 0;
    // One loop covers at least GuideUnbrokenShare of the guide (within 3/4
    // h) and is closed on a closed guide: then breaks is empty.  Otherwise
    // breaks has one entry per place where the loops along the guide stop
    // (stops within one h along the guide merged; an open guide's own ends
    // are not breaks).
    bool unbroken = false;
    std::vector<GuideBreak> breaks;
};
const double GuideUnbrokenShare = 0.95;
const double GuideNotFollowedShare = 0.5;

// Measured on the result mesh.  Field definitions are in INTERFACE.md §3.1.
struct QualityReport {
    size_t inputVertexCount = 0;
    size_t inputTriangleCount = 0;
    // Since 1.10.  Pairs in RemeshRequest::featureEdges, and how many of
    // them were ignored because they are not an edge of the cleaned input.
    size_t inputFeatureEdgeCount = 0;
    size_t ignoredFeatureEdgeCount = 0;
    size_t vertexCount = 0;
    size_t faceCount = 0;
    size_t quadCount = 0;
    size_t nonQuadCount = 0;
    size_t nonManifoldEdgeCount = 0;
    size_t boundaryEdgeCount = 0;
    size_t orientationFlipCount = 0;
    size_t foldedFaceCount = 0;
    size_t degenerateFaceCount = 0;
    // Since 1.11.  Quads folded under both diagonals (each split into two
    // triangles has them facing apart), which foldedFaceCount's corner test
    // mostly misses, and the faces that are folded, twisted or both.  A quad
    // with a diagonal along an input crease of 90 degrees or more is bent
    // along that crease, not twisted: it is counted in
    // creaseDiagonalQuadCount instead (remesh() only; measureMesh() alone
    // has no input).
    size_t twistedQuadCount = 0;
    size_t foldedOrTwistedFaceCount = 0;
    size_t creaseDiagonalQuadCount = 0;
    size_t componentCount = 0;
    // Since 1.4.  Connected pieces of the boundary-edge graph (one per hole
    // or open border; two loops touching at a vertex count once), and
    // vertices whose faces do not form one fan joined by shared edges.
    size_t boundaryLoopCount = 0;
    size_t nonManifoldVertexCount = 0;
    size_t islandCount = 0;
    size_t islandsWithoutOutput = 0;
    // Since 1.15.  Islands with more holes and handles than their share of
    // the quads can hold (chain mail, strung beads), remeshed on a closed
    // envelope that fills gaps narrower than about two quads.
    size_t envelopedIslandCount = 0;
    // Since 1.19.  RemeshParameters::keepParts: islands run a second time
    // for a lost part, and those of them whose second result was kept.
    size_t keepPartsRetriedIslandCount = 0;
    size_t keepPartsKeptIslandCount = 0;
    // Since 1.21.  RemeshParameters::raiseIslands: islands run again at more
    // quads for a lost part, those of them whose raised result was kept, and
    // the quads the kept raises added.  Islands over a quarter of the area
    // that lost a quad or more of their input are not raised; they are
    // counted here with those quads (parts thinner than a quad inside a
    // large island: raise Target Quads or thicken the part).
    size_t islandRaiseTriedIslandCount = 0;
    size_t islandRaiseKeptIslandCount = 0;
    size_t islandRaiseAddedQuads = 0;
    size_t lostLargeIslandCount = 0;
    double lostLargeIslandQuads = 0.0;
    // Since 1.4.  Input islands that are closed (no boundary or non-manifold
    // edge); those of them whose output has a boundary edge, a non-manifold
    // edge or a non-manifold vertex; and the boundary loops and edges in the
    // output of those islands, i.e. holes the input did not have.  Measured
    // by measureMesh() on each island's output.
    size_t closedInputIslandCount = 0;
    size_t openedClosedIslandCount = 0;
    size_t closedIslandHoleCount = 0;
    size_t closedIslandHoleEdgeCount = 0;
    // Since 1.7.  Handles (tunnels) the output has fewer or more than the
    // input, summed over the islands whose input has no non-manifold edge,
    // and the islands where the count changed.  Per island the count is
    // 2C - chi - B over its pieces, so a hole cut or filled does not count; a
    // handle lost and another one added on the same island cancel out.
    size_t handlesLost = 0;
    size_t handlesAdded = 0;
    size_t handlesChangedIslandCount = 0;
    // Since 1.8.  Parts of the input the output lost.  h0 = sqrt(input area /
    // target quads) is the planned quad width.  The largest distance from an
    // input vertex to the output, in h0, and the input vertices farther than
    // LostPartQuadWidths h0 (a lost limb, vine or spike; the output of a
    // part it kept lies within a fraction of h0).  Islands whose output has
    // fewer than half the quads they were planned (islands without output
    // not counted), and the faces and planned quads of the smallest of them
    // by that ratio.
    double farthestInputQuadWidths = 0.0;
    size_t farInputVertexCount = 0;
    // Since 1.14.  Share of the input surface area farther than one h0
    // (uncovered) and than LostPartQuadWidths h0 (far) from the output, on
    // area samples at most h0 / 2 apart (the far vertex count alone misleads
    // where the tessellation is dense or coarse: hole rims, a cone's apex).
    double uncoveredAreaShare = 0.0;
    double farAreaShare = 0.0;
    // Since 1.10.  The far input vertices by cause: on a piece of the input
    // (connected by shared vertices) with no output within one h0 at all
    // (lostPieceCount such pieces); in a thin part, whose other side (a
    // vertex with its normal facing back) lies within ThinLostPartQuadWidths
    // h0; otherwise within that distance of an open edge (an edge of one
    // input triangle: a leaf, a petal, cloth); or none of these.  The thin,
    // open edge and other counts are estimated from a sample of at most 1024
    // far vertices.
    size_t pieceLostVertexCount = 0;
    size_t lostPieceCount = 0;
    size_t thinLostVertexCount = 0;
    size_t openEdgeLostVertexCount = 0;
    size_t otherLostVertexCount = 0;
    // Since 1.12.  RemeshParameters::lostPartsReferenceTarget (0: not
    // measured) and the far vertices by cause at h0 of that target, with the
    // same distances and rules.  Each raise of the target shrinks h0, so finer
    // parts count as lost; at the reference width only what the earlier run
    // could have kept counts.
    size_t lostPartsReferenceTarget = 0;
    LostPartCounts referenceLostParts;
    size_t collapsedIslandCount = 0;
    size_t smallestCollapsedIslandFaces = 0;
    size_t smallestCollapsedIslandTargetQuads = 0;
    // Since 1.17.  With RemeshParameters::symmetryAxes (0 without): the
    // planes, the input triangles lying in a plane (dropped), the marked
    // edges on the dropped sides, the seam vertices, the border arcs pulled
    // onto a plane (notches: the remeshed part's border cut a corner of the
    // cross-section) and the deepest in mean edge lengths, inner vertices
    // that had crossed a plane, faces dropped because they lay in it, seam
    // vertices moved to straighten the edge paths across, and border edges
    // left on a plane (holes: the halves did not join there).  The other
    // counts are of the whole result, except the island, handle and
    // lost-part counts, which are of the remeshed part.
    uint32_t symmetryAxes = 0;
    size_t symmetryInPlaneTriangleCount = 0;
    size_t symmetryDroppedFeatureEdgeCount = 0;
    size_t symmetrySeamVertexCount = 0;
    size_t symmetryNotchCount = 0;
    double symmetryNotchDepthMax = 0.0;
    size_t symmetryCrossedVertexCount = 0;
    size_t symmetryFlatFaceCount = 0;
    size_t symmetryPinnedCornerCount = 0;
    size_t symmetryStraightenedVertexCount = 0;
    size_t symmetryOpenSeamEdgeCount = 0;
    // Since 1.22.  Runs of the half again at slightly more quads because the
    // mirrored result had more boundary loops than the input (a hole by the
    // half's border), and the Target Quads of the run that was kept, 0 if
    // the first was.
    size_t symmetryHoleRetryCount = 0;
    uint32_t symmetryHoleRetryTargetQuadCount = 0;
    // Wall time of the whole call.
    double seconds = 0.0;
    // Per-step times summed over the islands, in pipeline order.
    std::vector<std::pair<std::string, double>> stepSeconds;
    std::vector<std::string> warnings;
    // Since 1.20.  One entry per guide of RemeshRequest::guideEdges.
    std::vector<GuideResult> guides;
    // Numeric counters added by later versions (solver, rounding, cleanup);
    // readers must accept keys they don't know.  Since 1.1: whole-run totals
    // and maxima of `RemeshResult::stageDiagnostics` (summarizeDiagnostics()).
    std::vector<std::pair<std::string, double>> diagnostics;
};

// Since 1.13.  One island (connected part) of a plan.  Its quads at another
// Target Quads N, the other parameters kept, are about
// max(N * areaShare, floorQuads) / edgeScaling^2, and its edge lengths go
// with the inverse square root of its quads; a left-out island (a sliver
// thinner than its quads) gets none.
struct PlanIsland {
    double areaShare = 0.0;
    double plannedQuads = 0.0;
    double floorQuads = 0.0;
    bool leftOut = false;
};

// Since 1.13.  What remesh() would aim for, from planRemesh(): per input
// vertex the planned quad edge length in input units (0 on a left-out
// island) and the index of its island in `islands`.  A vertex no face uses
// takes the values of the nearest one that has them.  Planned, not
// realised: the run's extraction, retries and rounding move the count and
// the size by some percent.
//
// Since 1.18, `cover`: the meshes the islands were planned on (their
// isotropic remesh, in input units) with the continuous cover's map of each
// corner, where one uv unit is one quad of the island's plannedQuads and the
// quads' edges run along the integer lines of u and v.  The charts of two
// neighbouring faces differ by a quarter turn and a translation that is not
// yet an integer (the run rounds it), so lines jump there.  It holds no face
// of a left-out island or of one whose cover solve failed.
struct PlanCover {
    std::vector<float> positions; // 3 per vertex
    std::vector<uint32_t> triangles; // 3 per face
    std::vector<float> cornerUvs; // 2 per corner, corner c of face f at 3f + c
    std::vector<uint32_t> triangleIslands; // per face, the index in RemeshPlan::islands
};

struct RemeshPlan {
    std::vector<float> vertexEdgeLengths;
    std::vector<uint32_t> vertexIslands;
    std::vector<PlanIsland> islands;
    double plannedQuads = 0.0;
    PlanCover cover;
};

struct RemeshResult {
    RemeshStatus status = RemeshStatus::Failed;
    std::string message;
    RemeshParameters parameters;
    RemeshMesh mesh;
    QualityReport report;
    // Since 1.1: the per-stage records of the run, also after a failed run
    // (empty when the core never started).  diagnosticsToJsonLines() writes
    // them as JSON lines, schema "autoremesher.stage-diagnostics".
    std::vector<DiagnosticRecord> stageDiagnostics;
    // Since 1.13.  Filled by planRemesh() only.
    RemeshPlan plan;
};

RemeshResult remesh(const RemeshRequest& request,
    const RemeshCallbacks& callbacks = RemeshCallbacks());

// Since 1.13.  Runs remesh() up to the continuous cover solve of each island
// (input handling, island split, decimation, isotropic remesh, field and the
// cover before rounding: about half a run), takes the quad edge that map
// gives, and returns the plan in RemeshResult::plan, without a mesh
// (docs/PREVIEW.md).  The report holds the input counts, times and diagnostics.
RemeshResult planRemesh(const RemeshRequest& request,
    const RemeshCallbacks& callbacks = RemeshCallbacks());

// Status, message, parameters and report as one JSON object (everything but
// the mesh arrays), schema "autoremesher.remesh-result".
std::string toJson(const RemeshResult& result);

const char* toString(RemeshStatus status);

// Since 1.20.  "pole", "turn" and "gap", as in the JSON report.
const char* toString(GuideBreak::Kind kind);

// "fast" and "quality", as in the JSON report and on the command line.
const char* toString(MeshResolution resolution);
bool parseMeshResolution(const std::string& text, MeshResolution* resolution);

// "qex" and "trace".
const char* toString(Extractor extractor);
bool parseExtractor(const std::string& text, Extractor* extractor);
// "laplacian", "tangential" and "thin-part".
const char* toString(QuadSmoothing smoothing);
bool parseQuadSmoothing(const std::string& text, QuadSmoothing* smoothing);

}

#endif
