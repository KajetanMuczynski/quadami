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
#include <AutoRemesher/FeatureEdges>
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstdlib>
#include <functional>
#include <queue>
#include <limits>
#include <meshoptimizer.h>
#include <samemath.h>
#include <unordered_map>

namespace AutoRemesher {

constexpr unsigned char FeatureEdgeSet::Hard;

namespace {

    std::pair<size_t, size_t> undirected(size_t a, size_t b)
    {
        return a < b ? std::make_pair(a, b) : std::make_pair(b, a);
    }

    // The unsigned angle between the normals of the two faces at `corner`'s
    // edge; negative when the edge is a boundary or a face has no normal.
    double cornerNormalAngle(const SurfaceMesh& mesh, size_t corner)
    {
        const size_t neighbour = mesh.adjacentFace(corner);
        if (neighbour == SurfaceMesh::npos)
            return -1.0;
        const Vector3 first = mesh.faceNormal(mesh.cornerFace(corner));
        const Vector3 second = mesh.faceNormal(neighbour);
        if (first.isZero() || second.isZero())
            return -1.0;
        return std::fabs(mesh.normalAngle(corner));
    }

    // `carried` edges that are still edges of the mesh, plus every other
    // interior edge that passes the sharp test on it; `added` counts these.
    FeatureEdgeSet carryAndClassify(const FeatureEdgeSet& carried,
        const std::vector<Vector3>& vertices,
        const std::vector<std::vector<size_t>>& triangles,
        double sharpEdgeDegrees, size_t* added)
    {
        const SurfaceMesh mesh(vertices, triangles);
        FeatureEdgeSet result;
        size_t addedEdges = 0;
        for (size_t c = 0; c < mesh.cornerCount(); ++c) {
            const size_t opposite = mesh.oppositeCorner(c);
            if (opposite == SurfaceMesh::npos || opposite < c)
                continue;
            const size_t a = mesh.cornerVertex(c), b = mesh.cornerVertex(mesh.nextCorner(c));
            const auto edge = undirected(a, b);
            const auto found = std::lower_bound(carried.edges.begin(), carried.edges.end(), edge);
            if (found != carried.edges.end() && *found == edge) {
                result.edges.push_back(edge);
                result.flags.push_back(carried.flags[found - carried.edges.begin()]);
            } else if (isSharpNormalAngle(cornerNormalAngle(mesh, c), sharpEdgeDegrees)) {
                result.edges.push_back(edge);
                result.flags.push_back(0);
                ++addedEdges;
            }
        }
        result.normalize();
        if (nullptr != added)
            *added = addedEdges;
        return result;
    }

}

bool FeatureEdgeSet::contains(size_t a, size_t b) const
{
    return std::binary_search(edges.begin(), edges.end(), undirected(a, b));
}

void FeatureEdgeSet::normalize()
{
    flags.resize(edges.size(), 0);
    std::vector<size_t> order(edges.size());
    for (size_t i = 0; i < order.size(); ++i) {
        edges[i] = undirected(edges[i].first, edges[i].second);
        order[i] = i;
    }
    std::sort(order.begin(), order.end(), [&](size_t a, size_t b) { return edges[a] < edges[b]; });
    std::vector<std::pair<size_t, size_t>> sortedEdges;
    std::vector<unsigned char> sortedFlags;
    sortedEdges.reserve(edges.size());
    sortedFlags.reserve(edges.size());
    for (const size_t i : order) {
        if (!sortedEdges.empty() && sortedEdges.back() == edges[i]) {
            sortedFlags.back() |= flags[i];
            continue;
        }
        sortedEdges.push_back(edges[i]);
        sortedFlags.push_back(flags[i]);
    }
    edges = std::move(sortedEdges);
    flags = std::move(sortedFlags);
}

bool sharpEdgesEnabled(double sharpEdgeDegrees)
{
    return sharpEdgeDegrees > 0.0 && sharpEdgeDegrees < 180.0;
}

bool isSharpNormalAngle(double normalAngle, double sharpEdgeDegrees)
{
    if (!sharpEdgesEnabled(sharpEdgeDegrees))
        return false;
    return normalAngle >= (sharpEdgeDegrees - kSharpEdgeToleranceDegrees) * (M_PI / 180.0);
}

FeatureEdgeSet classifySharpEdges(const SurfaceMesh& mesh, double sharpEdgeDegrees)
{
    FeatureEdgeSet set;
    if (!sharpEdgesEnabled(sharpEdgeDegrees))
        return set;
    for (size_t c = 0; c < mesh.cornerCount(); ++c) {
        const size_t opposite = mesh.oppositeCorner(c);
        if (opposite == SurfaceMesh::npos || opposite < c)
            continue;
        if (!isSharpNormalAngle(cornerNormalAngle(mesh, c), sharpEdgeDegrees))
            continue;
        set.edges.push_back(undirected(mesh.cornerVertex(c), mesh.cornerVertex(mesh.nextCorner(c))));
    }
    set.normalize();
    return set;
}

FeatureEdgeSet classifySharpEdges(const std::vector<Vector3>& vertices,
    const std::vector<std::vector<size_t>>& triangles, double sharpEdgeDegrees)
{
    if (!sharpEdgesEnabled(sharpEdgeDegrees))
        return FeatureEdgeSet();
    return classifySharpEdges(SurfaceMesh(vertices, triangles), sharpEdgeDegrees);
}

FeatureEdgeSet reclassifyFeatureEdges(const FeatureEdgeSet& carried,
    const std::vector<Vector3>& vertices,
    const std::vector<std::vector<size_t>>& triangles,
    double sharpEdgeDegrees, size_t* classified)
{
    FeatureEdgeSet hard;
    for (size_t i = 0; i < carried.edges.size(); ++i) {
        if (0 != (carried.flags[i] & FeatureEdgeSet::Hard)) {
            hard.edges.push_back(carried.edges[i]);
            hard.flags.push_back(carried.flags[i]);
        }
    }
    return carryAndClassify(hard, vertices, triangles, sharpEdgeDegrees, classified);
}

FeatureEdgeSet remapFeatureEdges(const FeatureEdgeSet& set,
    const std::vector<size_t>& outputIndexOfInput,
    const std::vector<Vector3>& vertices,
    const std::vector<std::vector<size_t>>& triangles,
    double sharpEdgeDegrees, size_t* dropped)
{
    constexpr size_t removed = std::numeric_limits<size_t>::max();
    FeatureEdgeSet mapped;
    for (size_t i = 0; i < set.edges.size(); ++i) {
        const size_t a = outputIndexOfInput[set.edges[i].first];
        const size_t b = outputIndexOfInput[set.edges[i].second];
        if (a != removed && b != removed) {
            mapped.edges.push_back(undirected(a, b));
            mapped.flags.push_back(set.flags[i]);
        }
    }
    mapped.normalize();

    const FeatureEdgeSet result = carryAndClassify(mapped, vertices, triangles, sharpEdgeDegrees, nullptr);
    if (nullptr != dropped) {
        size_t kept = 0;
        for (const auto& edge : mapped.edges)
            kept += result.contains(edge.first, edge.second) ? 1 : 0;
        *dropped = mapped.edges.size() - kept;
    }
    return result;
}

FeatureEdgeSet filterDetectedChains(const FeatureEdgeSet& set,
    const std::vector<Vector3>& vertices,
    const std::vector<std::vector<size_t>>& triangles,
    double minLength, size_t* dropped)
{
    if (nullptr != dropped)
        *dropped = 0;
    if (set.empty())
        return set;
    const SurfaceMesh mesh(vertices, triangles);
    std::vector<double> normalAngle(set.size(), 0.0);
    for (size_t c = 0; c < mesh.cornerCount(); ++c) {
        const size_t opposite = mesh.oppositeCorner(c);
        if (opposite == SurfaceMesh::npos || opposite < c)
            continue;
        const auto edge = undirected(mesh.cornerVertex(c), mesh.cornerVertex(mesh.nextCorner(c)));
        const auto found = std::lower_bound(set.edges.begin(), set.edges.end(), edge);
        if (found != set.edges.end() && *found == edge)
            normalAngle[found - set.edges.begin()] = std::max(0.0, cornerNormalAngle(mesh, c));
    }

    std::vector<std::vector<size_t>> edgesAtVertex(vertices.size());
    for (size_t e = 0; e < set.size(); ++e) {
        edgesAtVertex[set.edges[e].first].push_back(e);
        edgesAtVertex[set.edges[e].second].push_back(e);
    }
    const auto otherEnd = [&](size_t e, size_t v) {
        return set.edges[e].first == v ? set.edges[e].second : set.edges[e].first;
    };
    // The remesher's corner test (IsotropicHalfedgeMesh::featureCorners).
    const double cosCornerTurn = qm_cos(45.0 * M_PI / 180.0);
    std::vector<char> corner(vertices.size(), 0);
    for (size_t v = 0; v < vertices.size(); ++v) {
        const auto& at = edgesAtVertex[v];
        if (at.empty())
            continue;
        if (2 != at.size()) {
            corner[v] = 1;
            continue;
        }
        const Vector3 in = vertices[v] - vertices[otherEnd(at[0], v)];
        const Vector3 out = vertices[otherEnd(at[1], v)] - vertices[v];
        const double inLength = in.length(), outLength = out.length();
        corner[v] = (inLength <= 0.0 || outLength <= 0.0
                        || Vector3::dotProduct(in, out) < cosCornerTurn * inLength * outLength)
            ? 1
            : 0;
    }

    constexpr size_t kZigzagChains = 5;
    // Components: vertices joined by set edges.
    std::vector<size_t> parent(vertices.size());
    for (size_t v = 0; v < parent.size(); ++v)
        parent[v] = v;
    const auto find = [&](size_t v) {
        while (parent[v] != v)
            v = parent[v] = parent[parent[v]];
        return v;
    };
    for (const auto& edge : set.edges)
        parent[find(edge.first)] = find(edge.second);

    struct Chain {
        size_t component = 0;
        double length = 0.0;
        bool hard = false;
        bool dropped = false;
    };
    std::vector<Chain> chains;
    std::vector<size_t> chainOfEdge(set.size(), SIZE_MAX);
    const auto walk = [&](size_t start, size_t firstEdge) {
        Chain chain;
        chain.component = find(start);
        double weightedAngle = 0.0;
        size_t v = start, e = firstEdge;
        while (true) {
            chainOfEdge[e] = chains.size();
            const double edgeLength = (vertices[set.edges[e].second] - vertices[set.edges[e].first]).length();
            chain.length += edgeLength;
            weightedAngle += normalAngle[e] * edgeLength;
            chain.hard = chain.hard || 0 != (set.flags[e] & FeatureEdgeSet::Hard);
            v = otherEnd(e, v);
            if (corner[v] || v == start)
                break;
            const auto& at = edgesAtVertex[v];
            e = SIZE_MAX != chainOfEdge[at[0]] ? at[1] : at[0];
            if (SIZE_MAX != chainOfEdge[e])
                break;
        }
        const bool fold = chain.length > 0.0
            && weightedAngle / chain.length > kFoldNormalAngleDegrees * (M_PI / 180.0);
        chain.dropped = !chain.hard && fold;
        chains.push_back(chain);
    };
    for (size_t v = 0; v < vertices.size(); ++v) {
        if (!corner[v])
            continue;
        for (const size_t e : edgesAtVertex[v]) {
            if (SIZE_MAX == chainOfEdge[e])
                walk(v, e);
        }
    }
    // Closed loops without a corner.
    for (size_t e = 0; e < set.size(); ++e) {
        if (SIZE_MAX == chainOfEdge[e])
            walk(set.edges[e].first, e);
    }

    // Zigzag noise: a component of kZigzagChains or more chains, shorter than
    // `minLength` on average.  Its longer chains are pieces of the same
    // crumpled region.  A short chain joined to long ones (between two
    // corners of a box) or to a few short ones (the ridges at a spike's tip)
    // is a real feature's.
    std::vector<double> componentLength(vertices.size(), 0.0);
    std::vector<size_t> componentChains(vertices.size(), 0);
    std::vector<char> componentHard(vertices.size(), 0);
    for (const Chain& chain : chains) {
        componentLength[chain.component] += chain.length;
        ++componentChains[chain.component];
        componentHard[chain.component] |= chain.hard ? 1 : 0;
    }
    for (Chain& chain : chains) {
        if (!componentHard[chain.component] && componentChains[chain.component] >= kZigzagChains
            && componentLength[chain.component] < minLength * (double)componentChains[chain.component])
            chain.dropped = true;
    }
    std::vector<char> keep(set.size(), 1);
    for (size_t e = 0; e < set.size(); ++e)
        keep[e] = chains[chainOfEdge[e]].dropped ? 0 : 1;

    FeatureEdgeSet result;
    for (size_t e = 0; e < set.size(); ++e) {
        if (keep[e]) {
            result.edges.push_back(set.edges[e]);
            result.flags.push_back(set.flags[e]);
        }
    }
    if (nullptr != dropped)
        *dropped = set.size() - result.size();
    return result;
}

std::vector<char> featureCornerFlags(const SurfaceMesh& mesh, const FeatureEdgeSet& set,
    unsigned char requiredFlags)
{
    std::vector<char> flags(mesh.cornerCount(), 0);
    if (set.empty())
        return flags;
    for (size_t c = 0; c < mesh.cornerCount(); ++c) {
        if (mesh.oppositeCorner(c) == SurfaceMesh::npos)
            continue;
        const auto edge = undirected(mesh.cornerVertex(c), mesh.cornerVertex(mesh.nextCorner(c)));
        const auto found = std::lower_bound(set.edges.begin(), set.edges.end(), edge);
        if (found != set.edges.end() && *found == edge
            && requiredFlags == (set.flags[found - set.edges.begin()] & requiredFlags))
            flags[c] = 1;
    }
    return flags;
}

std::vector<unsigned char> featureVertexLock(const FeatureEdgeSet& set, size_t vertexCount)
{
    std::vector<unsigned char> lock(vertexCount, 0);
    for (size_t i = 0; i < set.edges.size(); ++i) {
        // A hard edge stays as it is: no collapse moves its ends, so it
        // survives the decimation.
        const unsigned char bit = 0 != (set.flags[i] & FeatureEdgeSet::Hard)
            ? meshopt_SimplifyVertex_Lock
            : meshopt_SimplifyVertex_Priority;
        lock[set.edges[i].first] |= bit;
        lock[set.edges[i].second] |= bit;
    }
    return lock;
}

double featureEdgeLength(const FeatureEdgeSet& set, const std::vector<Vector3>& vertices)
{
    double length = 0.0;
    for (const auto& edge : set.edges)
        length += (vertices[edge.second] - vertices[edge.first]).length();
    return length;
}

std::vector<char> pointsOnFeatureEdges(const std::vector<Vector3>& points, const FeatureEdgeSet& set,
    const std::vector<Vector3>& vertices, unsigned char requiredFlags, double tolerance)
{
    std::vector<char> on(points.size(), 0);
    std::vector<size_t> chosen;
    double lengthSum = 0.0;
    for (size_t i = 0; i < set.edges.size(); ++i) {
        if ((set.flags[i] & requiredFlags) != requiredFlags)
            continue;
        chosen.push_back(i);
        lengthSum += (vertices[set.edges[i].second] - vertices[set.edges[i].first]).length();
    }
    if (chosen.empty() || points.empty())
        return on;
    // A hash grid of cells about one edge long; each edge goes into every
    // cell its box (grown by the tolerance) touches.
    const double cell = std::max(lengthSum / chosen.size(), 4.0 * tolerance);
    if (!(cell > 0.0))
        return on;
    const auto cellOf = [cell](double value) { return (long long)std::floor(value / cell); };
    const auto key = [](long long x, long long y, long long z) {
        return ((unsigned long long)(x * 73856093LL) ^ (unsigned long long)(y * 19349663LL)
            ^ (unsigned long long)(z * 83492791LL));
    };
    std::unordered_map<unsigned long long, std::vector<size_t>> grid;
    for (const size_t i : chosen) {
        const Vector3& a = vertices[set.edges[i].first];
        const Vector3& b = vertices[set.edges[i].second];
        const long long x0 = cellOf(std::min(a.x(), b.x()) - tolerance), x1 = cellOf(std::max(a.x(), b.x()) + tolerance);
        const long long y0 = cellOf(std::min(a.y(), b.y()) - tolerance), y1 = cellOf(std::max(a.y(), b.y()) + tolerance);
        const long long z0 = cellOf(std::min(a.z(), b.z()) - tolerance), z1 = cellOf(std::max(a.z(), b.z()) + tolerance);
        for (long long x = x0; x <= x1; ++x)
            for (long long y = y0; y <= y1; ++y)
                for (long long z = z0; z <= z1; ++z)
                    grid[key(x, y, z)].push_back(i);
    }
    const double toleranceSquared = tolerance * tolerance;
    for (size_t p = 0; p < points.size(); ++p) {
        const Vector3& point = points[p];
        const auto found = grid.find(key(cellOf(point.x()), cellOf(point.y()), cellOf(point.z())));
        if (found == grid.end())
            continue;
        for (const size_t i : found->second) {
            const Vector3& a = vertices[set.edges[i].first];
            const Vector3 ab = vertices[set.edges[i].second] - a;
            const double lengthSquared = Vector3::dotProduct(ab, ab);
            double t = lengthSquared > 0.0 ? Vector3::dotProduct(point - a, ab) / lengthSquared : 0.0;
            t = std::max(0.0, std::min(1.0, t));
            const Vector3 offset = point - (a + ab * t);
            if (Vector3::dotProduct(offset, offset) <= toleranceSquared) {
                on[p] = 1;
                break;
            }
        }
    }
    return on;
}

FeatureEdgeSet dropShortFeatureComponents(const FeatureEdgeSet& set, const std::vector<Vector3>& vertices,
    double minLength, size_t* dropped)
{
    if (nullptr != dropped)
        *dropped = 0;
    if (set.empty())
        return set;
    std::vector<size_t> parent(vertices.size());
    for (size_t v = 0; v < parent.size(); ++v)
        parent[v] = v;
    const auto find = [&](size_t v) {
        while (parent[v] != v)
            v = parent[v] = parent[parent[v]];
        return v;
    };
    for (const auto& edge : set.edges)
        parent[find(edge.first)] = find(edge.second);
    std::vector<double> componentLength(vertices.size(), 0.0);
    std::vector<char> componentHard(vertices.size(), 0);
    for (size_t e = 0; e < set.size(); ++e) {
        const size_t c = find(set.edges[e].first);
        componentLength[c] += (vertices[set.edges[e].second] - vertices[set.edges[e].first]).length();
        componentHard[c] |= 0 != (set.flags[e] & FeatureEdgeSet::Hard) ? 1 : 0;
    }
    FeatureEdgeSet result;
    for (size_t e = 0; e < set.size(); ++e) {
        const size_t c = find(set.edges[e].first);
        if (!componentHard[c] && componentLength[c] < minLength) {
            if (nullptr != dropped)
                ++*dropped;
            continue;
        }
        result.edges.push_back(set.edges[e]);
        result.flags.push_back(set.flags[e]);
    }
    return result;
}

FeatureEdgeSet dropSmallClosedLoops(const FeatureEdgeSet& set, const std::vector<Vector3>& vertices,
    double maxLength, size_t minCrowd, double crowdFactor, size_t* dropped)
{
    if (nullptr != dropped)
        *dropped = 0;
    if (set.empty() || !(maxLength > 0.0))
        return set;
    std::vector<size_t> parent(vertices.size());
    for (size_t v = 0; v < parent.size(); ++v)
        parent[v] = v;
    const auto find = [&](size_t v) {
        while (parent[v] != v)
            v = parent[v] = parent[parent[v]];
        return v;
    };
    std::vector<unsigned> degree(vertices.size(), 0);
    for (const auto& edge : set.edges) {
        parent[find(edge.first)] = find(edge.second);
        ++degree[edge.first];
        ++degree[edge.second];
    }
    // Per component (indexed by its root): length, centre of its edges'
    // midpoints weighted by length, and whether it is a candidate.
    std::vector<double> length(vertices.size(), 0.0);
    std::vector<Vector3> centre(vertices.size(), Vector3(0.0, 0.0, 0.0));
    std::vector<char> candidate(vertices.size(), 1);
    for (size_t e = 0; e < set.size(); ++e) {
        const auto& edge = set.edges[e];
        const size_t c = find(edge.first);
        const double l = (vertices[edge.second] - vertices[edge.first]).length();
        length[c] += l;
        centre[c] += (vertices[edge.first] + vertices[edge.second]) * (0.5 * l);
        if (0 != (set.flags[e] & FeatureEdgeSet::Hard) || 2 != degree[edge.first] || 2 != degree[edge.second])
            candidate[c] = 0;
    }
    std::vector<size_t> loops;
    for (size_t v = 0; v < vertices.size(); ++v) {
        if (0 == degree[v] || find(v) != v)
            continue;
        if (candidate[v] && length[v] < maxLength && length[v] > 0.0) {
            centre[v] = centre[v] / length[v];
            loops.push_back(v);
        } else {
            candidate[v] = 0;
        }
    }
    // A loop is dropped when at least `minCrowd` loops (itself included)
    // have their centres within `crowdFactor` times its length of its
    // centre.  Quadratic in the loops under `maxLength` only (a plate with
    // 8 x 8 holes has 128).
    std::vector<char> drop(vertices.size(), 0);
    for (const size_t a : loops) {
        size_t near = 0;
        for (const size_t b : loops)
            if ((centre[a] - centre[b]).length() <= crowdFactor * length[a])
                ++near;
        drop[a] = near >= minCrowd ? 1 : 0;
    }
    FeatureEdgeSet result;
    for (size_t e = 0; e < set.size(); ++e) {
        if (drop[find(set.edges[e].first)]) {
            if (nullptr != dropped)
                ++*dropped;
            continue;
        }
        result.edges.push_back(set.edges[e]);
        result.flags.push_back(set.flags[e]);
    }
    return result;
}


namespace {

