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
#include <AutoRemesher/AutoRemesher>
#include <AutoRemesher/FeatureEdges>
#include <AutoRemesher/GuideReport>
#include <AutoRemesher/InputCache>
#include <AutoRemesher/MeasureMesh>
#include <AutoRemesher/Remesh>
#include <AutoRemesher/RemeshPreview>
#include <AutoRemesher/SurfaceProjector>
#include <AutoRemesher/Symmetry>
#include <algorithm>
#include <array>
#include <chrono>
#include <cmath>
#include <exception>
#include <iomanip>
#include <iostream>
#include <limits>
#include <locale>
#include <memory>
#include <numeric>
#include <samemath.h>
#include <sstream>
#include <unordered_map>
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

namespace AutoRemesher {

namespace {

    const char* validate(const RemeshRequest& request)
    {
        if (request.positions.empty())
            return "input mesh has no vertices";
        if (0 != request.positions.size() % 3)
            return "positions must hold three coordinates per vertex";
        if (request.triangles.empty())
            return "input mesh has no triangles";
        if (0 != request.triangles.size() % 3)
            return "triangles must hold three vertex indices each";
        for (const double coordinate : request.positions) {
            if (!std::isfinite(coordinate))
                return "input mesh has a vertex coordinate that is not a finite number";
        }
        const size_t vertexCount = request.positions.size() / 3;
        for (const uint32_t index : request.triangles) {
            if (index >= vertexCount)
                return "a triangle refers to a vertex index past the end of positions";
        }
        if (0 != request.featureEdges.size() % 2)
            return "feature edges must hold two vertex indices each";
        for (const uint32_t index : request.featureEdges) {
            if (index >= vertexCount)
                return "a feature edge refers to a vertex index past the end of positions";
        }
        const RemeshParameters& parameters = request.parameters;
        if (0 == parameters.targetQuadCount)
            return "target quad count must be greater than zero";
        static_assert(2000000 == MaximumTargetQuadCount && 22e3 == ApproximatePeakBytesPerQuad,
            "the message below states both");
        if (parameters.targetQuadCount > MaximumTargetQuadCount)
            return "target quad count is above the maximum of 2000000 (it would need about 44 GB of memory)";
        if (!std::isfinite(parameters.adaptivity) || !std::isfinite(parameters.anisotropy)
            || !std::isfinite(parameters.edgeScaling) || !std::isfinite(parameters.sharpEdgeDegrees)
            || !std::isfinite(parameters.smoothNormalDegrees))
            return "parameters must be finite numbers";
        if (MeshResolution::Fast != parameters.resolution && MeshResolution::Quality != parameters.resolution)
            return "resolution must be fast or quality";
        if (Extractor::Qex != parameters.extractor && Extractor::Trace != parameters.extractor)
            return "extractor must be qex or trace";
        if (QuadSmoothing::Laplacian != parameters.quadSmoothing && QuadSmoothing::Tangential != parameters.quadSmoothing
            && QuadSmoothing::ThinPart != parameters.quadSmoothing)
            return "quad smoothing must be laplacian, tangential or thin-part";
        return nullptr;
    }

    void forwardProgress(void* tag, float progress, const char* status)
    {
        const auto* handler = static_cast<const RemeshProgressHandler*>(tag);
        (*handler)(progress, nullptr != status ? status : "");
    }

    struct FaceShape {
        bool degenerate = false;
        bool folded = false;
        bool twisted = false;
    };

    // The per-face tests of measureMesh() on a face of size > 0.
    FaceShape faceShape(const RemeshMesh& mesh, const uint32_t* corners, size_t size)
    {
        const auto position = [&](uint32_t vertex) {
            return Vector3(mesh.positions[3 * (size_t)vertex],
                mesh.positions[3 * (size_t)vertex + 1],
                mesh.positions[3 * (size_t)vertex + 2]);
        };
        FaceShape shape;
        bool repeated = false;
        for (size_t i = 0; i < size; ++i) {
            for (size_t j = i + 1; j < size; ++j) {
                if (corners[i] == corners[j])
                    repeated = true;
            }
        }

        // Twice the area vector, by a fan from the first corner.
        Vector3 normal;
        double longestEdgeSquared = 0.0;
        const Vector3 origin = position(corners[0]);
        for (size_t i = 0; i < size; ++i) {
            const Vector3 from = position(corners[i]);
            const Vector3 to = position(corners[(i + 1) % size]);
            longestEdgeSquared = std::max(longestEdgeSquared, (to - from).lengthSquared());
            if (i > 0 && i + 1 < size)
                normal += Vector3::crossProduct(from - origin, to - origin);
        }
        if (repeated || 0.5 * normal.length() <= 1e-12 * longestEdgeSquared) {
            shape.degenerate = true;
            return shape;
        }
        // Folded: some corner turns against the area vector, i.e. its
        // scaled Jacobian is <= 0, so the face is non-convex or twisted.
        for (size_t i = 0; i < size; ++i) {
            const Vector3 corner = position(corners[i]);
            const Vector3 next = position(corners[(i + 1) % size]);
            const Vector3 previous = position(corners[(i + size - 1) % size]);
            if (Vector3::dotProduct(Vector3::crossProduct(next - corner, previous - corner), normal) <= 0.0) {
                shape.folded = true;
                break;
            }
        }
        // Twisted: a quad folded under both diagonals, i.e. either way of
        // cutting it into two triangles gives triangles that face apart.
        // A quad bent like the sides of a tetrahedron is twisted with every
        // corner still turning with the area vector, so the corner test
        // above misses most twisted quads.
        if (4 == size) {
            const Vector3 a = position(corners[0]);
            const Vector3 b = position(corners[1]);
            const Vector3 c = position(corners[2]);
            const Vector3 d = position(corners[3]);
            shape.twisted = Vector3::dotProduct(Vector3::crossProduct(b - a, c - a), Vector3::crossProduct(c - a, d - a)) < 0.0
                && Vector3::dotProduct(Vector3::crossProduct(c - b, d - b), Vector3::crossProduct(d - b, a - b)) < 0.0;
        }
        return shape;
    }

