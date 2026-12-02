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
// The T-mesh tracer (research, TODO 5.7 part B) on maps whose T-mesh is
// known: a flat square with held borders (one cell, no path), a cube with
// one chart per side (eight cones of valence 3, their paths meet head-on on
// the cube's edges: six cells), and a flat torus (no cone: one added start
// point, one cell).
#include <AutoRemesher/SurfaceMesh>
#include <AutoRemesher/TMesh>
#include <algorithm>
#include <cmath>
#include <cstdio>
#include <map>
#include <vector>

using namespace AutoRemesher;

namespace {

int failures = 0;

void expect(bool condition, const char* what)
{
    if (!condition) {
        std::printf("FAILED: %s\n", what);
        ++failures;
    }
}

void expectClean(const TMeshReport& report, const char* name)
{
    std::printf("%s: reason %d, start points %zu, paths %zu, nodes %zu, arcs %zu, cells %zu, head-on %zu, ties %zu, "
                "B1 %zu+%zu, B2 %ld, B3 %zu (worst %.3g), B4 %zu, anomalies %zu\n",
        name, report.reason, report.startPoints, report.traces, report.nodes, report.arcs, report.cells, report.headOn,
        report.ties, report.cellsNotFourCorners, report.cellsNonAxis, report.eulerDefect, report.cellsUnequalSides,
        report.worstSideMismatch, report.flaggedEdgesOffArcs, report.anomalies);
    expect(report.reason == TMeshReport::Traced, "traced");
    expect(report.cellsNotFourCorners == 0 && report.cellsNonAxis == 0, "B1: every cell has four corners");
    expect(report.eulerDefect == 0, "B2: Euler characteristic");
    expect(report.cellsUnequalSides == 0, "B3: opposite sides equal");
    expect(report.flaggedEdgesOffArcs == 0, "B4: held edges on arcs");
    expect(report.anomalies == 0, "no anomaly");
    std::printf("    area: map %.9g, cells %.9g\n", report.mapArea, report.cellArea);
    expect(std::fabs(report.cellArea - report.mapArea) <= 1e-9 * report.mapArea, "the cells' areas add up to the map's");
}

struct Chart {
    Vector3 origin, u, v;
};

// A mesh of square charts, n by n quads each, split along one diagonal;
// uv in whole numbers, `step` per quad.
struct Charts {
    std::vector<Vector3> positions;
    std::vector<std::vector<size_t>> triangles;
    std::vector<std::int64_t> uv;
    std::map<std::vector<long>, size_t> index;

    size_t vertex(const Vector3& p)
    {
        const std::vector<long> key { std::lround(p.x() * 1024), std::lround(p.y() * 1024), std::lround(p.z() * 1024) };
        auto found = index.find(key);
        if (found != index.end())
            return found->second;
        positions.push_back(p);
        return index[key] = positions.size() - 1;
    }

    void add(const Chart& chart, int n, std::int64_t step, std::int64_t offsetU = 0, std::int64_t offsetV = 0)
    {
        const auto corner = [&](int i, int j) {
            triangles.back().push_back(vertex(chart.origin + chart.u * (double)i + chart.v * (double)j));
            uv.push_back(offsetU + step * i);
            uv.push_back(offsetV + step * j);
        };
        for (int i = 0; i < n; ++i)
            for (int j = 0; j < n; ++j) {
                triangles.push_back({});
                corner(i, j);
                corner(i + 1, j);
                corner(i + 1, j + 1);
                triangles.push_back({});
                corner(i, j);
                corner(i + 1, j + 1);
                corner(i, j + 1);
            }
    }
};

}