    // Undirected edges as adjacency lists, each sorted.
    std::vector<std::vector<size_t>> edgeAdjacency(const std::vector<std::pair<size_t, size_t>>& edges,
        size_t vertexCount)
    {
        std::vector<std::vector<size_t>> adjacency(vertexCount);
        for (const auto& edge : edges) {
            adjacency[edge.first].push_back(edge.second);
            adjacency[edge.second].push_back(edge.first);
        }
        for (auto& list : adjacency) {
            std::sort(list.begin(), list.end());
            list.erase(std::unique(list.begin(), list.end()), list.end());
        }
        return adjacency;
    }

    // The direction of edge a -> b over up to `window` more edges of its
    // chain each way (through vertices on exactly two of the graph's edges):
    // a staircase's single edges turn by up to 90 degrees, its run does not.
    Vector3 chainDirection(size_t a, size_t b, const std::vector<std::vector<size_t>>& adjacency,
        const std::vector<Vector3>& vertices, int window)
    {
        const auto walk = [&](size_t from, size_t at) {
            for (int step = 0; step < window; ++step) {
                const auto& next = adjacency[at];
                if (2 != next.size())
                    break;
                const size_t following = next[0] == from ? next[1] : next[0];
                from = at;
                at = following;
            }
            return at;
        };
        return vertices[walk(a, b)] - vertices[walk(b, a)];
    }