    size_t findRoot(std::vector<size_t>& parents, size_t vertex)
    {
        while (parents[vertex] != vertex) {
            parents[vertex] = parents[parents[vertex]];
            vertex = parents[vertex];
        }
        return vertex;
    }
}

std::vector<char> badFaceFlags(const RemeshMesh& mesh)
{
    std::vector<char> flags(mesh.faceSizes.size(), 0);
    size_t offset = 0;
    for (size_t face = 0; face < mesh.faceSizes.size(); ++face) {
        const size_t size = mesh.faceSizes[face];
        const uint32_t* corners = mesh.faceIndices.data() + offset;
        offset += size;
        if (4 != size) {
            flags[face] = 1;
            continue;
        }
        const FaceShape shape = faceShape(mesh, corners, size);
        flags[face] = (shape.degenerate || shape.folded) ? 1 : 0;
    }
    return flags;
}

void measureMesh(const RemeshMesh& mesh, QualityReport* report)
{
    const size_t vertexCount = mesh.positions.size() / 3;
    const size_t faceCount = mesh.faceSizes.size();

    report->vertexCount = vertexCount;
    report->faceCount = faceCount;

    // One entry per face side: the undirected edge as a sorted vertex pair,
    // which face it belongs to, whether the face walks it low to high, and
    // the face's corners at the low and the high vertex.
    struct EdgeUse {
        uint64_t key;
        uint32_t face;
        bool forward;
        size_t lowCorner;
        size_t highCorner;
    };
    std::vector<EdgeUse> uses;
    uses.reserve(mesh.faceIndices.size());
    std::vector<size_t> parents(vertexCount);
    std::iota(parents.begin(), parents.end(), (size_t)0);
    std::vector<uint8_t> used(vertexCount, 0);
    // Consecutive corners of a face on the same vertex: one corner for the
    // fans, as the edge between them has no length.
    std::vector<std::pair<size_t, size_t>> repeatedCorners;

    size_t offset = 0;
    for (size_t face = 0; face < faceCount; ++face) {
        const size_t size = mesh.faceSizes[face];
        const uint32_t* corners = mesh.faceIndices.data() + offset;
        offset += size;
        if (4 == size)
            ++report->quadCount;
        else
            ++report->nonQuadCount;
        if (0 == size) {
            ++report->degenerateFaceCount;
            continue;
        }

        const FaceShape shape = faceShape(mesh, corners, size);
        if (shape.degenerate) {
            ++report->degenerateFaceCount;
        } else {
            if (shape.folded)
                ++report->foldedFaceCount;
            if (shape.twisted)
                ++report->twistedQuadCount;
            if (shape.folded || shape.twisted)
                ++report->foldedOrTwistedFaceCount;
        }

        for (size_t i = 0; i < size; ++i) {
            const uint32_t first = corners[i];
            const uint32_t second = corners[(i + 1) % size];
            used[first] = 1;
            const size_t firstCorner = offset - size + i;
            const size_t secondCorner = offset - size + (i + 1) % size;
            if (first == second) {
                repeatedCorners.emplace_back(firstCorner, secondCorner);
                continue;
            }
            const uint32_t low = std::min(first, second);
            const uint32_t high = std::max(first, second);
            uses.push_back({ ((uint64_t)low << 32) | high, (uint32_t)face, first == low,
                first == low ? firstCorner : secondCorner, first == low ? secondCorner : firstCorner });
            const size_t firstRoot = findRoot(parents, first);
            const size_t secondRoot = findRoot(parents, second);
            if (firstRoot != secondRoot)
                parents[std::max(firstRoot, secondRoot)] = std::min(firstRoot, secondRoot);
        }
    }

    std::sort(uses.begin(), uses.end(), [](const EdgeUse& a, const EdgeUse& b) {
        return a.key != b.key ? a.key < b.key : a.face < b.face;
    });
    // Corners joined when their faces share an edge at the corner's vertex:
    // the fans around each vertex.  Vertices joined by boundary edges: the
    // boundary loops.
    std::vector<size_t> cornerParents(mesh.faceIndices.size());
    std::iota(cornerParents.begin(), cornerParents.end(), (size_t)0);
    std::vector<size_t> boundaryParents(vertexCount);
    std::iota(boundaryParents.begin(), boundaryParents.end(), (size_t)0);
    std::vector<uint8_t> onBoundary(vertexCount, 0);
    const auto join = [](std::vector<size_t>& parents, size_t a, size_t b) {
        a = findRoot(parents, a);
        b = findRoot(parents, b);
        if (a != b)
            parents[std::max(a, b)] = std::min(a, b);
    };
    for (const auto& pair : repeatedCorners)
        join(cornerParents, pair.first, pair.second);
    for (size_t begin = 0; begin < uses.size();) {
        size_t end = begin + 1;
        while (end < uses.size() && uses[end].key == uses[begin].key)
            ++end;
        const size_t count = end - begin;
        for (size_t k = begin + 1; k < end; ++k) {
            join(cornerParents, uses[begin].lowCorner, uses[k].lowCorner);
            join(cornerParents, uses[begin].highCorner, uses[k].highCorner);
        }
        if (1 == count) {
            ++report->boundaryEdgeCount;
            const size_t low = (size_t)(uses[begin].key >> 32);
            const size_t high = (size_t)(uses[begin].key & 0xffffffffu);
            onBoundary[low] = onBoundary[high] = 1;
            join(boundaryParents, low, high);
        } else if (2 == count) {
            const EdgeUse& a = uses[begin];
            const EdgeUse& b = uses[begin + 1];
            if (a.forward == b.forward)
                ++report->orientationFlipCount;
        } else {
            ++report->nonManifoldEdgeCount;
        }
        begin = end;
    }

    for (size_t vertex = 0; vertex < vertexCount; ++vertex) {
        if (used[vertex] && findRoot(parents, vertex) == vertex)
            ++report->componentCount;
        if (onBoundary[vertex] && findRoot(boundaryParents, vertex) == vertex)
            ++report->boundaryLoopCount;
    }

    // A vertex is non-manifold when its corners fall into more than one fan.
    const size_t noFan = std::numeric_limits<size_t>::max();
    std::vector<size_t> firstFan(vertexCount, noFan);
    std::vector<uint8_t> nonManifold(vertexCount, 0);
    for (size_t corner = 0; corner < mesh.faceIndices.size(); ++corner) {
        const uint32_t vertex = mesh.faceIndices[corner];
        const size_t fan = findRoot(cornerParents, corner);
        if (noFan == firstFan[vertex]) {
            firstFan[vertex] = fan;
        } else if (fan != firstFan[vertex] && !nonManifold[vertex]) {
            nonManifold[vertex] = 1;
            ++report->nonManifoldVertexCount;
        }
    }
}

void discountCreaseDiagonalQuads(const std::vector<double>& positions, const std::vector<uint32_t>& triangles,
    const RemeshMesh& mesh, QualityReport* report)
{
    // The twisted quads, with whether the corner test folds them too.
    struct Twisted {
        size_t offset;
        bool folded;
    };
    std::vector<Twisted> twisted;
    size_t offset = 0;
    for (const uint32_t size : mesh.faceSizes) {
        if (4 == size) {
            const FaceShape shape = faceShape(mesh, mesh.faceIndices.data() + offset, size);
            if (!shape.degenerate && shape.twisted)
                twisted.push_back({ offset, shape.folded });
        }
        offset += size;
    }
    if (twisted.empty())
        return;

    // Per twisted quad and diagonal: its two ends, which must lie on a crease
    // (to rounding), and its midpoint, which may be off a curved crease by a
    // twentieth of the diagonal (a chord's sagitta).
    struct Query {
        Vector3 point;
        double tolerance;
        bool onCrease;
    };
    const auto output = [&](uint32_t vertex) {
        return Vector3(mesh.positions[3 * (size_t)vertex], mesh.positions[3 * (size_t)vertex + 1],
            mesh.positions[3 * (size_t)vertex + 2]);
    };
    std::vector<Query> queries;
    queries.reserve(6 * twisted.size());
    for (const Twisted& quad : twisted) {
        const uint32_t* corners = mesh.faceIndices.data() + quad.offset;
        for (size_t k = 0; k < 2; ++k) {
            const Vector3 from = output(corners[k]);
            const Vector3 to = output(corners[k + 2]);
            const double length = (to - from).length();
            queries.push_back({ from, 1e-6 * length, false });
            queries.push_back({ to, 1e-6 * length, false });
            queries.push_back({ 0.5 * (from + to), 0.05 * length, false });
        }
    }
    double reach = 0.0;
    for (const Query& query : queries)
        reach = std::max(reach, query.tolerance);
    // Query points by cell of a grid 40 tolerances wide, so that most input
    // edges look in one cell; a cell's key is a hash, and cells that share
    // one only cost a few extra distance tests.
    const double cellSize = 40.0 * reach;
    if (!(cellSize > 0.0))
        return;
    const auto cell = [&](double coordinate) { return (int64_t)std::floor(coordinate / cellSize); };
    const auto cellKey = [](int64_t x, int64_t y, int64_t z) {
        return (uint64_t)x * 73856093u ^ (uint64_t)y * 19349663u ^ (uint64_t)z * 83492791u;
    };
    std::unordered_map<uint64_t, std::vector<size_t>> grid;
    for (size_t q = 0; q < queries.size(); ++q) {
        const Vector3& point = queries[q].point;
        grid[cellKey(cell(point.x()), cell(point.y()), cell(point.z()))].push_back(q);
    }

    // Input edges near a query point, then whether they are creases.
    const auto input = [&](uint32_t vertex) {
        return Vector3(positions[3 * (size_t)vertex], positions[3 * (size_t)vertex + 1], positions[3 * (size_t)vertex + 2]);
    };
    const auto key = [](uint32_t a, uint32_t b) {
        return ((uint64_t)std::min(a, b) << 32) | std::max(a, b);
    };
    std::vector<std::pair<uint64_t, size_t>> hits;
    const auto test = [&](uint32_t first, uint32_t second, const Vector3& a, const Vector3& b, size_t q) {
        const Query& query = queries[q];
        const Vector3 edge = b - a;
        const double edgeSquared = edge.lengthSquared();
        const double t = edgeSquared > 0.0
            ? std::max(0.0, std::min(1.0, Vector3::dotProduct(query.point - a, edge) / edgeSquared))
            : 0.0;
        if ((a + t * edge - query.point).length() <= query.tolerance)
            hits.emplace_back(key(first, second), q);
    };
    for (size_t i = 0; i + 2 < triangles.size(); i += 3) {
        for (size_t k = 0; k < 3; ++k) {
            const uint32_t first = triangles[i + k];
            const uint32_t second = triangles[i + (k + 1) % 3];
            const Vector3 a = input(first);
            const Vector3 b = input(second);
            int64_t low[3];
            int64_t high[3];
            double cells = 1.0;
            for (int axis = 0; axis < 3; ++axis) {
                low[axis] = cell(std::min(a[axis], b[axis]) - reach);
                high[axis] = cell(std::max(a[axis], b[axis]) + reach);
                cells *= (double)(high[axis] - low[axis] + 1);
            }
            if (cells > (double)queries.size()) {
                for (size_t q = 0; q < queries.size(); ++q)
                    test(first, second, a, b, q);
                continue;
            }
            for (int64_t x = low[0]; x <= high[0]; ++x) {
                for (int64_t y = low[1]; y <= high[1]; ++y) {
                    for (int64_t z = low[2]; z <= high[2]; ++z) {
                        const auto found = grid.find(cellKey(x, y, z));
                        if (found == grid.end())
                            continue;
                        for (const size_t q : found->second)
                            test(first, second, a, b, q);
                    }
                }
            }
        }
    }
    std::sort(hits.begin(), hits.end());
    hits.erase(std::unique(hits.begin(), hits.end()), hits.end());
    if (hits.empty())
        return;
    std::vector<uint64_t> candidates;
    candidates.reserve(hits.size());
    for (const auto& hit : hits)
        candidates.push_back(hit.first);
    std::sort(candidates.begin(), candidates.end());
    candidates.erase(std::unique(candidates.begin(), candidates.end()), candidates.end());
    std::vector<std::vector<Vector3>> normals(candidates.size());
    for (size_t i = 0; i + 2 < triangles.size(); i += 3) {
        for (size_t k = 0; k < 3; ++k) {
            const uint64_t edge = key(triangles[i + k], triangles[i + (k + 1) % 3]);
            const auto found = std::lower_bound(candidates.begin(), candidates.end(), edge);
            if (found != candidates.end() && *found == edge)
                normals[found - candidates.begin()].push_back(
                    Vector3::normal(input(triangles[i]), input(triangles[i + 1]), input(triangles[i + 2])));
        }
    }
    // A quad bent along its diagonal folds under that diagonal only past a
    // right angle, so only edges of 90 degrees and more (the one sharp test,
    // with its tolerance) can explain it; as in classifySharpEdges(), an edge
    // needs exactly two faces with a normal.
    std::vector<char> crease(candidates.size(), 0);
    for (size_t i = 0; i < candidates.size(); ++i) {
        const auto& faceNormals = normals[i];
        if (2 != faceNormals.size() || faceNormals[0].isZero() || faceNormals[1].isZero())
            continue;
        const double cosine = std::max(-1.0, std::min(1.0, Vector3::dotProduct(faceNormals[0], faceNormals[1])));
        crease[i] = isSharpNormalAngle(qm_acos(cosine), 90.0) ? 1 : 0;
    }
    for (const auto& hit : hits) {
        if (crease[std::lower_bound(candidates.begin(), candidates.end(), hit.first) - candidates.begin()])
            queries[hit.second].onCrease = true;
    }

    for (size_t i = 0; i < twisted.size(); ++i) {
        bool alongCrease = false;
        for (size_t k = 0; k < 2; ++k) {
            const Query* diagonal = &queries[6 * i + 3 * k];
            alongCrease = alongCrease || (diagonal[0].onCrease && diagonal[1].onCrease && diagonal[2].onCrease);
        }
        if (!alongCrease)
            continue;
        --report->twistedQuadCount;
        ++report->creaseDiagonalQuadCount;
        if (!twisted[i].folded)
            --report->foldedOrTwistedFaceCount;
    }
}

void measureClosedIslands(const RemeshMesh& mesh,
    const std::vector<::AutoRemesher::AutoRemesher::RemeshedIsland>& islands,
    QualityReport* report)
{
    size_t vertexBegin = 0;
    size_t faceBegin = 0;
    size_t cornerBegin = 0;
    for (const auto& island : islands) {
        size_t cornerCount = 0;
        for (size_t face = faceBegin; face < faceBegin + island.faceCount; ++face)
            cornerCount += mesh.faceSizes[face];
        if (island.inputTwiceHandles >= 0 && island.outputTwiceHandles >= 0
            && island.inputTwiceHandles != island.outputTwiceHandles) {
            // Rounded up: an odd difference (a one-sided piece) still changed.
            const long long change = island.outputTwiceHandles - island.inputTwiceHandles;
            if (change > 0)
                report->handlesAdded += (size_t)((change + 1) / 2);
            else
                report->handlesLost += (size_t)((1 - change) / 2);
            ++report->handlesChangedIslandCount;
        }
        if (island.closedInput) {
            ++report->closedInputIslandCount;
            if (island.faceCount > 0) {
                RemeshMesh part;
                part.positions.assign(mesh.positions.begin() + 3 * vertexBegin,
                    mesh.positions.begin() + 3 * (vertexBegin + island.vertexCount));
                part.faceSizes.assign(mesh.faceSizes.begin() + faceBegin,
                    mesh.faceSizes.begin() + faceBegin + island.faceCount);
                part.faceIndices.reserve(cornerCount);
                for (size_t corner = cornerBegin; corner < cornerBegin + cornerCount; ++corner)
                    part.faceIndices.push_back(mesh.faceIndices[corner] - (uint32_t)vertexBegin);
                QualityReport measured;
                measureMesh(part, &measured);
                if (measured.boundaryEdgeCount > 0 || measured.nonManifoldEdgeCount > 0
                    || measured.nonManifoldVertexCount > 0)
                    ++report->openedClosedIslandCount;
                report->closedIslandHoleCount += measured.boundaryLoopCount;
                report->closedIslandHoleEdgeCount += measured.boundaryEdgeCount;
            }
        }
        vertexBegin += island.vertexCount;
        faceBegin += island.faceCount;
        cornerBegin += cornerCount;
    }
}

void measureLostParts(const std::vector<double>& positions, const std::vector<uint32_t>& triangles,
    size_t targetQuads, const RemeshMesh& mesh,
    const std::vector<::AutoRemesher::AutoRemesher::RemeshedIsland>& islands,
    QualityReport* report, const std::vector<size_t>* leftOut, size_t referenceTargetQuads)
{
    for (const auto& island : islands) {
        if (0 == island.faceCount || island.faceCount >= 0.5 * island.targetQuads)
            continue;
        if (0 == report->collapsedIslandCount
            || island.faceCount * report->smallestCollapsedIslandTargetQuads
                < report->smallestCollapsedIslandFaces * island.targetQuads) {
            report->smallestCollapsedIslandFaces = island.faceCount;
            report->smallestCollapsedIslandTargetQuads = (size_t)std::lround(island.targetQuads);
        }
        ++report->collapsedIslandCount;
    }

    if (0 == targetQuads || mesh.faceSizes.empty())
        return;
    const auto point = [&](size_t vertex) {
        return Vector3(positions[3 * vertex], positions[3 * vertex + 1], positions[3 * vertex + 2]);
    };
    double area = 0.0;
    std::vector<char> used(positions.size() / 3, 0);
    for (size_t i = 0; i < triangles.size(); i += 3) {
        area += 0.5 * Vector3::crossProduct(point(triangles[i + 1]) - point(triangles[i]), point(triangles[i + 2]) - point(triangles[i])).length();
        used[triangles[i]] = used[triangles[i + 1]] = used[triangles[i + 2]] = 1;
    }
    if (nullptr != leftOut) {
        for (const size_t vertex : *leftOut) {
            if (vertex < used.size())
                used[vertex] = 0;
        }
    }
    std::vector<uint32_t> inputVertices;
    for (size_t vertex = 0; vertex < used.size(); ++vertex) {
        if (used[vertex])
            inputVertices.push_back((uint32_t)vertex);
    }
    const double quadWidth = std::sqrt(area / (double)targetQuads);
    if (!(quadWidth > 0.0))
        return;

    // The output as triangles, each face a fan from its first corner.
    std::vector<Vector3> outputVertices;
    outputVertices.reserve(mesh.positions.size() / 3);
    for (size_t i = 0; i < mesh.positions.size(); i += 3)
        outputVertices.emplace_back(mesh.positions[i], mesh.positions[i + 1], mesh.positions[i + 2]);
    std::vector<std::vector<size_t>> outputTriangles;
    outputTriangles.reserve(2 * mesh.faceSizes.size());
    size_t corner = 0;
    for (const uint32_t size : mesh.faceSizes) {
        for (uint32_t k = 1; k + 1 < size; ++k)
            outputTriangles.push_back({ mesh.faceIndices[corner], mesh.faceIndices[corner + k], mesh.faceIndices[corner + k + 1] });
        corner += size;
    }
    const SurfaceProjector output(&outputVertices, &outputTriangles);

    // The search radius bounds the work per vertex: the distance to the
    // output moves by at most the step between two vertices, so the previous
    // vertex's distance plus the step bounds the next search (the input
    // numbers neighbours close together).  Only a vertex with nothing within
    // the radius is searched again without a bound.
    const double radius = LostPartQuadWidths * quadWidth;
    std::vector<double> distances(inputVertices.size());
    tbb::parallel_for(tbb::blocked_range<size_t>(0, inputVertices.size()), [&](const tbb::blocked_range<size_t>& range) {
        Vector3 previous;
        double previousDistance = std::numeric_limits<double>::max();
        for (size_t i = range.begin(); i != range.end(); ++i) {
            const Vector3 position = point(inputVertices[i]);
            const double bound = previousDistance + (position - previous).length();
            double distance = output.distance(position, std::min(radius, bound * (1.0 + 1e-9) + 1e-12 * quadWidth));
            if (distance >= radius)
                distance = output.distance(position, std::numeric_limits<double>::max());
            distances[i] = distance;
            previous = position;
            previousDistance = distance;
        }
    });
    for (size_t i = 0; i < distances.size(); ++i)
        report->farthestInputQuadWidths = std::max(report->farthestInputQuadWidths, distances[i] / quadWidth);

    // The share of the input area farther than one and than three h0, on
    // samples spread by area: each triangle split into n x n parts no wider
    // than h0 / 2, one sample at the centroid of each.  Vertices alone
    // mislead both ways: a coarse cone's apex carries a third of its side
    // (23 % "missing" for a cut tip), a plate's 32-segment hole rims carry
    // most of its vertices.  Triangles at a left-out vertex are skipped.
    {
        const double step = 0.5 * quadWidth;
        // Per triangle, summed in order afterwards so the report is the same
        // on every run.  The distance to the output moves by at most the
        // distance moved, so a triangle whose nearest corner lies closer than
        // h0 minus its longest edge is covered all over, and one whose
        // farthest corner lies beyond 3 h0 plus that is far all over: their
        // samples are not searched (most triangles of a kept surface).
        std::vector<double> cornerDistance(used.size(), 0.0);
        for (size_t i = 0; i < inputVertices.size(); ++i)
            cornerDistance[inputVertices[i]] = distances[i];
        std::vector<std::array<double, 3>> shares(triangles.size() / 3, std::array<double, 3> { 0.0, 0.0, 0.0 });
        tbb::parallel_for(tbb::blocked_range<size_t>(0, triangles.size() / 3), [&](const tbb::blocked_range<size_t>& range) {
            for (size_t t = range.begin(); t != range.end(); ++t) {
                double& localSampled = shares[t][0];
                double& localUncovered = shares[t][1];
                double& localFar = shares[t][2];
                const uint32_t* corners = &triangles[3 * t];
                if (!used[corners[0]] || !used[corners[1]] || !used[corners[2]])
                    continue;
                const Vector3 a = point(corners[0]), b = point(corners[1]), c = point(corners[2]);
                const double triangleArea = 0.5 * Vector3::crossProduct(b - a, c - a).length();
                if (!(triangleArea > 0.0))
                    continue;
                const double longest = std::max({ (b - a).length(), (c - b).length(), (a - c).length() });
                const double nearest = std::min({ cornerDistance[corners[0]], cornerDistance[corners[1]], cornerDistance[corners[2]] });
                const double farthest = std::max({ cornerDistance[corners[0]], cornerDistance[corners[1]], cornerDistance[corners[2]] });
                localSampled += triangleArea;
                if (nearest + longest <= quadWidth)
                    continue;
                if (farthest - longest > radius) {
                    localUncovered += triangleArea;
                    localFar += triangleArea;
                    continue;
                }
                localSampled -= triangleArea;
                const size_t n = (size_t)std::min(64.0, std::max(1.0, std::ceil(longest / step)));
                const double weight = triangleArea / (double)(n * n);
                // Sub-triangle (i, j) of the n x n split, upright and inverted.
                for (size_t i = 0; i < n; ++i) {
                    for (size_t j = 0; i + j < n; ++j) {
                        for (int inverted = 0; inverted < 2; ++inverted) {
                            if (inverted && i + j + 1 >= n)
                                continue;
                            const double u = inverted ? (i + 2.0 / 3.0) / n : (i + 1.0 / 3.0) / n;
                            const double v = inverted ? (j + 2.0 / 3.0) / n : (j + 1.0 / 3.0) / n;
                            const Vector3 sample = a + (b - a) * u + (c - a) * v;
                            const double distance = output.distance(sample, radius * (1.0 + 1e-9));
                            localSampled += weight;
                            if (distance > quadWidth)
                                localUncovered += weight;
                            if (distance > radius)
                                localFar += weight;
                        }
                    }
                }
            }
        });
        double sampledArea = 0.0, uncoveredArea = 0.0, farArea = 0.0;
        for (const auto& share : shares) {
            sampledArea += share[0];
            uncoveredArea += share[1];
            farArea += share[2];
        }
        if (sampledArea > 0.0) {
            report->uncoveredAreaShare = uncoveredArea / sampledArea;
            report->farAreaShare = farArea / sampledArea;
        }
    }

    // What the classification needs besides the distances: the input's
    // pieces (connected by shared vertices), open edges and vertex normals.
    // The same for every width, so built once, when a vertex is far at all.
    std::vector<uint32_t> parent;
    std::vector<char> onOpenEdge;
    std::vector<Vector3> normals;
    const auto root = [&](uint32_t vertex) {
        while (parent[vertex] != vertex)
            vertex = parent[vertex] = parent[parent[vertex]];
        return vertex;
    };
    const auto buildTopology = [&]() {
        if (!parent.empty())
            return;
        parent.resize(used.size());
        std::iota(parent.begin(), parent.end(), 0u);
        for (size_t i = 0; i < triangles.size(); i += 3) {
            const uint32_t a = root(triangles[i]);
            parent[root(triangles[i + 1])] = a;
            parent[root(triangles[i + 2])] = a;
        }
        std::vector<std::pair<uint32_t, uint32_t>> edges;
        edges.reserve(triangles.size());
        for (size_t i = 0; i < triangles.size(); i += 3) {
            for (size_t k = 0; k < 3; ++k) {
                const uint32_t a = triangles[i + k], b = triangles[i + (k + 1) % 3];
                edges.emplace_back(std::min(a, b), std::max(a, b));
            }
        }
        std::sort(edges.begin(), edges.end());
        onOpenEdge.assign(used.size(), 0);
        for (size_t i = 0; i < edges.size();) {
            size_t j = i + 1;
            while (j < edges.size() && edges[j] == edges[i])
                ++j;
            if (j - i == 1)
                onOpenEdge[edges[i].first] = onOpenEdge[edges[i].second] = 1;
            i = j;
        }
        normals.assign(used.size(), Vector3());
        for (size_t i = 0; i < triangles.size(); i += 3) {
            const Vector3 normal = Vector3::crossProduct(point(triangles[i + 1]) - point(triangles[i]),
                point(triangles[i + 2]) - point(triangles[i]));
            for (size_t k = 0; k < 3; ++k)
                normals[triangles[i + k]] += normal;
        }
        for (auto& normal : normals)
            normal.normalize();
    };

    // Counts the vertices farther than LostPartQuadWidths widths and why each
    // is lost, with width as the quad width; the thin parts' thickness in
    // widths goes to thinWidths.  The distances do not depend on the width.
    const auto classify = [&](double width, LostPartCounts* counts, std::vector<double>* thinWidths) {
        const double farRadius = LostPartQuadWidths * width;
        std::vector<size_t> far;
        for (size_t i = 0; i < distances.size(); ++i) {
            if (distances[i] > farRadius)
                far.push_back(i);
        }
        counts->farInputVertexCount = far.size();
        if (far.empty())
            return;
        buildTopology();

        // A piece of the input with no output within one quad width came out
        // with nothing (a speck, a hair card, a whole island); a higher target
        // does not necessarily bring it back.  Otherwise the part was cut off
        // or smoothed away: thin if its other side is close, and then the
        // target is what limits it.
        std::vector<char> pieceHasOutput(used.size(), 0);
        for (size_t i = 0; i < inputVertices.size(); ++i) {
            if (distances[i] <= width)
                pieceHasOutput[root(inputVertices[i])] = 1;
        }
        std::vector<size_t> attached;
        std::vector<uint32_t> lostPieces;
        for (const size_t i : far) {
            const uint32_t piece = root(inputVertices[i]);
            if (pieceHasOutput[piece]) {
                attached.push_back(i);
            } else {
                ++counts->pieceLostVertexCount;
                lostPieces.push_back(piece);
            }
        }
        std::sort(lostPieces.begin(), lostPieces.end());
        counts->lostPieceCount = (size_t)(std::unique(lostPieces.begin(), lostPieces.end()) - lostPieces.begin());
        if (attached.empty())
            return;

        // Thickness at a sample of the attached far vertices: the distance to
        // the nearest input vertex whose normal faces it (the part's other
        // side), searched in a grid of cells as wide as the thin limit.  A
        // single-sided surface (a leaf, a petal, cloth) has no other side;
        // there the nearest open edge, an edge of one input triangle, is what
        // is close.
        const double cellSize = ThinLostPartQuadWidths * width;
        Vector3 low = point(inputVertices[0]);
        for (const uint32_t vertex : inputVertices) {
            for (int k = 0; k < 3; ++k)
                low[k] = std::min(low[k], point(vertex)[k]);
        }
        using Cell = std::array<long long, 3>;
        const auto cellOf = [&](const Vector3& position) {
            return Cell { (long long)std::floor((position[0] - low[0]) / cellSize),
                (long long)std::floor((position[1] - low[1]) / cellSize),
                (long long)std::floor((position[2] - low[2]) / cellSize) };
        };
        std::vector<std::pair<Cell, uint32_t>> grid;
        grid.reserve(inputVertices.size());
        for (const uint32_t vertex : inputVertices)
            grid.emplace_back(cellOf(point(vertex)), vertex);
        std::sort(grid.begin(), grid.end());
        const size_t sampleCount = std::min<size_t>(attached.size(), 1024);
        std::vector<double> thickness(sampleCount, std::numeric_limits<double>::max());
        std::vector<char> nearOpenEdge(sampleCount, 0);
        tbb::parallel_for(tbb::blocked_range<size_t>(0, sampleCount), [&](const tbb::blocked_range<size_t>& range) {
            for (size_t s = range.begin(); s != range.end(); ++s) {
                const uint32_t vertex = inputVertices[attached[s * attached.size() / sampleCount]];
                const Vector3 position = point(vertex);
                const Cell cell = cellOf(position);
                for (long long dx = -1; dx <= 1; ++dx) {
                    for (long long dy = -1; dy <= 1; ++dy) {
                        for (long long dz = -1; dz <= 1; ++dz) {
                            const Cell near = { cell[0] + dx, cell[1] + dy, cell[2] + dz };
                            auto it = std::lower_bound(grid.begin(), grid.end(), std::make_pair(near, (uint32_t)0));
                            for (; it != grid.end() && it->first == near; ++it) {
                                const double distance = (point(it->second) - position).length();
                                if (Vector3::dotProduct(normals[it->second], normals[vertex]) < -0.5)
                                    thickness[s] = std::min(thickness[s], distance);
                                if (onOpenEdge[it->second] && distance <= cellSize)
                                    nearOpenEdge[s] = 1;
                            }
                        }
                    }
                }
            }
        });
        size_t thinSamples = 0;
        size_t openEdgeSamples = 0;
        for (size_t s = 0; s < sampleCount; ++s) {
            if (thickness[s] <= cellSize) {
                ++thinSamples;
                if (nullptr != thinWidths)
                    thinWidths->push_back(thickness[s] / width);
            } else if (nearOpenEdge[s]) {
                ++openEdgeSamples;
            }
        }
        const auto scaled = [&](size_t samples) {
            return (size_t)std::llround((double)attached.size() * samples / sampleCount);
        };
        counts->thinLostVertexCount = scaled(thinSamples);
        counts->openEdgeLostVertexCount = std::min(scaled(openEdgeSamples), attached.size() - counts->thinLostVertexCount);
        counts->otherLostVertexCount = attached.size() - counts->thinLostVertexCount - counts->openEdgeLostVertexCount;
    };

    LostPartCounts own;
    std::vector<double> thin;
    classify(quadWidth, &own, &thin);
    report->farInputVertexCount = own.farInputVertexCount;
    report->pieceLostVertexCount = own.pieceLostVertexCount;
    report->lostPieceCount = own.lostPieceCount;
    report->thinLostVertexCount = own.thinLostVertexCount;
    report->openEdgeLostVertexCount = own.openEdgeLostVertexCount;
    report->otherLostVertexCount = own.otherLostVertexCount;
    if (!thin.empty()) {
        std::sort(thin.begin(), thin.end());
        // In quad widths; recorded only.  Neither predicts the target that
        // brings the parts back (off by up to 30 times on the ladder).
        report->diagnostics.emplace_back("lost_thin_thickness_p10", thin[thin.size() / 10]);
        report->diagnostics.emplace_back("lost_thin_thickness_p50", thin[thin.size() / 2]);
    }

    // The same count at the quad width of an earlier run's target, so a host
    // can tell whether the parts that run lost came back: at this run's own,
    // smaller width, finer parts count as lost too.
    if (referenceTargetQuads > 0) {
        report->lostPartsReferenceTarget = referenceTargetQuads;
        classify(std::sqrt(area / (double)referenceTargetQuads), &report->referenceLostParts, nullptr);
    }
}

namespace {

