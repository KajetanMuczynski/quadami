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
 *  The above copyright notice and this permission notice shall be included in all
 *  copies or substantial portions of the Software.
 *  THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
 *  IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
 *  FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
 *  AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
 *  LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
 *  OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
 *  SOFTWARE.
 */
#include "qexextraction.h"
#include <AutoRemesher/Double>
#include <AutoRemesher/MeshSeparator>
#include <AutoRemesher/PositionKey>
#include <AutoRemesher/QuadExtractor>
#include <AutoRemesher/SurfaceProjector>
#include <algorithm>
#include <cstdio>
#include <cstdlib>
#include <array>
#include <axisalignedboundingbox.h>
#include <axisalignedboundingboxtree.h>
#include <iostream>
#include <iterator>
#include <limits>
#include <map>
#include <set>
#if defined(__has_include)
#if __has_include(<oneapi/tbb/blocked_range.h>)
#include <oneapi/tbb/blocked_range.h>
#include <oneapi/tbb/parallel_for.h>
#else
#include <tbb/blocked_range.h>
#include <tbb/parallel_for.h>
#endif
#else
#include <tbb/blocked_range.h>
#include <tbb/parallel_for.h>
#endif
#include <unordered_map>
#include <unordered_set>

namespace AutoRemesher {

namespace {
    // The boxes of the tree that intersect one box, in the order
    // AxisAlignedBoudingBoxTree::test reports them against a tree built from
    // that box alone, without building that tree.
    void queryTreeWithBox(const AxisAlignedBoudingBoxTree& tree, const AxisAlignedBoudingBoxTree::Node* node,
        const AxisAlignedBoudingBox& box, std::vector<size_t>* indices)
    {
        if (!node->boundingBox.intersectWith(box))
            return;
        if (node->isLeaf()) {
            for (const auto index : node->boxIndices) {
                if ((*tree.boxes())[index].intersectWith(box))
                    indices->push_back(index);
            }
            return;
        }
        queryTreeWithBox(tree, node->left, box, indices);
        queryTreeWithBox(tree, node->right, box, indices);
    }

    // Faces the report counts as folded (a corner turning against the area
    // vector) or twisted (a quad folded under both diagonals), remesh.cpp.
    bool isFoldedOrTwistedFace(const std::vector<Vector3>& positions, const std::vector<size_t>& face,
        bool countTwisted)
    {
        const size_t size = face.size();
        if (size < 3)
            return false;
        Vector3 normal;
        for (size_t k = 1; k + 1 < size; ++k)
            normal += Vector3::crossProduct(positions[face[k]] - positions[face[0]],
                positions[face[k + 1]] - positions[face[0]]);
        for (size_t k = 0; k < size; ++k) {
            const Vector3& corner = positions[face[k]];
            if (Vector3::dotProduct(Vector3::crossProduct(positions[face[(k + 1) % size]] - corner,
                                        positions[face[(k + size - 1) % size]] - corner),
                    normal)
                <= 0.0)
                return true;
        }
        if (4 != size || !countTwisted)
            return false;
        const Vector3& a = positions[face[0]];
        const Vector3& b = positions[face[1]];
        const Vector3& c = positions[face[2]];
        const Vector3& d = positions[face[3]];
        return Vector3::dotProduct(Vector3::crossProduct(b - a, c - a), Vector3::crossProduct(c - a, d - a)) < 0.0
            && Vector3::dotProduct(Vector3::crossProduct(c - b, d - b), Vector3::crossProduct(d - b, a - b)) < 0.0;
    }

    size_t foldedOrTwistedFaceCount(const std::vector<Vector3>& positions,
        const std::vector<std::vector<size_t>>& polygons, bool countTwisted = true)
    {
        size_t count = 0;
        for (const auto& face : polygons)
            count += isFoldedOrTwistedFace(positions, face, countTwisted) ? 1 : 0;
        return count;
    }

    // The smallest of the face's rotations in both windings, compared as
    // sequences: equal for two faces exactly when they run through the same
    // points in the same cyclic order, either way round.
    std::vector<size_t> canonicalFace(const std::vector<size_t>& face)
    {
        const size_t n = face.size();
        if (0 == n)
            return {};
        const auto at = [&](bool reversed, size_t start, size_t i) {
            return reversed ? face[(2 * n - 1 - start - i) % n] : face[(start + i) % n];
        };
        bool bestReversed = false;
        size_t bestStart = 0;
        for (int reversed = 0; reversed < 2; ++reversed) {
            for (size_t start = 0; start < n; ++start) {
                for (size_t i = 0; i < n; ++i) {
                    const size_t candidate = at(0 != reversed, start, i);
                    const size_t best = at(bestReversed, bestStart, i);
                    if (candidate == best)
                        continue;
                    if (candidate < best) {
                        bestReversed = 0 != reversed;
                        bestStart = start;
                    }
                    break;
                }
            }
        }
        std::vector<size_t> canonical(n);
        for (size_t i = 0; i < n; ++i)
            canonical[i] = at(bestReversed, bestStart, i);
        return canonical;
    }

    struct FaceHash {
        size_t operator()(const std::vector<size_t>& face) const
        {
            size_t hash = face.size();
            for (const auto v : face)
                hash ^= std::hash<size_t>()(v) + 0x9e3779b97f4a7c15ULL + (hash << 6) + (hash >> 2);
            return hash;
        }
    };
    // Faces by their canonical form
    typedef std::unordered_set<std::vector<size_t>, FaceHash> FaceSet;

    // The faces of every edge of a polygon list, in one sorted array: what a
    // map from edge to faces held, for passes that need nothing else.
    struct EdgeFaceList {
        typedef std::pair<size_t, size_t> Edge;
        // Every (edge, face) pair, sorted: the faces of an edge follow each
        // other in face order, as a map from edge to faces would list them
        std::vector<std::pair<Edge, size_t>> edgeFaces;

        EdgeFaceList() = default;
        explicit EdgeFaceList(const std::vector<std::vector<size_t>>& polygons)
        {
            size_t corners = 0;
            for (const auto& face : polygons)
                corners += face.size();
            edgeFaces.reserve(corners);
            for (size_t f = 0; f < polygons.size(); ++f) {
                const auto& face = polygons[f];
                for (size_t i = 0; i < face.size(); ++i) {
                    const size_t a = face[i], b = face[(i + 1) % face.size()];
                    edgeFaces.push_back({ { std::min(a, b), std::max(a, b) }, f });
                }
            }
            std::sort(edgeFaces.begin(), edgeFaces.end());
        }
        // Calls visit(edge, first face, face count) for every edge in edge
        // order; the faces are edgeFaces[first .. first + count)
        template <typename Visit>
        void forEachEdge(Visit visit) const
        {
            for (size_t i = 0; i < edgeFaces.size();) {
                size_t k = i;
                while (k < edgeFaces.size() && edgeFaces[k].first == edgeFaces[i].first)
                    ++k;
                visit(edgeFaces[i].first, i, k - i);
                i = k;
            }
        }
        // The faces of edge (a, b): edgeFaces[first .. first + count)
        std::pair<size_t, size_t> facesOfEdge(size_t a, size_t b) const
        {
            const Edge edge(std::min(a, b), std::max(a, b));
            const auto begin = std::lower_bound(edgeFaces.begin(), edgeFaces.end(), edge,
                [](const std::pair<Edge, size_t>& item, const Edge& key) { return item.first < key; });
            auto end = begin;
            while (end != edgeFaces.end() && end->first == edge)
                ++end;
            return { (size_t)(begin - edgeFaces.begin()), (size_t)(end - begin) };
        }
    };

    // Adjacency of a polygon list in flat arrays, built once per round of a
    // clean-up pass: what the passes kept in maps of hash sets.
    struct PolygonAdjacency : EdgeFaceList {
        size_t vertexCount = 0;
        // Per vertex: its neighbours sorted and unique, and its faces in face
        // order, once per corner
        std::vector<size_t> neighborStart, neighbors;
        std::vector<size_t> faceStart, faces;