    double pointSegmentDistance(const Vector3& p, const Vector3& a, const Vector3& b)
    {
        const Vector3 d = b - a;
        const double length2 = d.lengthSquared();
        double t = length2 > 0.0 ? Vector3::dotProduct(p - a, d) / length2 : 0.0;
        t = std::max(0.0, std::min(1.0, t));
        return (a + d * t - p).length();
    }

    // Edges binned by the cells their bounding boxes overlap.
    class EdgeGrid {
    public:
        EdgeGrid(const std::vector<std::pair<size_t, size_t>>& edges, const std::vector<Vector3>& vertices,
            double cell)
            : m_cell(cell)
        {
            for (size_t i = 0; i < edges.size(); ++i) {
                const Vector3& a = vertices[edges[i].first];
                const Vector3& b = vertices[edges[i].second];
                const int64_t x0 = coordinate(std::min(a.x(), b.x())), x1 = coordinate(std::max(a.x(), b.x()));
                const int64_t y0 = coordinate(std::min(a.y(), b.y())), y1 = coordinate(std::max(a.y(), b.y()));
                const int64_t z0 = coordinate(std::min(a.z(), b.z())), z1 = coordinate(std::max(a.z(), b.z()));
                for (int64_t x = x0; x <= x1; ++x)
                    for (int64_t y = y0; y <= y1; ++y)
                        for (int64_t z = z0; z <= z1; ++z)
                            m_cells[key(x, y, z)].push_back(i);
            }
        }
        // Edges in the cells within one cell of p, each once, ascending.
        std::vector<size_t> near(const Vector3& p) const
        {
            std::vector<size_t> found;
            const int64_t cx = coordinate(p.x()), cy = coordinate(p.y()), cz = coordinate(p.z());
            for (int64_t x = cx - 1; x <= cx + 1; ++x)
                for (int64_t y = cy - 1; y <= cy + 1; ++y)
                    for (int64_t z = cz - 1; z <= cz + 1; ++z) {
                        const auto it = m_cells.find(key(x, y, z));
                        if (it != m_cells.end())
                            found.insert(found.end(), it->second.begin(), it->second.end());
                    }
            std::sort(found.begin(), found.end());
            found.erase(std::unique(found.begin(), found.end()), found.end());
            return found;
        }

