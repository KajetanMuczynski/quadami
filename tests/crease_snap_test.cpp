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

// Crease wins (TODO 5.4): a followed mark (a face set border) that runs
// along a detected crease within the reach is moved onto the crease as one
// chain; a mark that only crosses a crease, one farther away and a short
// parallel stretch stay where they are.

#include <AutoRemesher/FeatureEdges>
#include <algorithm>
#include <cstdio>
#include <utility>
#include <vector>

namespace {

using AutoRemesher::FeatureEdgeSet;
using AutoRemesher::Vector3;
using Edges = std::vector<std::pair<size_t, size_t>>;

bool check(bool ok, const char* what)
{
    std::printf("  %s: %s\n", ok ? "ok" : "FAILED", what);
    return ok;
}

const size_t N = 40;

size_t at(size_t i, size_t j)
{
    return j * (N + 1) + i;
}

// An N x N grid of unit squares, bent by 45 degrees along x = 20.
void bentSheet(std::vector<Vector3>* vertices, std::vector<std::vector<size_t>>* triangles)
{
    for (size_t j = 0; j <= N; ++j)
        for (size_t i = 0; i <= N; ++i)
            vertices->push_back(Vector3((double)i, (double)j, i > 20 ? (double)i - 20.0 : 0.0));
    for (size_t j = 0; j < N; ++j)
        for (size_t i = 0; i < N; ++i) {
            if ((i + j) % 2) {
                triangles->push_back({ at(i, j), at(i + 1, j), at(i + 1, j + 1) });
                triangles->push_back({ at(i, j), at(i + 1, j + 1), at(i, j + 1) });
            } else {
                triangles->push_back({ at(i, j), at(i + 1, j), at(i, j + 1) });
                triangles->push_back({ at(i + 1, j), at(i + 1, j + 1), at(i, j + 1) });
            }
        }
}

Edges column(size_t i, size_t from, size_t to)
{
    Edges edges;
    for (size_t j = from; j < to; ++j)
        edges.emplace_back(at(i, j), at(i, j + 1));
    return edges;
}

size_t hardCount(const FeatureEdgeSet& set, const Edges& edges)
{
    size_t count = 0;
    for (const auto& edge : edges) {
        const auto key = std::make_pair(std::min(edge.first, edge.second), std::max(edge.first, edge.second));
        const auto found = std::lower_bound(set.edges.begin(), set.edges.end(), key);
        if (found != set.edges.end() && *found == key && 0 != (set.flags[found - set.edges.begin()] & FeatureEdgeSet::Hard))
            ++count;
    }
    return count;
}

}

int main()
{
    std::vector<Vector3> vertices;
    std::vector<std::vector<size_t>> triangles;
    bentSheet(&vertices, &triangles);
    FeatureEdgeSet creases;
    creases.edges = column(20, 0, N);
    creases.normalize();
    const double reach = 1.5;
    bool ok = true;

    std::printf("mark along the crease, one edge beside it\n");
    {
        const Edges marks = column(21, 0, N);
        AutoRemesher::CreaseSnapStats stats;
        const FeatureEdgeSet set = AutoRemesher::snapMarksToCreases(creases, marks, vertices, triangles, reach, &stats);
        ok &= check(stats.marksDropped == N, "every mark moved");
        ok &= check(0 == hardCount(set, marks), "no mark left beside the crease");
        ok &= check(hardCount(set, column(20, 1, N - 1)) == N - 2, "the crease is hard between the ends");
        ok &= check(0 == stats.unbridgedEnds, "every piece routed");
    }

    std::printf("mark crossing the crease\n");
    {
        Edges marks;
        for (size_t i = 0; i < N; ++i)
            marks.emplace_back(at(i, 20), at(i + 1, 20));
        AutoRemesher::CreaseSnapStats stats;
        const FeatureEdgeSet set = AutoRemesher::snapMarksToCreases(creases, marks, vertices, triangles, reach, &stats);
        ok &= check(0 == stats.marksDropped && hardCount(set, marks) == N, "kept");
        ok &= check(0 == hardCount(set, column(20, 0, N)), "the crease stays soft");
    }

    std::printf("mark farther than the reach\n");
    {
        const Edges marks = column(24, 0, N);
        AutoRemesher::CreaseSnapStats stats;
        const FeatureEdgeSet set = AutoRemesher::snapMarksToCreases(creases, marks, vertices, triangles, reach, &stats);
        ok &= check(0 == stats.marksDropped && hardCount(set, marks) == N, "kept");
    }

    std::printf("short stretch beside the crease\n");
    {
        Edges marks = column(21, 10, 12);
        AutoRemesher::CreaseSnapStats stats;
        const FeatureEdgeSet set = AutoRemesher::snapMarksToCreases(creases, marks, vertices, triangles, reach, &stats);
        ok &= check(0 == stats.marksDropped && hardCount(set, marks) == 2, "kept");
    }

    std::printf("closed mark: a rectangle with one side along the crease\n");
    {
        Edges marks = column(21, 5, 35);
        const Edges far = column(30, 5, 35);
        marks.insert(marks.end(), far.begin(), far.end());
        for (size_t i = 21; i < 30; ++i) {
            marks.emplace_back(at(i, 5), at(i + 1, 5));
            marks.emplace_back(at(i, 35), at(i + 1, 35));
        }
        AutoRemesher::CreaseSnapStats stats;
        const FeatureEdgeSet set = AutoRemesher::snapMarksToCreases(creases, marks, vertices, triangles, reach, &stats);
        ok &= check(hardCount(set, column(20, 6, 34)) == 28, "the side moved onto the crease");
        ok &= check(hardCount(set, far) == 30, "the far side kept");
        // One closed chain: every hard vertex on exactly two hard edges.
        std::vector<size_t> degree(vertices.size(), 0);
        for (size_t e = 0; e < set.edges.size(); ++e) {
            if (0 == (set.flags[e] & FeatureEdgeSet::Hard))
                continue;
            ++degree[set.edges[e].first];
            ++degree[set.edges[e].second];
        }
        ok &= check(std::all_of(degree.begin(), degree.end(), [](size_t d) { return 0 == d || 2 == d; }),
            "still one closed chain");
    }

    std::printf(ok ? "PASS\n" : "FAIL\n");
    return ok ? 0 : 1;
}