        explicit PolygonAdjacency(const std::vector<std::vector<size_t>>& polygons, size_t minimumVertexCount = 0)
        {
            vertexCount = minimumVertexCount;
            size_t corners = 0;
            for (const auto& face : polygons) {
                corners += face.size();
                for (const auto v : face)
                    vertexCount = std::max(vertexCount, v + 1);
            }
            faceStart.assign(vertexCount + 1, 0);
            for (const auto& face : polygons)
                for (const auto v : face)
                    ++faceStart[v + 1];
            for (size_t v = 0; v < vertexCount; ++v)
                faceStart[v + 1] += faceStart[v];
            faces.resize(corners);
            std::vector<size_t> fill(faceStart.begin(), faceStart.end() - 1);
            edgeFaces.reserve(corners);
            std::vector<std::pair<size_t, size_t>> directed;
            directed.reserve(2 * corners);
            for (size_t f = 0; f < polygons.size(); ++f) {
                const auto& face = polygons[f];
                for (size_t i = 0; i < face.size(); ++i) {
                    const size_t a = face[i], b = face[(i + 1) % face.size()];
                    faces[fill[a]++] = f;
                    edgeFaces.push_back({ { std::min(a, b), std::max(a, b) }, f });
                    directed.push_back({ a, b });
                    directed.push_back({ b, a });
                }
            }
            std::sort(edgeFaces.begin(), edgeFaces.end());
            std::sort(directed.begin(), directed.end());
            directed.erase(std::unique(directed.begin(), directed.end()), directed.end());
            neighborStart.assign(vertexCount + 1, 0);
            for (const auto& it : directed)
                ++neighborStart[it.first + 1];
            for (size_t v = 0; v < vertexCount; ++v)
                neighborStart[v + 1] += neighborStart[v];
            neighbors.resize(directed.size());
            for (size_t k = 0; k < directed.size(); ++k)
                neighbors[k] = directed[k].second;
        }
        size_t valence(size_t v) const
        {
            return v < vertexCount ? neighborStart[v + 1] - neighborStart[v] : 0;
        }
        bool adjacent(size_t a, size_t b) const
        {
            return a < vertexCount
                && std::binary_search(neighbors.begin() + neighborStart[a], neighbors.begin() + neighborStart[a + 1], b);
        }
        size_t faceCount(size_t v) const
        {
            return v < vertexCount ? faceStart[v + 1] - faceStart[v] : 0;
        }
        const size_t* facesBegin(size_t v) const { return faces.data() + faceStart[std::min(v, vertexCount)]; }
        const size_t* facesEnd(size_t v) const { return faces.data() + faceStart[std::min(v + 1, vertexCount)]; }
        const size_t* neighborsBegin(size_t v) const { return neighbors.data() + neighborStart[std::min(v, vertexCount)]; }
        const size_t* neighborsEnd(size_t v) const { return neighbors.data() + neighborStart[std::min(v + 1, vertexCount)]; }
        // Ends of every edge not used by exactly two faces
        std::vector<char> borderVertices() const
        {
            std::vector<char> border(vertexCount, 0);
            forEachEdge([&](const Edge& edge, size_t, size_t count) {
                if (2 == count)
                    return;
                border[edge.first] = 1;
                border[edge.second] = 1;
            });
            return border;
        }
    };
}

bool QuadExtractor::extract()
{
    // libQEx extracts the faces (TODO 6.1b); an island it can't take, or one
    // where it hits a guard, falls back to tracing the graph ourselves. The
    // repair and cleanup below run on either.
    m_qexOutcome = QexOutcome();
    const bool usedQex = m_useQex && extractWithQexFrontEnd();
    if (!usedQex) {
        traceMesh();
        if (m_qexOutcome.traceCapped)
            return false;
    }
    finishMesh();

    // Across a fold libQEx can join two sheets into a handle that tracing the
    // same map does not make (suzanne_sub2 Quality 5000, 6 of 6 replicates on
    // master b4995a6); the raw QEx output is too torn to judge, so the island
    // is checked after the repair and traced again if it gained a handle.
    if (usedQex) {
        const long long handlesIn = twiceHandleCount(m_vertices->size(), *m_triangles);
        const long long handlesOut = twiceHandleCount(m_remeshedVertices.size(), m_remeshedPolygons);
        if (handlesOut > handlesIn) {
            m_qexOutcome.used = false;
            m_qexOutcome.reason = "QEx output has more handles (2g " + std::to_string(handlesIn) + " -> "
                + std::to_string(handlesOut) + ")";
            std::cerr << "QEx: falling back to own extraction: " << m_qexOutcome.reason << std::endl;
            m_remeshedVertices.clear();
            m_remeshedPolygons.clear();
            m_halfEdges.clear();
            traceMesh();
            if (m_qexOutcome.traceCapped)
                return false;
            finishMesh();
        }
    }
    return true;
}

void QuadExtractor::finishMesh()
{
    // The fractions are the measured share of extraction each step costs.  The
    // topology cleanup passes at the end are over half of it, so they report
    // individually instead of as one long silent block.
    const auto report = [this](float fraction, const char* name) {
        if (m_progressHandler)
            m_progressHandler(fraction, name);
    };

    report(0.29f, "Fixing holes");
    fixHoles();

#if AUTO_REMESHER_DEV
    {
        FILE* fp = fopen("debug-quadextractor-quads-withoutfix.obj", "wb");
        for (size_t i = 0; i < m_remeshedVertices.size(); ++i) {
            const auto& vertex = m_remeshedVertices[i];
            fprintf(fp, "v %f %f %f\n", vertex.x(), vertex.y(), vertex.z());
        }
        for (const auto& it : m_remeshedPolygons) {
            fprintf(fp, "f");
            std::unordered_set<size_t> indices;
            for (const auto& v : it) {
                indices.insert(v);
                fprintf(fp, " %zu", 1 + v);
            }
            if (indices.size() != it.size()) {
                std::cerr << "Found repeated vertices in face:";
                for (const auto& v : it) {
                    std::cerr << v << " ";
                }
                std::cerr << std::endl;
            }
            fprintf(fp, "\n");
        }
        fclose(fp);
    }
#endif

    report(0.30f, "Removing non-manifold faces");
    repairTopology();

    {
        // Used points keep their order
        std::vector<char> used(m_remeshedVertices.size(), 0);
        size_t usedCount = 0;
        for (const auto& face : m_remeshedPolygons) {
            for (const auto& v : face) {
                if (!used[v]) {
                    used[v] = 1;
                    ++usedCount;
                }
            }
        }
        if (usedCount < m_remeshedVertices.size()) {
            std::vector<Vector3> compactedVertices;
            std::vector<size_t> oldToNew(m_remeshedVertices.size(), 0);
            compactedVertices.reserve(usedCount);
            for (size_t oldIndex = 0; oldIndex < m_remeshedVertices.size(); ++oldIndex) {
                if (!used[oldIndex])
                    continue;
                oldToNew[oldIndex] = compactedVertices.size();
                compactedVertices.push_back(m_remeshedVertices[oldIndex]);
            }
            for (auto& face : m_remeshedPolygons) {
                for (auto& v : face)
                    v = oldToNew[v];
            }
            m_remeshedVertices = std::move(compactedVertices);
        }
    }

    // Sliding T's crease vertices along their creases (TODO 2.8) keeps the
    // creases sharp, but on some hard-surface islands the clean-up passes
    // then leave a few more quads folded or twisted. An island where any
    // vertex slid is finished again without slides, and that result is kept
    // when it has fewer folded or twisted faces.
    const std::vector<Vector3> vertices = m_remeshedVertices;
    const std::vector<std::vector<size_t>> polygons = m_remeshedPolygons;
    m_slideCreases = true;
    m_slidingVertexCount = 0;
    smoothAndCleanUp(false);
    m_slideCreases = false;
    m_creaseSlides = -1;
    m_alternativeVertices.clear();
    m_alternativePolygons.clear();
    if (m_slidingVertexCount > 0) {
        const size_t badWith = foldedOrTwistedFaceCount(m_remeshedVertices, m_remeshedPolygons);
        std::vector<Vector3> verticesWith = std::move(m_remeshedVertices);
        std::vector<std::vector<size_t>> polygonsWith = std::move(m_remeshedPolygons);
        m_remeshedVertices = vertices;
        m_remeshedPolygons = polygons;
        smoothAndCleanUp(true);
        if (foldedOrTwistedFaceCount(m_remeshedVertices, m_remeshedPolygons) < badWith) {
            m_creaseSlides = 0;
            m_alternativeVertices = std::move(verticesWith);
            m_alternativePolygons = std::move(polygonsWith);
        } else {
            m_alternativeVertices = std::move(m_remeshedVertices);
            m_alternativePolygons = std::move(m_remeshedPolygons);
            m_remeshedVertices = std::move(verticesWith);
            m_remeshedPolygons = std::move(polygonsWith);
            m_creaseSlides = 1;
        }
    }
    report(1.0f, "");

#if AUTO_REMESHER_DEV
    {
        FILE* fp = fopen("debug-quadextractor-quads.obj", "wb");
        for (size_t i = 0; i < m_remeshedVertices.size(); ++i) {
            const auto& vertex = m_remeshedVertices[i];
            fprintf(fp, "v %f %f %f\n", vertex.x(), vertex.y(), vertex.z());
        }
        for (const auto& it : m_remeshedPolygons) {
            fprintf(fp, "f");
            for (const auto& v : it)
                fprintf(fp, " %zu", 1 + v);
            fprintf(fp, "\n");
        }
        fclose(fp);
    }
#endif
}

void QuadExtractor::smoothAndCleanUp(bool quiet)
{
    const auto report = [this, quiet](float fraction, const char* name) {
        if (m_progressHandler && !quiet)
            m_progressHandler(fraction, name);
    };

    report(0.31f, "Smoothing and projecting");
    if (getenv("AR_PROBE_TWCOUNT")) {
        auto count = [&]() {
            size_t n = 0;
            for (const auto& f : m_remeshedPolygons) {
                if (4 != f.size())
                    continue;
                const auto &a = m_remeshedVertices[f[0]], &b = m_remeshedVertices[f[1]], &c = m_remeshedVertices[f[2]], &d = m_remeshedVertices[f[3]];
                if (Vector3::dotProduct(Vector3::crossProduct(b - a, c - a), Vector3::crossProduct(c - a, d - a)) < 0.0
                    && Vector3::dotProduct(Vector3::crossProduct(c - b, d - b), Vector3::crossProduct(d - b, a - b)) < 0.0)
                    ++n;
            }
            return n;
        };
        fprintf(stderr, "AR_PROBE_TWCOUNT before-smooth %zu of %zu\n", count(), m_remeshedPolygons.size());
        smoothAndProject(5);
        fprintf(stderr, "AR_PROBE_TWCOUNT after-smooth %zu\n", count());
    } else
        smoothAndProject(5);

    report(0.44f, "Splitting seven edge faces");
    splitSevenEdgeFaces();
    report(0.45f, "Splitting six edge faces");
    splitSixEdgeFaces();
    // A pentagon is the best place for a triangle to end up, it comes out of the
    // collapse as a quad, so the triangles run first and the merge takes care of
    // whatever pentagons are left over
    report(0.46f, "Cleaning up triangles");
    cleanupTriangles();
    report(0.53f, "Merging shared five edge faces");
    ProgressHandler mergeProgress;
    if (m_progressHandler && !quiet) {
        mergeProgress = [this](float fraction, const char* name) {
            m_progressHandler(0.53f + (0.85f - 0.53f) * fraction, name);
        };
    }
    mergeSharedFiveEdgeFaces(mergeProgress ? &mergeProgress : nullptr);
    // Runs last, it only reconnects quad pairs, so it wants the triangles and
    // pentagons to have become quads already
    report(0.85f, "Switching high valence edges");
    switchHighValenceEdges();
    report(0.89f, "Converting triangle and five edge fans");
    convertTriangleAndFiveEdgeFans();
    report(0.93f, "Collapsing three valence diagonals");
    collapseThreeValenceDiagonals();
    report(0.95f, "Merging double shared edge quads");
    mergeDoubleSharedEdgeQuads();
    report(0.96f, "Merging three and five valence triangles");
    mergeThreeAndFiveValenceTriangles();
    report(0.97f, "Collapsing three valence corners");
    collapseThreeValenceCorners();
    report(0.98f, "Splitting high valence triangle fans");
    splitHighValenceTriangleFans();
    report(0.99f, "Collapsing three valence edge pairs");
    collapseThreeValenceEdgePairs();
    // The passes since the first sweep can pinch a thin part down to a closed
    // crumb of a few faces (3 on a capsule attached by a thin neck), so the
    // crumbs are swept once more.  The sweep reorders the faces, so a mesh in
    // one piece is left alone.
    {
        std::vector<std::vector<std::vector<size_t>>> pieces;
        MeshSeparator::splitToIslands(m_remeshedPolygons, pieces);
        if (pieces.size() > 1)
            removeIsolatedFaces();
    }
}

bool QuadExtractor::extractWithQexFrontEnd()
{
    if (m_progressHandler)
        m_progressHandler(0.0f, "Extracting quads");
    QexLimits limits;
    limits.maxSteps = QexStepsPerTriangle * (m_triangles->size() + 100);
    if (m_targetQuadCount > 0)
        limits.maxGridVertices = QexGridVerticesPerQuad * m_targetQuadCount + 1000;
    m_qexOutcome.attempted = true;
    m_qexOutcome.used = extractWithQex(*m_vertices, *m_triangles, *m_triangleUvs, limits,
        &m_remeshedVertices, &m_remeshedPolygons, &m_qexOutcome);
    if (!m_qexOutcome.used) {
        std::cerr << "QEx: falling back to own extraction: " << m_qexOutcome.reason << std::endl;
        m_remeshedVertices.clear();
        m_remeshedPolygons.clear();
        return false;
    }
    m_extractedConnections.clear();
    m_extractedConnectionMoved.clear();
    rebuildHalfEdges();
    return true;
}

void QuadExtractor::traceMesh()
{
    const auto report = [this](float fraction, const char* name) {
        if (m_progressHandler)
            m_progressHandler(fraction, name);
    };
    // The tracing below costs about the square of the grid lines crossing a
    // triangle, and the cleanup in finishMesh() grows faster than linearly in
    // the faces, so a map that folds or is far finer than the island can take
    // many minutes or gigabytes (ext_nemetona, a lace island at 127 quads:
    // 28,812 quads; ext_iron_gate). Such an island is left empty, by the bound
    // libQEx's grid has: the map's UV area (about one grid vertex per unit)
    // before tracing, and the traced faces after.
    const size_t cap = QexGridVerticesPerQuad * m_targetQuadCount + 1000;
    double uvArea = 0.0;
    for (const auto& uvs : *m_triangleUvs) {
        if (uvs.size() == 3)
            uvArea += 0.5 * std::abs((uvs[1][0] - uvs[0][0]) * (uvs[2][1] - uvs[0][1]) - (uvs[2][0] - uvs[0][0]) * (uvs[1][1] - uvs[0][1]));
    }
    m_qexOutcome.traceUvArea = uvArea;
    if (m_targetQuadCount > 0 && uvArea > (double)cap) {
        m_qexOutcome.traceCapped = true;
        std::cerr << "Trace: map area " << uvArea << " for " << m_targetQuadCount << " quads, island left empty" << std::endl;
        return;
    }
    report(0.0f, "Extracting connections");
    std::cerr << "Extract connections..." << std::endl;
    std::vector<Vector3> crossPoints;
    std::vector<size_t> crossPointSourceTriangles;
    std::set<std::pair<size_t, size_t>> connections;
    extractConnections(&crossPoints, &crossPointSourceTriangles, &connections);
    m_qexOutcome.traceCrossPoints = crossPoints.size();
    report(0.07f, "Holding singular lines");
    holdSingularLines(&crossPoints, &crossPointSourceTriangles, &connections);
    m_extractedConnections.clear();
    m_extractedConnectionMoved.clear();
    m_extractedConnections.reserve(connections.size());
    std::vector<uint8_t> triangleMoved;
    if (nullptr != m_originalTriangleUvs
        && m_originalTriangleUvs->size() == m_triangleUvs->size()) {
        triangleMoved.assign(m_triangleUvs->size(), 0);
        for (size_t i = 0; i < triangleMoved.size(); ++i) {
            const auto& before = (*m_originalTriangleUvs)[i];
            const auto& after = (*m_triangleUvs)[i];
            for (size_t k = 0; k < 3 && k < before.size() && k < after.size(); ++k) {
                if (before[k].x() != after[k].x() || before[k].y() != after[k].y()) {
                    triangleMoved[i] = 1;
                    break;
                }
            }
        }
    }
    m_extractedConnectionMoved.reserve(connections.size());
    for (const auto& connection : connections) {
        m_extractedConnections.emplace_back(crossPoints[connection.first],
            crossPoints[connection.second]);
        const auto edge = std::make_pair(std::min(connection.first, connection.second),
            std::max(connection.first, connection.second));
        if (m_addedConnections.end() != m_addedConnections.find(edge)) {
            m_extractedConnectionMoved.push_back(2);
        } else if (!triangleMoved.empty()) {
            const size_t firstTriangle = crossPointSourceTriangles[connection.first];
            const size_t secondTriangle = crossPointSourceTriangles[connection.second];
            m_extractedConnectionMoved.push_back(
                (triangleMoved[firstTriangle] || triangleMoved[secondTriangle]) ? 1 : 0);
        } else {
            m_extractedConnectionMoved.push_back(0);
        }
    }
    std::cerr << "Extract connections done" << std::endl;

#if AUTO_REMESHER_DEV
    {
        FILE* fp = fopen("debug-quadextractor-connections.obj", "wb");
        for (size_t i = 0; i < crossPoints.size(); ++i) {
            const auto& vertex = crossPoints[i];
            fprintf(fp, "v %f %f %f\n", vertex.x(), vertex.y(), vertex.z());
        }
        for (const auto& it : connections) {
            fprintf(fp, "l %zu %zu\n", 1 + it.first, 1 + it.second);
        }
        fclose(fp);
    }
#endif

    report(0.21f, "Extracting edges");
    std::cerr << "Extract edges..." << std::endl;
    std::unordered_map<size_t, std::unordered_set<size_t>> edgeConnectMap;
    extractEdges(connections, &edgeConnectMap);
    if (collapseShortEdges(&crossPoints, &edgeConnectMap))
        simplifyGraph(edgeConnectMap);
    collapseTriangles(&crossPoints, &edgeConnectMap);
    if (removeSingleEndpoints(&crossPoints, &edgeConnectMap))
        simplifyGraph(edgeConnectMap);

    std::cerr << "Extract edges done" << std::endl;

#if AUTO_REMESHER_DEV
    {
        std::vector<Vector3> edgeVertices;
        std::unordered_map<size_t, size_t> oldToNewMap;
        auto addEdgeVertex = [&](size_t vertexIndex) {
            auto insertResult = oldToNewMap.insert({ vertexIndex, edgeVertices.size() });
            if (insertResult.second)
                edgeVertices.push_back(crossPoints[vertexIndex]);
            return insertResult.first->second;
        };
        for (const auto& it : edgeConnectMap) {
            addEdgeVertex(it.first);
            for (const auto& it2 : it.second) {
                addEdgeVertex(it2);
            }
        }
        FILE* fp = fopen("debug-quadextractor-edges.obj", "wb");
        for (size_t i = 0; i < edgeVertices.size(); ++i) {
            const auto& vertex = edgeVertices[i];
            fprintf(fp, "v %f %f %f\n", vertex.x(), vertex.y(), vertex.z());
        }
        for (const auto& it : edgeConnectMap) {
            for (const auto& it2 : it.second)
                fprintf(fp, "l %zu %zu\n", 1 + oldToNewMap[it.first], 1 + oldToNewMap[it2]);
        }
        fclose(fp);
    }
#endif

    report(0.25f, "Extracting mesh");
    std::cerr << "Extract mesh..." << std::endl;
    extractMesh(crossPoints, crossPointSourceTriangles, edgeConnectMap, &m_remeshedPolygons);
    std::cerr << "Extract mesh done" << std::endl;

    m_qexOutcome.traceFaces = m_remeshedPolygons.size();
    if (m_targetQuadCount > 0 && m_remeshedPolygons.size() > cap) {
        m_qexOutcome.traceCapped = true;
        std::cerr << "Trace: " << m_remeshedPolygons.size() << " faces for " << m_targetQuadCount
                  << " quads, island left empty" << std::endl;
        m_remeshedVertices.clear();
        m_remeshedPolygons.clear();
    }
}

void QuadExtractor::extractEdges(const std::set<std::pair<size_t, size_t>>& connections,
    std::unordered_map<size_t, std::unordered_set<size_t>>* edgeConnectMap)
{
    auto& graph = *edgeConnectMap;
    for (const auto& it : connections) {
        graph[it.first].insert(it.second);
        graph[it.second].insert(it.first);
    }
    simplifyGraph(graph);
}

void QuadExtractor::simplifyGraph(std::unordered_map<size_t, std::unordered_set<size_t>>& graph)
{
    for (;;) {
        std::unordered_map<size_t, std::pair<size_t, size_t>> delayPairs;
        for (auto it = graph.begin(); it != graph.end();) {
            if (it->second.size() != 2) {
                ++it;
                continue;
            }
            size_t firstNeighbor, secondNeighbor;
            auto neighborIt = it->second.begin();
            firstNeighbor = *neighborIt++;
            secondNeighbor = *neighborIt++;
            if (delayPairs.end() != delayPairs.find(firstNeighbor) || delayPairs.end() != delayPairs.find(secondNeighbor)) {
                ++it;
                continue;
            }
            delayPairs.insert({ it->first, { firstNeighbor, secondNeighbor } });
            it = graph.erase(it);
        }
        if (delayPairs.empty())
            break;
        for (const auto& it : delayPairs) {
            graph[it.second.first].erase(it.first);
            graph[it.second.first].insert(it.second.second);
            graph[it.second.second].erase(it.first);
            graph[it.second.second].insert(it.second.first);
        }
    }
}

bool QuadExtractor::removeSingleEndpoints(std::vector<Vector3>* crossPoints,
    std::unordered_map<size_t, std::unordered_set<size_t>>* edgeConnectMap)
{
    bool removed = false;
    std::unordered_map<size_t, std::unordered_set<size_t>>& graph = *edgeConnectMap;
    std::vector<size_t> endpoints;
    for (auto it = graph.begin(); it != graph.end(); ++it) {
        if (it->second.size() != 1)
            continue;
        endpoints.push_back(it->first);
    }
    for (const auto& endpoint : endpoints) {
        size_t loopIndex = endpoint;
        for (;;) {
            auto findEndpoint = graph.find(loopIndex);
            if (findEndpoint == graph.end())
                break;
            if (findEndpoint->second.size() != 1)
                break;
            size_t neighbor = *findEndpoint->second.begin();
            graph.erase(loopIndex);
            removed = true;
            auto findNeighbor = graph.find(neighbor);
            if (findNeighbor == graph.end())
                break;
            findNeighbor->second.erase(loopIndex);
            loopIndex = neighbor;
        }
    }
    return removed;
}

bool QuadExtractor::collapseTriangles(std::vector<Vector3>* crossPoints,
    std::unordered_map<size_t, std::unordered_set<size_t>>* edgeConnectMap)
{
    auto& graph = *edgeConnectMap;

    std::set<std::tuple<size_t, size_t, size_t>> triangles;
    for (const auto& level0It : graph) {
        const auto& level0 = level0It.first;
        for (const auto& level1 : level0It.second) {
            auto findLevel2 = graph.find(level1);
            if (findLevel2 == graph.end())
                continue;
            for (const auto& level2 : findLevel2->second) {
                if (level0 == level2)
                    continue;
                auto findLevel3 = graph.find(level2);
                if (findLevel3 == graph.end())
                    continue;
                if (findLevel3->second.end() == findLevel3->second.find(level0))
                    continue;
                std::vector<size_t> sorted = { level0, level1, level2 };
                std::sort(sorted.begin(), sorted.end());
                triangles.insert(std::make_tuple(sorted[0], sorted[1], sorted[2]));
            }
        }
    }

    if (triangles.empty())
        return false;

    // Collapse one edge per triangle, the shortest one. Merging every connected
    // triangle into a single point instead would drag all of their neighbors onto
    // that point and leave a star of slivers behind it
    bool collapsed = false;
    for (const auto& triangle : triangles) {
        const size_t corners[3] = { std::get<0>(triangle), std::get<1>(triangle), std::get<2>(triangle) };
        std::pair<size_t, size_t> shortestEdge;
        double shortestLength = std::numeric_limits<double>::max();
        bool stillATriangle = true;
        for (size_t i = 0; i < 3; ++i) {
            size_t j = (i + 1) % 3;
            auto findCorner = graph.find(corners[i]);
            if (findCorner == graph.end() || findCorner->second.end() == findCorner->second.find(corners[j])) {
                stillATriangle = false;
                break;
            }
            double length = ((*crossPoints)[corners[i]] - (*crossPoints)[corners[j]]).length();
            if (length < shortestLength) {
                shortestLength = length;
                shortestEdge = { corners[i], corners[j] };
            }
        }
        // An earlier collapse may have already taken this one apart
        if (!stillATriangle)
            continue;
        collapseEdge(crossPoints, edgeConnectMap, shortestEdge);
        collapsed = true;
    }

    return collapsed;
}

bool QuadExtractor::collapseShortEdges(std::vector<Vector3>* crossPoints,
    std::unordered_map<size_t, std::unordered_set<size_t>>* edgeConnectMap)
{
    double totalLength = 0.0;
    size_t edgeCount = 0;
    std::map<std::pair<size_t, size_t>, double> edgeLengths;
    for (const auto& it : *edgeConnectMap) {
        for (const auto& neighbor : it.second) {
            if (edgeLengths.end() != edgeLengths.find({ neighbor, it.first }))
                continue;
            double edgeLength = ((*crossPoints)[it.first] - (*crossPoints)[neighbor]).length();
            totalLength += edgeLength;
            edgeLengths.insert({ { it.first, neighbor }, edgeLength });
            ++edgeCount;
        }
    }
    if (0 == edgeCount)
        return false;
    double averageEdgeLength = totalLength / edgeCount;
    double collapsedLength = averageEdgeLength * 0.01;
    bool collapsed = false;
    for (const auto& it : edgeLengths) {
        if (it.second > collapsedLength)
            continue;
        collapseEdge(crossPoints, edgeConnectMap, it.first);
        collapsed = true;
    }
    return collapsed;
}

void QuadExtractor::collapseEdge(std::vector<Vector3>* crossPoints,
    std::unordered_map<size_t, std::unordered_set<size_t>>* edgeConnectMap,
    const std::pair<size_t, size_t>& edge)
{
    auto findSecondNeighbors = edgeConnectMap->find(edge.second);
    if (findSecondNeighbors == edgeConnectMap->end())
        return;
    auto findFirstNeighbors = edgeConnectMap->find(edge.first);
    if (findFirstNeighbors == edgeConnectMap->end())
        return;
    if (findSecondNeighbors->second.end() == findSecondNeighbors->second.find(edge.first))
        return;
    if (findFirstNeighbors->second.end() == findFirstNeighbors->second.find(edge.second))
        return;
    auto firstNeighbors = findFirstNeighbors->second;
    (*crossPoints)[edge.second] = ((*crossPoints)[edge.first] + (*crossPoints)[edge.second]) * 0.5;
    for (const auto& neighbor : firstNeighbors) {
        if (neighbor == edge.second)
            continue;
        (*edgeConnectMap)[edge.second].insert(neighbor);
        (*edgeConnectMap)[neighbor].insert(edge.second);
        (*edgeConnectMap)[neighbor].erase(edge.first);
    }
    (*edgeConnectMap).erase(edge.first);
    (*edgeConnectMap)[edge.second].erase(edge.first);
    if ((*edgeConnectMap)[edge.second].empty())
        (*edgeConnectMap).erase(edge.second);
}

void QuadExtractor::extractMesh(std::vector<Vector3>& points,
    const std::vector<size_t>& pointSourceTriangles,
    std::unordered_map<size_t, std::unordered_set<size_t>>& edgeConnectMap,
    std::vector<std::vector<size_t>>* quads)
{
    std::unordered_map<size_t, Vector3> triangleNormals;
    for (size_t pointIndex = 0; pointIndex < pointSourceTriangles.size(); ++pointIndex) {
        const auto& it = pointSourceTriangles[pointIndex];
        const auto& triangleVertices = (*m_triangles)[it];
        auto triangleNormal = Vector3::normal((*m_vertices)[triangleVertices[0]],
            (*m_vertices)[triangleVertices[1]],
            (*m_vertices)[triangleVertices[2]]);
        triangleNormals.insert({ pointIndex, triangleNormal });
    }

    auto calculateFaceNormal = [&](const std::vector<size_t>& corners) {
        Vector3 center;
        for (size_t i = 0; i < corners.size(); ++i) {
            center += points[corners[i]];
        }
        center /= corners.size();
        Vector3 normals;
        for (size_t i = 0; i < corners.size(); ++i) {
            normals += Vector3::normal(points[corners[(i + 0) % corners.size()]],
                points[corners[(i + 1) % corners.size()]],
                center);
        }
        return normals.normalized();
    };

    auto calculateSide = [&](const std::vector<size_t>& corners) {
        auto ringNormal = calculateFaceNormal(corners);
        Vector3 originalNormal;
        for (const auto& it : corners)
            originalNormal += triangleNormals[it];
        auto dot = Vector3::dotProduct(ringNormal, originalNormal.normalized());
        const double dotThreshold = 0.259; // > 75 or < 105 degrees
        if (dot > dotThreshold)
            return (int)1;
        else if (dot < -dotThreshold)
            return (int)-1;
        return (int)0;
    };

    std::set<std::tuple<size_t, size_t, size_t>> corners;
    auto& halfEdges = m_halfEdges;
    auto isConerUsed = [&](size_t previous, size_t current, size_t next) {
        if (corners.end() != corners.find(std::make_tuple(previous, current, next)))
            return true;
        if (corners.end() != corners.find(std::make_tuple(next, current, previous)))
            return true;
        return false;
    };
    auto isFaceCornerExist = [&](const std::vector<size_t>& vertices) {
        for (size_t i = 0; i < vertices.size(); ++i) {
            size_t j = (i + 1) % vertices.size();
            size_t k = (i + 2) % vertices.size();
            if (isConerUsed(vertices[i], vertices[j], vertices[k]))
                return true;
        }
        return false;
    };
    auto addFaceCorners = [&](const std::vector<size_t>& vertices) {
        for (size_t i = 0; i < vertices.size(); ++i) {
            size_t j = (i + 1) % vertices.size();
            size_t k = (i + 2) % vertices.size();
            corners.insert(std::make_tuple(vertices[i], vertices[j], vertices[k]));
            corners.insert(std::make_tuple(vertices[k], vertices[j], vertices[i]));
        }
    };
    auto isFaceHalfEdgeExist = [&](const std::vector<size_t>& vertices) {
        for (size_t i = 0; i < vertices.size(); ++i) {
            size_t j = (i + 1) % vertices.size();
            if (halfEdges.end() != halfEdges.find({ vertices[i], vertices[j] }))
                return true;
        }
        return false;
    };
    auto addFaceHalfEdges = [&](const std::vector<size_t>& vertices) {
        for (size_t i = 0; i < vertices.size(); ++i) {
            size_t j = (i + 1) % vertices.size();
            halfEdges.insert({ vertices[i], vertices[j] });
        }
    };

    size_t triangleRound = 4;
    for (size_t round = 0; round < 5; ++round) {
        for (const auto& level0It : edgeConnectMap) {
            const auto& level0 = level0It.first;
            auto findLevel1 = edgeConnectMap.find(level0);
            if (findLevel1 == edgeConnectMap.end())
                continue;
            const auto& triangleVertices = (*m_triangles)[pointSourceTriangles[level0]];
            auto triangleNormal = Vector3::normal((*m_vertices)[triangleVertices[0]],
                (*m_vertices)[triangleVertices[1]],
                (*m_vertices)[triangleVertices[2]]);
            for (const auto& level1 : findLevel1->second) {
                auto findLevel2 = edgeConnectMap.find(level1);
                if (findLevel2 == edgeConnectMap.end())
                    continue;
                if (halfEdges.find({ level0, level1 }) != halfEdges.end() && halfEdges.find({ level1, level0 }) != halfEdges.end())
                    continue;
                for (const auto& level2 : findLevel2->second) {
                    if (level0 == level2)
                        continue;
                    auto findLevel3 = edgeConnectMap.find(level2);
                    if (findLevel3 == edgeConnectMap.end())
                        continue;
                    if (halfEdges.find({ level1, level2 }) != halfEdges.end() && halfEdges.find({ level2, level1 }) != halfEdges.end())
                        continue;
                    for (const auto& level3 : findLevel3->second) {
                        if (level0 == level3) {
                            if (triangleRound == round) {
                                if (!isFaceCornerExist({ level0, level1, level2 })) {
                                    auto side = calculateSide({ level0, level1, level2 });
                                    if (side > 0) {
                                        if (!isFaceHalfEdgeExist({ level0, level1, level2 })) {
                                            quads->push_back({ level0, level1, level2 });
                                            addFaceCorners({ level0, level1, level2 });
                                            addFaceHalfEdges({ level0, level1, level2 });
                                        }
                                    } else if (side < 0) {
                                        if (!isFaceHalfEdgeExist({ level2, level1, level0 })) {
                                            quads->push_back({ level2, level1, level0 });
                                            addFaceCorners({ level2, level1, level0 });
                                            addFaceHalfEdges({ level2, level1, level0 });
                                        }
                                    }
                                }
                                break;
                            }
                        } else {
                            if (triangleRound == round)
                                break;
                        }
                        if (level1 == level3 || level0 == level3)
                            continue;
                        auto findLevel4 = edgeConnectMap.find(level3);
                        if (findLevel4 == edgeConnectMap.end())
                            continue;
                        if (halfEdges.find({ level2, level3 }) != halfEdges.end() && halfEdges.find({ level3, level2 }) != halfEdges.end())
                            continue;
                        for (const auto& level4 : findLevel4->second) {
                            if (level0 != level4) {
                                if (level2 == level4 || level1 == level4)
                                    continue;
                                if (round < 1)
                                    continue;
                                auto findLevel5 = edgeConnectMap.find(level4);
                                if (findLevel5 == edgeConnectMap.end())
                                    continue;
                                if (halfEdges.find({ level3, level4 }) != halfEdges.end() && halfEdges.find({ level4, level3 }) != halfEdges.end())
                                    continue;
                                for (const auto& level5 : findLevel5->second) {
                                    if (level0 != level5) {
                                        if (level3 == level5 || level2 == level5 || level1 == level5)
                                            continue;
                                        if (round < 2)
                                            continue;
                                        auto findLevel6 = edgeConnectMap.find(level5);
                                        if (findLevel6 == edgeConnectMap.end())
                                            continue;
                                        if (halfEdges.find({ level4, level5 }) != halfEdges.end() && halfEdges.find({ level5, level4 }) != halfEdges.end())
                                            continue;
                                        for (const auto& level6 : findLevel6->second) {
                                            if (level0 != level6) {
                                                if (level4 == level6 || level3 == level6 || level2 == level6 || level1 == level6)
                                                    continue;
                                                if (round < 3)
                                                    continue;
                                                auto findLevel7 = edgeConnectMap.find(level6);
                                                if (findLevel7 == edgeConnectMap.end())
                                                    continue;
                                                if (halfEdges.find({ level5, level6 }) != halfEdges.end() && halfEdges.find({ level6, level5 }) != halfEdges.end())
                                                    continue;
                                                for (const auto& level7 : findLevel7->second) {
                                                    if (level0 != level7)
                                                        continue;
                                                    if (3 != round)
                                                        break;
                                                    if (!isFaceCornerExist({ level0, level1, level2, level3, level4, level5, level6 })) {
                                                        auto side = calculateSide({ level0, level1, level2, level3, level4, level5, level6 });
                                                        if (side > 0) {
                                                            if (!isFaceHalfEdgeExist({ level0, level1, level2, level3, level4, level5, level6 })) {
                                                                quads->push_back({ level0, level1, level2, level3, level4, level5, level6 });
                                                                addFaceCorners({ level0, level1, level2, level3, level4, level5, level6 });
                                                                addFaceHalfEdges({ level0, level1, level2, level3, level4, level5, level6 });
                                                            }
                                                        } else if (side < 0) {
                                                            if (!isFaceHalfEdgeExist({ level6, level5, level4, level3, level2, level1, level0 })) {
                                                                quads->push_back({ level6, level5, level4, level3, level2, level1, level0 });
                                                                addFaceCorners({ level6, level5, level4, level3, level2, level1, level0 });
                                                                addFaceHalfEdges({ level6, level5, level4, level3, level2, level1, level0 });
                                                            }
                                                        }
                                                    }
                                                    break;
                                                }
                                                continue;
                                            }
                                            if (2 != round)
                                                break;
                                            if (!isFaceCornerExist({ level0, level1, level2, level3, level4, level5 })) {
                                                auto side = calculateSide({ level0, level1, level2, level3, level4, level5 });
                                                if (side > 0) {
                                                    if (!isFaceHalfEdgeExist({ level0, level1, level2, level3, level4, level5 })) {
                                                        quads->push_back({ level0, level1, level2, level3, level4, level5 });
                                                        addFaceCorners({ level0, level1, level2, level3, level4, level5 });
                                                        addFaceHalfEdges({ level0, level1, level2, level3, level4, level5 });
                                                    }
                                                } else if (side < 0) {
                                                    if (!isFaceHalfEdgeExist({ level5, level4, level3, level2, level1, level0 })) {
                                                        quads->push_back({ level5, level4, level3, level2, level1, level0 });
                                                        addFaceCorners({ level5, level4, level3, level2, level1, level0 });
                                                        addFaceHalfEdges({ level5, level4, level3, level2, level1, level0 });
                                                    }
                                                }
                                            }
                                            break;
                                        }
                                        continue;
                                    }
                                    if (1 != round)
                                        break;
                                    if (!isFaceCornerExist({ level0, level1, level2, level3, level4 })) {
                                        auto side = calculateSide({ level0, level1, level2, level3, level4 });
                                        if (side > 0) {
                                            if (!isFaceHalfEdgeExist({ level0, level1, level2, level3, level4 })) {
                                                quads->push_back({ level0, level1, level2, level3, level4 });
                                                addFaceCorners({ level0, level1, level2, level3, level4 });
                                                addFaceHalfEdges({ level0, level1, level2, level3, level4 });
                                            }
                                        } else if (side < 0) {
                                            if (!isFaceHalfEdgeExist({ level4, level3, level2, level1, level0 })) {
                                                quads->push_back({ level4, level3, level2, level1, level0 });
                                                addFaceCorners({ level4, level3, level2, level1, level0 });
                                                addFaceHalfEdges({ level4, level3, level2, level1, level0 });
                                            }
                                        }
                                    }
                                    break;
                                }
                                continue;
                            }
                            if (0 != round)
                                break;
                            if (!isFaceCornerExist({ level0, level1, level2, level3 })) {
                                auto side = calculateSide({ level0, level1, level2, level3 });
                                if (side > 0) {
                                    if (!isFaceHalfEdgeExist({ level0, level1, level2, level3 })) {
                                        quads->push_back({ level0, level1, level2, level3 });
                                        addFaceCorners({ level0, level1, level2, level3 });
                                        addFaceHalfEdges({ level0, level1, level2, level3 });
                                    }
                                } else if (side < 0) {
                                    if (!isFaceHalfEdgeExist({ level3, level2, level1, level0 })) {
                                        quads->push_back({ level3, level2, level1, level0 });
                                        addFaceCorners({ level3, level2, level1, level0 });
                                        addFaceHalfEdges({ level3, level2, level1, level0 });
                                    }
                                }
                            }
                            break;
                        }
                    }
                }
            }
        }
    }

    m_remeshedVertices = points;
}

void QuadExtractor::extractConnections(std::vector<Vector3>* crossPoints,
    std::vector<size_t>* sourceTriangles,
    std::set<std::pair<size_t, size_t>>* connections)
{
    std::map<PositionKey, size_t> crossPointMap;

    m_connectionInfos.clear();
    m_addedConnections.clear();

    auto addCrossPoint = [&](const Vector3& position3, size_t triangleIndex) {
        auto insertResult = crossPointMap.insert({ position3, crossPoints->size() });
        if (insertResult.second) {
            crossPoints->push_back(position3);
            sourceTriangles->push_back(triangleIndex);
        }
        return insertResult.first->second;
    };
    auto addConnection = [&](size_t fromPointIndex, size_t toPointIndex,
                             size_t triangleIndex, int coordIndex, int integer) {
        if (fromPointIndex == toPointIndex)
            return;
        connections->insert({ fromPointIndex, toPointIndex });
        m_connectionInfos.insert({ { std::min(fromPointIndex, toPointIndex),
                                       std::max(fromPointIndex, toPointIndex) },
            ConnectionInfo { triangleIndex, coordIndex, integer } });
    };

    struct CrossPoint {
        Vector3 position3;
        Vector2 position2;
        int integer;
    };

    for (size_t triangleIndex = 0; triangleIndex < m_triangles->size(); ++triangleIndex) {
        //std::cerr << "Extract connections for triangle:" << triangleIndex << "..." << std::endl;

        const auto& cornerUvs = (*m_triangleUvs)[triangleIndex];
        const auto& cornerIndices = (*m_triangles)[triangleIndex];

        // Extract intersections of isolines with edges
        std::map<int, std::vector<std::vector<CrossPoint>>> lines[2];
        bool edgeCollapsed[2][3] = { { false, false, false },
            { false, false, false } };
        for (size_t i = 0; i < 2; ++i) {
            for (size_t j = 0; j < 3; ++j) {
                size_t k = (j + 1) % 3;
                const auto& current = cornerUvs[j];
                const auto& next = cornerUvs[k];
                if ((Double::isZero((double)(int)current[i] - current[i]) && Double::isZero(current[i] - next[i]))) {
                    int integer = (int)current[i];
                    edgeCollapsed[i][j] = true;
                    CrossPoint fromPoint;
                    fromPoint.position3 = (*m_vertices)[cornerIndices[j]];
                    fromPoint.position2 = cornerUvs[j];
                    fromPoint.integer = integer;
                    CrossPoint toPoint;
                    toPoint.position3 = (*m_vertices)[cornerIndices[k]];
                    toPoint.position2 = cornerUvs[k];
                    toPoint.integer = integer;
                    lines[i][integer].push_back({ fromPoint, toPoint });
                }
            }
            std::map<int, std::vector<CrossPoint>> points;
            for (size_t j = 0; j < 3; ++j) {
                size_t k = (j + 1) % 3;
                const auto& current = cornerUvs[j];
                const auto& next = cornerUvs[k];
                double distance = std::abs(current[i] - next[i]);
                if ((int)current[i] != (int)next[i] || (current[i] > 0) != (next[i] > 0)) {
                    int lowInteger, highInteger;
                    double fromPosition;
                    double toPosition;
                    size_t fromIndex, toIndex;
                    if (current[i] < next[i]) {
                        lowInteger = (int)current[i];
                        highInteger = (int)next[i];
                        fromPosition = current[i];
                        toPosition = next[i];
                        fromIndex = j;
                        toIndex = k;
                    } else {
                        lowInteger = (int)next[i];
                        highInteger = (int)current[i];
                        fromPosition = next[i];
                        toPosition = current[i];
                        fromIndex = k;
                        toIndex = j;
                    }
                    for (int integer = lowInteger; integer <= highInteger; ++integer) {
                        double ratio = (integer - fromPosition) / distance;
                        if (ratio < 0 || ratio > 1)
                            continue;
                        if (Double::isZero(ratio) || Double::isZero(ratio - 1.0)) {
                            if (edgeCollapsed[i][j])
                                continue;
                        }
                        CrossPoint point;
                        point.position3 = (*m_vertices)[cornerIndices[fromIndex]] * (1 - ratio) + (*m_vertices)[cornerIndices[toIndex]] * ratio;
                        point.position2 = cornerUvs[fromIndex] * (1 - ratio) + cornerUvs[toIndex] * ratio;
                        point.integer = integer;
                        points[integer].push_back(point);
                    }
                }
            }
            for (const auto& it : points) {
                for (size_t pointIndex = 0; pointIndex < it.second.size(); ++pointIndex) {
                    size_t nextPointIndex = (pointIndex + 1) % it.second.size();
                    const auto& point = it.second[pointIndex];
                    const auto& nextPoint = it.second[nextPointIndex];
                    lines[i][it.first].push_back({ point, nextPoint });
                }
            }
        }

        //std::cerr << "Segment lines by isolines for triangle:" << triangleIndex << "..." << std::endl;

        // Segment lines by isolines
        for (size_t i = 0; i < 2; ++i) {
            size_t j = (i + 1) % 2;
            for (const auto& targetIt : lines[i]) {
                for (const auto& target : targetIt.second) {
                    std::vector<std::vector<CrossPoint>> segments = { target };
                    for (const auto& splitIt : lines[j]) {
                        const auto& split = splitIt.second.begin();
                        const auto& coordIndex = j;
                        double segmentPosition = split[0][0].position2[coordIndex];
                        for (int segmentIndex = (int)segments.size() - 1; segmentIndex >= 0; --segmentIndex) {
                            auto& segment = segments[segmentIndex];
                            double fromPosition;
                            double toPosition;
                            size_t fromIndex;
                            size_t toIndex;
                            const auto& uv0 = segment[0].position2;
                            const auto& uv1 = segment[1].position2;
                            double distance = std::abs(uv0[coordIndex] - uv1[coordIndex]);
                            if (Double::isZero(distance))
                                continue;
                            if (uv0[coordIndex] < uv1[coordIndex]) {
                                fromPosition = uv0[coordIndex];
                                toPosition = uv1[coordIndex];
                                fromIndex = 0;
                                toIndex = 1;
                            } else {
                                fromPosition = uv1[coordIndex];
                                toPosition = uv0[coordIndex];
                                fromIndex = 1;
                                toIndex = 0;
                            }
                            if (segmentPosition < fromPosition || segmentPosition > toPosition)
                                continue;
                            double ratio = (segmentPosition - fromPosition) / distance;
                            //std::cerr << "Split at ratio:" << ratio << std::endl;
                            Vector3 position3 = segment[fromIndex].position3 * (1 - ratio) + segment[toIndex].position3 * ratio;
                            Vector2 position2 = segment[fromIndex].position2 * (1 - ratio) + segment[toIndex].position2 * ratio;
                            int integer = segment[toIndex].integer;
                            CrossPoint newFromPoint;
                            newFromPoint.position3 = position3;
                            newFromPoint.position2 = position2;
                            newFromPoint.integer = integer;
                            CrossPoint newToPoint = segment[toIndex];
                            segment[toIndex] = newFromPoint;
                            segments.push_back({ newFromPoint, newToPoint });
                        }
                    }
                    for (const auto& segment : segments) {
                        addConnection(addCrossPoint(segment[0].position3, triangleIndex),
                            addCrossPoint(segment[1].position3, triangleIndex),
                            triangleIndex, (int)i, targetIt.first);
                    }
                }
            }
        }
    }
}

void QuadExtractor::holdSingularLines(std::vector<Vector3>* crossPoints,
    std::vector<size_t>* sourceTriangles,
    std::set<std::pair<size_t, size_t>>* connections)
{
    if (nullptr == m_singularVertices || m_singularVertices->empty())
        return;

    const size_t ringCount = 10;
    const size_t maxWalkSteps = 32;
    const double aheadCosineThreshold = std::cos(M_PI * 30.0 / 180.0);
    const double parallelCosineThreshold = 0.9;

    auto makeEdge = [](size_t first, size_t second) {
        return std::make_pair(std::min(first, second), std::max(first, second));
    };

    std::map<PositionKey, size_t> crossPointMap;
    for (size_t i = 0; i < crossPoints->size(); ++i)
        crossPointMap.insert({ (*crossPoints)[i], i });

    std::unordered_map<size_t, std::unordered_set<size_t>> branchesOfPoint;
    for (const auto& connection : *connections) {
        branchesOfPoint[connection.first].insert(connection.second);
        branchesOfPoint[connection.second].insert(connection.first);
    }

    std::unordered_map<size_t, std::vector<size_t>> trianglesAroundVertex;
    for (size_t triangleIndex = 0; triangleIndex < m_triangles->size(); ++triangleIndex) {
        for (const auto& vertexIndex : (*m_triangles)[triangleIndex])
            trianglesAroundVertex[vertexIndex].push_back(triangleIndex);
    }

    struct Crossing {
        Vector3 position;
        std::pair<size_t, size_t> edge;
        size_t triangleIndex;
    };

    size_t addedConnections = 0;

    auto splitAt = [&](const Crossing& crossing) {
        auto findInfo = m_connectionInfos.find(crossing.edge);
        if (findInfo == m_connectionInfos.end())
            return std::numeric_limits<size_t>::max();
        const auto info = findInfo->second;
        auto insertResult = crossPointMap.insert({ PositionKey(crossing.position), crossPoints->size() });
        if (!insertResult.second)
            return insertResult.first->second;
        const size_t newPointIndex = crossPoints->size();
        crossPoints->push_back(crossing.position);
        sourceTriangles->push_back(info.triangleIndex);
        connections->erase({ crossing.edge.first, crossing.edge.second });
        connections->erase({ crossing.edge.second, crossing.edge.first });
        m_connectionInfos.erase(crossing.edge);
        branchesOfPoint[crossing.edge.first].erase(crossing.edge.second);
        branchesOfPoint[crossing.edge.second].erase(crossing.edge.first);
        for (const auto& endpoint : { crossing.edge.first, crossing.edge.second }) {
            connections->insert({ endpoint, newPointIndex });
            m_connectionInfos.insert({ makeEdge(endpoint, newPointIndex), info });
            branchesOfPoint[endpoint].insert(newPointIndex);
            branchesOfPoint[newPointIndex].insert(endpoint);
        }
        return newPointIndex;
    };

    auto addWalkConnection = [&](size_t fromPointIndex, size_t toPointIndex) {
        if (fromPointIndex == toPointIndex)
            return;
        auto edge = makeEdge(fromPointIndex, toPointIndex);
        if (m_connectionInfos.end() != m_connectionInfos.find(edge))
            return;
        connections->insert({ fromPointIndex, toPointIndex });
        ConnectionInfo info;
        info.triangleIndex = (*sourceTriangles)[toPointIndex];
        info.coordIndex = -1;
        info.integer = 0;
        m_connectionInfos.insert({ edge, info });
        m_addedConnections.insert(edge);
        branchesOfPoint[fromPointIndex].insert(toPointIndex);
        branchesOfPoint[toPointIndex].insert(fromPointIndex);
        ++addedConnections;
    };

    size_t starvedCones = 0;
    size_t walkedCones = 0;
    for (const auto& singularVertexIndex : *m_singularVertices) {
        if (singularVertexIndex >= m_vertices->size())
            continue;
        const auto& singularPosition = (*m_vertices)[singularVertexIndex];

        size_t singularPointIndex = std::numeric_limits<size_t>::max();
        {
            auto findCrossPoint = crossPointMap.find(PositionKey(singularPosition));
            if (findCrossPoint == crossPointMap.end())
                continue;
            singularPointIndex = findCrossPoint->second;
        }
        auto findBranches = branchesOfPoint.find(singularPointIndex);
        if (findBranches == branchesOfPoint.end() || 1 != findBranches->second.size())
            continue;
        const size_t comingFromPointIndex = *findBranches->second.begin();
        ++starvedCones;

        std::unordered_set<size_t> neighborTriangles;
        {
            std::unordered_set<size_t> ringVertices = { singularVertexIndex };
            for (size_t ring = 0; ring < ringCount; ++ring) {
                std::unordered_set<size_t> nextRingVertices;
                for (const auto& vertexIndex : ringVertices) {
                    auto findTriangles = trianglesAroundVertex.find(vertexIndex);
                    if (findTriangles == trianglesAroundVertex.end())
                        continue;
                    for (const auto& triangleIndex : findTriangles->second) {
                        neighborTriangles.insert(triangleIndex);
                        for (const auto& corner : (*m_triangles)[triangleIndex])
                            nextRingVertices.insert(corner);
                    }
                }
                ringVertices = std::move(nextRingVertices);
            }
        }
        if (neighborTriangles.empty())
            continue;

        std::map<std::pair<size_t, size_t>, ConnectionInfo> localEdges;
        double totalEdgeLength = 0.0;
        for (const auto& connection : *connections) {
            auto edge = makeEdge(connection.first, connection.second);
            auto findInfo = m_connectionInfos.find(edge);
            if (findInfo == m_connectionInfos.end())
                continue;
            if (neighborTriangles.end() == neighborTriangles.find(findInfo->second.triangleIndex))
                continue;
            if (!localEdges.insert({ edge, findInfo->second }).second)
                continue;
            totalEdgeLength += ((*crossPoints)[edge.first] - (*crossPoints)[edge.second]).length();
        }
        if (localEdges.size() < 3)
            continue;
        const double averageEdgeLength = totalEdgeLength / localEdges.size();
        if (Double::isZero(averageEdgeLength))
            continue;
        const double tolerance = 0.5 * averageEdgeLength;
        const double nearbyRadius = 12.0 * averageEdgeLength;

        Vector3 coneNormal;
        {
            auto findTriangles = trianglesAroundVertex.find(singularVertexIndex);
            if (findTriangles == trianglesAroundVertex.end())
                continue;
            for (const auto& triangleIndex : findTriangles->second) {
                const auto& triangle = (*m_triangles)[triangleIndex];
                coneNormal += Vector3::normal((*m_vertices)[triangle[0]],
                    (*m_vertices)[triangle[1]], (*m_vertices)[triangle[2]]);
            }
            coneNormal = coneNormal.normalized();
            if (coneNormal.isZero())
                continue;
        }
        Vector3 seedTail = (*crossPoints)[comingFromPointIndex];
        {
            int coordIndex = -1;
            int integer = 0;
            auto findInfo = m_connectionInfos.find(makeEdge(singularPointIndex, comingFromPointIndex));
            if (findInfo != m_connectionInfos.end()) {
                coordIndex = findInfo->second.coordIndex;
                integer = findInfo->second.integer;
            }
            size_t previous = singularPointIndex;
            size_t current = comingFromPointIndex;
            for (size_t back = 0; back < maxWalkSteps; ++back) {
                auto findBranches = branchesOfPoint.find(current);
                if (findBranches == branchesOfPoint.end())
                    break;
                if (findBranches->second.size() > 2)
                    break;
                size_t next = std::numeric_limits<size_t>::max();
                for (const auto& neighbor : findBranches->second) {
                    if (neighbor == previous)
                        continue;
                    auto findNextInfo = m_connectionInfos.find(makeEdge(current, neighbor));
                    if (findNextInfo == m_connectionInfos.end())
                        continue;
                    if (coordIndex >= 0
                        && (findNextInfo->second.coordIndex != coordIndex
                            || findNextInfo->second.integer != integer))
                        continue;
                    next = neighbor;
                    break;
                }
                if (std::numeric_limits<size_t>::max() == next)
                    break;
                previous = current;
                current = next;
            }
            seedTail = (*crossPoints)[current];
        }
        Vector3 seedDirection = singularPosition - seedTail;
        seedDirection = (seedDirection - coneNormal * Vector3::dotProduct(seedDirection, coneNormal)).normalized();
        if (seedDirection.isZero())
            continue;

        const std::unordered_set<size_t> behindPoints = { singularPointIndex, comingFromPointIndex };

        auto findNodeAhead = [&](const Vector3& position, const Vector3& direction) {
            size_t nearest = std::numeric_limits<size_t>::max();
            double nearestDistance = nearbyRadius;
            for (const auto& it : localEdges) {
                for (const auto& endpoint : { it.first.first, it.first.second }) {
                    if (behindPoints.end() != behindPoints.find(endpoint))
                        continue;
                    auto findBranches = branchesOfPoint.find(endpoint);
                    if (findBranches == branchesOfPoint.end() || findBranches->second.size() <= 2)
                        continue;
                    Vector3 offset = (*crossPoints)[endpoint] - position;
                    double distance = offset.length();
                    if (Double::isZero(distance) || distance >= nearestDistance)
                        continue;
                    if (Vector3::dotProduct(offset / distance, direction) < aheadCosineThreshold)
                        continue;
                    nearest = endpoint;
                    nearestDistance = distance;
                }
            }
            return nearest;
        };

        auto findCrossing = [&](const Vector3& position, const Vector3& direction,
                                double limitDistance, size_t alsoBlockedPoint,
                                Crossing* crossing) {
            bool found = false;
            double nearestDistance = limitDistance;
            for (const auto& it : localEdges) {
                bool blocked = false;
                for (const auto& endpoint : { it.first.first, it.first.second }) {
                    if (endpoint == alsoBlockedPoint
                        || behindPoints.end() != behindPoints.find(endpoint)) {
                        blocked = true;
                        break;
                    }
                }
                if (blocked)
                    continue;
                const auto& from = (*crossPoints)[it.first.first];
                const auto& to = (*crossPoints)[it.first.second];
                Vector3 edgeVector = to - from;
                if (std::abs(Vector3::dotProduct(direction, edgeVector.normalized())) > parallelCosineThreshold)
                    continue;
                Vector3 offset = from - position;
                double a = Vector3::dotProduct(edgeVector, edgeVector);
                double b = Vector3::dotProduct(direction, edgeVector);
                double c = Vector3::dotProduct(direction, offset);
                double d = Vector3::dotProduct(edgeVector, offset);
                double denominator = a - b * b;
                double edgeRatio = Double::isZero(denominator) ? 0.0 : (b * c - d) / denominator;
                if (edgeRatio < 0.0)
                    edgeRatio = 0.0;
                else if (edgeRatio > 1.0)
                    edgeRatio = 1.0;
                Vector3 pointOnEdge = from + edgeVector * edgeRatio;
                double distance = Vector3::dotProduct(pointOnEdge - position, direction);
                if (distance <= tolerance || distance >= nearestDistance)
                    continue;
                Vector3 pointOnRay = position + direction * distance;
                Vector3 miss = pointOnEdge - pointOnRay;
                const auto& missTriangle = (*m_triangles)[it.second.triangleIndex];
                Vector3 missNormal = Vector3::normal((*m_vertices)[missTriangle[0]],
                    (*m_vertices)[missTriangle[1]], (*m_vertices)[missTriangle[2]]);
                if ((miss - missNormal * Vector3::dotProduct(miss, missNormal)).length() > tolerance)
                    continue;
                *crossing = Crossing { pointOnEdge, it.first, it.second.triangleIndex };
                nearestDistance = distance;
                found = true;
            }
            return found;
        };

        std::vector<Crossing> path;
        size_t nodePointIndex = std::numeric_limits<size_t>::max();
        {
            Vector3 walkPosition = singularPosition;
            Vector3 walkDirection = seedDirection;
            for (size_t step = 0; step < maxWalkSteps; ++step) {
                double limitDistance = std::numeric_limits<double>::max();
                if (std::numeric_limits<size_t>::max() == nodePointIndex)
                    nodePointIndex = findNodeAhead(walkPosition, walkDirection);
                if (std::numeric_limits<size_t>::max() != nodePointIndex) {
                    Vector3 offset = (*crossPoints)[nodePointIndex] - walkPosition;
                    limitDistance = offset.length();
                    walkDirection = offset.normalized();
                }
                Crossing crossing {};
                if (!findCrossing(walkPosition, walkDirection, limitDistance, nodePointIndex,
                        &crossing)) {
                    break;
                }
                path.push_back(crossing);
                walkPosition = crossing.position;
                const auto& triangle = (*m_triangles)[crossing.triangleIndex];
                Vector3 triangleNormal = Vector3::normal((*m_vertices)[triangle[0]],
                    (*m_vertices)[triangle[1]], (*m_vertices)[triangle[2]]);
                Vector3 flattened = walkDirection - triangleNormal * Vector3::dotProduct(walkDirection, triangleNormal);
                if (!flattened.isZero())
                    walkDirection = flattened.normalized();
            }
        }
        if (std::numeric_limits<size_t>::max() == nodePointIndex)
            continue;

        size_t previousPointIndex = singularPointIndex;
        for (const auto& crossing : path) {
            size_t pointIndex = splitAt(crossing);
            if (std::numeric_limits<size_t>::max() == pointIndex)
                continue;
            addWalkConnection(previousPointIndex, pointIndex);
            previousPointIndex = pointIndex;
        }
        addWalkConnection(previousPointIndex, nodePointIndex);
        ++walkedCones;
    }

    std::cerr << "Hold singular lines walked " << walkedCones << " of " << starvedCones
              << " starved cone(s), added " << addedConnections << " connection(s)" << std::endl;
}

bool QuadExtractor::testPointInTriangle(const std::vector<Vector3>& points,
    const std::vector<size_t>& triangle,
    const std::vector<size_t>& testPoints)
{
    Vector3 triangleNormal = Vector3::normal(points[triangle[0]],
        points[triangle[1]], points[triangle[2]]);
    std::vector<Vector3> pointsIn3d;
    for (const auto& it : triangle)
        pointsIn3d.push_back(points[it]);
    for (const auto& it : testPoints)
        pointsIn3d.push_back(points[it]);
    std::vector<Vector2> pointsIn2d;
    Vector3 origin = (points[triangle[0]] + points[triangle[1]] + points[triangle[2]]) / 3;
    Vector3 axis = (points[triangle[0]] - origin).normalized();
    Vector3::project(pointsIn3d, &pointsIn2d, triangleNormal, axis, origin);
    const Vector2& a = pointsIn2d[0];
    const Vector2& b = pointsIn2d[1];
    const Vector2& c = pointsIn2d[2];
    for (size_t i = 3; i < pointsIn2d.size(); ++i) {
        if (Vector2::isInTriangle(a, b, c, pointsIn2d[i]))
            return true;
    }
    return false;
}

void QuadExtractor::rebuildHalfEdges()
{
    m_halfEdges.clear();
    for (const auto& it : m_remeshedPolygons) {
        for (size_t i = 0; i < it.size(); ++i) {
            size_t j = (i + 1) % it.size();
            m_halfEdges.insert({ it[i], it[j] });
        }
    }
}

void QuadExtractor::repairTopology()
{
    bool changed = false;
    if (removeIsolatedFaces())
        changed = true;
    while (removeNonManifoldFaces()) {
        changed = true;
        removeIsolatedFaces();
    }

    if (changed) {
        rebuildHalfEdges();
        fixHoles();
    }
}

void QuadExtractor::fillHoles(std::vector<Vector3>* vertices,
    std::vector<std::vector<size_t>>* polygons,
    const Boundary* inputBoundary)
{
    QuadExtractor extractor(nullptr, nullptr, nullptr);
    extractor.m_remeshedVertices = std::move(*vertices);
    extractor.m_remeshedPolygons = std::move(*polygons);
    extractor.m_inputBoundary = inputBoundary;
    extractor.rebuildHalfEdges();
    extractor.fixHoles();
    *vertices = std::move(extractor.m_remeshedVertices);
    *polygons = std::move(extractor.m_remeshedPolygons);
}

void QuadExtractor::repairSurface(std::vector<Vector3>* vertices,
    std::vector<std::vector<size_t>>* polygons,
    const Boundary* inputBoundary)
{
    QuadExtractor extractor(nullptr, nullptr, nullptr);
    extractor.m_remeshedVertices = std::move(*vertices);
    extractor.m_remeshedPolygons = std::move(*polygons);
    extractor.m_inputBoundary = inputBoundary;
    extractor.rebuildHalfEdges();
    extractor.fixHoles();
    extractor.repairTopology();
    *vertices = std::move(extractor.m_remeshedVertices);
    *polygons = std::move(extractor.m_remeshedPolygons);
}

QuadExtractor::Boundary QuadExtractor::findBoundary(const std::vector<Vector3>& vertices,
    const std::vector<std::vector<size_t>>& triangles)
{
    std::vector<std::pair<size_t, size_t>> edges;
    edges.reserve(triangles.size() * 3);
    for (const auto& triangle : triangles) {
        for (size_t i = 0; i < triangle.size(); ++i) {
            const size_t a = triangle[i];
            const size_t b = triangle[(i + 1) % triangle.size()];
            edges.push_back({ std::min(a, b), std::max(a, b) });
        }
    }
    std::sort(edges.begin(), edges.end());

    std::vector<std::pair<size_t, size_t>> boundaryEdges;
    for (size_t begin = 0; begin < edges.size();) {
        size_t end = begin + 1;
        while (end < edges.size() && edges[end] == edges[begin])
            ++end;
        if (1 == end - begin)
            boundaryEdges.push_back(edges[begin]);
        begin = end;
    }
    Boundary boundary;
    if (boundaryEdges.empty())
        return boundary;

    // Boundary vertices are renumbered from 0 so the boundary carries its own
    // positions.
    const size_t none = std::numeric_limits<size_t>::max();
    std::vector<size_t> boundaryIndex(vertices.size(), none);
    const auto boundaryVertex = [&](size_t vertex) {
        if (none == boundaryIndex[vertex]) {
            boundaryIndex[vertex] = boundary.vertices.size();
            boundary.vertices.push_back(vertices[vertex]);
        }
        return boundaryIndex[vertex];
    };
    for (const auto& edge : boundaryEdges)
        boundary.edges.push_back({ boundaryVertex(edge.first), boundaryVertex(edge.second) });

    std::vector<size_t> parents(boundary.vertices.size());
    for (size_t i = 0; i < parents.size(); ++i)
        parents[i] = i;
    const auto findRoot = [&](size_t vertex) {
        while (parents[vertex] != vertex) {
            parents[vertex] = parents[parents[vertex]];
            vertex = parents[vertex];
        }
        return vertex;
    };
    for (const auto& edge : boundary.edges) {
        const size_t first = findRoot(edge.first);
        const size_t second = findRoot(edge.second);
        if (first != second)
            parents[std::max(first, second)] = std::min(first, second);
    }
    std::vector<size_t> rootToLoop(parents.size(), none);
    for (size_t vertex = 0; vertex < parents.size(); ++vertex) {
        const size_t root = findRoot(vertex);
        if (none == rootToLoop[root]) {
            rootToLoop[root] = boundary.loopVertices.size();
            boundary.loopVertices.emplace_back();
        }
        boundary.loopVertices[rootToLoop[root]].push_back(vertex);
    }
    boundary.edgeLoops.reserve(boundary.edges.size());
    for (const auto& edge : boundary.edges)
        boundary.edgeLoops.push_back(rootToLoop[findRoot(edge.first)]);
    return boundary;
}

namespace {