    private:
        double m_cell;
        std::unordered_map<uint64_t, std::vector<size_t>> m_cells;
        int64_t coordinate(double v) const { return (int64_t)std::floor(v / m_cell); }
        static uint64_t key(int64_t x, int64_t y, int64_t z)
        {
            return ((uint64_t)(x & 0x1fffff) << 42) | ((uint64_t)(y & 0x1fffff) << 21) | (uint64_t)(z & 0x1fffff);
        }
    };

}

FeatureEdgeSet snapMarksToCreases(const FeatureEdgeSet& creases,
    const std::vector<std::pair<size_t, size_t>>& marks,
    const std::vector<Vector3>& vertices,
    const std::vector<std::vector<size_t>>& triangles,
    double reach, CreaseSnapStats* stats)
{
    const auto plain = [&]() {
        FeatureEdgeSet set = creases;
        for (const auto& edge : marks) {
            set.edges.push_back(edge);
            set.flags.push_back(FeatureEdgeSet::Hard);
        }
        set.normalize();
        return set;
    };
    std::vector<std::pair<size_t, size_t>> soft;
    for (size_t i = 0; i < creases.edges.size(); ++i) {
        if (0 == (creases.flags[i] & FeatureEdgeSet::Hard))
            soft.push_back(creases.edges[i]);
    }
    if (!(reach > 0.0) || marks.empty() || soft.empty())
        return plain();
    const double minCosine = 0.8660254037844386;
    const auto markAdjacency = edgeAdjacency(marks, vertices.size());
    const auto softAdjacency = edgeAdjacency(soft, vertices.size());
    const auto parallel = [&](const Vector3& u, const Vector3& v) {
        const double lengths = u.length() * v.length();
        return lengths > 0.0 && std::fabs(Vector3::dotProduct(u, v)) >= minCosine * lengths;
    };

    // RESEARCH: crease edges count only on a component (soft edges joined
    // at shared vertices) at least AR_SNAP_MINCREASE * reach long.
    std::vector<char> longCrease(soft.size(), 1);
    if (const char* minCreaseEnv = std::getenv("AR_SNAP_MINCREASE")) {
        std::vector<size_t> parent(soft.size());
        for (size_t i = 0; i < parent.size(); ++i)
            parent[i] = i;
        const std::function<size_t(size_t)> root = [&](size_t i) {
            while (parent[i] != i)
                i = parent[i] = parent[parent[i]];
            return i;
        };
        std::vector<size_t> firstAt(vertices.size(), SIZE_MAX);
        for (size_t i = 0; i < soft.size(); ++i) {
            for (size_t v : { soft[i].first, soft[i].second }) {
                if (SIZE_MAX == firstAt[v]) {
                    firstAt[v] = i;
                    continue;
                }
                const size_t x = root(firstAt[v]), y = root(i);
                if (x != y)
                    parent[std::max(x, y)] = std::min(x, y);
            }
        }
        std::vector<double> componentLength(soft.size(), 0.0);
        for (size_t i = 0; i < soft.size(); ++i)
            componentLength[root(i)] += (vertices[soft[i].second] - vertices[soft[i].first]).length();
        const double minLength = std::atof(minCreaseEnv) * reach;
        for (size_t i = 0; i < soft.size(); ++i)
            longCrease[i] = componentLength[root(i)] >= minLength ? 1 : 0;
    }

    // Marks within reach of a crease edge along them.
    const EdgeGrid softGrid(soft, vertices, reach);
    std::vector<char> near(marks.size(), 0);
    for (size_t m = 0; m < marks.size(); ++m) {
        const Vector3& a = vertices[marks[m].first];
        const Vector3& b = vertices[marks[m].second];
        const Vector3 middle = (a + b) * 0.5;
        const Vector3 direction = chainDirection(marks[m].first, marks[m].second, markAdjacency, vertices,
            kSnapDirectionWindow);
        for (size_t s : softGrid.near(middle)) {
            if (!longCrease[s])
                continue;
            if (pointSegmentDistance(middle, vertices[soft[s].first], vertices[soft[s].second]) > reach)
                continue;
            if (!parallel(direction, chainDirection(soft[s].first, soft[s].second, softAdjacency, vertices,
                    kSnapDirectionWindow)))
                continue;
            near[m] = 1;
            break;
        }
    }
    // Stretches (near marks joined at shared vertices) shorter than 2 * reach
    // stay.
    {
        std::vector<size_t> parent(marks.size());
        for (size_t i = 0; i < parent.size(); ++i)
            parent[i] = i;
        const std::function<size_t(size_t)> find = [&](size_t i) {
            while (parent[i] != i)
                i = parent[i] = parent[parent[i]];
            return i;
        };
        std::vector<std::vector<size_t>> nearAt(vertices.size());
        for (size_t m = 0; m < marks.size(); ++m) {
            if (!near[m])
                continue;
            nearAt[marks[m].first].push_back(m);
            nearAt[marks[m].second].push_back(m);
        }
        for (const auto& list : nearAt) {
            for (size_t k = 1; k < list.size(); ++k) {
                const size_t x = find(list[0]), y = find(list[k]);
                if (x != y)
                    parent[std::max(x, y)] = std::min(x, y);
            }
        }
        std::vector<double> length(marks.size(), 0.0);
        for (size_t m = 0; m < marks.size(); ++m) {
            if (near[m])
                length[find(m)] += (vertices[marks[m].second] - vertices[marks[m].first]).length();
        }
        for (size_t m = 0; m < marks.size(); ++m) {
            if (near[m] && length[find(m)] < 2.0 * reach)
                near[m] = 0;
        }
    }
    std::vector<std::pair<size_t, size_t>> dropped;
    for (size_t m = 0; m < marks.size(); ++m) {
        if (near[m])
            dropped.emplace_back(std::min(marks[m].first, marks[m].second), std::max(marks[m].first, marks[m].second));
    }
    std::sort(dropped.begin(), dropped.end());
    dropped.erase(std::unique(dropped.begin(), dropped.end()), dropped.end());
    if (dropped.empty())
        return plain();

    if (std::getenv("AR_SNAP_BORDER")) {
        // RESEARCH: border wins: the crease edges within reach of the moved
        // stretches, along them, are dropped and every mark stays.
        const EdgeGrid droppedGrid(dropped, vertices, reach);
        const auto droppedAdjacencyB = edgeAdjacency(dropped, vertices.size());
        FeatureEdgeSet set;
        size_t removed = 0;
        for (size_t i = 0; i < creases.edges.size(); ++i) {
            bool drop = false;
            if (0 == (creases.flags[i] & FeatureEdgeSet::Hard)) {
                const auto& e = creases.edges[i];
                const Vector3 middle = (vertices[e.first] + vertices[e.second]) * 0.5;
                const Vector3 direction = chainDirection(e.first, e.second, softAdjacency, vertices, kSnapDirectionWindow);
                for (size_t d : droppedGrid.near(middle)) {
                    if (pointSegmentDistance(middle, vertices[dropped[d].first], vertices[dropped[d].second]) > reach)
                        continue;
                    if (!parallel(direction, chainDirection(dropped[d].first, dropped[d].second, droppedAdjacencyB, vertices,
                            kSnapDirectionWindow)))
                        continue;
                    drop = true;
                    break;
                }
            }
            if (drop) {
                ++removed;
                continue;
            }
            set.edges.push_back(creases.edges[i]);
            set.flags.push_back(creases.flags[i]);
        }
        for (const auto& edge : marks) {
            set.edges.push_back(edge);
            set.flags.push_back(FeatureEdgeSet::Hard);
        }
        set.normalize();
        if (nullptr != stats) {
            stats->marksDropped = 0;
            stats->creaseEdgesHardened = removed;
        }
        return set;
    }

    // Each piece of dropped marks (a path between vertices that are not on
    // exactly two dropped marks, or a loop) is replaced by the cheapest path
    // over the mesh's edges between its ends, a crease edge costing its
    // length and any other kCreaseSnapDetour times its length, through
    // vertices within 1.5 * reach of the piece's marks.  The path takes the
    // crease where one runs along the piece, crosses to it at the ends and
    // over any gap in it, and is one chain as the marks were.  A loop is
    // cut in two halves at its lowest vertex and the one half way round.
    const auto droppedAdjacency = edgeAdjacency(dropped, vertices.size());
    const auto isSoft = [&](size_t a, size_t b) {
        return std::binary_search(soft.begin(), soft.end(), std::make_pair(std::min(a, b), std::max(a, b)));
    };
    std::vector<std::pair<size_t, size_t>> meshEdges;
    for (const auto& triangle : triangles) {
        for (size_t k = 0; k < triangle.size(); ++k) {
            const size_t a = triangle[k], b = triangle[(k + 1) % triangle.size()];
            meshEdges.emplace_back(std::min(a, b), std::max(a, b));
        }
    }
    const auto meshAdjacency = edgeAdjacency(meshEdges, vertices.size());
    // RESEARCH: crease-like edges (bend at least AR_SNAP_LIKE degrees, or
    // detected) are cheap; a piece is moved only when its path is at least
    // AR_SNAP_MINSHARE of its length on them.
    const double likeDegrees = std::getenv("AR_SNAP_LIKE") ? std::atof(std::getenv("AR_SNAP_LIKE")) : 180.0;
    const double minShare = std::getenv("AR_SNAP_MINSHARE") ? std::atof(std::getenv("AR_SNAP_MINSHARE")) : 0.0;
    std::vector<std::pair<std::pair<size_t, size_t>, size_t>> edgeFaces;
    for (size_t t = 0; t < triangles.size(); ++t) {
        const auto& triangle = triangles[t];
        for (size_t k = 0; k < triangle.size(); ++k) {
            const size_t a = triangle[k], b = triangle[(k + 1) % triangle.size()];
            edgeFaces.push_back({ { std::min(a, b), std::max(a, b) }, t });
        }
    }
    std::sort(edgeFaces.begin(), edgeFaces.end());
    std::vector<std::pair<size_t, size_t>> likeEdges;
    const double likeCosine = qm_cos(likeDegrees * M_PI / 180.0);
    for (size_t i = 0; i + 1 < edgeFaces.size(); ++i) {
        if (edgeFaces[i].first != edgeFaces[i + 1].first || (i + 2 < edgeFaces.size() && edgeFaces[i + 2].first == edgeFaces[i].first))
            continue;
        const auto& f = triangles[edgeFaces[i].second];
        const auto& g = triangles[edgeFaces[i + 1].second];
        const Vector3 n = Vector3::normal(vertices[f[0]], vertices[f[1]], vertices[f[2]]);
        const Vector3 m = Vector3::normal(vertices[g[0]], vertices[g[1]], vertices[g[2]]);
        if (likeDegrees < 180.0 && Vector3::dotProduct(n, m) <= likeCosine)
            likeEdges.push_back(edgeFaces[i].first);
    }
    const auto isLike = [&](size_t a, size_t b) {
        return isSoft(a, b) || std::binary_search(likeEdges.begin(), likeEdges.end(), std::make_pair(std::min(a, b), std::max(a, b)));
    };
    std::vector<double> cost(vertices.size(), std::numeric_limits<double>::infinity());
    std::vector<size_t> previous(vertices.size(), SIZE_MAX);
    std::vector<std::pair<size_t, size_t>> paths;
    size_t unrouted = 0;
    std::vector<std::pair<size_t, size_t>> keptPieces;
    // Cheapest path from `from` to `to` near the piece's edges, or false.
    const auto route = [&](size_t from, size_t to, const std::vector<std::pair<size_t, size_t>>& piece) {
        const EdgeGrid corridor(piece, vertices, 1.5 * reach);
        const auto inside = [&](size_t v) {
            for (size_t e : corridor.near(vertices[v])) {
                if (pointSegmentDistance(vertices[v], vertices[piece[e].first], vertices[piece[e].second]) <= 1.5 * reach)
                    return true;
            }
            return false;
        };
        std::vector<size_t> touched = { from };
        typedef std::pair<double, size_t> Entry;
        std::priority_queue<Entry, std::vector<Entry>, std::greater<Entry>> queue;
        cost[from] = 0.0;
        queue.push({ 0.0, from });
        bool reached = false;
        while (!queue.empty()) {
            const Entry top = queue.top();
            queue.pop();
            if (top.first > cost[top.second])
                continue;
            if (top.second == to) {
                reached = true;
                break;
            }
            for (size_t next : meshAdjacency[top.second]) {
                const double length = (vertices[next] - vertices[top.second]).length();
                const double candidate = top.first + (isLike(top.second, next) ? length : kCreaseSnapDetour * length);
                if (!(candidate < cost[next]))
                    continue;
                if (std::isinf(cost[next])) {
                    if (!inside(next))
                        continue;
                    touched.push_back(next);
                }
                cost[next] = candidate;
                previous[next] = top.second;
                queue.push({ candidate, next });
            }
        }
        if (reached) {
            std::vector<std::pair<size_t, size_t>> path;
            double total = 0.0, like = 0.0;
            for (size_t at = to; at != from; at = previous[at]) {
                path.emplace_back(std::min(at, previous[at]), std::max(at, previous[at]));
                const double length = (vertices[at] - vertices[previous[at]]).length();
                total += length;
                like += isLike(at, previous[at]) ? length : 0.0;
            }
            if (total > 0.0 && like < minShare * total)
                reached = false;
            else
                paths.insert(paths.end(), path.begin(), path.end());
        }
        for (size_t t : touched) {
            cost[t] = std::numeric_limits<double>::infinity();
            previous[t] = SIZE_MAX;
        }
        return reached;
    };
    std::vector<char> walked(dropped.size(), 0);
    const auto droppedIndex = [&](size_t a, size_t b) {
        const auto key = std::make_pair(std::min(a, b), std::max(a, b));
        return (size_t)(std::lower_bound(dropped.begin(), dropped.end(), key) - dropped.begin());
    };
    // Walks the piece from vertex `start` along dropped mark `first`.
    const auto walkPiece = [&](size_t start, size_t next, std::vector<size_t>* chain) {
        chain->assign({ start, next });
        walked[droppedIndex(start, next)] = 1;
        while (2 == droppedAdjacency[chain->back()].size() && chain->back() != start) {
            const auto& around = droppedAdjacency[chain->back()];
            const size_t following = around[0] == (*chain)[chain->size() - 2] ? around[1] : around[0];
            const size_t e = droppedIndex(chain->back(), following);
            if (walked[e])
                break;
            walked[e] = 1;
            chain->push_back(following);
        }
    };
    std::function<void(const std::vector<size_t>&)> routeChain = [&](const std::vector<size_t>& chain) {
        if (chain.size() > 2 && chain.front() == chain.back()) {
            const size_t half = chain.size() / 2;
            routeChain(std::vector<size_t>(chain.begin(), chain.begin() + half + 1));
            routeChain(std::vector<size_t>(chain.begin() + half, chain.end()));
            return;
        }
        std::vector<std::pair<size_t, size_t>> piece;
        for (size_t k = 0; k + 1 < chain.size(); ++k)
            piece.emplace_back(chain[k], chain[k + 1]);
        if (!route(chain.front(), chain.back(), piece)) {
            ++unrouted;
            keptPieces.insert(keptPieces.end(), piece.begin(), piece.end());
        }
    };
    for (size_t v = 0; v < vertices.size(); ++v) {
        if (droppedAdjacency[v].empty() || 2 == droppedAdjacency[v].size())
            continue;
        for (size_t next : droppedAdjacency[v]) {
            if (walked[droppedIndex(v, next)])
                continue;
            std::vector<size_t> chain;
            walkPiece(v, next, &chain);
            routeChain(chain);
        }
    }
    for (size_t e = 0; e < dropped.size(); ++e) {
        if (walked[e])
            continue;
        // A loop: from its lowest vertex (dropped is sorted) half way round
        // and on back to it.
        std::vector<size_t> loop;
        walkPiece(dropped[e].first, dropped[e].second, &loop);
        routeChain(loop);
    }

    FeatureEdgeSet set = creases;
    for (size_t m = 0; m < marks.size(); ++m) {
        if (near[m])
            continue;
        set.edges.push_back(marks[m]);
        set.flags.push_back(FeatureEdgeSet::Hard);
    }
    for (const auto& edge : keptPieces) {
        set.edges.push_back(edge);
        set.flags.push_back(FeatureEdgeSet::Hard);
    }
    size_t onCrease = 0;
    for (const auto& edge : paths) {
        onCrease += isLike(edge.first, edge.second) ? 1 : 0;
        set.edges.push_back(edge);
        set.flags.push_back(FeatureEdgeSet::Hard);
    }
    set.normalize();
    if (nullptr != stats) {
        stats->marksDropped = dropped.size() - keptPieces.size();
        stats->creaseEdgesHardened = onCrease;
        stats->bridgeEdges = paths.size() - onCrease;
        stats->unbridgedEnds = unrouted;
    }
    return set;
}

}