    // Always the classic locale, so a host that installs the user's locale
    // globally still gets a decimal point and no digit grouping.
    std::string jsonNumber(double value)
    {
        if (!std::isfinite(value))
            return "null";
        std::ostringstream stream;
        stream.imbue(std::locale::classic());
        stream << std::setprecision(9) << value;
        return stream.str();
    }

    std::string jsonString(const std::string& text)
    {
        std::string out = "\"";
        for (const char c : text) {
            if ('"' == c || '\\' == c) {
                out += '\\';
                out += c;
            } else if ('\n' == c) {
                out += "\\n";
            } else if ((unsigned char)c < 0x20) {
                const char* hex = "0123456789abcdef";
                out += "\\u00";
                out += hex[((unsigned char)c >> 4) & 0xf];
                out += hex[(unsigned char)c & 0xf];
            } else {
                out += c;
            }
        }
        out += '"';
        return out;
    }

    // "x,-y": the planes, a minus where the negative side is kept; "" without.
    std::string symmetryText(const RemeshParameters& parameters)
    {
        std::string text;
        for (int axis = 0; axis < 3; ++axis) {
            if (!(parameters.symmetryAxes & (1u << axis)))
                continue;
            if (!text.empty())
                text += ",";
            if (parameters.symmetryKeepNegative & (1u << axis))
                text += "-";
            text += "xyz"[axis];
        }
        return text;
    }