    double distanceToSegment(const Vector3& point, const Vector3& from, const Vector3& to)
    {
        const Vector3 direction = to - from;
        const double lengthSquared = direction.lengthSquared();
        double t = lengthSquared > 0.0 ? Vector3::dotProduct(point - from, direction) / lengthSquared : 0.0;
        t = std::max(0.0, std::min(1.0, t));
        return (point - (from + direction * t)).length();
    }

    // Whether an output boundary loop runs along one loop of the input
    // boundary, i.e. is the input's own boundary and not a hole left by the
    // extraction: every loop vertex lies within `tolerance` of that boundary
    // loop and every vertex of that boundary loop lies within `tolerance` of
    // the output loop (a two-sided Hausdorff test).  A hole next to the
    // boundary fails the second half, since the rest of the boundary loop is
    // far from it.
    bool followsBoundary(const std::vector<Vector3>& loop,
        const QuadExtractor::Boundary& boundary,
        double tolerance)
    {
        if (loop.empty() || boundary.edges.empty())
            return false;
        Vector3 lower = loop[0];
        Vector3 upper = loop[0];
        for (const auto& position : loop) {
            for (size_t axis = 0; axis < 3; ++axis) {
                lower[axis] = std::min(lower[axis], position[axis] - tolerance);
                upper[axis] = std::max(upper[axis], position[axis] + tolerance);
            }
        }
        const auto insideBox = [&](const Vector3& position) {
            for (size_t axis = 0; axis < 3; ++axis) {
                if (position[axis] < lower[axis] || position[axis] > upper[axis])
                    return false;
            }
            return true;
        };

        std::vector<size_t> nearbyEdges;
        for (size_t i = 0; i < boundary.edges.size(); ++i) {
            if (insideBox(boundary.vertices[boundary.edges[i].first]) || insideBox(boundary.vertices[boundary.edges[i].second]))
                nearbyEdges.push_back(i);
        }

        size_t boundaryLoop = boundary.loopVertices.size();
        for (const auto& position : loop) {
            double nearestDistance = std::numeric_limits<double>::max();
            size_t nearestLoop = boundary.loopVertices.size();
            for (const size_t i : nearbyEdges) {
                const double distance = distanceToSegment(position,
                    boundary.vertices[boundary.edges[i].first], boundary.vertices[boundary.edges[i].second]);
                if (distance < nearestDistance) {
                    nearestDistance = distance;
                    nearestLoop = boundary.edgeLoops[i];
                }
            }
            if (nearestDistance > tolerance)
                return false;
            if (boundaryLoop == boundary.loopVertices.size())
                boundaryLoop = nearestLoop;
            else if (boundaryLoop != nearestLoop)
                return false;
        }

        for (const size_t vertex : boundary.loopVertices[boundaryLoop]) {
            const Vector3& position = boundary.vertices[vertex];
            if (!insideBox(position))
                return false;
            double nearestDistance = std::numeric_limits<double>::max();
            for (size_t i = 0; i < loop.size(); ++i)
                nearestDistance = std::min(nearestDistance, distanceToSegment(position, loop[i], loop[(i + 1) % loop.size()]));
            if (nearestDistance > tolerance)
                return false;
        }
        return true;
    }

}

void QuadExtractor::fixHoles()
{
    std::vector<std::vector<size_t>> loops;
    searchBoundaries(m_halfEdges, &loops);
    for (auto& loop : loops) {
        if (loop.size() > 65) {
            std::cerr << "Ignore long hole at length:" << loop.size() << std::endl;
            continue;
        }

        // An open input keeps its boundary.  The extraction drops the cells that
        // the boundary cuts, and sometimes a few next to them, so the output loop
        // runs up to a few cells inside the input's.  kTolerance is in units of
        // the loop's mean edge length.  Measured on the baseline corpus at 2k and
        // 10k quads: real boundaries are within 2.5 of the input's, holes left
        // by the extraction at least 3.8 away.
        if (nullptr != m_inputBoundary && !m_inputBoundary->edges.empty()) {
            std::vector<Vector3> positions;
            positions.reserve(loop.size());
            double perimeter = 0.0;
            for (size_t i = 0; i < loop.size(); ++i) {
                positions.push_back(m_remeshedVertices[loop[i]]);
                perimeter += (m_remeshedVertices[loop[(i + 1) % loop.size()]] - m_remeshedVertices[loop[i]]).length();
            }
            const double kTolerance = 3.0;
            if (followsBoundary(positions, *m_inputBoundary, kTolerance * perimeter / loop.size())) {
                std::cerr << "Keep input boundary at length:" << loop.size() << std::endl;
                continue;
            }
        }

        std::cerr << "Fixing hole at length:" << loop.size() << "..." << std::endl;
        // The second pass only takes over a hole the scored pass left open:
        // run on a closed one it would add the closing face again.
        if (fixHoleWithQuads(loop, true))
            continue;
        if (loop.size() >= 4 && fixHoleWithQuads(loop, false))
            continue;
        fixHoleAroundCenter(loop);
    }
}

void QuadExtractor::fixHoleAroundCenter(const std::vector<size_t>& hole)
{
    std::cerr << "Fixing hole around its center at length:" << hole.size() << std::endl;
    Vector3 center;
    for (const auto& v : hole)
        center += m_remeshedVertices[v];
    center /= hole.size();
    const size_t centerIndex = m_remeshedVertices.size();
    m_remeshedVertices.push_back(center);
    auto addFace = [&](std::vector<size_t> face) {
        for (size_t i = 0; i < face.size(); ++i)
            m_halfEdges.insert({ face[i], face[(i + 1) % face.size()] });
        m_remeshedPolygons.push_back(std::move(face));
    };
    // The loop runs along the existing faces' half-edges, so the new faces
    // take it backwards, as fixHoleWithQuads() does.
    const size_t n = hole.size();
    for (size_t i = 0; i + 1 < n; i += 2)
        addFace({ centerIndex, hole[(i + 2) % n], hole[i + 1], hole[i] });
    if (1 == n % 2)
        addFace({ centerIndex, hole[0], hole[n - 1] });
}

bool QuadExtractor::fixHoleWithQuads(std::vector<size_t>& hole, bool checkScore)
{
    auto recordHalfEdgesOfLastPolygon = [&]() {
        const auto& it = m_remeshedPolygons[m_remeshedPolygons.size() - 1];
        for (size_t i = 0; i < it.size(); ++i) {
            size_t j = (i + 1) % it.size();
            m_halfEdges.insert({ it[i], it[j] });
        }
    };

    for (;;) {
        if (hole.size() <= 2) {
            std::cerr << "fixHoleWithQuads cancel on edge length:" << hole.size() << std::endl;
            return false;
        }

        if (3 == hole.size()) {
            m_remeshedPolygons.push_back({ (size_t)hole[2], (size_t)hole[1], (size_t)hole[0] });
            recordHalfEdgesOfLastPolygon();
            return true;
        }

        if (4 == hole.size()) {
            m_remeshedPolygons.push_back({ (size_t)hole[3], (size_t)hole[2], (size_t)hole[1], (size_t)hole[0] });
            recordHalfEdgesOfLastPolygon();
            return true;
        }

        std::vector<std::pair<int, double>> edgeScores;
        edgeScores.reserve(hole.size());
        for (int i = 0; i < hole.size(); ++i) {
            int h = (i + hole.size() - 1) % hole.size();
            int j = (i + 1) % hole.size();
            int k = (j + 1) % hole.size();
            auto left = (m_remeshedVertices[hole[h]] - m_remeshedVertices[hole[i]]).normalized();
            auto right = (m_remeshedVertices[hole[k]] - m_remeshedVertices[hole[j]]).normalized();
            edgeScores.push_back({ i, Vector3::dotProduct(left, right) });
        }
        std::sort(edgeScores.begin(), edgeScores.end(), [](const std::pair<int, double>& first, const std::pair<int, double>& second) {
            return first.second < second.second;
        });
        bool holeChanged = false;
        for (int edgeIndex = edgeScores.size() - 1; edgeIndex >= 0; --edgeIndex) {
            const auto& score = edgeScores[edgeIndex];
            if (checkScore) {
                if (score.second <= 0) {
                    std::cerr << "fixHoleWithQuads failed, highest score(dot):" << score.second << std::endl;
                    return false;
                }
            }
            int i = score.first;
            int h = (i + hole.size() - 1) % hole.size();
            int j = (i + 1) % hole.size();
            int k = (j + 1) % hole.size();
            std::vector<size_t> candidate = { (size_t)hole[k], (size_t)hole[j], (size_t)hole[i], (size_t)hole[h] };
            if (m_halfEdges.end() != m_halfEdges.find({ candidate[0], candidate[1] }) || m_halfEdges.end() != m_halfEdges.find({ candidate[1], candidate[2] }) || m_halfEdges.end() != m_halfEdges.find({ candidate[2], candidate[3] }) || m_halfEdges.end() != m_halfEdges.find({ candidate[3], candidate[0] })) {
                std::cerr << "fixHoleWithQuads ignore score:" << score.second << " because conflicts with existed quads" << std::endl;
                continue;
            }
            std::vector<size_t> remainPoints;
            for (int w = 0; w < hole.size(); ++w) {
                if (w == i || w == j || w == h || w == k)
                    continue;
                remainPoints.push_back(hole[w]);
            }
            if (testPointInTriangle(m_remeshedVertices, { candidate[0], candidate[1], candidate[2] }, remainPoints) || testPointInTriangle(m_remeshedVertices, { candidate[2], candidate[3], candidate[0] }, remainPoints)) {
                std::cerr << "fixHoleWithQuads ignore score:" << score.second << " because other point in the same loop fall into quad plane" << std::endl;
                continue;
            }
            m_remeshedPolygons.push_back(candidate);
            recordHalfEdgesOfLastPolygon();

            std::vector<size_t> newHole;
            for (int w = 0; w < hole.size(); ++w) {
                if (w == i || w == j)
                    continue;
                newHole.push_back(hole[w]);
            }
            hole = newHole;
            holeChanged = true;
            break;
        }
        if (!holeChanged)
            break;
    }
    return false;
}

void QuadExtractor::searchBoundaries(const std::set<std::pair<size_t, size_t>>& halfEdges,
    std::vector<std::vector<size_t>>* loops)
{
    std::cerr << "Searching boundaries..." << std::endl;

    std::unordered_map<size_t, std::unordered_set<size_t>> nextMap;
    for (const auto& it : halfEdges) {
        if (halfEdges.end() != halfEdges.find({ it.second, it.first }))
            continue;
        nextMap[it.first].insert(it.second);
    }

    while (!nextMap.empty()) {
        auto it = nextMap.begin();
        std::vector<size_t> loop;
        size_t startVertex = it->first;
        bool validate = false;
        std::cerr << "Searching loop from:" << startVertex << std::endl;
        while (it != nextMap.end()) {
            if (startVertex == it->first && loop.size() >= 3) {
                std::cerr << "Found valid loop, size:" << loop.size() << std::endl;
                validate = true;
                break;
            }
            std::cerr << "Loop add vertex:" << it->first << std::endl;
            loop.push_back(it->first);
            if (it->second.size() != 1) {
                std::cerr << "Break loop, because of next size:" << it->second.size() << std::endl;
                break;
            }
            it = nextMap.find(*it->second.begin());
        }
        for (const auto& v : loop)
            nextMap.erase(v);
        if (validate)
            loops->push_back(loop);
    }

    std::cerr << "Searching boundaries done" << std::endl;
}

bool QuadExtractor::removeIsolatedFaces()
{
    std::vector<std::vector<std::vector<size_t>>> quadsIslands;
    MeshSeparator::splitToIslands(m_remeshedPolygons, quadsIslands);
    if (quadsIslands.empty())
        return false;
    // Only crumbs go: a folded map leaves pieces of 1-7 faces (measured on the
    // corpus and sculpt sets), while a thin part the extraction cut off its
    // island is a real piece of the model (sword vines at 2k: pieces of 40-623
    // faces were dropped when only the largest piece was kept).  The largest
    // piece always stays.
    const size_t minimumKeptFaces = 16;
    const auto largest = std::max_element(quadsIslands.begin(), quadsIslands.end(), [&](const std::vector<std::vector<size_t>>& first, const std::vector<std::vector<size_t>>& second) {
        return first.size() < second.size();
    });
    std::vector<std::vector<size_t>> kept;
    for (auto it = quadsIslands.begin(); it != quadsIslands.end(); ++it) {
        if (it != largest && it->size() < minimumKeptFaces)
            continue;
        kept.insert(kept.end(), std::make_move_iterator(it->begin()), std::make_move_iterator(it->end()));
    }
    m_remeshedPolygons = std::move(kept);
    return true;
}

std::unordered_set<size_t> QuadExtractor::findPinchedVertices(const std::vector<std::vector<size_t>>& polygons)
{
    // Corner c of a face is where it passes through a vertex.  Two corners at
    // the same vertex lie in the same fan when their faces share an edge there:
    // the edge from the vertex to the previous corner of one face is the edge
    // to the next corner of the other, in the opposite direction.
    std::vector<size_t> cornerOffsets(polygons.size() + 1, 0);
    for (size_t f = 0; f < polygons.size(); ++f)
        cornerOffsets[f + 1] = cornerOffsets[f] + polygons[f].size();
    // Half edge -> corner, sorted; a half edge used twice keeps its last
    // corner, as a map written in this order would
    std::vector<std::pair<std::pair<size_t, size_t>, size_t>> cornerOfHalfEdge;
    cornerOfHalfEdge.reserve(cornerOffsets.back());
    for (size_t f = 0; f < polygons.size(); ++f) {
        const auto& face = polygons[f];
        for (size_t i = 0; i < face.size(); ++i)
            cornerOfHalfEdge.push_back({ { face[i], face[(i + 1) % face.size()] }, cornerOffsets[f] + i });
    }
    std::sort(cornerOfHalfEdge.begin(), cornerOfHalfEdge.end());
    const auto findCorner = [&](size_t from, size_t to) {
        const std::pair<size_t, size_t> key(from, to);
        auto it = std::upper_bound(cornerOfHalfEdge.begin(), cornerOfHalfEdge.end(), key,
            [](const std::pair<size_t, size_t>& value, const std::pair<std::pair<size_t, size_t>, size_t>& entry) {
                return value < entry.first;
            });
        if (it == cornerOfHalfEdge.begin() || (it - 1)->first != key)
            return std::numeric_limits<size_t>::max();
        return (it - 1)->second;
    };
    std::vector<size_t> parents(cornerOffsets.back());
    for (size_t c = 0; c < parents.size(); ++c)
        parents[c] = c;
    const auto findRoot = [&](size_t corner) {
        while (parents[corner] != corner) {
            parents[corner] = parents[parents[corner]];
            corner = parents[corner];
        }
        return corner;
    };
    for (size_t f = 0; f < polygons.size(); ++f) {
        const auto& face = polygons[f];
        for (size_t i = 0; i < face.size(); ++i) {
            const size_t previous = face[(i + face.size() - 1) % face.size()];
            const size_t twin = findCorner(face[i], previous);
            if (std::numeric_limits<size_t>::max() == twin)
                continue;
            const size_t first = findRoot(cornerOffsets[f] + i);
            const size_t second = findRoot(twin);
            if (first != second)
                parents[std::max(first, second)] = std::min(first, second);
        }
    }
    size_t vertexCount = 0;
    for (const auto& face : polygons)
        for (const auto v : face)
            vertexCount = std::max(vertexCount, v + 1);
    const size_t noFan = std::numeric_limits<size_t>::max();
    std::vector<size_t> fanOfVertex(vertexCount, noFan);
    std::unordered_set<size_t> pinchedVertices;
    for (size_t f = 0; f < polygons.size(); ++f) {
        const auto& face = polygons[f];
        for (size_t i = 0; i < face.size(); ++i) {
            const size_t fan = findRoot(cornerOffsets[f] + i);
            if (noFan == fanOfVertex[face[i]])
                fanOfVertex[face[i]] = fan;
            else if (fanOfVertex[face[i]] != fan)
                pinchedVertices.insert(face[i]);
        }
    }
    return pinchedVertices;
}

bool QuadExtractor::removeNonManifoldFaces()
{
    bool changed = false;
    // Every half edge once, sorted; one without its twin is open
    std::vector<std::pair<size_t, size_t>> halfEdges;
    size_t vertexCount = 0;
    for (const auto& face : m_remeshedPolygons) {
        for (size_t i = 0; i < face.size(); ++i) {
            halfEdges.push_back({ face[i], face[(i + 1) % face.size()] });
            vertexCount = std::max(vertexCount, face[i] + 1);
        }
    }
    std::sort(halfEdges.begin(), halfEdges.end());
    halfEdges.erase(std::unique(halfEdges.begin(), halfEdges.end()), halfEdges.end());
    std::vector<size_t> openBoundaryCounts(vertexCount, 0);
    for (const auto& it : halfEdges) {
        if (std::binary_search(halfEdges.begin(), halfEdges.end(), std::make_pair(it.second, it.first)))
            continue;
        openBoundaryCounts[it.first]++;
        openBoundaryCounts[it.second]++;
    }
    const std::unordered_set<size_t> pinchedVertices = findPinchedVertices(m_remeshedPolygons);
    std::vector<std::vector<size_t>> manifoldFaces;
    for (const auto& it : m_remeshedPolygons) {
        bool isNonManifold = false;
        for (size_t i = 0; i < it.size(); ++i) {
            if (pinchedVertices.end() != pinchedVertices.find(it[i])) {
                isNonManifold = true;
                break;
            }
            if (openBoundaryCounts[it[i]] > 2) {
                isNonManifold = true;
                break;
            }
        }
        if (isNonManifold) {
            changed = true;
            continue;
        }
        manifoldFaces.push_back(it);
    }
    m_remeshedPolygons = std::move(manifoldFaces);
    return changed;
}

struct QuadExtractor::TargetTree {
    std::vector<AxisAlignedBoudingBox> boxes;
    std::unique_ptr<AxisAlignedBoudingBoxTree> tree;
};

std::vector<size_t> QuadExtractor::pinnedVertices() const
{
    std::vector<size_t> pinned;
    if (nullptr == m_featureEdges || m_featureEdges->empty() || nullptr == m_vertices)
        return pinned;
    const double meanLength = featureEdgeLength(*m_featureEdges, *m_vertices) / m_featureEdges->size();
    const std::vector<char> on = pointsOnFeatureEdges(m_remeshedVertices, *m_featureEdges, *m_vertices,
        FeatureEdgeSet::Hard, kPinnedToleranceOfEdge * meanLength);
    for (size_t v = 0; v < on.size(); ++v) {
        if (on[v])
            pinned.push_back(v);
    }
    return pinned;
}

std::vector<char> QuadExtractor::conicalTipVertices() const
{
    std::vector<char> tips(m_remeshedVertices.size(), 0);
    if (nullptr == m_conicalTips || m_conicalTips->empty())
        return tips;
    double totalEdgeLength = 0.0;
    size_t edgeCount = 0;
    for (const auto& face : m_remeshedPolygons)
        for (size_t i = 0; i < face.size(); ++i) {
            totalEdgeLength += (m_remeshedVertices[face[i]] - m_remeshedVertices[face[(i + 1) % face.size()]]).length();
            ++edgeCount;
        }
    if (0 == edgeCount)
        return tips;
    // The extraction puts the tip's vertex on it up to rounding, while its
    // neighbours are about a quad edge away.
    const double tolerance = 0.01 * totalEdgeLength / (double)edgeCount;
    for (const Vector3& tip : *m_conicalTips) {
        size_t nearest = m_remeshedVertices.size();
        double nearestDistance = tolerance;
        for (size_t v = 0; v < m_remeshedVertices.size(); ++v) {
            const double distance = (m_remeshedVertices[v] - tip).length();
            if (distance <= nearestDistance) {
                nearest = v;
                nearestDistance = distance;
            }
        }
        if (nearest < tips.size())
            tips[nearest] = 1;
    }
    return tips;
}

void QuadExtractor::smoothAndProject(size_t iterations,
    const std::vector<char>* movableVertices)
{
    if (0 == iterations
        || m_remeshedVertices.empty()
        || m_remeshedPolygons.empty()
        || nullptr == m_vertices
        || nullptr == m_triangles
        || m_triangles->empty())
        return;

    const size_t vertexCount = m_remeshedVertices.size();
    // Every edge once per use, sorted: runs of one are border edges, and the
    // average length below sums the edges in this order
    std::vector<std::pair<size_t, size_t>> edgeUses;
    for (const auto& face : m_remeshedPolygons) {
        for (size_t i = 0; i < face.size(); ++i) {
            size_t j = (i + 1) % face.size();
            if (face[i] >= vertexCount || face[j] >= vertexCount)
                continue;
            edgeUses.push_back({ std::min(face[i], face[j]), std::max(face[i], face[j]) });
        }
    }
    std::sort(edgeUses.begin(), edgeUses.end());
    std::vector<char> locked(vertexCount, 0);
    if (nullptr != movableVertices) {
        for (size_t i = 0; i < vertexCount; ++i)
            locked[i] = i >= movableVertices->size() || !(*movableVertices)[i];
    }
    std::vector<std::pair<size_t, size_t>> edges;
    edges.reserve(edgeUses.size() / 2 + 1);
    for (size_t k = 0; k < edgeUses.size();) {
        size_t end = k;
        while (end < edgeUses.size() && edgeUses[end] == edgeUses[k])
            ++end;
        if (1 == end - k) {
            locked[edgeUses[k].first] = 1;
            locked[edgeUses[k].second] = 1;
        }
        edges.push_back(edgeUses[k]);
        k = end;
    }
    std::vector<std::pair<size_t, size_t>>().swap(edgeUses);
    for (size_t v : pinnedVertices())
        locked[v] = 1;
    {
        // A conical tip stays where the extraction put it (TODO 2.23).
        const std::vector<char> tips = conicalTipVertices();
        for (size_t v = 0; v < locked.size(); ++v)
            if (tips[v])
                locked[v] = 1;
    }

    // Neighbours of the points that move only. Each set gets its insertions in
    // the same order as when every point had one, so it lists them in the
    // same order and the averages below add up in the same order.
    std::vector<std::unordered_set<size_t>> neighbors(vertexCount);
    for (const auto& face : m_remeshedPolygons) {
        for (size_t i = 0; i < face.size(); ++i) {
            size_t j = (i + 1) % face.size();
            if (face[i] >= vertexCount || face[j] >= vertexCount)
                continue;
            if (!locked[face[i]])
                neighbors[face[i]].insert(face[j]);
            if (!locked[face[j]])
                neighbors[face[j]].insert(face[i]);
        }
    }
    std::vector<size_t> moving;
    for (size_t i = 0; i < vertexCount; ++i) {
        if (!locked[i] && !neighbors[i].empty())
            moving.push_back(i);
    }
    if (moving.empty())
        return;

    if (!m_targetTree) {
        m_targetTree = std::make_shared<TargetTree>();
        std::vector<::Vector3> targetVertices;
        targetVertices.reserve(m_vertices->size());
        for (const auto& it : *m_vertices)
            targetVertices.push_back(::Vector3(it.x(), it.y(), it.z()));
        auto& triangleBoxes = m_targetTree->boxes;
        triangleBoxes.resize(m_triangles->size());
        std::vector<size_t> triangleIndices(m_triangles->size());
        AxisAlignedBoudingBox groupBox;
        for (size_t i = 0; i < m_triangles->size(); ++i) {
            const auto& triangle = (*m_triangles)[i];
            for (size_t k = 0; k < 3; ++k) {
                triangleBoxes[i].update(targetVertices[triangle[k]]);
                groupBox.update(targetVertices[triangle[k]]);
            }
            triangleBoxes[i].updateCenter();
            triangleIndices[i] = i;
        }
        groupBox.updateCenter();
        m_targetTree->tree.reset(new AxisAlignedBoudingBoxTree(&triangleBoxes, triangleIndices, groupBox));
    }
    AxisAlignedBoudingBoxTree& tree = *m_targetTree->tree;

    // Average quad edge length drives the initial search radius
    double totalEdgeLength = 0.0;
    size_t edgeNum = 0;
    for (const auto& it : edges) {
        totalEdgeLength += (m_remeshedVertices[it.first] - m_remeshedVertices[it.second]).length();
        ++edgeNum;
    }
    if (0 == edgeNum)
        return;
    const double averageEdgeLength = totalEdgeLength / edgeNum;
    if (averageEdgeLength <= 0.0)
        return;

    auto projectToTargetMesh = [&](const Vector3& position, Vector3* projected, size_t* hitTriangle = nullptr) {
        // One list per thread, reused across queries
        static thread_local std::vector<size_t> candidates;
        for (double radius = averageEdgeLength; radius <= averageEdgeLength * 8.0; radius *= 2.0) {
            AxisAlignedBoudingBox queryBox;
            queryBox.update(::Vector3(position.x() - radius, position.y() - radius, position.z() - radius));
            queryBox.update(::Vector3(position.x() + radius, position.y() + radius, position.z() + radius));
            candidates.clear();
            queryTreeWithBox(tree, tree.root(), queryBox, &candidates);
            double minDistance2 = std::numeric_limits<double>::max();
            for (const auto triangleIndex : candidates) {
                const auto& triangle = (*m_triangles)[triangleIndex];
                const auto candidate = closestPointOnTriangle(position,
                    (*m_vertices)[triangle[0]],
                    (*m_vertices)[triangle[1]],
                    (*m_vertices)[triangle[2]]);
                double distance2 = (candidate - position).lengthSquared();
                if (distance2 < minDistance2) {
                    minDistance2 = distance2;
                    *projected = candidate;
                    if (nullptr != hitTriangle)
                        *hitTriangle = triangleIndex;
                }
            }
            if (minDistance2 < std::numeric_limits<double>::max())
                return true;
        }
        return false;
    };

    // Vertices on T's sharp edges (TODO 2.8). The smoothing below pulled them
    // towards their neighbours on both sides and the projection put them back
    // on T's faces, not its creases, which rounded every crease T kept off by
    // up to a quad (box isolines on creases 0.99, extracted quads 0.41,
    // research/crease-preservation-2026-10-26.md section 5). A vertex within
    // a small tolerance of a sharp edge of T is a crease vertex; an output
    // edge between two crease vertices whose midpoint is on a sharp edge too
    // is a crease edge. A crease vertex with exactly two crease edges slides
    // along the crease: its Laplace step uses only those two neighbours and it
    // is projected onto the nearest sharp edge. A vertex on a chain end or a
    // corner where creases meet stays where it is.
    std::vector<std::pair<size_t, size_t>> creaseNeighbors;
    std::vector<AxisAlignedBoudingBox> segmentBoxes;
    std::unique_ptr<AxisAlignedBoudingBoxTree> segmentTree;
    const double creaseTolerance = 0.02 * averageEdgeLength;
    // Sharp edges whose boxes meet the cube of half side radius at position
    const auto segmentsNear = [&](const Vector3& position, double radius, std::vector<size_t>* segments) {
        AxisAlignedBoudingBox queryBox;
        queryBox.update(::Vector3(position.x() - radius, position.y() - radius, position.z() - radius));
        queryBox.update(::Vector3(position.x() + radius, position.y() + radius, position.z() + radius));
        segments->clear();
        queryTreeWithBox(*segmentTree, segmentTree->root(), queryBox, segments);
    };
    const auto nearestOnSegments = [&](const Vector3& position, double radius, Vector3* nearest) {
        static thread_local std::vector<size_t> segments;
        segmentsNear(position, radius, &segments);
        double minDistance2 = std::numeric_limits<double>::max();
        for (const auto segment : segments) {
            const auto& edge = m_featureEdges->edges[segment];
            const Vector3& a = (*m_vertices)[edge.first];
            const Vector3& b = (*m_vertices)[edge.second];
            const Vector3 ab = b - a;
            const double length2 = ab.lengthSquared();
            double t = length2 > 0.0 ? Vector3::dotProduct(position - a, ab) / length2 : 0.0;
            t = std::max(0.0, std::min(1.0, t));
            const Vector3 candidate = a + ab * t;
            const double distance2 = (candidate - position).lengthSquared();
            if (distance2 < minDistance2) {
                minDistance2 = distance2;
                *nearest = candidate;
            }
        }
        return minDistance2 <= radius * radius;
    };
    // Only the full pass slides; the local passes after the clean-up (a
    // patch of movable vertices) smooth as before.
    if (m_slideCreases && nullptr == movableVertices && nullptr != m_featureEdges && !m_featureEdges->empty()) {
        segmentBoxes.resize(m_featureEdges->size());
        std::vector<size_t> segmentIndices(m_featureEdges->size());
        AxisAlignedBoudingBox segmentGroupBox;
        for (size_t e = 0; e < m_featureEdges->size(); ++e) {
            for (const auto v : { m_featureEdges->edges[e].first, m_featureEdges->edges[e].second }) {
                const Vector3& position = (*m_vertices)[v];
                const ::Vector3 corner(position.x(), position.y(), position.z());
                segmentBoxes[e].update(corner);
                segmentGroupBox.update(corner);
            }
            segmentBoxes[e].updateCenter();
            segmentIndices[e] = e;
        }
        segmentGroupBox.updateCenter();
        segmentTree.reset(new AxisAlignedBoudingBoxTree(&segmentBoxes, segmentIndices, segmentGroupBox));
        std::vector<char> onCrease(m_remeshedVertices.size(), 0);
        for (size_t i = 0; i < m_remeshedVertices.size(); ++i) {
            Vector3 nearest;
            onCrease[i] = nearestOnSegments(m_remeshedVertices[i], creaseTolerance, &nearest) ? 1 : 0;
        }
        // Chain corners and ends of T's set (feature valence other than 2)
        // stay where they are; a crease vertex elsewhere without exactly two
        // crease edges (the quads cut across the crease) is smoothed like
        // any other vertex.
        std::unordered_map<size_t, size_t> featureValence;
        for (const auto& edge : m_featureEdges->edges) {
            ++featureValence[edge.first];
            ++featureValence[edge.second];
        }
        const auto isChainCorner = [&](const Vector3& position) {
            const double radius = creaseTolerance;
            std::vector<size_t> segments;
            segmentsNear(position, radius, &segments);
            for (const auto segment : segments) {
                for (const auto v : { m_featureEdges->edges[segment].first, m_featureEdges->edges[segment].second }) {
                    if (2 != featureValence[v] && ((*m_vertices)[v] - position).lengthSquared() <= radius * radius)
                        return true;
                }
            }
            return false;
        };
        creaseNeighbors.assign(m_remeshedVertices.size(),
            std::make_pair(std::numeric_limits<size_t>::max(), std::numeric_limits<size_t>::max()));
        for (size_t i = 0; i < m_remeshedVertices.size(); ++i) {
            if (!onCrease[i] || locked[i] || neighbors[i].empty())
                continue;
            std::vector<size_t> along;
            for (const auto& j : neighbors[i]) {
                if (!onCrease[j])
                    continue;
                Vector3 nearest;
                // A chord of a curved crease (a cylinder's rim) has its
                // midpoint off the crease by its sagitta, L^2 / 8R; 0.15 of
                // its length allows a radius down to about one edge, while an
                // edge that crosses the crease is off by about half its length.
                const double chord = (m_remeshedVertices[i] - m_remeshedVertices[j]).length();
                if (nearestOnSegments((m_remeshedVertices[i] + m_remeshedVertices[j]) * 0.5,
                        std::max(creaseTolerance, 0.15 * chord), &nearest))
                    along.push_back(j);
            }
            // A chain corner's "neighbours" are itself: its step is zero
            if (isChainCorner(m_remeshedVertices[i]))
                creaseNeighbors[i] = std::make_pair(i, i);
            else if (2 == along.size())
                creaseNeighbors[i] = std::make_pair(along[0], along[1]);
            else
                continue;
            ++m_slidingVertexCount;
        }
    }
    const auto onCreaseChain = [&](size_t i) {
        return !creaseNeighbors.empty() && creaseNeighbors[i].first != std::numeric_limits<size_t>::max();
    };

    // Both passes below already read one buffer and write another, and the
    // projection only reads the bounding box tree, so each vertex is independent
    // and the parallel result is the same as the serial one.
    const double smoothFactor = 0.5;
    // Tangential smoothing: each step loses its part along the vertex normal
    // (the sum of its faces' area vectors at the start of the round), so a
    // vertex slides over the surface instead of cutting the corner of a ridge
    // or crease, which the projection onto T only partly brings back.
    // PROBE (adaptive smoothing, 2026-12-08, not for merge): AR_PROBE_ADAPT=1 uses the
    // Laplacian step unless its projection lands on a face of T turned away from the
    // vertex normal (dot < AR_PROBE_ADAPT_COS, default 0): the step crossed a thin part
    // or a gap and snapped to the other side. Such a vertex takes the tangential step
    // from then on. AR_PROBE_ADAPT=2 also switches its quad neighbours (one ring, once).
    const char* adaptEnv = getenv("AR_PROBE_ADAPT");
    const int adaptMode = (!m_tangentialSmoothing && adaptEnv) ? atoi(adaptEnv) : 0;
    const char* adaptCosEnv = getenv("AR_PROBE_ADAPT_COS");
    const double adaptCos = adaptCosEnv ? atof(adaptCosEnv) : 0.0;
    const bool needNormals = m_tangentialSmoothing || adaptMode > 0;
    std::vector<char> useTangential(adaptMode > 0 ? vertexCount : 0, 0);
    std::vector<Vector3> tangentialCandidates(adaptMode > 0 ? vertexCount : 0);
    std::vector<std::vector<size_t>> vertexPolygons;
    std::vector<Vector3> unitNormals;
    std::vector<size_t> movingFaces;
    if (needNormals) {
        vertexPolygons.resize(vertexCount);
        std::vector<char> faceTouched(m_remeshedPolygons.size(), 0);
        for (size_t f = 0; f < m_remeshedPolygons.size(); ++f) {
            for (const auto v : m_remeshedPolygons[f]) {
                if (v >= vertexCount || locked[v] || neighbors[v].empty())
                    continue;
                vertexPolygons[v].push_back(f);
                faceTouched[f] = 1;
            }
        }
        for (size_t f = 0; f < m_remeshedPolygons.size(); ++f) {
            if (faceTouched[f])
                movingFaces.push_back(f);
        }
        unitNormals.resize(vertexCount);
    }
    const auto faceNormal = [&](const std::vector<size_t>& face) {
        Vector3 normal;
        const auto& origin = m_remeshedVertices[face[0]];
        for (size_t i = 1; i + 1 < face.size(); ++i) {
            normal += Vector3::crossProduct(m_remeshedVertices[face[i]] - origin,
                m_remeshedVertices[face[i + 1]] - origin);
        }
        return normal;
    };
    std::vector<Vector3> faceNormals(needNormals ? m_remeshedPolygons.size() : 0);
    if (adaptMode >= 3) {
        // PROBE mode 3: thickness/gap mask before smoothing. A point AR_PROBE_ADAPT_DEPTH
        // edge lengths (default 0.5) inside (-n) or outside (+n) the vertex whose nearest
        // point on T is on a face turned away from n: material or a gap thinner than
        // about twice that depth. Such vertices and their ring smooth tangentially.
        const char* depthEnv = getenv("AR_PROBE_ADAPT_DEPTH");
        const double depth = (depthEnv ? atof(depthEnv) : 0.5) * averageEdgeLength;
        // Facing away by more than 120 degrees: the far wall, not a side wall at a corner
        const double maskCos = adaptCosEnv ? adaptCos : -0.5;
        for (const auto f : movingFaces)
            faceNormals[f] = faceNormal(m_remeshedPolygons[f]);
        std::vector<char> thin(vertexCount, 0);
        tbb::parallel_for(tbb::blocked_range<size_t>(0, moving.size()),
            [&](const tbb::blocked_range<size_t>& range) {
                for (size_t k = range.begin(); k != range.end(); ++k) {
                    const size_t i = moving[k];
                    Vector3 normal;
                    for (const auto f : vertexPolygons[i])
                        normal += faceNormals[f];
                    normal = normal.normalized();
                    for (const double sign : { -1.0, 1.0 }) {
                        if (getenv("AR_PROBE_ADAPT_MATERIAL") && sign > 0.0)
                            continue;
                        Vector3 projected;
                        size_t hit = 0;
                        if (!projectToTargetMesh(m_remeshedVertices[i] + sign * depth * normal, &projected, &hit))
                            continue;
                        const auto& t = (*m_triangles)[hit];
                        const Vector3 n = Vector3::crossProduct((*m_vertices)[t[1]] - (*m_vertices)[t[0]],
                            (*m_vertices)[t[2]] - (*m_vertices)[t[0]]);
                        if (Vector3::dotProduct(n.normalized(), normal) < maskCos) {
                            if (getenv("AR_PROBE_ADAPT_DEBUG") && k % 50 == 0)
                                fprintf(stderr, "thin v=(%g %g %g) n=(%g %g %g) sign=%g depth=%g hit=(%g %g %g) tn=(%g %g %g)\n",
                                    m_remeshedVertices[i].x(), m_remeshedVertices[i].y(), m_remeshedVertices[i].z(),
                                    normal.x(), normal.y(), normal.z(), sign, depth, projected.x(), projected.y(), projected.z(),
                                    n.normalized().x(), n.normalized().y(), n.normalized().z());
                            thin[i] = 1;
                            break;
                        }
                    }
                }
            });
        for (const auto i : moving) {
            if (!thin[i])
                continue;
            useTangential[i] = 2;
            for (const auto& neighbor : neighbors[i])
                useTangential[neighbor] = 2;
        }
        if (getenv("AR_PROBE_ADAPT_LOG")) {
            size_t count = 0;
            for (const auto i : moving)
                count += useTangential[i] ? 1 : 0;
            fprintf(stderr, "AR_PROBE_ADAPT mask: %zu of %zu tangential\n", count, moving.size());
        }
    }
    for (size_t iteration = 0; iteration < iterations; ++iteration) {
        std::vector<Vector3> smoothedVertices(m_remeshedVertices);
        if (needNormals) {
            for (const auto f : movingFaces)
                faceNormals[f] = faceNormal(m_remeshedPolygons[f]);
            for (const auto i : moving) {
                Vector3 normal;
                for (const auto f : vertexPolygons[i])
                    normal += faceNormals[f];
                unitNormals[i] = normal.normalized();
            }
        }
        tbb::parallel_for(tbb::blocked_range<size_t>(0, moving.size()),
            [&](const tbb::blocked_range<size_t>& range) {
                for (size_t k = range.begin(); k != range.end(); ++k) {
                    const size_t i = moving[k];
                    if (onCreaseChain(i)) {
                        const Vector3 center = (m_remeshedVertices[creaseNeighbors[i].first]
                                                   + m_remeshedVertices[creaseNeighbors[i].second])
                            * 0.5;
                        smoothedVertices[i] = m_remeshedVertices[i] + smoothFactor * (center - m_remeshedVertices[i]);
                        continue;
                    }
                    Vector3 center;
                    for (const auto& neighbor : neighbors[i])
                        center += m_remeshedVertices[neighbor];
                    center /= (double)neighbors[i].size();
                    if (m_tangentialSmoothing) {
                        Vector3 step = smoothFactor * (center - m_remeshedVertices[i]);
                        step = step - Vector3::dotProduct(step, unitNormals[i]) * unitNormals[i];
                        smoothedVertices[i] = m_remeshedVertices[i] + step;
                    } else {
                        smoothedVertices[i] = m_remeshedVertices[i] + smoothFactor * (center - m_remeshedVertices[i]);
                        if (adaptMode > 0) {
                            Vector3 step = smoothFactor * (center - m_remeshedVertices[i]);
                            step = step - Vector3::dotProduct(step, unitNormals[i]) * unitNormals[i];
                            tangentialCandidates[i] = m_remeshedVertices[i] + step;
                        }
                    }
                }
            });
        tbb::parallel_for(tbb::blocked_range<size_t>(0, moving.size()),
            [&](const tbb::blocked_range<size_t>& range) {
                for (size_t k = range.begin(); k != range.end(); ++k) {
                    const size_t i = moving[k];
                    Vector3 projected;
                    if (onCreaseChain(i)) {
                        if (nearestOnSegments(smoothedVertices[i], averageEdgeLength, &projected))
                            smoothedVertices[i] = projected;
                        else
                            smoothedVertices[i] = m_remeshedVertices[i];
                        continue;
                    }
                    if (adaptMode > 0) {
                        size_t hit = 0;
                        bool switchNow = useTangential[i];
                        if (!switchNow && projectToTargetMesh(smoothedVertices[i], &projected, &hit)) {
                            const auto& t = (*m_triangles)[hit];
                            const Vector3 n = Vector3::crossProduct((*m_vertices)[t[1]] - (*m_vertices)[t[0]],
                                (*m_vertices)[t[2]] - (*m_vertices)[t[0]])
                                                  .normalized();
                            if (Vector3::dotProduct(n, unitNormals[i]) < adaptCos)
                                switchNow = true;
                            else {
                                smoothedVertices[i] = projected;
                                continue;
                            }
                        }
                        if (switchNow) {
                            if (!useTangential[i])
                                useTangential[i] = 1;
                            smoothedVertices[i] = tangentialCandidates[i];
                        }
                    }
                    if (projectToTargetMesh(smoothedVertices[i], &projected))
                        smoothedVertices[i] = projected;
                }
            });
        if (2 <= adaptMode) {
            // Only vertices that switched in this round pass it on to their ring, once
            std::vector<char> grown(useTangential);
            for (const auto i : moving) {
                if (1 != useTangential[i])
                    continue;
                grown[i] = 2;
                for (const auto& neighbor : neighbors[i]) {
                    if (!grown[neighbor])
                        grown[neighbor] = 2;
                }
            }
            useTangential = std::move(grown);
        }
        if (adaptMode > 0 && getenv("AR_PROBE_ADAPT_LOG")) {
            size_t count = 0;
            for (const auto i : moving)
                count += useTangential[i] ? 1 : 0;
            fprintf(stderr, "AR_PROBE_ADAPT round %zu: %zu of %zu tangential\n", iteration, count, moving.size());
        }
        m_remeshedVertices = std::move(smoothedVertices);
    }
}

void QuadExtractor::splitSixEdgeFaces()
{
    if (m_remeshedVertices.empty() || m_remeshedPolygons.empty())
        return;

    // Most meshes have no six edge face, so the neighbour map is built only when one exists
    if (std::none_of(m_remeshedPolygons.begin(), m_remeshedPolygons.end(),
            [](const std::vector<size_t>& face) { return 6 == face.size(); }))
        return;

    std::unordered_map<size_t, std::unordered_set<size_t>> vertexNeighbors;
    for (const auto& face : m_remeshedPolygons) {
        for (size_t i = 0; i < face.size(); ++i) {
            size_t j = (i + 1) % face.size();
            vertexNeighbors[face[i]].insert(face[j]);
            vertexNeighbors[face[j]].insert(face[i]);
        }
    }

    auto flowScoreAt = [&](size_t vertex, const Vector3& direction,
                           const std::unordered_set<size_t>& faceNeighbors) {
        double best = -1.0;
        const auto& findNeighbors = vertexNeighbors.find(vertex);
        if (vertexNeighbors.end() == findNeighbors)
            return 0.0;
        bool found = false;
        for (const auto& neighbor : findNeighbors->second) {
            if (faceNeighbors.end() != faceNeighbors.find(neighbor))
                continue;
            auto incoming = (m_remeshedVertices[vertex] - m_remeshedVertices[neighbor]).normalized();
            double score = Vector3::dotProduct(incoming, direction);
            if (score > best)
                best = score;
            found = true;
        }
        return found ? best : 0.0;
    };

    auto cornerScore = [&](const std::vector<size_t>& quad) {
        double total = 0.0;
        for (size_t i = 0; i < quad.size(); ++i) {
            size_t h = (i + quad.size() - 1) % quad.size();
            size_t j = (i + 1) % quad.size();
            auto left = (m_remeshedVertices[quad[h]] - m_remeshedVertices[quad[i]]).normalized();
            auto right = (m_remeshedVertices[quad[j]] - m_remeshedVertices[quad[i]]).normalized();
            total += std::abs(Vector3::dotProduct(left, right));
        }
        return -total / quad.size();
    };

    size_t splitNum = 0;
    std::vector<std::vector<size_t>> polygons;
    polygons.reserve(m_remeshedPolygons.size());
    for (const auto& face : m_remeshedPolygons) {
        if (6 != face.size()) {
            polygons.push_back(face);
            continue;
        }
        std::unordered_set<size_t> uniqueVertices(face.begin(), face.end());
        if (6 != uniqueVertices.size()) {
            polygons.push_back(face);
            continue;
        }

        int bestCorner = -1;
        double bestScore = 0.0;
        for (size_t i = 0; i < 3; ++i) {
            size_t a = face[i];
            size_t b = face[i + 3];
            const auto& findNeighbors = vertexNeighbors.find(a);
            if (vertexNeighbors.end() != findNeighbors
                && findNeighbors->second.end() != findNeighbors->second.find(b)) {
                continue;
            }
            auto direction = (m_remeshedVertices[b] - m_remeshedVertices[a]).normalized();
            std::unordered_set<size_t> aFaceNeighbors = {
                face[(i + 5) % 6], face[(i + 1) % 6], b
            };
            std::unordered_set<size_t> bFaceNeighbors = {
                face[(i + 2) % 6], face[(i + 4) % 6], a
            };
            double score = flowScoreAt(a, direction, aFaceNeighbors)
                + flowScoreAt(b, -direction, bFaceNeighbors);
            score += cornerScore({ face[i], face[(i + 1) % 6], face[(i + 2) % 6], face[i + 3] });
            score += cornerScore({ face[i + 3], face[(i + 4) % 6], face[(i + 5) % 6], face[i] });
            if (-1 == bestCorner || score > bestScore) {
                bestCorner = (int)i;
                bestScore = score;
            }
        }
        if (-1 == bestCorner) {
            std::cerr << "Six edge face kept, no diagonal available" << std::endl;
            polygons.push_back(face);
            continue;
        }

        size_t i = (size_t)bestCorner;
        polygons.push_back({ face[i], face[(i + 1) % 6], face[(i + 2) % 6], face[i + 3] });
        polygons.push_back({ face[i + 3], face[(i + 4) % 6], face[(i + 5) % 6], face[i] });
        ++splitNum;
        vertexNeighbors[face[i]].insert(face[i + 3]);
        vertexNeighbors[face[i + 3]].insert(face[i]);
    }

    if (0 == splitNum)
        return;

    std::cerr << "Split six edge faces:" << splitNum << std::endl;
    m_remeshedPolygons = std::move(polygons);
    rebuildHalfEdges();
}

void QuadExtractor::convertTriangleAndFiveEdgeFans()
{
    if (m_remeshedVertices.empty() || m_remeshedPolygons.empty())
        return;

    using Edge = std::pair<size_t, size_t>;
    const auto edgeOf = [](size_t a, size_t b) {
        return std::make_pair(std::min(a, b), std::max(a, b));
    };
    const auto hasRepeatedVertex = [](const std::vector<size_t>& face) {
        std::unordered_set<size_t> vertices(face.begin(), face.end());
        return vertices.size() != face.size();
    };
    const size_t noVertex = std::numeric_limits<size_t>::max();
    Vector3 addedPosition;
    size_t addedVertex = noVertex;
    const auto positionOf = [&](size_t vertex) {
        return vertex == addedVertex ? addedPosition : m_remeshedVertices[vertex];
    };
    const auto faceNormal = [&](const std::vector<size_t>& face) {
        Vector3 normal;
        const auto origin = positionOf(face[0]);
        for (size_t i = 1; i + 1 < face.size(); ++i) {
            normal += Vector3::crossProduct(positionOf(face[i]) - origin,
                positionOf(face[i + 1]) - origin);
        }
        return normal;
    };
    const size_t maxValence = 6;
    const size_t minFanValence = 4;
    const size_t maxFanValence = 6;

    size_t convertNum = 0;
    std::unordered_set<size_t> convertedVertices;
    for (;;) {
        const PolygonAdjacency adjacency(m_remeshedPolygons, m_remeshedVertices.size());
        const std::vector<char> borderVertices = adjacency.borderVertices();

        const auto fanAround = [&](size_t vertex, std::vector<size_t>* fan) {
            fan->clear();
            const size_t faceCount = adjacency.faceCount(vertex);
            if (0 == faceCount)
                return false;
            const size_t startFace = *adjacency.facesBegin(vertex);
            size_t currentFace = startFace;
            for (;;) {
                fan->push_back(currentFace);
                if (fan->size() > faceCount)
                    return false;
                const auto& face = m_remeshedPolygons[currentFace];
                size_t at = face.size();
                for (size_t i = 0; i < face.size(); ++i) {
                    if (vertex == face[i]) {
                        at = i;
                        break;
                    }
                }
                if (at >= face.size())
                    return false;
                const auto incident = adjacency.facesOfEdge(vertex, face[(at + 1) % face.size()]);
                if (2 != incident.second)
                    return false;
                const size_t incident0 = adjacency.edgeFaces[incident.first].second;
                const size_t incident1 = adjacency.edgeFaces[incident.first + 1].second;
                currentFace = incident0 == currentFace ? incident1 : incident0;
                if (currentFace == startFace)
                    break;
            }
            return fan->size() == faceCount;
        };

        std::vector<char> touchedVertices(adjacency.vertexCount, 0);
        size_t roundConvertNum = 0;
        for (size_t vertex = 0; vertex < adjacency.vertexCount; ++vertex) {
            if (adjacency.valence(vertex) < minFanValence || adjacency.valence(vertex) > maxFanValence)
                continue;
            if (touchedVertices[vertex] || borderVertices[vertex])
                continue;
            std::vector<size_t> fan;
            if (!fanAround(vertex, &fan) || fan.size() != adjacency.valence(vertex))
                continue;

            size_t trianglePosition = fan.size();
            size_t pentagonPosition = fan.size();
            bool wellFormed = true;
            for (size_t i = 0; i < fan.size() && wellFormed; ++i) {
                const auto& face = m_remeshedPolygons[fan[i]];
                if (hasRepeatedVertex(face)) {
                    wellFormed = false;
                } else if (3 == face.size()) {
                    if (trianglePosition < fan.size())
                        wellFormed = false;
                    trianglePosition = i;
                } else if (5 == face.size()) {
                    if (pentagonPosition < fan.size())
                        wellFormed = false;
                    pentagonPosition = i;
                } else if (4 != face.size()) {
                    wellFormed = false;
                }
            }
            if (!wellFormed || trianglePosition >= fan.size() || pentagonPosition >= fan.size())
                continue;

            const size_t forwardGap = (pentagonPosition + fan.size() - trianglePosition) % fan.size();
            const size_t backwardGap = fan.size() - forwardGap;
            if (2 != std::min(forwardGap, backwardGap))
                continue;
            const size_t runStart = forwardGap <= backwardGap ? trianglePosition : pentagonPosition;
            std::vector<size_t> run;
            run.reserve(3);
            for (size_t i = 0; i < 3; ++i)
                run.push_back(fan[(runStart + i) % fan.size()]);

            std::set<std::pair<size_t, size_t>> directedEdges;
            for (const auto& faceIndex : run) {
                const auto& face = m_remeshedPolygons[faceIndex];
                for (size_t i = 0; i < face.size(); ++i)
                    directedEdges.insert({ face[i], face[(i + 1) % face.size()] });
            }
            std::unordered_map<size_t, size_t> boundaryNext;
            std::vector<Edge> buriedEdges;
            bool simpleBoundary = true;
            for (const auto& it : directedEdges) {
                if (directedEdges.end() != directedEdges.find({ it.second, it.first })) {
                    if (it.first < it.second)
                        buriedEdges.push_back(edgeOf(it.first, it.second));
                    continue;
                }
                if (!boundaryNext.insert({ it.first, it.second }).second) {
                    simpleBoundary = false;
                    break;
                }
            }
            if (!simpleBoundary || 8 != boundaryNext.size() || 2 != buriedEdges.size())
                continue;
            bool buriedAtFanVertex = true;
            for (const auto& edge : buriedEdges) {
                if (vertex != edge.first && vertex != edge.second) {
                    buriedAtFanVertex = false;
                    break;
                }
            }
            if (!buriedAtFanVertex)
                continue;

            std::vector<size_t> octagon;
            octagon.reserve(8);
            size_t walk = vertex;
            for (size_t i = 0; i < 8; ++i) {
                octagon.push_back(walk);
                const auto& findNext = boundaryNext.find(walk);
                if (boundaryNext.end() == findNext)
                    break;
                walk = findNext->second;
            }
            if (8 != octagon.size() || walk != vertex || hasRepeatedVertex(octagon))
                continue;
            bool touched = false;
            for (const auto& corner : octagon) {
                if (touchedVertices[corner]) {
                    touched = true;
                    break;
                }
            }
            if (touched)
                continue;

            bool lopsided = false;
            for (size_t i = 0; i < 8 && !lopsided; i += 2) {
                size_t valence = adjacency.valence(octagon[i]);
                for (const auto& edge : buriedEdges) {
                    if (octagon[i] == edge.first || octagon[i] == edge.second)
                        --valence;
                }
                if (++valence > maxValence)
                    lopsided = true;
            }
            if (lopsided)
                continue;

            addedVertex = m_remeshedVertices.size();
            addedPosition = Vector3();
            for (size_t i = 0; i < 8; i += 2)
                addedPosition += m_remeshedVertices[octagon[i]];
            addedPosition /= 4.0;

            std::vector<std::vector<size_t>> quads;
            quads.reserve(4);
            for (size_t i = 0; i < 8; i += 2) {
                quads.push_back({ octagon[i], octagon[(i + 1) % 8],
                    octagon[(i + 2) % 8], addedVertex });
            }

            Vector3 oldNormal;
            for (const auto& faceIndex : run)
                oldNormal += faceNormal(m_remeshedPolygons[faceIndex]);
            bool shaped = true;
            for (const auto& quad : quads) {
                if (Vector3::dotProduct(oldNormal, faceNormal(quad)) <= 0.0) {
                    shaped = false;
                    break;
                }
            }
            if (!shaped) {
                addedVertex = noVertex;
                continue;
            }

            m_remeshedVertices.push_back(addedPosition);
            for (size_t i = 0; i < quads.size(); ++i) {
                if (i < run.size())
                    m_remeshedPolygons[run[i]] = quads[i];
                else
                    m_remeshedPolygons.push_back(quads[i]);
            }
            for (const auto corner : octagon)
                touchedVertices[corner] = 1;
            convertedVertices.insert(octagon.begin(), octagon.end());
            convertedVertices.insert(addedVertex);
            addedVertex = noVertex;
            ++roundConvertNum;
        }

        if (0 == roundConvertNum)
            break;
        convertNum += roundConvertNum;
    }

    if (0 == convertNum)
        return;

    std::cerr << "Convert triangle and five edge fans:" << convertNum << std::endl;
    rebuildHalfEdges();

    smoothAroundVertices(convertedVertices, 3, 5);
}

void QuadExtractor::collapseThreeValenceDiagonals()
{
    if (m_remeshedVertices.empty() || m_remeshedPolygons.empty())
        return;

    using Edge = std::pair<size_t, size_t>;
    const auto edgeOf = [](size_t a, size_t b) {
        return std::make_pair(std::min(a, b), std::max(a, b));
    };
    const auto hasRepeatedVertex = [](const std::vector<size_t>& face) {
        std::unordered_set<size_t> vertices(face.begin(), face.end());
        return vertices.size() != face.size();
    };
    const size_t noVertex = std::numeric_limits<size_t>::max();
    Vector3 addedPosition;
    size_t addedVertex = noVertex;
    const auto positionOf = [&](size_t vertex) {
        return vertex == addedVertex ? addedPosition : m_remeshedVertices[vertex];
    };
    const auto faceNormal = [&](const std::vector<size_t>& face) {
        Vector3 normal;
        const auto origin = positionOf(face[0]);
        for (size_t i = 1; i + 1 < face.size(); ++i) {
            normal += Vector3::crossProduct(positionOf(face[i]) - origin,
                positionOf(face[i + 1]) - origin);
        }
        return normal;
    };
    // The quad closes up along the diagonal, so the two corners left standing each
    // hand one neighbor over to the point in the middle. Three neighbors is as low
    // as a corner may go before it turns into a doublet, so the sides need four
    const size_t minSideValence = 4;

    // Faces keep their index while the rounds run (a collapsed face is only
    // marked), and every round takes the first face that qualifies, so the
    // result is the same as rescanning the whole list each round. Whether a
    // face qualifies depends only on the neighbors of its own corners, so a
    // collapse only sends the faces around the points whose neighbors changed
    // back for another look.
    auto& polygons = m_remeshedPolygons;
    const size_t faceCount = polygons.size();
    std::vector<char> alive(faceCount, 1);
    // Neighbors of every point, sorted, each with the number of face sides
    // running along that edge: the neighbor list of the rebuilt adjacency, and
    // the edge use that marks a border point
    std::vector<std::vector<std::pair<size_t, size_t>>> vertexNeighbors(m_remeshedVertices.size());
    std::vector<size_t> vertexFaceCounts(m_remeshedVertices.size(), 0);
    // Number of edges at a point used by other than two face sides
    std::vector<size_t> borderEdgeCounts(m_remeshedVertices.size(), 0);
    std::vector<std::vector<size_t>> vertexFaces(m_remeshedVertices.size());
    const auto growTo = [&](size_t vertexCount) {
        if (vertexNeighbors.size() >= vertexCount)
            return;
        vertexNeighbors.resize(vertexCount);
        vertexFaceCounts.resize(vertexCount, 0);
        borderEdgeCounts.resize(vertexCount, 0);
        vertexFaces.resize(vertexCount);
    };
    // Changes the use of edge (v, n) as seen from v; an edge used by other
    // than two face sides makes v a border point
    const auto changeUse = [&](size_t v, size_t n, bool add) {
        auto& list = vertexNeighbors[v];
        auto it = std::lower_bound(list.begin(), list.end(), std::make_pair(n, size_t(0)));
        if (list.end() == it || it->first != n)
            it = list.insert(it, { n, 0 });
        else if (2 != it->second)
            --borderEdgeCounts[v];
        if (add)
            ++it->second;
        else
            --it->second;
        if (0 == it->second)
            list.erase(it);
        else if (2 != it->second)
            ++borderEdgeCounts[v];
    };
    const auto useEdge = [&](size_t a, size_t b, bool add) {
        changeUse(a, b, add);
        if (a != b)
            changeUse(b, a, add);
    };
    const auto addFace = [&](size_t f) {
        const auto& face = polygons[f];
        for (size_t i = 0; i < face.size(); ++i)
            useEdge(face[i], face[(i + 1) % face.size()], true);
        for (const auto& vertex : face) {
            ++vertexFaceCounts[vertex];
            vertexFaces[vertex].push_back(f);
        }
    };
    const auto removeFace = [&](size_t f) {
        const auto& face = polygons[f];
        for (size_t i = 0; i < face.size(); ++i)
            useEdge(face[i], face[(i + 1) % face.size()], false);
        for (const auto& vertex : face)
            --vertexFaceCounts[vertex];
    };
    for (size_t f = 0; f < faceCount; ++f)
        addFace(f);
    const auto valence = [&](size_t v) { return vertexNeighbors[v].size(); };
    const auto hasNeighbor = [&](size_t v, size_t n) {
        const auto& list = vertexNeighbors[v];
        const auto it = std::lower_bound(list.begin(), list.end(), std::make_pair(n, size_t(0)));
        return list.end() != it && it->first == n;
    };

    // Two three valence points facing each other across a quad are the two halves of
    // a single point which the extraction split apart, the quad between them is the
    // gap. Collapsing the diagonal puts a point back in the middle carrying the four
    // neighbors the pair had between them, and takes the quad away along with both
    // singularities, the sides paying for it with one neighbor each
    std::set<Edge> rejectedDiagonals;
    // The diagonal of a face that qualifies, 0 or 1, or 2 if none does
    const auto qualifyingDiagonal = [&](size_t faceIndex) -> size_t {
        if (!alive[faceIndex])
            return 2;
        const auto& face = polygons[faceIndex];
        if (4 != face.size() || hasRepeatedVertex(face))
            return 2;
        for (const auto& vertex : face) {
            if (0 != borderEdgeCounts[vertex])
                return 2;
        }
        for (size_t i = 0; i < 2; ++i) {
            const size_t diagonalFirst = face[i];
            const size_t diagonalSecond = face[i + 2];
            if (rejectedDiagonals.end() != rejectedDiagonals.find(edgeOf(diagonalFirst, diagonalSecond)))
                continue;
            if (3 != valence(diagonalFirst) || 3 != valence(diagonalSecond))
                continue;
            // A closed fan of three faces is the only shape a three valence point
            // may have here, anything else is not the pair this is looking for
            if (3 != vertexFaceCounts[diagonalFirst] || 3 != vertexFaceCounts[diagonalSecond])
                continue;
            const size_t diagonalLeft = face[(i + 1) % 4];
            const size_t diagonalRight = face[(i + 3) % 4];
            if (valence(diagonalLeft) < minSideValence || valence(diagonalRight) < minSideValence)
                continue;
            // The two fans are only allowed to meet at the sides of the quad, any
            // other point shared between them, an edge included, would fold the
            // faces of the merged point over each other
            if (hasNeighbor(diagonalFirst, diagonalSecond))
                continue;
            size_t sharedNum = 0;
            for (const auto& neighbor : vertexNeighbors[diagonalFirst]) {
                if (hasNeighbor(diagonalSecond, neighbor.first))
                    ++sharedNum;
            }
            if (2 != sharedNum)
                continue;
            return i;
        }
        return 2;
    };
    std::set<size_t> qualifying;
    for (size_t f = 0; f < faceCount; ++f) {
        if (2 != qualifyingDiagonal(f))
            qualifying.insert(f);
    }
    std::vector<size_t> recheck;
    const auto facesAround = [&](size_t v) {
        for (const auto f : vertexFaces[v]) {
            if (!alive[f])
                continue;
            const auto& face = polygons[f];
            if (face.end() != std::find(face.begin(), face.end(), v))
                recheck.push_back(f);
        }
    };
    const auto runRecheck = [&]() {
        std::sort(recheck.begin(), recheck.end());
        recheck.erase(std::unique(recheck.begin(), recheck.end()), recheck.end());
        for (const auto f : recheck) {
            if (2 != qualifyingDiagonal(f))
                qualifying.insert(f);
            else
                qualifying.erase(f);
        }
        recheck.clear();
    };

    std::unordered_set<size_t> collapsedVertices;
    size_t collapseCount = 0;
    std::vector<size_t> affectedIndices;
    std::vector<std::vector<size_t>> affectedFaces;
    while (!qualifying.empty()) {
        const size_t collapsingFace = *qualifying.begin();
        const size_t i = qualifyingDiagonal(collapsingFace);
        const auto& collapsing = polygons[collapsingFace];
        const size_t first = collapsing[i];
        const size_t second = collapsing[i + 2];
        const size_t left = collapsing[(i + 1) % 4];
        const size_t right = collapsing[(i + 3) % 4];

        addedVertex = m_remeshedVertices.size();
        addedPosition = (m_remeshedVertices[first] + m_remeshedVertices[second]) * 0.5;

        // Only faces holding first or second change; the others cannot repeat a
        // face or an edge that holds the added vertex, so the checks run on the
        // changed faces alone
        recheck.clear();
        facesAround(first);
        facesAround(second);
        std::sort(recheck.begin(), recheck.end());
        recheck.erase(std::unique(recheck.begin(), recheck.end()), recheck.end());
        affectedIndices.clear();
        affectedFaces.clear();
        bool valid = true;
        for (const auto faceIndex : recheck) {
            if (collapsingFace == faceIndex)
                continue;
            const auto& face = polygons[faceIndex];
            std::vector<size_t> candidate;
            candidate.reserve(face.size());
            for (const auto& vertex : face) {
                const size_t rewrittenVertex = first == vertex || second == vertex
                    ? addedVertex
                    : vertex;
                if (candidate.empty() || candidate.back() != rewrittenVertex)
                    candidate.push_back(rewrittenVertex);
            }
            if (candidate.size() > 1 && candidate.front() == candidate.back())
                candidate.pop_back();
            if (candidate.size() != face.size() || hasRepeatedVertex(candidate)) {
                valid = false;
                break;
            }
            if (Vector3::dotProduct(faceNormal(face), faceNormal(candidate)) <= 0.0) {
                valid = false;
                break;
            }
            affectedIndices.push_back(faceIndex);
            affectedFaces.push_back(std::move(candidate));
        }
        recheck.clear();

        if (valid) {
            FaceSet uniqueFaces;
            std::map<Edge, size_t> addedEdgeCounts;
            for (size_t k = 0; k < affectedFaces.size() && valid; ++k) {
                const auto& face = affectedFaces[k];
                if (!uniqueFaces.insert(canonicalFace(face)).second) {
                    valid = false;
                    break;
                }
                for (size_t j = 0; j < face.size(); ++j) {
                    const Edge edge = edgeOf(face[j], face[(j + 1) % face.size()]);
                    if (addedVertex != edge.first && addedVertex != edge.second)
                        continue;
                    if (++addedEdgeCounts[edge] > 2) {
                        valid = false;
                        break;
                    }
                }
            }
        }
        if (!valid) {
            rejectedDiagonals.insert(edgeOf(first, second));
            addedVertex = noVertex;
            // Only a face holding both ends has this diagonal
            facesAround(first);
            runRecheck();
            continue;
        }

        m_remeshedVertices.push_back(addedPosition);
        growTo(m_remeshedVertices.size());
        // Every point of a changed face may have new neighbors, and every face
        // around such a point may now qualify or stop qualifying
        std::vector<size_t> changedVertices(collapsing.begin(), collapsing.end());
        removeFace(collapsingFace);
        alive[collapsingFace] = 0;
        qualifying.erase(collapsingFace);
        for (size_t k = 0; k < affectedIndices.size(); ++k) {
            const size_t f = affectedIndices[k];
            for (const auto v : polygons[f])
                changedVertices.push_back(v);
            removeFace(f);
            polygons[f] = std::move(affectedFaces[k]);
            addFace(f);
            for (const auto v : polygons[f])
                changedVertices.push_back(v);
        }
        polygons[collapsingFace].clear();
        std::sort(changedVertices.begin(), changedVertices.end());
        changedVertices.erase(std::unique(changedVertices.begin(), changedVertices.end()), changedVertices.end());
        for (const auto v : changedVertices)
            facesAround(v);
        runRecheck();

        collapsedVertices.insert(addedVertex);
        collapsedVertices.insert(left);
        collapsedVertices.insert(right);
        addedVertex = noVertex;
        ++collapseCount;
    }

    if (0 == collapseCount)
        return;

    {
        size_t kept = 0;
        for (size_t f = 0; f < faceCount; ++f) {
            if (!alive[f])
                continue;
            if (kept != f)
                polygons[kept] = std::move(polygons[f]);
            ++kept;
        }
        polygons.resize(kept);
    }

    // The two collapsed points are left with no face of their own
    const std::unordered_set<size_t> compactedCollapsedVertices = compactRemeshedVertices(collapsedVertices);

    std::cerr << "Collapse three valence diagonals:" << collapseCount << std::endl;
    rebuildHalfEdges();

    // The point in the middle came from the diagonal, not from the source mesh, pull
    // the patch which closed up around it back onto the surface
    smoothAroundVertices(compactedCollapsedVertices, 3, 5);
}

void QuadExtractor::mergeDoubleSharedEdgeQuads()
{
    if (m_remeshedVertices.empty() || m_remeshedPolygons.empty())
        return;

    const auto hasRepeatedVertex = [](const std::vector<size_t>& face) {
        std::unordered_set<size_t> vertices(face.begin(), face.end());
        return vertices.size() != face.size();
    };
    const auto indexOfVertex = [](const std::vector<size_t>& face, size_t vertex) {
        for (size_t i = 0; i < face.size(); ++i) {
            if (vertex == face[i])
                return i;
        }
        return face.size();
    };
    const auto faceNormal = [&](const std::vector<size_t>& face) {
        Vector3 normal;
        for (size_t i = 1; i + 1 < face.size(); ++i) {
            normal += Vector3::crossProduct(
                m_remeshedVertices[face[i]] - m_remeshedVertices[face[0]],
                m_remeshedVertices[face[i + 1]] - m_remeshedVertices[face[0]]);
        }
        return normal;
    };

    size_t mergeNum = 0;
    std::unordered_set<size_t> mergedVertices;
    const std::vector<char> tips = conicalTipVertices();
    for (;;) {
        const PolygonAdjacency adjacency(m_remeshedPolygons, m_remeshedVertices.size());

        // In vertex order, as the sorted set of them used to be visited
        std::vector<size_t> middleVertices;
        for (size_t vertex = 0; vertex < adjacency.vertexCount; ++vertex) {
            if (2 == adjacency.valence(vertex) && 2 == adjacency.faceCount(vertex))
                middleVertices.push_back(vertex);
        }

        // Faces are only rewritten after the round, so a merged quad repeats a
        // face of the round's start exactly when one through its first point
        // runs the same way; quads merged this round are kept aside.
        FaceSet addedFaces;
        const auto faceExists = [&](const std::vector<size_t>& face) {
            const std::vector<size_t> canonical = canonicalFace(face);
            if (addedFaces.end() != addedFaces.find(canonical))
                return true;
            for (const size_t* other = adjacency.facesBegin(face[0]); other != adjacency.facesEnd(face[0]); ++other) {
                if (m_remeshedPolygons[*other].size() == face.size()
                    && canonicalFace(m_remeshedPolygons[*other]) == canonical)
                    return true;
            }
            return false;
        };

        std::vector<char> touchedVertices(adjacency.vertexCount, 0);
        std::unordered_map<size_t, std::vector<size_t>> replacedFaces;
        std::vector<char> removedFaces(m_remeshedPolygons.size(), 0);
        size_t roundMergeNum = 0;
        for (const auto& middle : middleVertices) {
            const size_t* faces = adjacency.facesBegin(middle);
            const size_t firstFaceIndex = faces[0];
            const size_t secondFaceIndex = faces[1];
            if (firstFaceIndex == secondFaceIndex)
                continue;
            const auto& firstFace = m_remeshedPolygons[firstFaceIndex];
            const auto& secondFace = m_remeshedPolygons[secondFaceIndex];
            if (4 != firstFace.size() || 4 != secondFace.size())
                continue;
            if (hasRepeatedVertex(firstFace) || hasRepeatedVertex(secondFace))
                continue;
            const size_t firstAt = indexOfVertex(firstFace, middle);
            const size_t secondAt = indexOfVertex(secondFace, middle);
            if (firstAt >= firstFace.size() || secondAt >= secondFace.size())
                continue;
            const size_t previous = firstFace[(firstAt + 3) % 4];
            const size_t next = firstFace[(firstAt + 1) % 4];
            if (previous != secondFace[(secondAt + 1) % 4]
                || next != secondFace[(secondAt + 3) % 4])
                continue;
            const size_t firstApex = firstFace[(firstAt + 2) % 4];
            const size_t secondApex = secondFace[(secondAt + 2) % 4];
            if (firstApex == secondApex)
                continue;
            // The apex of a cone asks for a valence-2 vertex (TODO 2.23);
            // merging it would cut the tip off.
            if (tips[middle])
                continue;
            bool touched = false;
            for (const auto& vertex : { middle, previous, next, firstApex, secondApex }) {
                if (touchedVertices[vertex]) {
                    touched = true;
                    break;
                }
            }
            if (touched)
                continue;

            std::vector<size_t> merged { firstApex, previous, secondApex, next };
            if (hasRepeatedVertex(merged))
                continue;
            if (faceExists(merged))
                continue;
            if (Vector3::dotProduct(faceNormal(firstFace) + faceNormal(secondFace),
                    faceNormal(merged))
                <= 0.0)
                continue;

            addedFaces.insert(canonicalFace(merged));
            replacedFaces.insert({ firstFaceIndex, merged });
            removedFaces[secondFaceIndex] = 1;
            for (const auto vertex : merged)
                touchedVertices[vertex] = 1;
            touchedVertices[middle] = 1;
            mergedVertices.insert(merged.begin(), merged.end());
            ++roundMergeNum;
        }

        if (0 == roundMergeNum)
            break;

        std::vector<std::vector<size_t>> rewritten;
        rewritten.reserve(m_remeshedPolygons.size() - roundMergeNum);
        for (size_t faceIndex = 0; faceIndex < m_remeshedPolygons.size(); ++faceIndex) {
            if (removedFaces[faceIndex])
                continue;
            const auto& findReplaced = replacedFaces.find(faceIndex);
            if (replacedFaces.end() != findReplaced) {
                rewritten.push_back(std::move(findReplaced->second));
                continue;
            }
            rewritten.push_back(std::move(m_remeshedPolygons[faceIndex]));
        }
        m_remeshedPolygons = std::move(rewritten);
        mergeNum += roundMergeNum;
    }

    if (0 == mergeNum)
        return;

    const std::unordered_set<size_t> compactedMergedVertices = compactRemeshedVertices(mergedVertices);

    std::cerr << "Merge double shared edge quads:" << mergeNum << std::endl;
    rebuildHalfEdges();

    smoothAroundVertices(compactedMergedVertices, 3, 5);
}

void QuadExtractor::mergeThreeAndFiveValenceTriangles()
{
    if (m_remeshedVertices.empty() || m_remeshedPolygons.empty())
        return;

    using Edge = std::pair<size_t, size_t>;
    const auto edgeOf = [](size_t a, size_t b) {
        return std::make_pair(std::min(a, b), std::max(a, b));
    };
    const auto hasRepeatedVertex = [](const std::vector<size_t>& face) {
        std::unordered_set<size_t> vertices(face.begin(), face.end());
        return vertices.size() != face.size();
    };
    const size_t noVertex = std::numeric_limits<size_t>::max();
    Vector3 addedPosition;
    size_t addedVertex = noVertex;
    const auto positionOf = [&](size_t vertex) {
        return vertex == addedVertex ? addedPosition : m_remeshedVertices[vertex];
    };
    const auto faceNormal = [&](const std::vector<size_t>& face) {
        Vector3 normal;
        const auto origin = positionOf(face[0]);
        for (size_t i = 1; i + 1 < face.size(); ++i) {
            normal += Vector3::crossProduct(positionOf(face[i]) - origin,
                positionOf(face[i + 1]) - origin);
        }
        return normal;
    };
    const auto valenceScore = [](size_t valence) {
        return valence > 4 ? (int)(valence - 4) : (int)(4 - valence);
    };
    const size_t minValence = 3;

    size_t mergeNum = 0;
    std::unordered_set<size_t> mergedVertices;
    const std::vector<char> tips = conicalTipVertices();
    for (;;) {
        const PolygonAdjacency adjacency(m_remeshedPolygons, m_remeshedVertices.size());
        const std::vector<char> borderVertices = adjacency.borderVertices();

        const auto fanAround = [&](size_t vertex, std::vector<size_t>* fan) {
            fan->clear();
            const size_t faceCount = adjacency.faceCount(vertex);
            if (0 == faceCount)
                return false;
            const size_t startFace = *adjacency.facesBegin(vertex);
            size_t currentFace = startFace;
            for (;;) {
                fan->push_back(currentFace);
                if (fan->size() > faceCount)
                    return false;
                const auto& face = m_remeshedPolygons[currentFace];
                size_t at = face.size();
                for (size_t i = 0; i < face.size(); ++i) {
                    if (vertex == face[i]) {
                        at = i;
                        break;
                    }
                }
                if (at >= face.size())
                    return false;
                const auto incident = adjacency.facesOfEdge(vertex, face[(at + 1) % face.size()]);
                if (2 != incident.second)
                    return false;
                const size_t incident0 = adjacency.edgeFaces[incident.first].second;
                const size_t incident1 = adjacency.edgeFaces[incident.first + 1].second;
                currentFace = incident0 == currentFace ? incident1 : incident0;
                if (currentFace == startFace)
                    break;
            }
            return fan->size() == faceCount;
        };

        const auto countTriangles = [&](const std::vector<size_t>& fan, size_t* triangleNum) {
            *triangleNum = 0;
            for (const auto& faceIndex : fan) {
                const auto& face = m_remeshedPolygons[faceIndex];
                if (hasRepeatedVertex(face))
                    return false;
                if (3 == face.size())
                    ++(*triangleNum);
                else if (4 != face.size())
                    return false;
            }
            return true;
        };

        FaceSet existingFaces;
        for (const auto& face : m_remeshedPolygons)
            existingFaces.insert(canonicalFace(face));

        std::vector<char> touchedVertices(adjacency.vertexCount, 0);
        std::unordered_map<size_t, std::vector<size_t>> replacedFaces;
        std::vector<char> removedFaces(m_remeshedPolygons.size(), 0);
        size_t removedFaceNum = 0;
        size_t roundMergeNum = 0;
        for (size_t edgeAt = 0; edgeAt < adjacency.edgeFaces.size();) {
            const Edge edge = adjacency.edgeFaces[edgeAt].first;
            size_t edgeEnd = edgeAt;
            while (edgeEnd < adjacency.edgeFaces.size() && adjacency.edgeFaces[edgeEnd].first == edge)
                ++edgeEnd;
            const size_t edgeFaceBegin = edgeAt;
            const size_t edgeFaceCount = edgeEnd - edgeAt;
            edgeAt = edgeEnd;
            if (2 != edgeFaceCount)
                continue;

            size_t three = edge.first;
            size_t five = edge.second;
            if (3 != adjacency.valence(three))
                std::swap(three, five);
            if (3 != adjacency.valence(three)
                || 5 != adjacency.valence(five))
                continue;
            if (borderVertices[three] || borderVertices[five])
                continue;

            std::vector<size_t> threeFan;
            std::vector<size_t> fiveFan;
            if (!fanAround(three, &threeFan) || 3 != threeFan.size())
                continue;
            if (!fanAround(five, &fiveFan) || 5 != fiveFan.size())
                continue;
            size_t threeTriangleNum = 0;
            size_t fiveTriangleNum = 0;
            if (!countTriangles(threeFan, &threeTriangleNum)
                || !countTriangles(fiveFan, &fiveTriangleNum))
                continue;
            if (1 != threeTriangleNum || 1 != fiveTriangleNum)
                continue;

            const size_t sharedFace0 = adjacency.edgeFaces[edgeFaceBegin].second;
            const size_t sharedFace1 = adjacency.edgeFaces[edgeFaceBegin + 1].second;
            const auto isShared = [&](size_t face) { return face == sharedFace0 || face == sharedFace1; };
            size_t sharedAt = fiveFan.size();
            for (size_t i = 0; i < fiveFan.size(); ++i) {
                if (isShared(fiveFan[i]) && isShared(fiveFan[(i + 1) % fiveFan.size()])) {
                    sharedAt = i;
                    break;
                }
            }
            if (sharedAt >= fiveFan.size())
                continue;
            const size_t triangleFace = fiveFan[(sharedAt + 3) % fiveFan.size()];
            if (3 != m_remeshedPolygons[triangleFace].size())
                continue;

            int bestScore = 0;
            std::vector<std::vector<size_t>> bestQuads;
            std::vector<size_t> bestRun;
            std::vector<size_t> bestOctagon;
            Vector3 bestPosition;
            for (size_t direction = 0; direction < 2; ++direction) {
                const size_t middleFace = fiveFan[(sharedAt + (0 == direction ? 2 : 4)) % fiveFan.size()];
                if (4 != m_remeshedPolygons[middleFace].size())
                    continue;
                std::vector<size_t> run(threeFan);
                run.push_back(middleFace);
                run.push_back(triangleFace);

                std::set<std::pair<size_t, size_t>> directedEdges;
                for (const auto& faceIndex : run) {
                    const auto& face = m_remeshedPolygons[faceIndex];
                    for (size_t i = 0; i < face.size(); ++i)
                        directedEdges.insert({ face[i], face[(i + 1) % face.size()] });
                }
                std::unordered_map<size_t, size_t> boundaryNext;
                std::vector<Edge> buriedEdges;
                bool simpleBoundary = true;
                for (const auto& directedEdge : directedEdges) {
                    if (directedEdges.end() != directedEdges.find({ directedEdge.second, directedEdge.first })) {
                        if (directedEdge.first < directedEdge.second)
                            buriedEdges.push_back(edgeOf(directedEdge.first, directedEdge.second));
                        continue;
                    }
                    if (!boundaryNext.insert({ directedEdge.first, directedEdge.second }).second) {
                        simpleBoundary = false;
                        break;
                    }
                }
                if (!simpleBoundary || 8 != boundaryNext.size() || 5 != buriedEdges.size())
                    continue;
                bool buriedAtDefect = true;
                std::unordered_map<size_t, size_t> buriedCounts;
                for (const auto& buried : buriedEdges) {
                    if (three != buried.first && three != buried.second
                        && five != buried.first && five != buried.second) {
                        buriedAtDefect = false;
                        break;
                    }
                    ++buriedCounts[buried.first];
                    ++buriedCounts[buried.second];
                }
                if (!buriedAtDefect || 3 != buriedCounts[three])
                    continue;

                std::vector<size_t> octagon;
                octagon.reserve(8);
                size_t walk = five;
                for (size_t i = 0; i < 8; ++i) {
                    octagon.push_back(walk);
                    const auto& findNext = boundaryNext.find(walk);
                    if (boundaryNext.end() == findNext)
                        break;
                    walk = findNext->second;
                }
                if (8 != octagon.size() || walk != five || hasRepeatedVertex(octagon))
                    continue;
                bool touched = false;
                for (const auto& corner : octagon) {
                    if (touchedVertices[corner]) {
                        touched = true;
                        break;
                    }
                }
                if (touched || touchedVertices[three])
                    continue;

                int newScore = 0;
                bool lopsided = false;
                for (size_t i = 0; i < 8 && !lopsided; ++i) {
                    const size_t valence = adjacency.valence(octagon[i])
                        - buriedCounts[octagon[i]] + (0 == i % 2 ? 1 : 0);
                    if (valence < minValence)
                        lopsided = true;
                    newScore += valenceScore(valence);
                }
                if (lopsided)
                    continue;
                int oldScore = valenceScore(adjacency.valence(three));
                for (const auto& corner : octagon)
                    oldScore += valenceScore(adjacency.valence(corner));
                if (newScore > oldScore)
                    continue;
                if (!bestQuads.empty() && newScore >= bestScore)
                    continue;

                addedVertex = m_remeshedVertices.size();
                addedPosition = Vector3();
                for (size_t i = 0; i < 8; i += 2)
                    addedPosition += m_remeshedVertices[octagon[i]];
                addedPosition /= 4.0;

                std::vector<std::vector<size_t>> quads;
                quads.reserve(4);
                for (size_t i = 0; i < 8; i += 2) {
                    quads.push_back({ octagon[i], octagon[(i + 1) % 8],
                        octagon[(i + 2) % 8], addedVertex });
                }

                Vector3 oldNormal;
                for (const auto& faceIndex : run)
                    oldNormal += faceNormal(m_remeshedPolygons[faceIndex]);
                bool shaped = true;
                for (const auto& quad : quads) {
                    if (Vector3::dotProduct(oldNormal, faceNormal(quad)) <= 0.0
                        || existingFaces.end() != existingFaces.find(canonicalFace(quad))) {
                        shaped = false;
                        break;
                    }
                }
                addedVertex = noVertex;
                if (!shaped)
                    continue;

                bestScore = newScore;
                bestQuads = std::move(quads);
                bestRun = std::move(run);
                bestOctagon = std::move(octagon);
                bestPosition = addedPosition;
            }
            if (bestQuads.empty())
                continue;

            addedVertex = m_remeshedVertices.size();
            m_remeshedVertices.push_back(bestPosition);
            for (const auto& quad : bestQuads)
                existingFaces.insert(canonicalFace(quad));
            for (size_t i = 0; i < bestRun.size(); ++i) {
                if (i < bestQuads.size())
                    replacedFaces.insert({ bestRun[i], bestQuads[i] });
                else if (!removedFaces[bestRun[i]]) {
                    removedFaces[bestRun[i]] = 1;
                    ++removedFaceNum;
                }
            }
            for (const auto corner : bestOctagon)
                touchedVertices[corner] = 1;
            touchedVertices[three] = 1;
            mergedVertices.insert(bestOctagon.begin(), bestOctagon.end());
            mergedVertices.insert(addedVertex);
            addedVertex = noVertex;
            ++roundMergeNum;
        }

        if (0 == roundMergeNum)
            break;

        std::vector<std::vector<size_t>> rewritten;
        rewritten.reserve(m_remeshedPolygons.size() - removedFaceNum);
        for (size_t faceIndex = 0; faceIndex < m_remeshedPolygons.size(); ++faceIndex) {
            if (removedFaces[faceIndex])
                continue;
            const auto& findReplaced = replacedFaces.find(faceIndex);
            if (replacedFaces.end() != findReplaced) {
                rewritten.push_back(std::move(findReplaced->second));
                continue;
            }
            rewritten.push_back(std::move(m_remeshedPolygons[faceIndex]));
        }
        m_remeshedPolygons = std::move(rewritten);
        mergeNum += roundMergeNum;
    }

    if (0 == mergeNum)
        return;

    const std::unordered_set<size_t> compactedMergedVertices = compactRemeshedVertices(mergedVertices);

    std::cerr << "Merge three and five valence triangles:" << mergeNum << std::endl;
    rebuildHalfEdges();

    smoothAroundVertices(compactedMergedVertices, 3, 5);
}

void QuadExtractor::collapseThreeValenceCorners()
{
    if (m_remeshedVertices.empty() || m_remeshedPolygons.empty())
        return;

    using Edge = std::pair<size_t, size_t>;
    const auto edgeOf = [](size_t a, size_t b) {
        return std::make_pair(std::min(a, b), std::max(a, b));
    };
    const auto hasRepeatedVertex = [](const std::vector<size_t>& face) {
        std::unordered_set<size_t> vertices(face.begin(), face.end());
        return vertices.size() != face.size();
    };
    const size_t noVertex = std::numeric_limits<size_t>::max();
    Vector3 addedPosition;
    size_t addedVertex = noVertex;
    const auto positionOf = [&](size_t vertex) {
        return vertex == addedVertex ? addedPosition : m_remeshedVertices[vertex];
    };
    const auto faceNormal = [&](const std::vector<size_t>& face) {
        Vector3 normal;
        const auto origin = positionOf(face[0]);
        for (size_t i = 1; i + 1 < face.size(); ++i) {
            normal += Vector3::crossProduct(positionOf(face[i]) - origin,
                positionOf(face[i + 1]) - origin);
        }
        return normal;
    };
    const size_t minSideValence = 5;

    size_t collapseCount = 0;
    std::unordered_set<size_t> collapsedVertices;
    for (;;) {
        const PolygonAdjacency adjacency(m_remeshedPolygons, m_remeshedVertices.size());
        const std::vector<char> borderVertices = adjacency.borderVertices();

        std::vector<char> touchedVertices(adjacency.vertexCount, 0);
        std::unordered_map<size_t, std::vector<size_t>> replacedFaces;
        std::vector<char> removedFaces(m_remeshedPolygons.size(), 0);
        size_t removedFaceNum = 0;
        size_t roundCollapseCount = 0;
        for (size_t faceIndex = 0; faceIndex < m_remeshedPolygons.size(); ++faceIndex) {
            const auto& quad = m_remeshedPolygons[faceIndex];
            if (4 != quad.size() || hasRepeatedVertex(quad))
                continue;
            bool onBorder = false;
            for (const auto& vertex : quad) {
                if (borderVertices[vertex]) {
                    onBorder = true;
                    break;
                }
            }
            if (onBorder)
                continue;
            for (size_t i = 0; i < 4; ++i) {
                const size_t corner = quad[i];
                const size_t leftSide = quad[(i + 1) % 4];
                const size_t opposite = quad[(i + 2) % 4];
                const size_t rightSide = quad[(i + 3) % 4];
                if (3 != adjacency.valence(corner))
                    continue;
                if (3 != adjacency.faceCount(corner))
                    continue;
                if (adjacency.valence(leftSide) < minSideValence
                    || adjacency.valence(rightSide) < minSideValence)
                    continue;
                if (adjacency.adjacent(corner, opposite))
                    continue;
                size_t sharedNum = 0;
                for (const size_t* neighbor = adjacency.neighborsBegin(corner); neighbor != adjacency.neighborsEnd(corner); ++neighbor) {
                    if (adjacency.adjacent(opposite, *neighbor))
                        ++sharedNum;
                }
                if (2 != sharedNum)
                    continue;

                std::vector<size_t> affectedFaces(adjacency.facesBegin(corner), adjacency.facesEnd(corner));
                affectedFaces.insert(affectedFaces.end(),
                    adjacency.facesBegin(opposite), adjacency.facesEnd(opposite));
                std::sort(affectedFaces.begin(), affectedFaces.end());
                affectedFaces.erase(std::unique(affectedFaces.begin(), affectedFaces.end()),
                    affectedFaces.end());
                bool touched = false;
                for (const auto& affected : affectedFaces) {
                    for (const auto& vertex : m_remeshedPolygons[affected]) {
                        if (touchedVertices[vertex]) {
                            touched = true;
                            break;
                        }
                    }
                    if (touched)
                        break;
                }
                if (touched)
                    continue;

                addedVertex = m_remeshedVertices.size();
                addedPosition = (m_remeshedVertices[corner] + m_remeshedVertices[opposite]) * 0.5;

                std::vector<std::vector<size_t>> rewritten;
                rewritten.reserve(affectedFaces.size());
                bool valid = true;
                for (const auto& affected : affectedFaces) {
                    if (faceIndex == affected)
                        continue;
                    const auto& face = m_remeshedPolygons[affected];
                    std::vector<size_t> candidate;
                    candidate.reserve(face.size());
                    for (const auto& vertex : face) {
                        const size_t rewrittenVertex = corner == vertex || opposite == vertex
                            ? addedVertex
                            : vertex;
                        if (candidate.empty() || candidate.back() != rewrittenVertex)
                            candidate.push_back(rewrittenVertex);
                    }
                    if (candidate.size() > 1 && candidate.front() == candidate.back())
                        candidate.pop_back();
                    if (candidate.size() != face.size() || hasRepeatedVertex(candidate)) {
                        valid = false;
                        break;
                    }
                    if (Vector3::dotProduct(faceNormal(face), faceNormal(candidate)) <= 0.0) {
                        valid = false;
                        break;
                    }
                    rewritten.push_back(std::move(candidate));
                }
                if (valid) {
                    FaceSet uniqueFaces;
                    std::map<Edge, size_t> addedEdgeCounts;
                    for (const auto& face : rewritten) {
                        if (!uniqueFaces.insert(canonicalFace(face)).second) {
                            valid = false;
                            break;
                        }
                        for (size_t j = 0; j < face.size() && valid; ++j) {
                            const Edge edge = edgeOf(face[j], face[(j + 1) % face.size()]);
                            if (addedVertex != edge.first && addedVertex != edge.second)
                                continue;
                            if (++addedEdgeCounts[edge] > 2)
                                valid = false;
                        }
                        if (!valid)
                            break;
                    }
                }
                if (!valid) {
                    addedVertex = noVertex;
                    continue;
                }

                m_remeshedVertices.push_back(addedPosition);
                removedFaces[faceIndex] = 1;
                ++removedFaceNum;
                size_t rewrittenIndex = 0;
                for (const auto& affected : affectedFaces) {
                    if (faceIndex == affected)
                        continue;
                    for (const auto& vertex : m_remeshedPolygons[affected])
                        touchedVertices[vertex] = 1;
                    replacedFaces.insert({ affected, std::move(rewritten[rewrittenIndex++]) });
                }
                for (const auto& vertex : quad)
                    touchedVertices[vertex] = 1;
                collapsedVertices.insert(addedVertex);
                collapsedVertices.insert(leftSide);
                collapsedVertices.insert(rightSide);
                addedVertex = noVertex;
                ++roundCollapseCount;
                break;
            }
        }

        if (0 == roundCollapseCount)
            break;

        std::vector<std::vector<size_t>> rewritten;
        rewritten.reserve(m_remeshedPolygons.size() - removedFaceNum);
        for (size_t faceIndex = 0; faceIndex < m_remeshedPolygons.size(); ++faceIndex) {
            if (removedFaces[faceIndex])
                continue;
            const auto& findReplaced = replacedFaces.find(faceIndex);
            if (replacedFaces.end() != findReplaced) {
                rewritten.push_back(std::move(findReplaced->second));
                continue;
            }
            rewritten.push_back(std::move(m_remeshedPolygons[faceIndex]));
        }
        m_remeshedPolygons = std::move(rewritten);
        collapseCount += roundCollapseCount;
    }

    if (0 == collapseCount)
        return;

    const std::unordered_set<size_t> compactedCollapsedVertices = compactRemeshedVertices(collapsedVertices);

    std::cerr << "Collapse three valence corners:" << collapseCount << std::endl;
    rebuildHalfEdges();

    smoothAroundVertices(compactedCollapsedVertices, 3, 5);
}

void QuadExtractor::splitHighValenceTriangleFans()
{
    if (m_remeshedVertices.empty() || m_remeshedPolygons.empty())
        return;

    using Edge = std::pair<size_t, size_t>;
    const auto edgeOf = [](size_t a, size_t b) {
        return std::make_pair(std::min(a, b), std::max(a, b));
    };
    const auto hasRepeatedVertex = [](const std::vector<size_t>& face) {
        std::unordered_set<size_t> vertices(face.begin(), face.end());
        return vertices.size() != face.size();
    };
    const size_t noVertex = std::numeric_limits<size_t>::max();
    Vector3 addedPosition;
    size_t addedVertex = noVertex;
    const auto positionOf = [&](size_t vertex) {
        return vertex == addedVertex ? addedPosition : m_remeshedVertices[vertex];
    };
    const auto faceNormal = [&](const std::vector<size_t>& face) {
        Vector3 normal;
        const auto origin = positionOf(face[0]);
        for (size_t i = 1; i + 1 < face.size(); ++i) {
            normal += Vector3::crossProduct(positionOf(face[i]) - origin,
                positionOf(face[i + 1]) - origin);
        }
        return normal;
    };
    const auto valenceScore = [](size_t valence) {
        return valence > 4 ? (int)(valence - 4) : (int)(4 - valence);
    };
    const size_t minValence = 3;
    const size_t minFanValence = 5;
    const int trianglePayment = 2;

    size_t splitNum = 0;
    std::unordered_set<size_t> splitVertices;
    for (;;) {
        const PolygonAdjacency adjacency(m_remeshedPolygons, m_remeshedVertices.size());
        const std::vector<char> borderVertices = adjacency.borderVertices();

        const auto fanAround = [&](size_t vertex, std::vector<size_t>* fan) {
            fan->clear();
            const size_t faceCount = adjacency.faceCount(vertex);
            if (0 == faceCount)
                return false;
            const size_t startFace = *adjacency.facesBegin(vertex);
            size_t currentFace = startFace;
            for (;;) {
                fan->push_back(currentFace);
                if (fan->size() > faceCount)
                    return false;
                const auto& face = m_remeshedPolygons[currentFace];
                size_t at = face.size();
                for (size_t i = 0; i < face.size(); ++i) {
                    if (vertex == face[i]) {
                        at = i;
                        break;
                    }
                }
                if (at >= face.size())
                    return false;
                const auto incident = adjacency.facesOfEdge(vertex, face[(at + 1) % face.size()]);
                if (2 != incident.second)
                    return false;
                const size_t incident0 = adjacency.edgeFaces[incident.first].second;
                const size_t incident1 = adjacency.edgeFaces[incident.first + 1].second;
                currentFace = incident0 == currentFace ? incident1 : incident0;
                if (currentFace == startFace)
                    break;
            }
            return fan->size() == faceCount;
        };

        std::vector<char> touchedVertices(adjacency.vertexCount, 0);
        size_t roundSplitNum = 0;
        for (size_t vertex = 0; vertex < adjacency.vertexCount; ++vertex) {
            if (0 == adjacency.valence(vertex) || adjacency.valence(vertex) < minFanValence)
                continue;
            if (touchedVertices[vertex] || borderVertices[vertex])
                continue;
            std::vector<size_t> fan;
            if (!fanAround(vertex, &fan) || fan.size() != adjacency.valence(vertex))
                continue;

            int bestScore = 0;
            std::vector<std::vector<size_t>> bestQuads;
            std::vector<size_t> bestRun;
            std::vector<size_t> bestOctagon;
            Vector3 bestPosition;
            for (size_t runStart = 0; runStart < fan.size(); ++runStart) {
                const size_t oddSize = m_remeshedPolygons[fan[runStart]].size();
                if (3 != oddSize && 4 != oddSize)
                    continue;
                const size_t evenSize = 3 == oddSize ? 4 : 3;
                std::vector<size_t> run;
                run.reserve(4);
                for (size_t i = 0; i < 4; ++i) {
                    const size_t faceIndex = fan[(runStart + i) % fan.size()];
                    const auto& face = m_remeshedPolygons[faceIndex];
                    if (face.size() != (0 == i % 2 ? oddSize : evenSize)
                        || hasRepeatedVertex(face))
                        break;
                    run.push_back(faceIndex);
                }
                if (4 != run.size())
                    continue;

                std::set<std::pair<size_t, size_t>> directedEdges;
                for (const auto& faceIndex : run) {
                    const auto& face = m_remeshedPolygons[faceIndex];
                    for (size_t i = 0; i < face.size(); ++i)
                        directedEdges.insert({ face[i], face[(i + 1) % face.size()] });
                }
                std::unordered_map<size_t, size_t> boundaryNext;
                std::vector<Edge> buriedEdges;
                bool simpleBoundary = true;
                for (const auto& directedEdge : directedEdges) {
                    if (directedEdges.end() != directedEdges.find({ directedEdge.second, directedEdge.first })) {
                        if (directedEdge.first < directedEdge.second)
                            buriedEdges.push_back(edgeOf(directedEdge.first, directedEdge.second));
                        continue;
                    }
                    if (!boundaryNext.insert({ directedEdge.first, directedEdge.second }).second) {
                        simpleBoundary = false;
                        break;
                    }
                }
                if (!simpleBoundary || 8 != boundaryNext.size() || 3 != buriedEdges.size())
                    continue;
                bool buriedAtFanVertex = true;
                std::unordered_map<size_t, size_t> buriedCounts;
                for (const auto& buried : buriedEdges) {
                    if (vertex != buried.first && vertex != buried.second) {
                        buriedAtFanVertex = false;
                        break;
                    }
                    ++buriedCounts[buried.first];
                    ++buriedCounts[buried.second];
                }
                if (!buriedAtFanVertex)
                    continue;

                std::vector<size_t> octagon;
                octagon.reserve(8);
                size_t walk = vertex;
                for (size_t i = 0; i < 8; ++i) {
                    octagon.push_back(walk);
                    const auto& findNext = boundaryNext.find(walk);
                    if (boundaryNext.end() == findNext)
                        break;
                    walk = findNext->second;
                }
                if (8 != octagon.size() || walk != vertex || hasRepeatedVertex(octagon))
                    continue;
                const size_t brokenAt = octagon[4];
                if (buriedEdges.end() == std::find(buriedEdges.begin(), buriedEdges.end(), edgeOf(vertex, brokenAt)))
                    continue;
                bool touched = false;
                for (const auto& corner : octagon) {
                    if (touchedVertices[corner]) {
                        touched = true;
                        break;
                    }
                }
                if (touched)
                    continue;

                int newScore = 0;
                bool lopsided = false;
                for (size_t i = 0; i < 8 && !lopsided; ++i) {
                    const size_t valence = adjacency.valence(octagon[i])
                        - buriedCounts[octagon[i]] + (0 == i % 2 ? 1 : 0);
                    if (valence < minValence)
                        lopsided = true;
                    newScore += valenceScore(valence);
                }
                if (lopsided)
                    continue;
                int oldScore = trianglePayment;
                for (const auto& corner : octagon)
                    oldScore += valenceScore(adjacency.valence(corner));
                if (newScore > oldScore)
                    continue;
                if (!bestQuads.empty() && newScore >= bestScore)
                    continue;

                addedVertex = m_remeshedVertices.size();
                addedPosition = (m_remeshedVertices[vertex] + m_remeshedVertices[brokenAt]) * 0.5;

                std::vector<std::vector<size_t>> quads;
                quads.reserve(4);
                for (size_t i = 0; i < 8; i += 2) {
                    quads.push_back({ octagon[i], octagon[(i + 1) % 8],
                        octagon[(i + 2) % 8], addedVertex });
                }

                Vector3 oldNormal;
                for (const auto& faceIndex : run)
                    oldNormal += faceNormal(m_remeshedPolygons[faceIndex]);
                bool shaped = true;
                for (const auto& quad : quads) {
                    if (Vector3::dotProduct(oldNormal, faceNormal(quad)) <= 0.0) {
                        shaped = false;
                        break;
                    }
                }
                addedVertex = noVertex;
                if (!shaped)
                    continue;

                bestScore = newScore;
                bestQuads = std::move(quads);
                bestRun = std::move(run);
                bestOctagon = std::move(octagon);
                bestPosition = addedPosition;
            }
            if (bestQuads.empty())
                continue;

            splitVertices.insert(m_remeshedVertices.size());
            m_remeshedVertices.push_back(bestPosition);
            for (size_t i = 0; i < bestRun.size(); ++i)
                m_remeshedPolygons[bestRun[i]] = bestQuads[i];
            for (const auto corner : bestOctagon)
                touchedVertices[corner] = 1;
            splitVertices.insert(bestOctagon.begin(), bestOctagon.end());
            ++roundSplitNum;
        }

        if (0 == roundSplitNum)
            break;
        splitNum += roundSplitNum;
    }

    if (0 == splitNum)
        return;

    std::cerr << "Split high valence triangle fans:" << splitNum << std::endl;
    rebuildHalfEdges();

    smoothAroundVertices(splitVertices, 3, 5);
}

void QuadExtractor::collapseThreeValenceEdgePairs()
{
    if (m_remeshedVertices.empty() || m_remeshedPolygons.empty())
        return;

    using Edge = std::pair<size_t, size_t>;
    const auto edgeOf = [](size_t a, size_t b) {
        return std::make_pair(std::min(a, b), std::max(a, b));
    };
    const auto hasRepeatedVertex = [](const std::vector<size_t>& face) {
        std::unordered_set<size_t> vertices(face.begin(), face.end());
        return vertices.size() != face.size();
    };
    const auto faceNormal = [this](const std::vector<size_t>& face) {
        Vector3 normal;
        const auto origin = m_remeshedVertices[face[0]];
        for (size_t i = 1; i + 1 < face.size(); ++i) {
            normal += Vector3::crossProduct(m_remeshedVertices[face[i]] - origin,
                m_remeshedVertices[face[i + 1]] - origin);
        }
        return normal;
    };
    const auto valenceScore = [](size_t valence) {
        return valence > 4 ? (int)(valence - 4) : (int)(4 - valence);
    };
    const auto cornerScore = [this](const std::vector<size_t>& quad) {
        double total = 0.0;
        for (size_t i = 0; i < quad.size(); ++i) {
            const size_t h = (i + quad.size() - 1) % quad.size();
            const size_t j = (i + 1) % quad.size();
            const auto left = (m_remeshedVertices[quad[h]] - m_remeshedVertices[quad[i]]).normalized();
            const auto right = (m_remeshedVertices[quad[j]] - m_remeshedVertices[quad[i]]).normalized();
            total += std::abs(Vector3::dotProduct(left, right));
        }
        return -total / quad.size();
    };
    const size_t minValence = 3;
    const size_t hexagonSize = 6;
    const size_t patchFaceNum = 4;
    const size_t patchBuriedEdgeNum = 5;
    const double maximumSagittaRatio = 0.4;

    size_t collapseCount = 0;
    std::unordered_set<size_t> collapsedVertices;
    for (;;) {
        const PolygonAdjacency adjacency(m_remeshedPolygons, m_remeshedVertices.size());
        const std::vector<char> borderVertices = adjacency.borderVertices();

        const auto flowScoreAt = [&](size_t vertex, const Vector3& direction,
                                     const std::array<size_t, 4>& skipNeighbors) {
            double best = -1.0;
            bool found = false;
            for (const size_t* it = adjacency.neighborsBegin(vertex); it != adjacency.neighborsEnd(vertex); ++it) {
                const size_t neighbor = *it;
                if (skipNeighbors.end() != std::find(skipNeighbors.begin(), skipNeighbors.end(), neighbor))
                    continue;
                const auto incoming = (m_remeshedVertices[vertex] - m_remeshedVertices[neighbor]).normalized();
                const double score = Vector3::dotProduct(incoming, direction);
                if (score > best)
                    best = score;
                found = true;
            }
            return found ? best : 0.0;
        };

        std::vector<char> touchedVertices(adjacency.vertexCount, 0);
        std::vector<char> removedFaces(m_remeshedPolygons.size(), 0);
        size_t removedFaceNum = 0;
        std::vector<std::vector<size_t>> addedFaces;
        size_t roundCollapseCount = 0;
        for (size_t edgeAt = 0; edgeAt < adjacency.edgeFaces.size();) {
            const Edge edge = adjacency.edgeFaces[edgeAt].first;
            size_t edgeEnd = edgeAt;
            while (edgeEnd < adjacency.edgeFaces.size() && adjacency.edgeFaces[edgeEnd].first == edge)
                ++edgeEnd;
            const size_t edgeFaceCount = edgeEnd - edgeAt;
            edgeAt = edgeEnd;
            if (2 != edgeFaceCount)
                continue;
            const size_t first = edge.first;
            const size_t second = edge.second;
            if (3 != adjacency.valence(first) || 3 != adjacency.valence(second))
                continue;
            if (3 != adjacency.faceCount(first) || 3 != adjacency.faceCount(second))
                continue;

            std::vector<size_t> patchFaces(adjacency.facesBegin(first), adjacency.facesEnd(first));
            patchFaces.insert(patchFaces.end(),
                adjacency.facesBegin(second), adjacency.facesEnd(second));
            std::sort(patchFaces.begin(), patchFaces.end());
            patchFaces.erase(std::unique(patchFaces.begin(), patchFaces.end()), patchFaces.end());
            if (patchFaceNum != patchFaces.size())
                continue;
            bool usable = true;
            for (const auto& faceIndex : patchFaces) {
                const auto& face = m_remeshedPolygons[faceIndex];
                if (4 != face.size() || hasRepeatedVertex(face)) {
                    usable = false;
                    break;
                }
                for (const auto& vertex : face) {
                    if (borderVertices[vertex] || touchedVertices[vertex]) {
                        usable = false;
                        break;
                    }
                }
                if (!usable)
                    break;
            }
            if (!usable)
                continue;

            std::set<std::pair<size_t, size_t>> directedEdges;
            for (const auto& faceIndex : patchFaces) {
                const auto& face = m_remeshedPolygons[faceIndex];
                for (size_t i = 0; i < face.size(); ++i)
                    directedEdges.insert({ face[i], face[(i + 1) % face.size()] });
            }
            std::map<size_t, size_t> boundaryNext;
            std::unordered_map<size_t, size_t> buriedCounts;
            size_t buriedEdgeNum = 0;
            bool simpleBoundary = true;
            for (const auto& directedEdge : directedEdges) {
                if (directedEdges.end() != directedEdges.find({ directedEdge.second, directedEdge.first })) {
                    if (directedEdge.first < directedEdge.second) {
                        ++buriedEdgeNum;
                        ++buriedCounts[directedEdge.first];
                        ++buriedCounts[directedEdge.second];
                    }
                    continue;
                }
                if (!boundaryNext.insert({ directedEdge.first, directedEdge.second }).second) {
                    simpleBoundary = false;
                    break;
                }
            }
            if (!simpleBoundary || hexagonSize != boundaryNext.size()
                || patchBuriedEdgeNum != buriedEdgeNum)
                continue;

            std::vector<size_t> hexagon;
            hexagon.reserve(hexagonSize);
            const size_t start = boundaryNext.begin()->first;
            size_t walk = start;
            for (size_t i = 0; i < hexagonSize; ++i) {
                hexagon.push_back(walk);
                const auto& findNext = boundaryNext.find(walk);
                if (boundaryNext.end() == findNext)
                    break;
                walk = findNext->second;
            }
            if (hexagonSize != hexagon.size() || walk != start || hasRepeatedVertex(hexagon))
                continue;

            int oldScore = valenceScore(adjacency.valence(first))
                + valenceScore(adjacency.valence(second));
            for (const auto& corner : hexagon)
                oldScore += valenceScore(adjacency.valence(corner));
            Vector3 oldNormal;
            for (const auto& faceIndex : patchFaces)
                oldNormal += faceNormal(m_remeshedPolygons[faceIndex]);

            int bestScore = 0;
            double bestFlow = 0.0;
            std::vector<std::vector<size_t>> bestQuads;
            for (size_t i = 0; i < hexagonSize / 2; ++i) {
                const size_t across = i + hexagonSize / 2;
                const size_t corner = hexagon[i];
                const size_t opposite = hexagon[across];
                if (adjacency.adjacent(corner, opposite))
                    continue;

                int newScore = 0;
                bool lopsided = false;
                for (size_t j = 0; j < hexagonSize && !lopsided; ++j) {
                    const size_t valence = adjacency.valence(hexagon[j])
                        - buriedCounts[hexagon[j]] + (i == j || across == j ? 1 : 0);
                    if (valence < minValence)
                        lopsided = true;
                    newScore += valenceScore(valence);
                }
                if (lopsided || newScore > oldScore)
                    continue;

                std::vector<std::vector<size_t>> quads = {
                    { corner, hexagon[(i + 1) % hexagonSize],
                        hexagon[(i + 2) % hexagonSize], opposite },
                    { opposite, hexagon[(across + 1) % hexagonSize],
                        hexagon[(across + 2) % hexagonSize], corner }
                };
                bool folded = false;
                for (const auto& quad : quads) {
                    if (Vector3::dotProduct(oldNormal, faceNormal(quad)) <= 0.0) {
                        folded = true;
                        break;
                    }
                }
                if (folded)
                    continue;

                const auto span = m_remeshedVertices[opposite] - m_remeshedVertices[corner];
                const auto direction = span.normalized();
                const std::array<size_t, 4> cornerSkip = {
                    hexagon[(i + 1) % hexagonSize],
                    hexagon[(i + hexagonSize - 1) % hexagonSize], first, second
                };
                const std::array<size_t, 4> oppositeSkip = {
                    hexagon[(across + 1) % hexagonSize],
                    hexagon[(across + hexagonSize - 1) % hexagonSize], first, second
                };
                double newFlow = flowScoreAt(corner, direction, cornerSkip)
                    + flowScoreAt(opposite, -direction, oppositeSkip);
                for (const auto& quad : quads)
                    newFlow += cornerScore(quad);
                if (!bestQuads.empty()
                    && (newScore > bestScore
                        || (newScore == bestScore && newFlow <= bestFlow)))
                    continue;

                bestScore = newScore;
                bestFlow = newFlow;
                bestQuads = std::move(quads);
            }
            if (bestQuads.empty())
                continue;
            // The two quads span the hexagon through its middle, where the
            // collapsed pair sat.  On a flat or gently curved patch that
            // middle is near the new diagonal's midpoint; on a strip or tube
            // about two quads wide the hexagon wraps round it, the diagonal
            // cuts through the inside, and repeated collapses ate thin vines
            // (8-10 % of their faces at 3k-6k) and capsules (70 -> 6 faces).
            // Offset of that middle over the diagonal, measured: >= 0.45 on most
            // sword-vine collapses, < 0.25 on demosthenes; 0.4 kept the vines
            // with fewer extra valence-3 pairs than 0.25.
            {
                const auto& diagonal = bestQuads[0];
                const Vector3 middle = (m_remeshedVertices[diagonal[0]] + m_remeshedVertices[diagonal[3]]) * 0.5;
                const Vector3 pair = (m_remeshedVertices[first] + m_remeshedVertices[second]) * 0.5;
                const double span = (m_remeshedVertices[diagonal[3]] - m_remeshedVertices[diagonal[0]]).length();
                if ((middle - pair).length() > maximumSagittaRatio * span)
                    continue;
            }

            for (const auto& faceIndex : patchFaces) {
                if (!removedFaces[faceIndex]) {
                    removedFaces[faceIndex] = 1;
                    ++removedFaceNum;
                }
                for (const auto& vertex : m_remeshedPolygons[faceIndex])
                    touchedVertices[vertex] = 1;
            }
            for (auto& quad : bestQuads)
                addedFaces.push_back(std::move(quad));
            collapsedVertices.insert(hexagon.begin(), hexagon.end());
            ++roundCollapseCount;
        }

        if (0 == roundCollapseCount)
            break;

        std::vector<std::vector<size_t>> rewritten;
        rewritten.reserve(m_remeshedPolygons.size() - removedFaceNum + addedFaces.size());
        for (size_t faceIndex = 0; faceIndex < m_remeshedPolygons.size(); ++faceIndex) {
            if (removedFaces[faceIndex])
                continue;
            rewritten.push_back(std::move(m_remeshedPolygons[faceIndex]));
        }
        for (auto& face : addedFaces)
            rewritten.push_back(std::move(face));
        m_remeshedPolygons = std::move(rewritten);
        collapseCount += roundCollapseCount;
    }

    if (0 == collapseCount)
        return;

    const std::unordered_set<size_t> compactedCollapsedVertices = compactRemeshedVertices(collapsedVertices);

    std::cerr << "Collapse three valence edge pairs:" << collapseCount << std::endl;
    rebuildHalfEdges();

    smoothAroundVertices(compactedCollapsedVertices, 3, 5);
}

void QuadExtractor::switchHighValenceEdges()
{
    if (m_remeshedVertices.empty() || m_remeshedPolygons.empty())
        return;

    using Edge = std::pair<size_t, size_t>;
    const auto edgeOf = [](size_t a, size_t b) {
        return std::make_pair(std::min(a, b), std::max(a, b));
    };
    const auto findDirectedEdge = [](const std::vector<size_t>& face, size_t from, size_t to) {
        for (size_t i = 0; i < face.size(); ++i) {
            if (from == face[i] && to == face[(i + 1) % face.size()])
                return i;
        }
        return face.size();
    };
    const auto faceNormal = [&](const std::vector<size_t>& face) {
        Vector3 normal;
        for (size_t i = 1; i + 1 < face.size(); ++i) {
            normal += Vector3::crossProduct(
                m_remeshedVertices[face[i]] - m_remeshedVertices[face[0]],
                m_remeshedVertices[face[i + 1]] - m_remeshedVertices[face[0]]);
        }
        return normal;
    };
    const auto cornerScore = [&](const std::vector<size_t>& quad) {
        double total = 0.0;
        for (size_t i = 0; i < quad.size(); ++i) {
            size_t h = (i + quad.size() - 1) % quad.size();
            size_t j = (i + 1) % quad.size();
            auto left = (m_remeshedVertices[quad[h]] - m_remeshedVertices[quad[i]]).normalized();
            auto right = (m_remeshedVertices[quad[j]] - m_remeshedVertices[quad[i]]).normalized();
            total += std::abs(Vector3::dotProduct(left, right));
        }
        return -total / quad.size();
    };
    // How far a point is from the four neighbors a quad point wants
    const auto valenceScore = [](size_t valence) {
        return valence > 4 ? (int)(valence - 4) : (int)(4 - valence);
    };

    // Two quads sharing an edge make a hexagon with three diagonals, the shared
    // edge being one of them. Switching to another diagonal takes one neighbor
    // away from each end of the shared edge and hands one to each end of the new
    // diagonal, no point is added, removed or moved
    size_t switchNum = 0;
    std::unordered_set<size_t> switchedVertices;
    for (;;) {
        const PolygonAdjacency adjacency(m_remeshedPolygons, m_remeshedVertices.size());

        // Four neighbors is the wrong target on a border, leave those alone
        const std::vector<char> borderVertices = adjacency.borderVertices();

        FaceSet existingFaces;
        existingFaces.reserve(m_remeshedPolygons.size() * 2);
        for (const auto& face : m_remeshedPolygons)
            existingFaces.insert(canonicalFace(face));

        // A second switch reaching into the same hexagon would work off the face
        // indices and the valences the first one left behind
        std::vector<char> touchedVertices(adjacency.vertexCount, 0);
        size_t roundSwitchNum = 0;
        for (size_t edgeAt = 0; edgeAt < adjacency.edgeFaces.size();) {
            const Edge edge = adjacency.edgeFaces[edgeAt].first;
            size_t edgeEnd = edgeAt;
            while (edgeEnd < adjacency.edgeFaces.size() && adjacency.edgeFaces[edgeEnd].first == edge)
                ++edgeEnd;
            const size_t edgeFaceBegin = edgeAt;
            const size_t edgeFaceCount = edgeEnd - edgeAt;
            edgeAt = edgeEnd;
            if (2 != edgeFaceCount)
                continue;

            const size_t a = edge.first;
            const size_t b = edge.second;
            const size_t aValence = adjacency.valence(a);
            const size_t bValence = adjacency.valence(b);
            if (aValence <= 4 || bValence <= 4)
                continue;
            if (borderVertices[a] || borderVertices[b])
                continue;

            size_t first = adjacency.edgeFaces[edgeFaceBegin].second;
            size_t second = adjacency.edgeFaces[edgeFaceBegin + 1].second;
            if (4 != m_remeshedPolygons[first].size()
                || 4 != m_remeshedPolygons[second].size())
                continue;
            size_t firstEntry = findDirectedEdge(m_remeshedPolygons[first], a, b);
            if (firstEntry >= m_remeshedPolygons[first].size()) {
                std::swap(first, second);
                firstEntry = findDirectedEdge(m_remeshedPolygons[first], a, b);
            }
            const size_t secondEntry = findDirectedEdge(m_remeshedPolygons[second], b, a);
            if (firstEntry >= m_remeshedPolygons[first].size()
                || secondEntry >= m_remeshedPolygons[second].size())
                continue;

            // The hexagon runs b, c, d, a, e, f, keeping the winding of both quads
            const auto& firstFace = m_remeshedPolygons[first];
            const auto& secondFace = m_remeshedPolygons[second];
            const size_t c = firstFace[(firstEntry + 2) % 4];
            const size_t d = firstFace[(firstEntry + 3) % 4];
            const size_t e = secondFace[(secondEntry + 2) % 4];
            const size_t f = secondFace[(secondEntry + 3) % 4];
            std::array<size_t, 6> hexagon = { a, b, c, d, e, f };
            std::sort(hexagon.begin(), hexagon.end());
            if (hexagon.end() != std::adjacent_find(hexagon.begin(), hexagon.end()))
                continue;
            bool touched = false;
            for (const auto& vertex : hexagon) {
                if (vertex < touchedVertices.size() && touchedVertices[vertex]) {
                    touched = true;
                    break;
                }
            }
            if (touched)
                continue;

            const Vector3 oldNormal = faceNormal(firstFace) + faceNormal(secondFace);
            const int oldValenceScore = valenceScore(aValence) + valenceScore(bValence);

            int bestGain = 0;
            double bestShape = 0.0;
            std::vector<size_t> bestFace1;
            std::vector<size_t> bestFace2;
            for (size_t candidate = 0; candidate < 2; ++candidate) {
                const size_t x = 0 == candidate ? c : d;
                const size_t y = 0 == candidate ? e : f;
                if (borderVertices[x] || borderVertices[y])
                    continue;
                // The new diagonal would land on an edge which is already there
                if (adjacency.adjacent(x, y))
                    continue;
                const size_t xValence = adjacency.valence(x);
                const size_t yValence = adjacency.valence(y);
                const int gain = oldValenceScore + valenceScore(xValence) + valenceScore(yValence)
                    - (valenceScore(aValence - 1) + valenceScore(bValence - 1)
                        + valenceScore(xValence + 1) + valenceScore(yValence + 1));
                if (gain <= 0)
                    continue;
                std::vector<size_t> face1 = 0 == candidate
                    ? std::vector<size_t> { c, d, a, e }
                    : std::vector<size_t> { d, a, e, f };
                std::vector<size_t> face2 = 0 == candidate
                    ? std::vector<size_t> { e, f, b, c }
                    : std::vector<size_t> { f, b, c, d };
                if (Vector3::dotProduct(oldNormal, faceNormal(face1)) <= 0.0
                    || Vector3::dotProduct(oldNormal, faceNormal(face2)) <= 0.0)
                    continue;
                if (existingFaces.end() != existingFaces.find(canonicalFace(face1))
                    || existingFaces.end() != existingFaces.find(canonicalFace(face2)))
                    continue;
                const double shape = cornerScore(face1) + cornerScore(face2);
                if (gain < bestGain || (gain == bestGain && shape <= bestShape))
                    continue;
                bestGain = gain;
                bestShape = shape;
                bestFace1 = std::move(face1);
                bestFace2 = std::move(face2);
            }
            if (bestFace1.empty())
                continue;

            existingFaces.erase(canonicalFace(firstFace));
            existingFaces.erase(canonicalFace(secondFace));
            existingFaces.insert(canonicalFace(bestFace1));
            existingFaces.insert(canonicalFace(bestFace2));
            m_remeshedPolygons[first] = std::move(bestFace1);
            m_remeshedPolygons[second] = std::move(bestFace2);
            for (const auto vertex : hexagon) {
                touchedVertices[vertex] = 1;
                switchedVertices.insert(vertex);
            }
            ++roundSwitchNum;
        }

        if (0 == roundSwitchNum)
            break;
        switchNum += roundSwitchNum;
    }

    if (0 == switchNum)
        return;

    std::cerr << "Switch high valence edges:" << switchNum << std::endl;
    rebuildHalfEdges();

    // The switched quads kept their points, pull the reconnected patches back
    // into shape
    smoothAroundVertices(switchedVertices, 3, 5);
}

// Drops the points no face uses and numbers the rest in the order the faces
// first use them; returns the new numbers of the tracked points still in use.
std::unordered_set<size_t> QuadExtractor::compactRemeshedVertices(const std::unordered_set<size_t>& tracked)
{
    const size_t unused = std::numeric_limits<size_t>::max();
    std::vector<size_t> oldToNew(m_remeshedVertices.size(), unused);
    std::vector<Vector3> compactedVertices;
    for (const auto& face : m_remeshedPolygons) {
        for (const auto vertex : face) {
            if (unused != oldToNew[vertex])
                continue;
            oldToNew[vertex] = compactedVertices.size();
            compactedVertices.push_back(m_remeshedVertices[vertex]);
        }
    }
    for (auto& face : m_remeshedPolygons) {
        for (auto& vertex : face)
            vertex = oldToNew[vertex];
    }
    m_remeshedVertices = std::move(compactedVertices);
    std::unordered_set<size_t> compacted;
    for (const auto& vertex : tracked) {
        if (vertex < oldToNew.size() && unused != oldToNew[vertex])
            compacted.insert(oldToNew[vertex]);
    }
    return compacted;
}

void QuadExtractor::smoothAroundVertices(const std::unordered_set<size_t>& seedVertices,
    size_t rings, size_t iterations)
{
    if (seedVertices.empty() || m_remeshedPolygons.empty())
        return;

    const PolygonAdjacency adjacency(m_remeshedPolygons, m_remeshedVertices.size());

    // Rings of faces grown from the seed points, the vertices sitting on the outer
    // border of the patch anchor the smoothing
    std::vector<char> patchFaces(m_remeshedPolygons.size(), 0);
    std::vector<char> inFrontier(adjacency.vertexCount, 0);
    std::vector<size_t> frontier;
    for (const auto& vertex : seedVertices) {
        if (0 == adjacency.faceCount(vertex))
            continue;
        inFrontier[vertex] = 1;
        frontier.push_back(vertex);
    }
    for (size_t ring = 0; ring < rings && !frontier.empty(); ++ring) {
        std::vector<size_t> nextFrontier;
        std::vector<char> inNext(adjacency.vertexCount, 0);
        for (const auto& vertex : frontier) {
            for (const size_t* face = adjacency.facesBegin(vertex); face != adjacency.facesEnd(vertex); ++face) {
                if (patchFaces[*face])
                    continue;
                patchFaces[*face] = 1;
                for (const auto& neighborVertex : m_remeshedPolygons[*face]) {
                    if (!inNext[neighborVertex]) {
                        inNext[neighborVertex] = 1;
                        nextFrontier.push_back(neighborVertex);
                    }
                }
            }
        }
        frontier = std::move(nextFrontier);
    }

    // Points of the patch that only touch patch faces
    std::vector<char> movableVertices(m_remeshedVertices.size(), 0);
    bool anyMovable = false;
    for (size_t faceIndex = 0; faceIndex < m_remeshedPolygons.size(); ++faceIndex) {
        if (!patchFaces[faceIndex])
            continue;
        for (const auto& vertex : m_remeshedPolygons[faceIndex]) {
            if (vertex >= movableVertices.size() || movableVertices[vertex])
                continue;
            bool onPatchBorder = false;
            for (const size_t* face = adjacency.facesBegin(vertex); face != adjacency.facesEnd(vertex); ++face) {
                if (!patchFaces[*face]) {
                    onPatchBorder = true;
                    break;
                }
            }
            if (!onPatchBorder) {
                movableVertices[vertex] = 1;
                anyMovable = true;
            }
        }
    }

    if (!anyMovable)
        return;

    smoothAndProject(iterations, &movableVertices);
}

void QuadExtractor::cleanupTriangles()
{
    if (m_remeshedVertices.empty() || m_remeshedPolygons.empty())
        return;
    if (std::none_of(m_remeshedPolygons.begin(), m_remeshedPolygons.end(),
            [](const std::vector<size_t>& face) { return 3 == face.size(); }))
        return;

    using Edge = std::pair<size_t, size_t>;
    const auto edgeOf = [](size_t a, size_t b) {
        return std::make_pair(std::min(a, b), std::max(a, b));
    };
    const auto faceHasRepeatedVertex = [](const std::vector<size_t>& face) {
        std::set<size_t> vertices(face.begin(), face.end());
        return vertices.size() != face.size();
    };
    const auto polygonNormal = [](const std::vector<Vector3>& positions) {
        Vector3 normal;
        for (size_t i = 1; i + 1 < positions.size(); ++i) {
            normal += Vector3::crossProduct(positions[i] - positions[0],
                positions[i + 1] - positions[0]);
        }
        return normal;
    };

    // The route of a triangle is the ladder of edges crossing the quad strip that
    // leads to the nearest sink, a border or another non quad face. Every rung of
    // the ladder collapses in the same step: the strip closes up, the sink loses
    // one side, and the valence of the vertices along the way is left untouched
    // because each pair of side edges merges together with its rung.
    // Collapsing one rung at a time instead lets the surviving vertex take part in
    // the next collapse as well, which grows a fan of slivers around a single point
    const size_t maxRouteLength = 20;
    const size_t noFace = std::numeric_limits<size_t>::max();

    // Each round collapses the shortest route of the whole mesh (ties go to the
    // earlier face, then the earlier edge of it). Faces keep their index while
    // the rounds run, a dissolved face is only marked, so the face order the
    // ties depend on is the order of the faces still alive. A collapse changes
    // only the faces around the rung vertices, so only the routes that looked at
    // one of those faces are walked again.
    auto& polygons = m_remeshedPolygons;
    const size_t faceCount = polygons.size();
    std::vector<char> alive(faceCount, 1);

    struct EdgeHash {
        size_t operator()(const Edge& edge) const
        {
            return std::hash<size_t>()(edge.first * 0x9e3779b97f4a7c15ULL ^ edge.second);
        }
    };
    // Faces of every edge in face order, a face as often as it runs along the
    // edge, as the sorted edge face list lists them
    std::unordered_map<Edge, std::vector<size_t>, EdgeHash> edgeFaces;
    edgeFaces.reserve(faceCount * 2);
    std::vector<std::vector<size_t>> vertexFaces(m_remeshedVertices.size());
    size_t repeatedFaceCount = 0;
    const auto addFace = [&](size_t f) {
        const auto& face = polygons[f];
        for (size_t i = 0; i < face.size(); ++i) {
            auto& faces = edgeFaces[edgeOf(face[i], face[(i + 1) % face.size()])];
            faces.insert(std::upper_bound(faces.begin(), faces.end(), f), f);
            vertexFaces[face[i]].push_back(f);
        }
        if (faceHasRepeatedVertex(face))
            ++repeatedFaceCount;
    };
    // vertexFaces is left as it is, readers check that the face still holds the vertex
    const auto removeFace = [&](size_t f) {
        const auto& face = polygons[f];
        for (size_t i = 0; i < face.size(); ++i) {
            const Edge edge = edgeOf(face[i], face[(i + 1) % face.size()]);
            auto found = edgeFaces.find(edge);
            auto& faces = found->second;
            faces.erase(std::lower_bound(faces.begin(), faces.end(), f));
            if (faces.empty())
                edgeFaces.erase(found);
        }
        if (faceHasRepeatedVertex(face))
            --repeatedFaceCount;
    };
    for (size_t f = 0; f < faceCount; ++f)
        addFace(f);
    const std::vector<size_t> noFaces;
    const auto facesOfEdge = [&](const Edge& edge) -> const std::vector<size_t>& {
        const auto found = edgeFaces.find(edge);
        return edgeFaces.end() == found ? noFaces : found->second;
    };

    // Walks one route; every face it looks at goes into readFaces, whether the
    // route works out or not, because a change to any of them can change the answer
    auto walkRoute = [&](size_t startFace, const Edge& startEdge,
                         std::vector<Edge>* rungs,
                         std::vector<size_t>* dissolvedFaces,
                         size_t* sinkFace,
                         std::vector<size_t>* readFaces) {
        rungs->clear();
        dissolvedFaces->clear();
        dissolvedFaces->push_back(startFace);
        readFaces->push_back(startFace);
        *sinkFace = noFace;
        std::vector<size_t> rungVertices;
        size_t currentFace = startFace;
        Edge rung = startEdge;
        for (;;) {
            if (rungs->size() >= maxRouteLength)
                return false;
            // Two rungs sharing a vertex would collapse into each other
            for (const auto v : { rung.first, rung.second }) {
                if (rungVertices.end() != std::find(rungVertices.begin(), rungVertices.end(), v))
                    return false;
                rungVertices.push_back(v);
            }
            rungs->push_back(rung);
            const auto& incident = facesOfEdge(rung);
            if (1 == incident.size())
                return true;
            if (2 != incident.size())
                return false;
            readFaces->push_back(incident[0]);
            readFaces->push_back(incident[1]);
            const size_t neighbor = incident[0] == currentFace ? incident[1] : incident[0];
            if (dissolvedFaces->end() != std::find(dissolvedFaces->begin(), dissolvedFaces->end(), neighbor))
                return false;
            const auto& neighborFace = polygons[neighbor];
            if (4 != neighborFace.size()) {
                *sinkFace = neighbor;
                return true;
            }
            size_t entry = neighborFace.size();
            for (size_t i = 0; i < neighborFace.size(); ++i) {
                if (edgeOf(neighborFace[i], neighborFace[(i + 1) % neighborFace.size()]) == rung) {
                    entry = i;
                    break;
                }
            }
            if (entry >= neighborFace.size())
                return false;
            dissolvedFaces->push_back(neighbor);
            currentFace = neighbor;
            rung = edgeOf(neighborFace[(entry + 2) % 4], neighborFace[(entry + 3) % 4]);
        }
    };

    std::set<Edge> rejectedEdges;
    // Best route of every triangle as (length, face, edge), and the faces each
    // triangle looked at to find it
    using Candidate = std::array<size_t, 3>;
    std::set<Candidate> candidates;
    std::vector<Candidate> candidateOf(faceCount, Candidate { 0, 0, 0 });
    std::vector<char> hasCandidate(faceCount, 0);
    std::vector<std::vector<size_t>> faceReaders(faceCount);
    std::vector<Edge> walkRungs;
    std::vector<size_t> walkFaces;
    std::vector<size_t> readFaces;
    const auto updateCandidate = [&](size_t f) {
        if (hasCandidate[f]) {
            candidates.erase(candidateOf[f]);
            hasCandidate[f] = 0;
        }
        if (!alive[f])
            return;
        const auto& triangle = polygons[f];
        if (3 != triangle.size() || faceHasRepeatedVertex(triangle))
            return;
        readFaces.clear();
        size_t bestLength = 0;
        size_t bestEdge = 0;
        for (size_t i = 0; i < 3; ++i) {
            const Edge startEdge = edgeOf(triangle[i], triangle[(i + 1) % 3]);
            if (rejectedEdges.end() != rejectedEdges.find(startEdge))
                continue;
            size_t sink = noFace;
            if (!walkRoute(f, startEdge, &walkRungs, &walkFaces, &sink, &readFaces))
                continue;
            if (0 == bestLength || walkRungs.size() < bestLength) {
                bestLength = walkRungs.size();
                bestEdge = i;
            }
        }
        std::sort(readFaces.begin(), readFaces.end());
        readFaces.erase(std::unique(readFaces.begin(), readFaces.end()), readFaces.end());
        for (const auto read : readFaces)
            faceReaders[read].push_back(f);
        if (0 == bestLength)
            return;
        candidateOf[f] = Candidate { bestLength, f, bestEdge };
        hasCandidate[f] = 1;
        candidates.insert(candidateOf[f]);
    };
    for (size_t f = 0; f < faceCount; ++f)
        updateCandidate(f);

    std::unordered_set<size_t> collapsedVertices;
    size_t collapseCount = 0;
    std::vector<Edge> route;
    std::vector<size_t> routeFaces;
    std::vector<size_t> touchedFaceList;
    std::vector<size_t> recheck;
    std::vector<std::vector<size_t>> rewrittenFaces;
    while (!candidates.empty()) {
        const Candidate best = *candidates.begin();
        const size_t startFace = best[1];
        const Edge startEdge = edgeOf(polygons[startFace][best[2]], polygons[startFace][(best[2] + 1) % 3]);
        size_t routeSink = noFace;
        readFaces.clear();
        walkRoute(startFace, startEdge, &route, &routeFaces, &routeSink, &readFaces);
        std::sort(routeFaces.begin(), routeFaces.end());

        std::unordered_map<size_t, size_t> mergedInto;
        std::unordered_map<size_t, Vector3> mergedPositions;
        for (const auto& rung : route) {
            mergedInto.insert({ rung.second, rung.first });
            mergedPositions.insert({ rung.first,
                (m_remeshedVertices[rung.first] + m_remeshedVertices[rung.second]) * 0.5 });
        }
        const auto rewriteVertex = [&](size_t vertex) {
            const auto& findMerged = mergedInto.find(vertex);
            return mergedInto.end() == findMerged ? vertex : findMerged->second;
        };
        const auto rewritePosition = [&](size_t vertex) {
            const auto& findPosition = mergedPositions.find(vertex);
            return mergedPositions.end() == findPosition
                ? m_remeshedVertices[vertex]
                : findPosition->second;
        };

        // The faces holding a rung vertex are the only ones the collapse rewrites
        touchedFaceList.clear();
        for (const auto& rung : route) {
            for (const auto v : { rung.first, rung.second }) {
                for (const auto f : vertexFaces[v]) {
                    if (!alive[f])
                        continue;
                    const auto& face = polygons[f];
                    if (face.end() != std::find(face.begin(), face.end(), v))
                        touchedFaceList.push_back(f);
                }
            }
        }
        std::sort(touchedFaceList.begin(), touchedFaceList.end());
        touchedFaceList.erase(std::unique(touchedFaceList.begin(), touchedFaceList.end()), touchedFaceList.end());

        // An untouched face comes out as it went in, which fails only if it
        // repeats a vertex: then no collapse can go through
        size_t touchedRepeated = 0;
        for (const auto f : touchedFaceList) {
            if (faceHasRepeatedVertex(polygons[f]))
                ++touchedRepeated;
        }
        bool valid = touchedRepeated == repeatedFaceCount;

        rewrittenFaces.assign(touchedFaceList.size(), std::vector<size_t>());
        FaceSet touchedFaces;
        std::map<Edge, size_t> touchedEdgeCounts;
        for (size_t k = 0; valid && k < touchedFaceList.size(); ++k) {
            const size_t faceIndex = touchedFaceList[k];
            const auto& face = polygons[faceIndex];
            std::vector<size_t> candidate;
            candidate.reserve(face.size());
            for (const auto& vertex : face) {
                const size_t rewrittenVertex = rewriteVertex(vertex);
                if (candidate.empty() || candidate.back() != rewrittenVertex)
                    candidate.push_back(rewrittenVertex);
            }
            if (candidate.size() > 1 && candidate.front() == candidate.back())
                candidate.pop_back();
            // The strip faces and a triangle sink are meant to disappear, everything
            // else has to come out of the collapse with the shape it went in with,
            // apart from the sink which gives up exactly one side
            const bool dissolving = std::binary_search(routeFaces.begin(), routeFaces.end(), faceIndex)
                || (faceIndex == routeSink && 3 == face.size());
            if (dissolving) {
                if (candidate.size() >= 3)
                    valid = false;
                continue;
            }
            const size_t expectedSize = faceIndex == routeSink ? face.size() - 1 : face.size();
            if (candidate.size() != expectedSize || faceHasRepeatedVertex(candidate)) {
                valid = false;
                break;
            }
            std::vector<Vector3> before;
            before.reserve(face.size());
            for (const auto& vertex : face)
                before.push_back(m_remeshedVertices[vertex]);
            std::vector<Vector3> after;
            after.reserve(candidate.size());
            for (const auto& vertex : candidate)
                after.push_back(rewritePosition(vertex));
            if (Vector3::dotProduct(polygonNormal(before), polygonNormal(after)) <= 0.0) {
                valid = false;
                break;
            }
            // A face that duplicates another one must share every vertex with it,
            // so both of them are among the faces touched by the collapse
            if (!touchedFaces.insert(canonicalFace(candidate)).second) {
                valid = false;
                break;
            }
            for (size_t i = 0; i < candidate.size(); ++i) {
                const Edge edge = edgeOf(candidate[i], candidate[(i + 1) % candidate.size()]);
                if (mergedPositions.end() == mergedPositions.find(edge.first)
                    && mergedPositions.end() == mergedPositions.find(edge.second))
                    continue;
                if (++touchedEdgeCounts[edge] > 2) {
                    valid = false;
                    break;
                }
            }
            rewrittenFaces[k] = std::move(candidate);
        }

        recheck.clear();
        if (!valid) {
            rejectedEdges.insert(route.front());
            for (const auto f : facesOfEdge(route.front()))
                recheck.push_back(f);
        } else {
            for (const auto& it : mergedPositions) {
                m_remeshedVertices[it.first] = it.second;
                collapsedVertices.insert(it.first);
            }
            for (size_t k = 0; k < touchedFaceList.size(); ++k) {
                const size_t f = touchedFaceList[k];
                removeFace(f);
                recheck.push_back(f);
                for (const auto reader : faceReaders[f])
                    recheck.push_back(reader);
                faceReaders[f].clear();
                if (rewrittenFaces[k].empty()) {
                    alive[f] = 0;
                    polygons[f].clear();
                    continue;
                }
                polygons[f] = std::move(rewrittenFaces[k]);
                addFace(f);
            }
            ++collapseCount;
        }
        std::sort(recheck.begin(), recheck.end());
        recheck.erase(std::unique(recheck.begin(), recheck.end()), recheck.end());
        for (const auto f : recheck)
            updateCandidate(f);
    }

    if (0 == collapseCount)
        return;

    {
        size_t kept = 0;
        for (size_t f = 0; f < faceCount; ++f) {
            if (!alive[f])
                continue;
            if (kept != f)
                polygons[kept] = std::move(polygons[f]);
            ++kept;
        }
        polygons.resize(kept);
    }

    const std::unordered_set<size_t> compactedCollapsedVertices = compactRemeshedVertices(collapsedVertices);

    std::cerr << "Cleanup triangle faces:" << collapseCount << std::endl;
    rebuildHalfEdges();

    // The rungs met halfway, pull the closed up strips back onto the source mesh
    smoothAroundVertices(compactedCollapsedVertices, 3, 5);
}

void QuadExtractor::splitSevenEdgeFaces()
{
    if (m_remeshedVertices.empty() || m_remeshedPolygons.empty())
        return;

    // Most meshes have no seven edge face, so the neighbour map is built only when one exists
    if (std::none_of(m_remeshedPolygons.begin(), m_remeshedPolygons.end(),
            [](const std::vector<size_t>& face) { return 7 == face.size(); }))
        return;

    std::unordered_map<size_t, std::unordered_set<size_t>> vertexNeighbors;
    for (const auto& face : m_remeshedPolygons) {
        for (size_t i = 0; i < face.size(); ++i) {
            size_t j = (i + 1) % face.size();
            vertexNeighbors[face[i]].insert(face[j]);
            vertexNeighbors[face[j]].insert(face[i]);
        }
    }

    auto flowScoreAt = [&](size_t vertex, const Vector3& direction,
                           const std::unordered_set<size_t>& faceNeighbors) {
        double best = -1.0;
        const auto& findNeighbors = vertexNeighbors.find(vertex);
        if (vertexNeighbors.end() == findNeighbors)
            return 0.0;
        bool found = false;
        for (const auto& neighbor : findNeighbors->second) {
            if (faceNeighbors.end() != faceNeighbors.find(neighbor))
                continue;
            auto incoming = (m_remeshedVertices[vertex] - m_remeshedVertices[neighbor]).normalized();
            double score = Vector3::dotProduct(incoming, direction);
            if (score > best)
                best = score;
            found = true;
        }
        return found ? best : 0.0;
    };

    auto cornerScore = [&](const std::vector<size_t>& polygon) {
        double total = 0.0;
        for (size_t i = 0; i < polygon.size(); ++i) {
            size_t h = (i + polygon.size() - 1) % polygon.size();
            size_t j = (i + 1) % polygon.size();
            auto left = (m_remeshedVertices[polygon[h]] - m_remeshedVertices[polygon[i]]).normalized();
            auto right = (m_remeshedVertices[polygon[j]] - m_remeshedVertices[polygon[i]]).normalized();
            total += std::abs(Vector3::dotProduct(left, right));
        }
        return -total / polygon.size();
    };

    size_t splitNum = 0;
    std::vector<std::vector<size_t>> polygons;
    polygons.reserve(m_remeshedPolygons.size());
    for (const auto& face : m_remeshedPolygons) {
        if (7 != face.size()) {
            polygons.push_back(face);
            continue;
        }
        std::unordered_set<size_t> uniqueVertices(face.begin(), face.end());
        if (7 != uniqueVertices.size()) {
            polygons.push_back(face);
            continue;
        }

        int bestCorner = -1;
        double bestScore = 0.0;
        for (size_t i = 0; i < 7; ++i) {
            size_t a = face[i];
            size_t b = face[(i + 3) % 7];
            const auto& findNeighbors = vertexNeighbors.find(a);
            if (vertexNeighbors.end() != findNeighbors
                && findNeighbors->second.end() != findNeighbors->second.find(b)) {
                continue;
            }
            auto direction = (m_remeshedVertices[b] - m_remeshedVertices[a]).normalized();
            std::unordered_set<size_t> aFaceNeighbors = {
                face[(i + 6) % 7], face[(i + 1) % 7], b
            };
            std::unordered_set<size_t> bFaceNeighbors = {
                face[(i + 2) % 7], face[(i + 4) % 7], a
            };
            double score = flowScoreAt(a, direction, aFaceNeighbors)
                + flowScoreAt(b, -direction, bFaceNeighbors);
            score += cornerScore({ face[i], face[(i + 1) % 7], face[(i + 2) % 7], face[(i + 3) % 7] });
            score += cornerScore({ face[(i + 3) % 7], face[(i + 4) % 7], face[(i + 5) % 7], face[(i + 6) % 7], face[i] });
            if (-1 == bestCorner || score > bestScore) {
                bestCorner = (int)i;
                bestScore = score;
            }
        }
        if (-1 == bestCorner) {
            std::cerr << "Seven edge face kept, no diagonal available" << std::endl;
            polygons.push_back(face);
            continue;
        }

        size_t i = (size_t)bestCorner;
        polygons.push_back({ face[i], face[(i + 1) % 7], face[(i + 2) % 7], face[(i + 3) % 7] });
        polygons.push_back({ face[(i + 3) % 7], face[(i + 4) % 7], face[(i + 5) % 7], face[(i + 6) % 7], face[i] });
        ++splitNum;
        vertexNeighbors[face[i]].insert(face[(i + 3) % 7]);
        vertexNeighbors[face[(i + 3) % 7]].insert(face[i]);
    }

    if (0 == splitNum)
        return;

    std::cerr << "Split seven edge faces:" << splitNum << std::endl;
    m_remeshedPolygons = std::move(polygons);
    rebuildHalfEdges();
}

void QuadExtractor::mergeSharedFiveEdgeFaces(const ProgressHandler* progressHandler)
{
    if (m_remeshedVertices.empty() || m_remeshedPolygons.empty())
        return;

    // Every merge consumes a pair of pentagons, so half the pentagon count is a
    // real ceiling on how many rounds can succeed and makes an honest
    // denominator for the fraction reported below.
    size_t pentagonCount = 0;
    for (const auto& face : m_remeshedPolygons) {
        if (5 == face.size())
            ++pentagonCount;
    }
    const size_t mergeCeiling = std::max<size_t>(1, pentagonCount / 2);

    using Edge = std::pair<size_t, size_t>;
    const auto edgeOf = [](size_t a, size_t b) {
        return std::make_pair(std::min(a, b), std::max(a, b));
    };
    const auto faceHasRepeatedVertex = [](const std::vector<size_t>& face) {
        std::set<size_t> vertices(face.begin(), face.end());
        return vertices.size() != face.size();
    };
    const auto repeatsInRow = [](const std::vector<size_t>& face) {
        for (size_t i = 0; i < face.size(); ++i) {
            if (face[i] == face[(i + 1) % face.size()])
                return true;
        }
        return false;
    };
    const auto positionOf = [&](size_t vertex, size_t movedVertex, const Vector3& movedPosition) {
        return vertex == movedVertex ? movedPosition : m_remeshedVertices[vertex];
    };
    const auto faceNormal = [&](const std::vector<size_t>& face, size_t movedVertex,
                                const Vector3& movedPosition) {
        Vector3 normal;
        const auto origin = positionOf(face[0], movedVertex, movedPosition);
        for (size_t i = 1; i + 1 < face.size(); ++i) {
            normal += Vector3::crossProduct(
                positionOf(face[i], movedVertex, movedPosition) - origin,
                positionOf(face[i + 1], movedVertex, movedPosition) - origin);
        }
        return normal;
    };
    const auto dropRepeatsInRow = [](const std::vector<size_t>& face, size_t remove, size_t keep) {
        std::vector<size_t> candidate;
        candidate.reserve(face.size());
        for (const auto vertex : face) {
            const size_t rewrittenVertex = vertex == remove ? keep : vertex;
            if (candidate.empty() || candidate.back() != rewrittenVertex)
                candidate.push_back(rewrittenVertex);
        }
        if (candidate.size() > 1 && candidate.front() == candidate.back())
            candidate.pop_back();
        return candidate;
    };

    // The merged point inherits the neighbors of both ends of the collapsed edge.
    // The pair of pentagons is worth trading for a six valence point, past that
    // the singularity left behind is a worse defect than the faces it replaces
    const size_t maxMergedValence = 6;

    // Every round takes the first edge, in edge order, that qualifies. Whether
    // an edge qualifies depends on its two faces and the neighbors of its two
    // ends, so after a merge only the edges at the points whose neighbors
    // changed are looked at again; the result is the same as rescanning the
    // whole mesh each round.
    auto& polygons = m_remeshedPolygons;
    struct EdgeHash {
        size_t operator()(const Edge& edge) const
        {
            return std::hash<size_t>()(edge.first * 0x9e3779b97f4a7c15ULL ^ edge.second);
        }
    };
    std::unordered_map<Edge, std::vector<size_t>, EdgeHash> edgeFaces;
    edgeFaces.reserve(polygons.size() * 2);
    // Neighbors of every point, sorted, with the number of face sides along each
    std::vector<std::vector<std::pair<size_t, size_t>>> vertexNeighbors(m_remeshedVertices.size());
    std::vector<std::vector<size_t>> vertexFaces(m_remeshedVertices.size());
    std::set<size_t> rowRepeatingFaces;
    const auto changeUse = [&](size_t v, size_t n, bool add) {
        auto& list = vertexNeighbors[v];
        auto it = std::lower_bound(list.begin(), list.end(), std::make_pair(n, size_t(0)));
        if (list.end() == it || it->first != n)
            it = list.insert(it, { n, 0 });
        if (add)
            ++it->second;
        else
            --it->second;
        if (0 == it->second)
            list.erase(it);
    };
    const auto addFace = [&](size_t f) {
        const auto& face = polygons[f];
        for (size_t i = 0; i < face.size(); ++i) {
            const size_t a = face[i], b = face[(i + 1) % face.size()];
            auto& faces = edgeFaces[edgeOf(a, b)];
            faces.insert(std::upper_bound(faces.begin(), faces.end(), f), f);
            changeUse(a, b, true);
            changeUse(b, a, true);
            vertexFaces[a].push_back(f);
        }
        if (repeatsInRow(face))
            rowRepeatingFaces.insert(f);
    };
    const auto removeFace = [&](size_t f) {
        const auto& face = polygons[f];
        for (size_t i = 0; i < face.size(); ++i) {
            const size_t a = face[i], b = face[(i + 1) % face.size()];
            const auto found = edgeFaces.find(edgeOf(a, b));
            auto& faces = found->second;
            faces.erase(std::lower_bound(faces.begin(), faces.end(), f));
            if (faces.empty())
                edgeFaces.erase(found);
            changeUse(a, b, false);
            changeUse(b, a, false);
        }
        rowRepeatingFaces.erase(f);
    };
    for (size_t f = 0; f < polygons.size(); ++f)
        addFace(f);

    // Points next to either end, the ends themselves left out
    const auto mergedValence = [&](const Edge& edge) {
        const auto& firstList = vertexNeighbors[edge.first];
        const auto& secondList = vertexNeighbors[edge.second];
        size_t count = 0;
        size_t i = 0, j = 0;
        while (i < firstList.size() || j < secondList.size()) {
            size_t v;
            if (j >= secondList.size() || (i < firstList.size() && firstList[i].first < secondList[j].first))
                v = firstList[i++].first;
            else if (i >= firstList.size() || secondList[j].first < firstList[i].first)
                v = secondList[j++].first;
            else {
                v = firstList[i++].first;
                ++j;
            }
            if (v != edge.first && v != edge.second)
                ++count;
        }
        return count;
    };

    std::set<Edge> rejectedEdges;
    const auto qualifies = [&](const Edge& edge) {
        if (rejectedEdges.end() != rejectedEdges.find(edge))
            return false;
        const auto found = edgeFaces.find(edge);
        if (edgeFaces.end() == found || 2 != found->second.size())
            return false;
        for (const auto f : found->second) {
            const auto& face = polygons[f];
            if (5 != face.size() || faceHasRepeatedVertex(face))
                return false;
        }
        return mergedValence(edge) <= maxMergedValence;
    };
    std::set<Edge> qualifying;
    for (const auto& it : edgeFaces) {
        if (qualifies(it.first))
            qualifying.insert(it.first);
    }

    std::unordered_set<size_t> mergedVertices;
    size_t mergeCount = 0;
    std::vector<size_t> touched;
    std::vector<std::vector<size_t>> rewrittenFaces;
    std::vector<size_t> changedVertices;
    for (;;) {
        if (nullptr != progressHandler && *progressHandler) {
            (*progressHandler)(std::min(0.99f, (float)mergeCount / mergeCeiling),
                "Merging shared five edge faces");
        }
        if (qualifying.empty())
            break;
        const Edge sharedEdge = *qualifying.begin();

        const size_t keep = sharedEdge.first;
        const size_t remove = sharedEdge.second;
        const size_t unmovedVertex = m_remeshedVertices.size();
        const Vector3 keepPosition = (m_remeshedVertices[keep]
                                         + m_remeshedVertices[remove])
            * 0.5;
        // Only faces through keep or remove change shape; any other face is
        // copied as it is unless it repeats a point in a row, which the
        // rewrite drops. An unchanged face holds neither end, so it can
        // neither repeat a changed face nor use an edge at keep.
        touched.clear();
        for (const auto v : { keep, remove }) {
            for (const auto f : vertexFaces[v]) {
                const auto& face = polygons[f];
                if (face.end() != std::find(face.begin(), face.end(), v))
                    touched.push_back(f);
            }
        }
        std::sort(touched.begin(), touched.end());
        touched.erase(std::unique(touched.begin(), touched.end()), touched.end());
        rewrittenFaces.assign(touched.size(), std::vector<size_t>());
        bool valid = true;
        for (size_t k = 0; k < touched.size(); ++k) {
            const auto& face = polygons[touched[k]];
            std::vector<size_t> candidate = dropRepeatsInRow(face, remove, keep);
            // The two five edge faces become quads, no other face is allowed to
            // degrade, otherwise the merge is trading one defect for another
            if (candidate.size() < 3
                || (face.size() >= 4 && candidate.size() < 4)) {
                valid = false;
                break;
            }
            if (faceHasRepeatedVertex(candidate)) {
                valid = false;
                break;
            }
            const auto oldNormal = faceNormal(face, unmovedVertex, Vector3());
            const auto newNormal = faceNormal(candidate, keep, keepPosition);
            if (Vector3::dotProduct(oldNormal, newNormal) <= 0.0) {
                valid = false;
                break;
            }
            rewrittenFaces[k] = std::move(candidate);
        }

        if (valid) {
            FaceSet uniqueFaces;
            std::map<Edge, size_t> keepEdgeCounts;
            for (size_t k = 0; k < touched.size() && valid; ++k) {
                const auto& face = rewrittenFaces[k];
                if (!uniqueFaces.insert(canonicalFace(face)).second) {
                    valid = false;
                    break;
                }
                for (size_t i = 0; i < face.size(); ++i) {
                    const Edge edge = edgeOf(face[i], face[(i + 1) % face.size()]);
                    if (keep != edge.first && keep != edge.second)
                        continue;
                    if (++keepEdgeCounts[edge] > 2) {
                        valid = false;
                        break;
                    }
                }
            }
        }
        if (!valid) {
            rejectedEdges.insert(sharedEdge);
            qualifying.erase(sharedEdge);
            continue;
        }

        m_remeshedVertices[keep] = keepPosition;
        // Faces repeating a point in a row lose the repeat in every merge
        // that goes through, whether the merge touches them or not
        std::vector<size_t> changedFaces(touched);
        for (const auto f : rowRepeatingFaces) {
            if (!std::binary_search(touched.begin(), touched.end(), f))
                changedFaces.push_back(f);
        }
        changedVertices.clear();
        for (const auto f : changedFaces) {
            for (const auto v : polygons[f])
                changedVertices.push_back(v);
        }
        for (const auto f : changedFaces)
            removeFace(f);
        for (size_t k = 0; k < touched.size(); ++k)
            polygons[touched[k]] = std::move(rewrittenFaces[k]);
        for (size_t k = touched.size(); k < changedFaces.size(); ++k) {
            const size_t f = changedFaces[k];
            polygons[f] = dropRepeatsInRow(polygons[f], remove, keep);
        }
        for (const auto f : changedFaces) {
            addFace(f);
            for (const auto v : polygons[f])
                changedVertices.push_back(v);
        }
        mergedVertices.insert(keep);
        ++mergeCount;

        // An edge qualifies by its faces and the neighbors of its ends: look
        // again at every edge, old or new, with an end whose neighbors changed
        std::sort(changedVertices.begin(), changedVertices.end());
        changedVertices.erase(std::unique(changedVertices.begin(), changedVertices.end()), changedVertices.end());
        std::vector<Edge> recheck;
        for (auto it = qualifying.begin(); it != qualifying.end();) {
            if (std::binary_search(changedVertices.begin(), changedVertices.end(), it->first)
                || std::binary_search(changedVertices.begin(), changedVertices.end(), it->second))
                it = qualifying.erase(it);
            else
                ++it;
        }
        for (const auto v : changedVertices) {
            for (const auto& neighbor : vertexNeighbors[v])
                recheck.push_back(edgeOf(v, neighbor.first));
        }
        for (const auto& edge : recheck) {
            if (qualifies(edge))
                qualifying.insert(edge);
        }
    }

    if (0 == mergeCount)
        return;

    const std::unordered_set<size_t> compactedMergedVertices = compactRemeshedVertices(mergedVertices);

    std::cerr << "Merge shared five edge faces:" << mergeCount << std::endl;
    rebuildHalfEdges();

    // The two pentagons closed up around the merged point, pull the patch back
    // onto the source mesh
    smoothAroundVertices(compactedMergedVertices, 3, 5);
}

size_t QuadExtractor::foldedOrTwistedFaceCount(const std::vector<Vector3>& positions,
    const std::vector<std::vector<size_t>>& polygons)
{
    return AutoRemesher::foldedOrTwistedFaceCount(positions, polygons);
}

size_t QuadExtractor::foldedFaceCount(const std::vector<Vector3>& positions,
    const std::vector<std::vector<size_t>>& polygons)
{
    return AutoRemesher::foldedOrTwistedFaceCount(positions, polygons, false);
}

size_t QuadExtractor::revertAtBadFaces(std::vector<Vector3>* positions, const std::vector<Vector3>& fallback,
    const std::vector<std::vector<size_t>>& polygons, size_t rounds)
{
    const auto moved = [&](size_t v) {
        const Vector3& a = (*positions)[v];
        const Vector3& b = fallback[v];
        return a.x() != b.x() || a.y() != b.y() || a.z() != b.z();
    };
    size_t reverted = 0;
    std::vector<size_t> moving;
    for (size_t round = 0; round < rounds; ++round) {
        moving.clear();
        for (const auto& face : polygons) {
            if (!isFoldedOrTwistedFace(*positions, face, true))
                continue;
            for (const size_t v : face) {
                if (moved(v))
                    moving.push_back(v);
            }
        }
        if (moving.empty())
            break;
        for (const size_t v : moving) {
            if (moved(v)) {
                (*positions)[v] = fallback[v];
                ++reverted;
            }
        }
    }
    return reverted;
}

}