int main()
{
    {
        Charts square;
        square.add({ Vector3(0, 0, 0), Vector3(1, 0, 0), Vector3(0, 1, 0) }, 3, 16);
        const SurfaceMesh mesh(square.positions, square.triangles);
        std::vector<signed char> held(mesh.cornerCount(), 0);
        const TMeshReport report = traceTMesh(mesh, square.uv, held, 1.0 / 16);
        expectClean(report, "square");
        expect(report.cells == 1, "square: one cell");
        expect(report.traces == 0, "square: no path");
    }
    {
        // Each side's chart has u x v pointing outwards.
        Charts cube;
        const int n = 3;
        const double a = n;
        cube.add({ Vector3(0, 0, 0), Vector3(0, 1, 0), Vector3(1, 0, 0) }, n, 16); // z = 0
        cube.add({ Vector3(0, 0, a), Vector3(1, 0, 0), Vector3(0, 1, 0) }, n, 16); // z = a
        cube.add({ Vector3(0, 0, 0), Vector3(1, 0, 0), Vector3(0, 0, 1) }, n, 16); // y = 0
        cube.add({ Vector3(0, a, 0), Vector3(0, 0, 1), Vector3(1, 0, 0) }, n, 16); // y = a
        cube.add({ Vector3(0, 0, 0), Vector3(0, 0, 1), Vector3(0, 1, 0) }, n, 16); // x = 0
        cube.add({ Vector3(a, 0, 0), Vector3(0, 1, 0), Vector3(0, 0, 1) }, n, 16); // x = a
        const SurfaceMesh mesh(cube.positions, cube.triangles);
        std::vector<signed char> held(mesh.cornerCount(), 0);
        const TMeshReport report = traceTMesh(mesh, cube.uv, held, 1.0 / 16);
        expectClean(report, "cube");
        expect(report.cones == 8, "cube: eight cones");
        expect(report.traces == 24, "cube: three paths per cone");
        expect(report.headOn == 12, "cube: paths meet head-on on the twelve edges");
        expect(report.cells == 6, "cube: six cells");
    }
    {
        // A flat torus: one chart, opposite sides glued (the gluing shows
        // as a shift of the whole chart, a multiple of four units).
        const int n = 4;
        std::vector<Vector3> positions;
        std::vector<std::vector<size_t>> triangles;
        std::vector<std::int64_t> uv;
        const auto id = [&](int i, int j) { return (size_t)(((i % n) + n) % n * n + ((j % n) + n) % n); };
        for (int i = 0; i < n; ++i)
            for (int j = 0; j < n; ++j)
                positions.push_back(Vector3(i, j, 0)); // positions are not used by the tracer
        const auto corner = [&](int i, int j) {
            triangles.back().push_back(id(i, j));
            uv.push_back(16 * i);
            uv.push_back(16 * j);
        };
        for (int i = 0; i < n; ++i)
            for (int j = 0; j < n; ++j) {
                triangles.push_back({});
                corner(i, j);
                corner(i + 1, j);
                corner(i + 1, j + 1);
                triangles.push_back({});
                corner(i, j);
                corner(i + 1, j + 1);
                corner(i, j + 1);
            }
        const SurfaceMesh mesh(positions, triangles);
        std::vector<signed char> held(mesh.cornerCount(), 0);
        const TMeshReport report = traceTMesh(mesh, uv, held, 1.0 / 16);
        expectClean(report, "torus");
        expect(report.seeds == 1, "torus: one added start point");
        expect(report.cells == 1, "torus: one cell");
    }
    {
        // A held line inside a square, with no cone on it: both ends are
        // start points with three paths each, as the paper's added start
        // points. The square falls into six cells.
        Charts square;
        square.add({ Vector3(0, 0, 0), Vector3(1, 0, 0), Vector3(0, 1, 0) }, 4, 16);
        const SurfaceMesh mesh(square.positions, square.triangles);
        std::vector<signed char> held(mesh.cornerCount(), 0);
        for (size_t c = 0; c < mesh.cornerCount(); ++c) {
            const Vector3 a = mesh.position(mesh.cornerVertex(c)), b = mesh.position(mesh.cornerVertex(mesh.nextCorner(c)));
            if (a.y() == 2 && b.y() == 2 && std::min(a.x(), b.x()) >= 1 && std::max(a.x(), b.x()) <= 3)
                held[c] = 2;
        }
        const TMeshReport report = traceTMesh(mesh, square.uv, held, 1.0 / 16);
        expectClean(report, "square with a held line");
        expect(report.conedLineEnds == 0, "held line without a cone: no end is reduced");
        expect(report.traces == 6, "held line without a cone: three paths per end");
        expect(report.cells == 6, "held line without a cone: six cells");
    }
    {
        // The cube again, with the first third of one of its edges held:
        // the line starts at a cone, so its end sends out only the straight
        // continuation, which meets the path from the cone at the edge's
        // other end. Same six cells and same number of paths as without
        // the line; the two side paths the earlier construction added at
        // the end would cut two of the cube's sides.
        Charts cube;
        const int n = 3;
        const double a = n;
        cube.add({ Vector3(0, 0, 0), Vector3(0, 1, 0), Vector3(1, 0, 0) }, n, 16);
        cube.add({ Vector3(0, 0, a), Vector3(1, 0, 0), Vector3(0, 1, 0) }, n, 16);
        cube.add({ Vector3(0, 0, 0), Vector3(1, 0, 0), Vector3(0, 0, 1) }, n, 16);
        cube.add({ Vector3(0, a, 0), Vector3(0, 0, 1), Vector3(1, 0, 0) }, n, 16);
        cube.add({ Vector3(0, 0, 0), Vector3(0, 0, 1), Vector3(0, 1, 0) }, n, 16);
        cube.add({ Vector3(a, 0, 0), Vector3(0, 1, 0), Vector3(0, 0, 1) }, n, 16);
        const SurfaceMesh mesh(cube.positions, cube.triangles);
        std::vector<signed char> held(mesh.cornerCount(), 0);
        const size_t corner = cube.vertex(Vector3(0, 0, 0)), end = cube.vertex(Vector3(1, 0, 0));
        size_t marked = 0;
        for (size_t c = 0; c < mesh.cornerCount(); ++c) {
            const size_t from = mesh.cornerVertex(c), to = mesh.cornerVertex(mesh.nextCorner(c));
            if ((from == corner && to == end) || (from == end && to == corner)) {
                held[c] = 1;
                ++marked;
            }
        }
        expect(marked == 2, "cube with a held line: the edge was found");
        const TMeshReport report = traceTMesh(mesh, cube.uv, held, 1.0 / 16);
        expectClean(report, "cube with a held line from a cone");
        expect(report.conedLineEnds == 1, "held line from a cone: its end is reduced");
        expect(report.traces == 24, "held line from a cone: one path from the end, none along the line");
        expect(report.cells == 6, "held line from a cone: still six cells");
    }
    for (int shape = 0; shape < 3; ++shape) {
        // Blocks of unit cubes, every flat side in the chart of its plane's
        // direction: cones of valence 3, 5 and (third shape) 6, whose paths
        // run into each other, so the T-mesh has T-junctions.
        const std::vector<std::vector<int>> voxels = shape == 0
            ? std::vector<std::vector<int>> { { 0, 0, 0 }, { 1, 0, 0 }, { 0, 1, 0 } }
            : shape == 1 ? std::vector<std::vector<int>> { { 0, 0, 0 }, { 1, 0, 0 }, { 2, 0, 0 }, { 1, 1, 0 }, { 1, 0, 1 }, { 2, 0, 1 } }
                         : std::vector<std::vector<int>> { { 0, 0, 0 }, { 1, 0, 0 }, { 0, 1, 0 }, { 0, 0, 1 } };
        const int n = 3;
        const std::int64_t step = 16;
        const Vector3 axes[3] = { Vector3(1, 0, 0), Vector3(0, 1, 0), Vector3(0, 0, 1) };
        // Per direction (axis, sign): the chart's u and v axes, u x v outwards.
        const int chartAxes[3][2][2] = { { { 2, 1 }, { 1, 2 } }, { { 0, 2 }, { 2, 0 } }, { { 1, 0 }, { 0, 1 } } };
        Charts blocks;
        const auto filled = [&](int x, int y, int z) {
            for (const auto& voxel : voxels)
                if (voxel[0] == x && voxel[1] == y && voxel[2] == z)
                    return true;
            return false;
        };
        for (const auto& voxel : voxels)
            for (int axis = 0; axis < 3; ++axis)
                for (int positive = 0; positive < 2; ++positive) {
                    int beside[3] = { voxel[0], voxel[1], voxel[2] };
                    beside[axis] += positive ? 1 : -1;
                    if (filled(beside[0], beside[1], beside[2]))
                        continue;
                    const int ua = chartAxes[axis][positive][0], va = chartAxes[axis][positive][1];
                    Vector3 origin(voxel[0], voxel[1], voxel[2]);
                    if (positive)
                        origin = origin + axes[axis];
                    blocks.add({ origin, axes[ua] * (1.0 / n), axes[va] * (1.0 / n) }, n, step,
                        step * n * voxel[ua], step * n * voxel[va]);
                }
        const SurfaceMesh mesh(blocks.positions, blocks.triangles);
        std::vector<signed char> held(mesh.cornerCount(), 0);
        const TMeshReport report = traceTMesh(mesh, blocks.uv, held, 1.0 / step);
        expectClean(report, shape == 0 ? "three blocks" : shape == 1 ? "six blocks"
                                                                     : "four blocks, a valence-6 cone");
        expect(report.traces > 0 && report.cells > 0, "blocks: traced");
    }
    if (failures == 0)
        std::printf("tmesh_test: all passed\n");
    return failures == 0 ? 0 : 1;
}
