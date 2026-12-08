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

// A hard line drawn as a staircase of input edges on a smooth surface (a
// face set border, TODO 5.4) is coarsened by the isotropic remesh to T's
// edge length.  Before, a collapse of a line edge was refused whenever a
// face next to it had a second feature edge, which on a staircase is the
// line's own next edge (an ear), so T kept the line at the input's
// resolution with a kink at every step, and the quads folded along it
// (research/face-sets-fallback-2026-12-06.md).  A hard line on a crease
// still stays on the input's crease.  A scan's noise bends the faces along
// the line steeply at single pairs, both ways; a crease bends one way, so
// the sign of the bend tells them apart.

#include <AutoRemesher/FeatureEdges>
#include <AutoRemesher/IsotropicRemesher>
#include <algorithm>
#include <cmath>
#include <cstdio>
#include <map>
#include <vector>

namespace {

using AutoRemesher::FeatureEdgeSet;
using AutoRemesher::Vector3;
using Faces = std::vector<std::vector<size_t>>;

bool check(bool ok, const char* what)
{
    std::printf("  %s: %s\n", ok ? "ok" : "FAILED", what);
    return ok;
}

// An n x n grid of unit squares on a gently curved, noisy sheet (noise up to `noise` edges),
// each square split into two triangles along alternating diagonals.
void sheet(size_t n, std::vector<Vector3>* vertices, Faces* triangles, double noise = 0.2)
{
    for (size_t j = 0; j <= n; ++j)
        for (size_t i = 0; i <= n; ++i) {
            const double x = (double)i, y = (double)j;
            // Scan-like noise, from a fixed hash.
            const double z = noise * (std::fmod(std::sin(12.9898 * x + 78.233 * y) * 43758.5453, 1.0));
            vertices->push_back(Vector3(x, y, 0.002 * ((x - 0.5 * n) * (x - 0.5 * n) + (y - 0.5 * n) * (y - 0.5 * n)) + z));
        }
    const auto at = [n](size_t i, size_t j) { return j * (n + 1) + i; };
    for (size_t j = 0; j < n; ++j)
        for (size_t i = 0; i < n; ++i) {
            if (0 == (i + j) % 2) {
                triangles->push_back({ at(i, j), at(i + 1, j), at(i + 1, j + 1) });
                triangles->push_back({ at(i, j), at(i + 1, j + 1), at(i, j + 1) });
            } else {
                triangles->push_back({ at(i, j), at(i + 1, j), at(i, j + 1) });
                triangles->push_back({ at(i + 1, j), at(i + 1, j + 1), at(i, j + 1) });
            }
        }
}

// The edges between triangles on either side of the line y = slope x + c,
// by centroid: a staircase of triangle edges, as face sets painted on
// polygons give.
FeatureEdgeSet staircase(const std::vector<Vector3>& vertices, const Faces& triangles, double slope, double c,
    unsigned char flags)
{
    std::map<std::pair<size_t, size_t>, std::vector<int>> sides;
    for (const auto& f : triangles) {
        const Vector3 centroid = (vertices[f[0]] + vertices[f[1]] + vertices[f[2]]) / 3.0;
        const int side = centroid.y() > slope * centroid.x() + c ? 1 : 0;
        for (size_t k = 0; k < 3; ++k)
            sides[{ std::min(f[k], f[(k + 1) % 3]), std::max(f[k], f[(k + 1) % 3]) }].push_back(side);
    }
    FeatureEdgeSet set;
    for (const auto& item : sides)
        if (2 == item.second.size() && item.second[0] != item.second[1]) {
            set.edges.push_back(item.first);
            set.flags.push_back(flags);
        }
    set.normalize();
    return set;
}

struct LineStats {
    size_t edges = 0;
    size_t facesOnTwo = 0;
    double meanEdge = 0.0;
    size_t sharpTurns = 0; // line vertices turning by more than 45 degrees
};

LineStats lineStats(const std::vector<Vector3>& vertices, const Faces& triangles, const FeatureEdgeSet& line)
{
    LineStats stats;
    stats.edges = line.size();
    std::map<size_t, std::vector<size_t>> neighbours;
    for (const auto& edge : line.edges) {
        stats.meanEdge += (vertices[edge.first] - vertices[edge.second]).length();
        neighbours[edge.first].push_back(edge.second);
        neighbours[edge.second].push_back(edge.first);
    }
    if (stats.edges > 0)
        stats.meanEdge /= (double)stats.edges;
    for (const auto& item : neighbours) {
        if (2 != item.second.size())
            continue;
        const Vector3 in = (vertices[item.first] - vertices[item.second[0]]).normalized();
        const Vector3 out = (vertices[item.second[1]] - vertices[item.first]).normalized();
        stats.sharpTurns += Vector3::dotProduct(in, out) < std::cos(45.0 * M_PI / 180.0) ? 1 : 0;
    }
    for (const auto& f : triangles) {
        size_t onLine = 0;
        for (size_t k = 0; k < 3; ++k)
            onLine += line.contains(std::min(f[k], f[(k + 1) % 3]), std::max(f[k], f[(k + 1) % 3])) ? 1 : 0;
        stats.facesOnTwo += onLine >= 2 ? 1 : 0;
    }
    return stats;
}

bool staircaseIsCoarsened(double noise)
{
    std::printf("a staircase hard line on a smooth sheet with noise up to %.1f edges, T edge 6 input edges\n", noise);
    std::vector<Vector3> vertices;
    Faces triangles;
    sheet(80, &vertices, &triangles, noise);
    const FeatureEdgeSet line = staircase(vertices, triangles, 0.45, 19.3, FeatureEdgeSet::Hard);
    const LineStats input = lineStats(vertices, triangles, line);
    // How many of the line's input edges have faces bending by more than
    // 40 degrees across them: the steep pairs a scan's noise leaves.
    size_t steep = 0;
    {
        std::map<std::pair<size_t, size_t>, std::vector<Vector3>> normals;
        for (const auto& f : triangles) {
            const Vector3 normal = Vector3::normal(vertices[f[0]], vertices[f[1]], vertices[f[2]]);
            for (size_t k = 0; k < 3; ++k)
                normals[{ std::min(f[k], f[(k + 1) % 3]), std::max(f[k], f[(k + 1) % 3]) }].push_back(normal);
        }
        for (const auto& edge : line.edges) {
            const auto& pair = normals[edge];
            steep += 2 == pair.size() && Vector3::dotProduct(pair[0], pair[1]) < std::cos(40.0 * M_PI / 180.0) ? 1 : 0;
        }
    }
    std::printf("  %zu of %zu input line edges bend by more than 40 degrees\n", steep, input.edges);
    AutoRemesher::IsotropicRemesher remesher(vertices, triangles);
    remesher.setTargetEdgeLength(6.0);
    remesher.setFeatureEdges(line);
    if (!remesher.remesh())
        return check(false, "the remesh ran");
    const FeatureEdgeSet& kept = remesher.featureEdges();
    const LineStats t = lineStats(remesher.remeshedVertices(), remesher.remeshedTriangles(), kept);
    std::printf("  input: %zu line edges, mean %.2f, %zu turns over 45 degrees; T: %zu edges, mean %.2f, %zu turns over 45 degrees, %zu faces on two line edges\n",
        input.edges, input.meanEdge, input.sharpTurns, t.edges, t.meanEdge, t.sharpTurns, t.facesOnTwo);
    bool ok = check(input.sharpTurns > 10, "the input line is a staircase");
    // 2.9 before the fix (30 edges where 16 do).
    ok = check(t.meanEdge > 4.5, "T's line edges are near T's edge length") && ok;
    ok = check(t.sharpTurns <= 2, "and the line has no steps left") && ok;
    ok = check(0 == t.facesOnTwo, "no face of T lies on two line edges") && ok;
    return ok;
}

bool creaseLineStaysOnCrease(double degrees)
{
    // The same kind of staircase, but the sheet is folded along it: a hard
    // mark on a crease keeps its corners and stays on the input's line,
    // also where the fold is shallow enough for a scan's noise to reach it
    // (the noise bends both ways, a crease one way).
    std::printf("a staircase hard line on a %.0f degree crease\n", degrees);
    std::vector<Vector3> vertices;
    Faces triangles;
    sheet(40, &vertices, &triangles);
    const FeatureEdgeSet line = staircase(vertices, triangles, 0.0, 20.2, FeatureEdgeSet::Hard);
    // Fold along y = 20 (the line's middle row): beyond it the sheet turns
    // up by `degrees`.
    const double c = std::cos(degrees * M_PI / 180.0), s = std::sin(degrees * M_PI / 180.0);
    for (auto& v : vertices)
        if (v.y() > 20.0)
            v = Vector3(v.x(), 20.0 + c * (v.y() - 20.0) - s * v.z(), v.z() * c + s * (v.y() - 20.0));
    AutoRemesher::IsotropicRemesher remesher(vertices, triangles);
    remesher.setTargetEdgeLength(4.0);
    remesher.setFeatureEdges(line);
    if (!remesher.remesh())
        return check(false, "the remesh ran");
    const FeatureEdgeSet& kept = remesher.featureEdges();
    const std::vector<Vector3>& tVertices = remesher.remeshedVertices();
    double farthest = 0.0;
    for (const auto& edge : kept.edges)
        for (const size_t v : { edge.first, edge.second }) {
            double nearest = 1e300;
            for (const auto& inputEdge : line.edges) {
                const Vector3 a = vertices[inputEdge.first], b = vertices[inputEdge.second];
                const Vector3 d = b - a;
                double s = Vector3::dotProduct(tVertices[v] - a, d) / std::max(1e-300, d.lengthSquared());
                s = std::max(0.0, std::min(1.0, s));
                nearest = std::min(nearest, (a + d * s - tVertices[v]).length());
            }
            farthest = std::max(farthest, nearest);
        }
    std::printf("  %zu line edges in T, farthest line vertex %.2g off the input's line\n", kept.size(), farthest);
    return check(!kept.empty() && farthest < 1e-6, "every line vertex of T lies on the input's line");
}

}

int main()
{
    int failures = 0;
    failures += staircaseIsCoarsened(0.2) ? 0 : 1;
    // A scan's noise: before, the steep pairs made a third of the line
    // corners, which kept their kinks (TODO 5.4, washington).
    failures += staircaseIsCoarsened(0.5) ? 0 : 1;
    failures += creaseLineStaysOnCrease(90.0) ? 0 : 1;
    failures += creaseLineStaysOnCrease(60.0) ? 0 : 1;
    std::printf("%s\n", 0 == failures ? "all passed" : "FAILED");
    return 0 == failures ? 0 : 1;
}