    std::string jsonCount(size_t value)
    {
        return std::to_string(value);
    }

    // Warns when the small-island floor adds more than this share of Target
    // Quads. Measured with --plan-only on all 569 default mesh-target pairs of
    // the public, hand-downloaded, thin, stress and private sets (2026-11-12):
    // 28 pass it, all models of many loose parts (chain mail 35 times the
    // target, a plant's leaves, a cloud of 1,000 crumbs; Rain's eyes and
    // teeth at 3,000 with 71 %); no sculpt, CAD part or primitive comes near.
    constexpr double floorExtraWarningShare = 0.25;

    // Small islands are raised to a floor of quads (64 triangles) so they
    // keep their shape; Target Quads does not change that floor (TODO G13,
    // research/crumb-floor-2026-11-12.md).
    void warnAboutFloor(QualityReport& report, uint32_t targetQuads)
    {
        double raised = 0.0, share = 0.0;
        for (const auto& it : report.diagnostics) {
            if (it.first == "floor_raised_islands")
                raised = it.second;
            else if (it.first == "floor_extra_quad_share")
                share = it.second;
        }
        if (!(share > floorExtraWarningShare) || raised < 1.0)
            return;
        // Two significant digits.
        const double expected = (1.0 + share) * (double)targetQuads;
        const double step = qm_pow(10.0, std::floor(qm_log10(std::max(expected, 1.0))) - 1.0);
        report.warnings.push_back(std::to_string((long long)raised)
            + (1.0 == raised ? " small part was" : " small parts were")
            + " each given a minimum of quads (up to 32) so they keep their shape, which can raise the result up "
              "to about "
            + std::to_string((long long)(std::round(expected / step) * step)) + " quads for "
            + std::to_string(targetQuads) + " asked. A lower Target Quads does not make these parts smaller. To stay near the "
                                            "target, separate the small loose parts (Edit Mode, P > By Loose Parts) and remesh only the parts "
                                            "that need quads");
    }

}

const char* toString(RemeshStatus status)
{
    switch (status) {
    case RemeshStatus::Ok:
        return "ok";
    case RemeshStatus::InvalidInput:
        return "invalid_input";
    case RemeshStatus::Cancelled:
        return "cancelled";
    case RemeshStatus::Failed:
        return "failed";
    }
    return "failed";
}

const char* toString(GuideBreak::Kind kind)
{
    switch (kind) {
    case GuideBreak::Kind::Pole:
        return "pole";
    case GuideBreak::Kind::Turn:
        return "turn";
    case GuideBreak::Kind::Gap:
        return "gap";
    }
    return "pole";
}

const char* toString(MeshResolution resolution)
{
    return MeshResolution::Fast == resolution ? "fast" : "quality";
}

bool parseMeshResolution(const std::string& text, MeshResolution* resolution)
{
    if ("fast" == text)
        *resolution = MeshResolution::Fast;
    else if ("quality" == text)
        *resolution = MeshResolution::Quality;
    else
        return false;
    return true;
}

const char* toString(Extractor extractor)
{
    return Extractor::Trace == extractor ? "trace" : "qex";
}

bool parseExtractor(const std::string& text, Extractor* extractor)
{
    if ("qex" == text)
        *extractor = Extractor::Qex;
    else if ("trace" == text)
        *extractor = Extractor::Trace;
    else
        return false;
    return true;
}

const char* toString(QuadSmoothing smoothing)
{
    switch (smoothing) {
    case QuadSmoothing::Tangential:
        return "tangential";
    case QuadSmoothing::ThinPart:
        return "thin-part";
    default:
        return "laplacian";
    }
}

bool parseQuadSmoothing(const std::string& text, QuadSmoothing* smoothing)
{
    if ("laplacian" == text)
        *smoothing = QuadSmoothing::Laplacian;
    else if ("tangential" == text)
        *smoothing = QuadSmoothing::Tangential;
    else if ("thin-part" == text)
        *smoothing = QuadSmoothing::ThinPart;
    else
        return false;
    return true;
}

// The engine for a request: its mesh, parameters and callbacks.
// What the input cache (RemeshRequest::inputCachePath) gives one run.
struct InputCacheUse {
    // The prepared input to start from; null: prepare and write the file.
    std::shared_ptr<PreparedInput> prepared;
    double writeMilliseconds = 0.0;
    bool writeFailed = false;
};

static std::unique_ptr<::AutoRemesher::AutoRemesher> makeEngine(const RemeshRequest& request,
    const RemeshCallbacks& callbacks, InputCacheUse* cache = nullptr)
{
    const bool prepared = nullptr != cache && nullptr != cache->prepared;
    std::vector<Vector3> vertices;
    std::vector<std::vector<size_t>> triangles;
    if (!prepared) {
        vertices.reserve(request.positions.size() / 3);
        for (size_t i = 0; i < request.positions.size(); i += 3)
            vertices.emplace_back(request.positions[i], request.positions[i + 1], request.positions[i + 2]);
        triangles.reserve(request.triangles.size() / 3);
        for (size_t i = 0; i < request.triangles.size(); i += 3)
            triangles.push_back({ request.triangles[i], request.triangles[i + 1], request.triangles[i + 2] });
    }

    const RemeshParameters& parameters = request.parameters;
    auto enginePointer = std::make_unique<::AutoRemesher::AutoRemesher>(std::move(vertices), std::move(triangles));
    auto& engine = *enginePointer;
    // The engine counts triangles, two per quad, as the app always passed it.
    engine.setTargetTriangleCount((size_t)parameters.targetQuadCount * 2);
    if (parameters.edgeScaling > 0.0)
        engine.setScaling(parameters.edgeScaling);
    engine.setGradientAdaptivity(parameters.adaptivity);
    engine.setAnisotropy(parameters.anisotropy);
    engine.setSharpEdgeDegrees(parameters.sharpEdgeDegrees);
    if (!prepared && !request.featureEdges.empty()) {
        std::vector<std::pair<size_t, size_t>> marked;
        marked.reserve(request.featureEdges.size() / 2);
        for (size_t i = 0; i + 1 < request.featureEdges.size(); i += 2)
            marked.emplace_back(request.featureEdges[i], request.featureEdges[i + 1]);
        engine.setMarkedEdges(std::move(marked));
    }
    engine.setSmoothNormalDegrees(parameters.smoothNormalDegrees);
    engine.setUseQex(Extractor::Qex == parameters.extractor);
    engine.setRepairInputFolds(parameters.repairFolds);
    engine.setFlattenSpikes(parameters.flattenSpikes);
    engine.setKeepParts(parameters.keepParts);
    engine.setRaiseIslands(parameters.raiseIslands);
    engine.setTangentialQuadSmoothing(QuadSmoothing::Tangential == parameters.quadSmoothing);
    engine.setThinPartQuadSmoothing(QuadSmoothing::ThinPart == parameters.quadSmoothing);
    engine.setSurfaceFit(parameters.surfaceFit);
    engine.setTrianglesPerQuad(MeshResolution::Fast == parameters.resolution
            ? ::AutoRemesher::FastTrianglesPerQuad
            : ::AutoRemesher::QualityTrianglesPerQuad);
    if (callbacks.progress) {
        engine.setTag(const_cast<RemeshProgressHandler*>(&callbacks.progress));
        engine.setProgressHandler(forwardProgress);
    }
    if (nullptr != callbacks.cancel) {
        const CancelToken* token = callbacks.cancel;
        engine.setCancelCheck([token]() { return token->cancelRequested(); });
    }
    if (nullptr != cache && !request.inputCachePath.empty()) {
        if (prepared)
            engine.setPreparedInput(cache->prepared);
        cache->prepared.reset();
        engine.setPreparedInputSink([&request, cache](const PreparedInput& input) {
            const auto start = std::chrono::steady_clock::now();
            std::string error;
            if (!writeInputCache(request.inputCachePath, request.inputCacheTag, request.positions,
                    request.triangles, request.featureEdges, input, &error)) {
                cache->writeFailed = true;
                std::cerr << "Input cache not written: " << error << std::endl;
            }
            cache->writeMilliseconds = 1000.0 * std::chrono::duration<double>(std::chrono::steady_clock::now() - start).count();
        });
    }

    return enginePointer;
}

// The request a run works on and what the cache gives it.  With an input
// cache, a request without arrays takes them from the file; the prepared
// input is used only when the file's arrays and fold settings match.  False
// (message set) when the request has no arrays and the file cannot give them.
static bool openInputCache(const RemeshRequest& request, RemeshRequest* filled, InputCacheUse* cache,
    std::string* message)
{
    if (request.inputCachePath.empty())
        return true;
    const bool arraysLeftOut = request.positions.empty() && request.triangles.empty() && request.featureEdges.empty();
    auto prepared = std::make_shared<PreparedInput>();
    RawInput raw;
    std::string error;
    if (!readInputCache(request.inputCachePath, request.inputCacheTag, &raw, prepared.get(), &error)) {
        if (arraysLeftOut) {
            *message = std::string(InputCacheUnusableMessage) + ": " + error;
            return false;
        }
        return true;
    }
    const RemeshParameters& parameters = request.parameters;
    const bool sameSettings = prepared->repairFolds == parameters.repairFolds
        && prepared->flattenSpikes == (parameters.repairFolds && parameters.flattenSpikes);
    if (arraysLeftOut) {
        *filled = request;
        filled->positions = std::move(raw.positions);
        filled->triangles = std::move(raw.triangles);
        filled->featureEdges = std::move(raw.featureEdges);
    } else if (raw.positions != request.positions || raw.triangles != request.triangles
        || raw.featureEdges != request.featureEdges) {
        return true;
    }
    if (sameSettings)
        cache->prepared = std::move(prepared);
    return true;
}

// The cache's line in the report's diagnostics.
static void reportInputCache(const RemeshRequest& request, const ::AutoRemesher::AutoRemesher& engine,
    const InputCacheUse& cache, QualityReport* report)
{
    if (request.inputCachePath.empty())
        return;
    report->diagnostics.emplace_back("input_cache_read", engine.usedPreparedInput() ? 1.0 : 0.0);
    report->diagnostics.emplace_back("input_cache_write_ms", cache.writeMilliseconds);
    if (cache.writeFailed)
        report->diagnostics.emplace_back("input_cache_write_failed", 1.0);
}

// The plan the engine made, its floor warning, into result.
static void fillPlan(const RemeshRequest& request, const ::AutoRemesher::AutoRemesher& engine, RemeshResult* result)
{
    RemeshPlan& plan = result->plan;
    plan.vertexEdgeLengths = engine.planVertexEdgeLengths();
    plan.vertexIslands = engine.planVertexIslands();
    const double scaling = request.parameters.edgeScaling > 0.0 ? request.parameters.edgeScaling : 1.0;
    for (const auto& island : engine.planIslands()) {
        PlanIsland out;
        out.areaShare = island.areaShare;
        out.floorQuads = island.floorQuads;
        out.leftOut = island.leftOut;
        out.plannedQuads = island.leftOut ? 0.0 : island.plannedQuads / (scaling * scaling);
        plan.plannedQuads += out.plannedQuads;
        plan.islands.push_back(out);
    }
    PlanCover& cover = plan.cover;
    const auto& covers = engine.planCovers();
    for (size_t i = 0; i < covers.size(); ++i) {
        const uint32_t first = (uint32_t)(cover.positions.size() / 3);
        for (const auto& v : covers[i].vertices) {
            cover.positions.push_back((float)v.x());
            cover.positions.push_back((float)v.y());
            cover.positions.push_back((float)v.z());
        }
        for (const auto& t : covers[i].triangles) {
            for (const size_t v : t)
                cover.triangles.push_back(first + (uint32_t)v);
            cover.triangleIslands.push_back((uint32_t)i);
        }
        for (const auto& uv : covers[i].cornerUvs) {
            cover.cornerUvs.push_back((float)uv.x());
            cover.cornerUvs.push_back((float)uv.y());
        }
    }
    warnAboutFloor(result->report, request.parameters.targetQuadCount);
}

static RemeshResult runRemesh(const RemeshRequest& request,
    const RemeshCallbacks& callbacks,
    RemeshPreview* preview,
    InputCacheUse* cache)
{
    const auto start = std::chrono::steady_clock::now();
    RemeshResult result;
    result.parameters = request.parameters;
    QualityReport& report = result.report;
    report.inputVertexCount = request.positions.size() / 3;
    report.inputTriangleCount = request.triangles.size() / 3;
    report.inputFeatureEdgeCount = request.featureEdges.size() / 2;
    // The host's wait after the plan (RemeshCallbacks::planReady) is no time of the run.
    double waited = 0.0;
    const auto finish = [&](RemeshStatus status, const std::string& message) {
        result.status = status;
        result.message = message;
        report.seconds = std::chrono::duration<double>(std::chrono::steady_clock::now() - start).count() - waited;
        return result;
    };

    if (const char* reason = validate(request))
        return finish(RemeshStatus::InvalidInput, reason);
    if (nullptr != callbacks.cancel && callbacks.cancel->cancelRequested())
        return finish(RemeshStatus::Cancelled, "cancelled before the run started");

    auto enginePointer = makeEngine(request, callbacks, cache);
    auto& engine = *enginePointer;
    const RemeshParameters& parameters = request.parameters;
    engine.setKeepPreviewData(nullptr != preview);
    if (callbacks.planReady) {
        engine.setPlanReadyHandler([&]() {
            RemeshResult plan;
            plan.status = RemeshStatus::Ok;
            plan.parameters = parameters;
            plan.report.inputVertexCount = report.inputVertexCount;
            plan.report.inputTriangleCount = report.inputTriangleCount;
            plan.report.inputFeatureEdgeCount = report.inputFeatureEdgeCount;
            plan.report.ignoredFeatureEdgeCount = engine.ignoredMarkedEdgeCount();
            plan.stageDiagnostics = engine.diagnostics();
            if (!plan.stageDiagnostics.empty())
                plan.report.diagnostics = summarizeDiagnostics(plan.stageDiagnostics);
            reportInputCache(request, engine, *cache, &plan.report);
            plan.report.islandCount = engine.planIslands().size();
            fillPlan(request, engine, &plan);
            plan.report.seconds = std::chrono::duration<double>(std::chrono::steady_clock::now() - start).count();
            return callbacks.planReady(plan);
        });
    }
    // The run's progress, mapped so the plan lands at PlanReadyProgress.
    RemeshProgressHandler mappedProgress;
    if (callbacks.planReady && callbacks.progress) {
        const float planned = engine.planReadyProgress();
        mappedProgress = [&callbacks, planned](float fraction, const char* step) {
            const float mapped = fraction <= planned
                ? PlanReadyProgress * fraction / planned
                : PlanReadyProgress + (1.0f - PlanReadyProgress) * (fraction - planned) / (1.0f - planned);
            callbacks.progress(std::min(1.0f, std::max(0.0f, mapped)), step);
        };
        engine.setTag(&mappedProgress);
    }

    // Hosts get every outcome as a status: a worker process should report an
    // error, and an exception escaping into a Qt thread would end the app.
    bool completed = false;
    try {
        completed = engine.remesh();
    } catch (const std::exception& e) {
        waited = engine.planWaitSeconds();
        return finish(RemeshStatus::Failed, std::string("remeshing failed: ") + e.what());
    }
    waited = engine.planWaitSeconds();

    report.ignoredFeatureEdgeCount = engine.ignoredMarkedEdgeCount();
    const size_t marksDroppedIslands = engine.markedEdgesDroppedIslandCount();
    const size_t marksPartlyDroppedIslands = engine.markedEdgesPartlyDroppedIslandCount();
    const size_t marksTooDenseIslands = engine.markedEdgesTooDenseIslandCount();
    const size_t sharpDroppedIslands = engine.sharpEdgesDroppedIslandCount();
    if (nullptr != preview)
        preview->phaseReport = engine.phaseReport();
    result.stageDiagnostics = engine.takeDiagnostics();
    if (!result.stageDiagnostics.empty())
        report.diagnostics = summarizeDiagnostics(result.stageDiagnostics);
    reportInputCache(request, engine, *cache, &report);
    if (engine.cancelled())
        return finish(RemeshStatus::Cancelled, "cancelled");
    if (!completed)
        return finish(RemeshStatus::Failed, "the core stopped before remeshing any island");

    for (const auto& step : engine.stepTimes())
        report.stepSeconds.emplace_back(step.name, step.microseconds / 1e6);
    report.islandCount = engine.islandCount();
    report.islandsWithoutOutput = engine.islandsWithoutOutput();
    report.envelopedIslandCount = engine.envelopedIslandCount();
    report.keepPartsRetriedIslandCount = engine.keepPartsRetriedIslandCount();
    report.keepPartsKeptIslandCount = engine.keepPartsKeptIslandCount();
    report.islandRaiseTriedIslandCount = engine.islandRaiseTriedIslandCount();
    report.islandRaiseKeptIslandCount = engine.islandRaiseKeptIslandCount();
    report.islandRaiseAddedQuads = engine.islandRaiseAddedQuads();
    report.lostLargeIslandCount = engine.lostLargeIslandCount();
    report.lostLargeIslandQuads = engine.lostLargeIslandQuads();

    const auto& remeshedVertices = engine.remeshedVertices();
    const auto& remeshedFaces = engine.remeshedQuads();
    RemeshMesh& mesh = result.mesh;
    mesh.positions.reserve(remeshedVertices.size() * 3);
    for (const auto& vertex : remeshedVertices) {
        mesh.positions.push_back(vertex.x());
        mesh.positions.push_back(vertex.y());
        mesh.positions.push_back(vertex.z());
    }
    mesh.faceSizes.reserve(remeshedFaces.size());
    mesh.faceIndices.reserve(remeshedFaces.size() * 4);
    for (const auto& face : remeshedFaces) {
        mesh.faceSizes.push_back((uint32_t)face.size());
        for (const size_t vertex : face)
            mesh.faceIndices.push_back((uint32_t)vertex);
    }
    measureMesh(mesh, &report);
    discountCreaseDiagonalQuads(request.positions, request.triangles, mesh, &report);
    measureClosedIslands(mesh, engine.remeshedIslands(), &report);
    {
        const auto lostPartsStart = std::chrono::steady_clock::now();
        measureLostParts(request.positions, request.triangles, parameters.targetQuadCount, mesh,
            engine.remeshedIslands(), &report, &engine.leftOutVertices(), parameters.lostPartsReferenceTarget);
        report.diagnostics.emplace_back("lost_parts_ms",
            1000.0 * std::chrono::duration<double>(std::chrono::steady_clock::now() - lostPartsStart).count());
    }
    if (!request.guideEdges.empty()) {
        const auto guidesStart = std::chrono::steady_clock::now();
        report.guides = measureGuides(request.positions, request.guideEdges, mesh);
        report.diagnostics.emplace_back("guide_report_ms",
            1000.0 * std::chrono::duration<double>(std::chrono::steady_clock::now() - guidesStart).count());
    }

    if (nullptr != preview) {
        preview->decimated = engine.decimated();
        preview->decimatedVertices = engine.decimatedVertices();
        preview->decimatedTriangles = engine.decimatedTriangles();
        preview->isotropicVertices = engine.isotropicVertices();
        preview->isotropicTriangles = engine.isotropicTriangles();
        preview->isotropicTriangleUvs = engine.isotropicTriangleUvs();
        preview->isotropicOriginalTriangleUvs = engine.isotropicOriginalTriangleUvs();
        preview->isotropicExtractedConnectionMoved = engine.isotropicExtractedConnectionMoved();
        preview->isotropicSingularVertices = engine.isotropicSingularVertices();
        preview->isotropicExtractedConnections = engine.isotropicExtractedConnections();
    }

    if (0 == report.faceCount)
        return finish(RemeshStatus::Failed, "remeshing produced no faces");
    if (report.uncoveredAreaShare >= LargeSurfaceLossShare) {
        // First, since it says how much of the result is unusable.  Said apart
        // from the causes the far-vertex warning gives: on a perforated plate at a few
        // quads per hole the output collapses to a fraction of the input
        // (48-98 % of the surface farther than a quad), while the far-vertex
        // warning alone read like a thin part going missing.
        report.warnings.push_back("About " + std::to_string((long long)std::lround(100.0 * report.uncoveredAreaShare))
            + " % of the input surface is missing from the result (farther than one quad width from it). "
              "Check the result before using it.");
    }
    if (report.islandsWithoutOutput > 0) {
        report.warnings.push_back(std::to_string(report.islandsWithoutOutput) + " of "
            + std::to_string(report.islandCount) + " islands produced no faces");
    }
    if (report.envelopedIslandCount > 0) {
        report.warnings.push_back(std::to_string(report.envelopedIslandCount)
            + (1 == report.envelopedIslandCount ? " part has more holes and handles than its share"
                                                : " parts have more holes and handles than their share")
            + " of Target Quads can hold (chain mail, strung beads): remeshed as a closed shell over them."
              " A higher Target Quads keeps more of them.");
    }
    if (marksTooDenseIslands > 0) {
        report.warnings.push_back("Marked edges were not used on " + std::to_string(marksTooDenseIslands)
            + (1 == marksTooDenseIslands ? " part" : " parts")
            + ": they are too dense for the quad count (an import often marks nearly every edge Sharp)");
    }
    if (marksDroppedIslands > 0) {
        report.warnings.push_back("Marked edges were not followed on " + std::to_string(marksDroppedIslands)
            + (1 == marksDroppedIslands ? " part" : " parts")
            + ": following them folded the quads there (marks that cross other creases or each other)");
    }
    if (marksPartlyDroppedIslands > 0) {
        report.warnings.push_back("Some marked edges were not followed on " + std::to_string(marksPartlyDroppedIslands)
            + (1 == marksPartlyDroppedIslands ? " part" : " parts")
            + ": following those lines folded the quads next to them; the other lines were kept");
    }
    if (sharpDroppedIslands > 0) {
        report.warnings.push_back("Sharp edges were not kept on " + std::to_string(sharpDroppedIslands)
            + (1 == sharpDroppedIslands ? " part" : " parts")
            + ": keeping them changed the part's shape (a hole closed or the part collapsed)");
    }
    if (report.ignoredFeatureEdgeCount > 0) {
        report.warnings.push_back(std::to_string(report.ignoredFeatureEdgeCount)
            + (1 == report.ignoredFeatureEdgeCount ? " marked edge is" : " marked edges are")
            + " not an edge of the mesh and " + (1 == report.ignoredFeatureEdgeCount ? "was" : "were") + " ignored");
    }
    if (report.closedIslandHoleCount > 0) {
        report.warnings.push_back("Output has " + std::to_string(report.closedIslandHoleCount)
            + (1 == report.closedIslandHoleCount ? " hole" : " holes") + " where the input was closed ("
            + std::to_string(report.closedIslandHoleEdgeCount) + " open edges)");
    }
    if (report.farInputVertexCount > 0) {
        // One sentence per cause that holds at least a quarter of the far
        // vertices.  What each says a higher target does was measured in
        // research/thin-warning-2026-10-27.md (10 models, targets x1 to x8, 6
        // replicates, at a fixed distance of 3 h0 of the first target): the
        // thin parts lost first came back on 7 models, mostly on 2 more, and
        // on 2 of 6 replicates of the last; 25 of 50 and 9 of 9 lost pieces
        // came back; 9 in 10 open-edge vertices came back.  Each raise also
        // finds finer parts that are now thinner than a quad, so the warning
        // itself can stay.
        const std::string away = " (up to " + std::to_string((long long)std::floor(report.farthestInputQuadWidths))
            + " quad widths away)";
        const auto counts = [&](size_t vertices) { return 4 * vertices >= report.farInputVertexCount; };
        std::string text;
        if (counts(report.thinLostVertexCount)) {
            text = "Parts thinner than one quad are missing" + away + ". At "
                + std::to_string(parameters.targetQuadCount)
                + " target quads there is no room for them: a limit of Target Quads, not a remeshing error. "
                  "Raise Target Quads (1.5 to 8 times as many brought such parts back on most test models), "
                  "though each raise can show finer parts still too thin; or thicken them.";
        }
        if (counts(report.pieceLostVertexCount)) {
            text += std::string(text.empty() ? "" : " ") + std::to_string(report.lostPieceCount)
                + (1 == report.lostPieceCount ? " separate piece" : " separate pieces")
                + " came out with no quads at all" + (text.empty() ? away : std::string())
                + ". Raising Target Quads brought some or all such pieces back on test models (at up to 8 "
                  "times as many); delete specks you do not need.";
        }
        if (counts(report.openEdgeLostVertexCount)) {
            text += std::string(text.empty() ? "" : " ") + "Parts along open edges of single-sided surfaces "
                                                           "(leaves, petals, cloth) are missing"
                + (text.empty() ? away : std::string())
                + ". Raising Target Quads brought most of them back on a test model, not all; giving the "
                  "surface thickness (Solidify) removes the open edges.";
        }
        if (counts(report.otherLostVertexCount) || text.empty()) {
            text += std::string(text.empty() ? "" : " ") + "Parts that are not thinner than a quad are missing"
                + away + ", so Target Quads may not be the cause. If raising it does not bring them back, "
                         "please report it.";
        }
        report.warnings.push_back(text);
    }
    if (report.collapsedIslandCount > 0) {
        report.warnings.push_back(std::to_string(report.collapsedIslandCount)
            + (1 == report.collapsedIslandCount ? " island" : " islands")
            + " came out with far fewer quads than planned (smallest: "
            + std::to_string(report.smallestCollapsedIslandFaces) + " of "
            + std::to_string(report.smallestCollapsedIslandTargetQuads) + ")");
    }
    if (report.handlesLost > 0) {
        report.warnings.push_back("Output has " + std::to_string(report.handlesLost)
            + (1 == report.handlesLost ? " handle" : " handles")
            + " fewer than the input (tunnels or loops closed up, on "
            + std::to_string(report.handlesChangedIslandCount)
            + (1 == report.handlesChangedIslandCount ? " island" : " islands")
            + "): handles only a few quads around close up. A higher Target Quads keeps more of them");
    }
    if (report.handlesAdded > 0) {
        report.warnings.push_back("Output has " + std::to_string(report.handlesAdded)
            + (1 == report.handlesAdded ? " handle" : " handles")
            + " more than the input (surfaces joined across a thin gap)");
    }
    {
        // Parts thinner than one quad (ThinParts).  On the corpus, 3 % of the
        // surface, or 10 spots on 1 %, catches 84 % of the runs whose thin
        // parts fold or get lost; a third of the runs it fires on come out
        // clean (closed thin shells, sharp creases), so it states a risk.
        double share = 0.0, spots = 0.0, growth = 0.0;
        for (const auto& it : report.diagnostics) {
            if (it.first == "thin_area_share")
                share = it.second;
            else if (it.first == "thin_spots")
                spots = it.second;
            else if (it.first == "thin_growth_p50")
                growth = it.second;
        }
        const bool warned = share >= 0.03 || (spots >= 10 && share >= 0.01);
        if (warned) {
            std::string text = std::to_string((int)std::lround(100.0 * share)) + " % of the surface ("
                + std::to_string((long long)spots) + (1 == spots ? " spot" : " spots")
                + ") is thinner than one quad at " + std::to_string(parameters.targetQuadCount)
                + " target quads, a limit of Target Quads rather than a remeshing error: expect folds or "
                  "lost parts there. ";
            const double needed = growth * (double)parameters.targetQuadCount;
            if (needed > (double)MaximumTargetQuadCount) {
                text += "No target quad count fits a quad across half of it: thicken those parts";
            } else {
                // Two significant digits, rounded up. The count fits a quad across
                // the area-weighted median of the parts thin at this count, and a
                // finer T shows thinner parts, so it is a first step, not the count
                // that clears the warning: on a vine-covered sword it came out at
                // 1.6-2.1 times the count asked for at every count from 3,000 to 75,000.
                const double step = qm_pow(10.0, std::floor(qm_log10(std::max(needed, 1.0))) - 1.0);
                text += "At least "
                    + std::to_string((long long)(std::ceil(needed / step) * step))
                    + " target quads (an estimate) would fit a quad across about half of it, but each raise "
                      "also reveals thinner parts, so it can take several raises; thickening those parts "
                      "also works";
            }
            report.warnings.push_back(text);
        }
        // For front ends that add their own hint under the warning.
        report.diagnostics.push_back({ "thin_parts_warned", warned ? 1.0 : 0.0 });
    }
    for (const auto& it : report.diagnostics) {
        // Retries skipped for size (highTargetRetryQuads in autoremesher.cpp).
        if (it.first == "high_target_retry_skipped_islands" && it.second > 0.0)
            report.warnings.push_back("A part above 200,000 target quads was not run again after a failed "
                                      "check, to save time and memory: lower Target Quads to let Quadami retry it");
    }
    warnAboutFloor(report, parameters.targetQuadCount);
    return finish(RemeshStatus::Ok, std::string());
}

// Runs `run` on the request, or on its arrays from the input cache.
template <typename Run>
static RemeshResult withInputCache(const RemeshRequest& request, Run run)
{
    InputCacheUse cache;
    RemeshRequest filled;
    std::string message;
    if (!openInputCache(request, &filled, &cache, &message)) {
        RemeshResult result;
        result.parameters = request.parameters;
        result.status = RemeshStatus::InvalidInput;
        result.message = message;
        return result;
    }
    return run(filled.positions.empty() ? request : filled, &cache);
}

RemeshResult remeshWithPreview(const RemeshRequest& request,
    const RemeshCallbacks& callbacks,
    RemeshPreview* preview)
{
    return withInputCache(request, [&](const RemeshRequest& used, InputCacheUse* cache) {
        return runRemesh(used, callbacks, preview, cache);
    });
}

RemeshResult remesh(const RemeshRequest& request, const RemeshCallbacks& callbacks)
{
    if (0 != request.parameters.symmetryAxes)
        return remeshSymmetric(request, callbacks);
    return remeshWithPreview(request, callbacks, nullptr);
}

static RemeshResult runPlan(const RemeshRequest& request, const RemeshCallbacks& callbacks, InputCacheUse* cache)
{
    const auto start = std::chrono::steady_clock::now();
    RemeshResult result;
    result.parameters = request.parameters;
    QualityReport& report = result.report;
    report.inputVertexCount = request.positions.size() / 3;
    report.inputTriangleCount = request.triangles.size() / 3;
    report.inputFeatureEdgeCount = request.featureEdges.size() / 2;
    const auto finish = [&](RemeshStatus status, const std::string& message) {
        result.status = status;
        result.message = message;
        report.seconds = std::chrono::duration<double>(std::chrono::steady_clock::now() - start).count();
        return result;
    };
    if (const char* reason = validate(request))
        return finish(RemeshStatus::InvalidInput, reason);
    if (nullptr != callbacks.cancel && callbacks.cancel->cancelRequested())
        return finish(RemeshStatus::Cancelled, "cancelled before the run started");

    auto enginePointer = makeEngine(request, callbacks, cache);
    auto& engine = *enginePointer;
    engine.setKeepPreviewData(false);
    engine.setPlanOnly(true);
    bool completed = false;
    try {
        completed = engine.remesh();
    } catch (const std::exception& e) {
        return finish(RemeshStatus::Failed, std::string("planning failed: ") + e.what());
    }
    report.ignoredFeatureEdgeCount = engine.ignoredMarkedEdgeCount();
    result.stageDiagnostics = engine.takeDiagnostics();
    if (!result.stageDiagnostics.empty())
        report.diagnostics = summarizeDiagnostics(result.stageDiagnostics);
    reportInputCache(request, engine, *cache, &report);
    if (engine.cancelled())
        return finish(RemeshStatus::Cancelled, "cancelled");
    if (!completed)
        return finish(RemeshStatus::Failed, "the core stopped before planning any island");
    for (const auto& step : engine.stepTimes())
        report.stepSeconds.emplace_back(step.name, step.microseconds / 1e6);
    report.islandCount = engine.islandCount();
    fillPlan(request, engine, &result);
    return finish(RemeshStatus::Ok, std::string());
}

RemeshResult planRemesh(const RemeshRequest& request, const RemeshCallbacks& callbacks)
{
    return withInputCache(request, [&](const RemeshRequest& used, InputCacheUse* cache) {
        return runPlan(used, callbacks, cache);
    });
}

std::string toJson(const RemeshResult& result)
{
    const RemeshParameters& parameters = result.parameters;
    const QualityReport& report = result.report;
    std::ostringstream out;
    out.imbue(std::locale::classic());
    out << "{\n";
    out << "  \"schema\": \"autoremesher.remesh-result\",\n";
    out << "  \"interface_version\": \"" << InterfaceVersionMajor << "." << InterfaceVersionMinor << "\",\n";
    out << "  \"status\": " << jsonString(toString(result.status)) << ",\n";
    out << "  \"message\": " << jsonString(result.message) << ",\n";
    out << "  \"parameters\": {"
        << "\"target_quads\": " << parameters.targetQuadCount
        << ", \"adaptivity\": " << jsonNumber(parameters.adaptivity)
        << ", \"anisotropy\": " << jsonNumber(parameters.anisotropy)
        << ", \"edge_scaling\": " << jsonNumber(parameters.edgeScaling)
        << ", \"sharp_edge_degrees\": " << jsonNumber(parameters.sharpEdgeDegrees)
        << ", \"smooth_normal_degrees\": " << jsonNumber(parameters.smoothNormalDegrees)
        << ", \"resolution\": " << jsonString(toString(parameters.resolution))
        << ", \"repair_folds\": " << (parameters.repairFolds ? "true" : "false")
        << ", \"flatten_spikes\": " << (parameters.flattenSpikes ? "true" : "false")
        << ", \"extractor\": " << jsonString(toString(parameters.extractor))
        << ", \"quad_smoothing\": " << jsonString(toString(parameters.quadSmoothing))
        << ", \"lost_parts_reference\": " << parameters.lostPartsReferenceTarget
        << ", \"symmetry\": " << jsonString(symmetryText(parameters))
        << ", \"keep_parts\": " << (parameters.keepParts ? "true" : "false")
        << ", \"raise_islands\": " << (parameters.raiseIslands ? "true" : "false")
        << ", \"surface_fit\": " << (parameters.surfaceFit ? "true" : "false")
        << "},\n";
    out << "  \"input\": {"
        << "\"vertices\": " << jsonCount(report.inputVertexCount)
        << ", \"triangles\": " << jsonCount(report.inputTriangleCount)
        << ", \"feature_edges\": " << jsonCount(report.inputFeatureEdgeCount)
        << ", \"ignored_feature_edges\": " << jsonCount(report.ignoredFeatureEdgeCount)
        << "},\n";
    out << "  \"output\": {"
        << "\"vertices\": " << jsonCount(report.vertexCount)
        << ", \"faces\": " << jsonCount(report.faceCount)
        << ", \"quads\": " << jsonCount(report.quadCount)
        << ", \"non_quads\": " << jsonCount(report.nonQuadCount)
        << ", \"quad_ratio\": " << jsonNumber(parameters.targetQuadCount > 0 ? (double)report.quadCount / parameters.targetQuadCount : 0.0)
        << ",\n             \"non_manifold_edges\": " << jsonCount(report.nonManifoldEdgeCount)
        << ", \"boundary_edges\": " << jsonCount(report.boundaryEdgeCount)
        << ", \"orientation_flips\": " << jsonCount(report.orientationFlipCount)
        << ", \"folded_faces\": " << jsonCount(report.foldedFaceCount)
        << ", \"twisted_quads\": " << jsonCount(report.twistedQuadCount)
        << ", \"folded_or_twisted_faces\": " << jsonCount(report.foldedOrTwistedFaceCount)
        << ", \"crease_diagonal_quads\": " << jsonCount(report.creaseDiagonalQuadCount)
        << ",\n             \"degenerate_faces\": " << jsonCount(report.degenerateFaceCount)
        << ", \"components\": " << jsonCount(report.componentCount)
        << ", \"boundary_loops\": " << jsonCount(report.boundaryLoopCount)
        << ", \"non_manifold_vertices\": " << jsonCount(report.nonManifoldVertexCount)
        << "},\n";
    out << "  \"islands\": {"
        << "\"input\": " << jsonCount(report.islandCount)
        << ", \"without_output\": " << jsonCount(report.islandsWithoutOutput)
        << ", \"enveloped\": " << jsonCount(report.envelopedIslandCount)
        << ", \"keep_parts_retried\": " << jsonCount(report.keepPartsRetriedIslandCount)
        << ", \"keep_parts_kept\": " << jsonCount(report.keepPartsKeptIslandCount)
        << ", \"raised\": " << jsonCount(report.islandRaiseTriedIslandCount)
        << ", \"raised_kept\": " << jsonCount(report.islandRaiseKeptIslandCount)
        << ", \"raised_quads\": " << jsonCount(report.islandRaiseAddedQuads)
        << ", \"lost_large\": " << jsonCount(report.lostLargeIslandCount)
        << ", \"lost_large_quads\": " << jsonNumber(report.lostLargeIslandQuads)
        << ", \"closed_in_input\": " << jsonCount(report.closedInputIslandCount)
        << ", \"opened\": " << jsonCount(report.openedClosedIslandCount)
        << ",\n              \"holes\": " << jsonCount(report.closedIslandHoleCount)
        << ", \"hole_edges\": " << jsonCount(report.closedIslandHoleEdgeCount)
        << ",\n              \"handles_lost\": " << jsonCount(report.handlesLost)
        << ", \"handles_added\": " << jsonCount(report.handlesAdded)
        << ", \"handles_changed\": " << jsonCount(report.handlesChangedIslandCount)
        << ",\n              \"collapsed\": " << jsonCount(report.collapsedIslandCount)
        << ", \"smallest_collapsed_faces\": " << jsonCount(report.smallestCollapsedIslandFaces)
        << ", \"smallest_collapsed_target_quads\": " << jsonCount(report.smallestCollapsedIslandTargetQuads)
        << "},\n";
    if (0 != report.symmetryAxes) {
        out << "  \"symmetry\": {"
            << "\"planes\": " << jsonString(symmetryText(parameters))
            << ", \"center\": [" << jsonNumber(parameters.symmetryCenter[0]) << ", "
            << jsonNumber(parameters.symmetryCenter[1]) << ", " << jsonNumber(parameters.symmetryCenter[2]) << "]"
            << ", \"in_plane_triangles\": " << jsonCount(report.symmetryInPlaneTriangleCount)
            << ", \"dropped_feature_edges\": " << jsonCount(report.symmetryDroppedFeatureEdgeCount)
            << ",\n               \"seam_vertices\": " << jsonCount(report.symmetrySeamVertexCount)
            << ", \"notches\": " << jsonCount(report.symmetryNotchCount)
            << ", \"notch_depth_max\": " << jsonNumber(report.symmetryNotchDepthMax)
            << ", \"crossed_vertices\": " << jsonCount(report.symmetryCrossedVertexCount)
            << ", \"flat_faces\": " << jsonCount(report.symmetryFlatFaceCount)
            << ",\n               \"pinned_corners\": " << jsonCount(report.symmetryPinnedCornerCount)
            << ",\n               \"straightened_vertices\": " << jsonCount(report.symmetryStraightenedVertexCount)
            << ", \"open_seam_edges\": " << jsonCount(report.symmetryOpenSeamEdgeCount)
            << ",\n               \"hole_retries\": " << jsonCount(report.symmetryHoleRetryCount)
            << ", \"hole_retry_target_quads\": " << jsonCount(report.symmetryHoleRetryTargetQuadCount)
            << "},\n";
    }
    out << "  \"lost_parts\": {"
        << "\"farthest_input_quad_widths\": " << jsonNumber(report.farthestInputQuadWidths)
        << ", \"far_input_vertices\": " << jsonCount(report.farInputVertexCount)
        << ", \"uncovered_area_share\": " << jsonNumber(report.uncoveredAreaShare)
        << ", \"far_area_share\": " << jsonNumber(report.farAreaShare)
        << ", \"threshold_quad_widths\": " << jsonNumber(LostPartQuadWidths)
        << ", \"piece_vertices\": " << jsonCount(report.pieceLostVertexCount)
        << ", \"pieces\": " << jsonCount(report.lostPieceCount)
        << ", \"thin_vertices\": " << jsonCount(report.thinLostVertexCount)
        << ", \"open_edge_vertices\": " << jsonCount(report.openEdgeLostVertexCount)
        << ", \"other_vertices\": " << jsonCount(report.otherLostVertexCount)
        << ",\n                 \"reference\": ";
    if (0 == report.lostPartsReferenceTarget) {
        out << "null";
    } else {
        const LostPartCounts& reference = report.referenceLostParts;
        out << "{\"target_quads\": " << jsonCount(report.lostPartsReferenceTarget)
            << ", \"far_input_vertices\": " << jsonCount(reference.farInputVertexCount)
            << ", \"piece_vertices\": " << jsonCount(reference.pieceLostVertexCount)
            << ", \"pieces\": " << jsonCount(reference.lostPieceCount)
            << ", \"thin_vertices\": " << jsonCount(reference.thinLostVertexCount)
            << ", \"open_edge_vertices\": " << jsonCount(reference.openEdgeLostVertexCount)
            << ", \"other_vertices\": " << jsonCount(reference.otherLostVertexCount) << "}";
    }
    out << "},\n";
    out << "  \"time\": {\"total_seconds\": " << jsonNumber(report.seconds) << ", \"steps\": [";
    for (size_t i = 0; i < report.stepSeconds.size(); ++i) {
        out << (0 == i ? "\n" : ",\n")
            << "    {\"name\": " << jsonString(report.stepSeconds[i].first)
            << ", \"seconds\": " << jsonNumber(report.stepSeconds[i].second) << "}";
    }
    out << (report.stepSeconds.empty() ? "]},\n" : "\n  ]},\n");
    out << "  \"warnings\": [";
    for (size_t i = 0; i < report.warnings.size(); ++i)
        out << (0 == i ? "" : ", ") << jsonString(report.warnings[i]);
    out << "],\n";
    if (!report.guides.empty()) {
        out << "  \"guides\": [";
        for (size_t i = 0; i < report.guides.size(); ++i) {
            const GuideResult& guide = report.guides[i];
            out << (0 == i ? "\n" : ",\n")
                << "    {\"loop\": " << (guide.loop ? "true" : "false")
                << ", \"input_edges\": " << jsonCount(guide.inputEdgeCount)
                << ", \"length_quads\": " << jsonNumber(guide.lengthQuads)
                << ", \"followed_share\": " << jsonNumber(guide.followedShare)
                << ", \"unbroken\": " << (guide.unbroken ? "true" : "false")
                << ", \"poles\": " << jsonCount(guide.poleCount)
                << ", \"breaks\": [";
            for (size_t k = 0; k < guide.breaks.size(); ++k) {
                const GuideBreak& stop = guide.breaks[k];
                out << (0 == k ? "" : ", ") << "{\"kind\": " << jsonString(toString(stop.kind))
                    << ", \"at\": [" << jsonNumber(stop.position[0]) << ", " << jsonNumber(stop.position[1])
                    << ", " << jsonNumber(stop.position[2]) << "]}";
            }
            out << "]}";
        }
        out << "\n  ],\n";
    }
    if (!result.plan.islands.empty()) {
        const RemeshPlan& plan = result.plan;
        out << "  \"plan\": {\"vertices\": " << jsonCount(plan.vertexEdgeLengths.size())
            << ", \"planned_quads\": " << jsonNumber(plan.plannedQuads)
            << ", \"cover_vertices\": " << jsonCount(plan.cover.positions.size() / 3)
            << ", \"cover_triangles\": " << jsonCount(plan.cover.triangleIslands.size())
            << ", \"islands\": [";
        for (size_t i = 0; i < plan.islands.size(); ++i) {
            const PlanIsland& island = plan.islands[i];
            out << (0 == i ? "\n" : ",\n")
                << "    {\"area_share\": " << jsonNumber(island.areaShare)
                << ", \"planned_quads\": " << jsonNumber(island.plannedQuads)
                << ", \"floor_quads\": " << jsonNumber(island.floorQuads)
                << ", \"left_out\": " << (island.leftOut ? "true" : "false") << "}";
        }
        out << "\n  ]},\n";
    }
    out << "  \"diagnostics\": {";
    for (size_t i = 0; i < report.diagnostics.size(); ++i) {
        out << (0 == i ? "" : ", ") << jsonString(report.diagnostics[i].first)
            << ": " << jsonNumber(report.diagnostics[i].second);
    }
    out << "}\n";
    out << "}\n";
    return out.str();
}

}
