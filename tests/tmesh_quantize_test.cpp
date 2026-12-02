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
// The T-mesh quantizer (research, TODO 5.7 part C) on maps whose answer is
// known: the six cases of line C8 in
// docs/sessions/2026-12-02-plan-part-c-quantization.md.
#include <AutoRemesher/SurfaceMesh>
#include <AutoRemesher/TMesh>
#include <AutoRemesher/TMeshQuantizer>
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

// Unit squares of the planes x, y, z = whole number, each in the chart of
// its plane's direction (u x v outwards), n by n quads per square.
struct Blocks {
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

    Blocks(int sx, int sy, int sz, int n, std::int64_t step)
    {
        const Vector3 axes[3] = { Vector3(1, 0, 0), Vector3(0, 1, 0), Vector3(0, 0, 1) };
        const int chartAxes[3][2][2] = { { { 2, 1 }, { 1, 2 } }, { { 0, 2 }, { 2, 0 } }, { { 1, 0 }, { 0, 1 } } };
        const int size[3] = { sx, sy, sz };
        for (int x = 0; x < sx; ++x)
            for (int y = 0; y < sy; ++y)
                for (int z = 0; z < sz; ++z) {
                    const int voxel[3] = { x, y, z };
                    for (int axis = 0; axis < 3; ++axis)
                        for (int positive = 0; positive < 2; ++positive) {
                            if (voxel[axis] != (positive ? size[axis] - 1 : 0))
                                continue;
                            const int ua = chartAxes[axis][positive][0], va = chartAxes[axis][positive][1];
                            Vector3 origin(x, y, z);
                            if (positive)
                                origin = origin + axes[axis];
                            const auto corner = [&](int i, int j) {
                                triangles.back().push_back(vertex(origin + axes[ua] * ((double)i / n) + axes[va] * ((double)j / n)));
                                uv.push_back(step * n * voxel[ua] + step * i);
                                uv.push_back(step * n * voxel[va] + step * j);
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
                }
    }
};

// A flat sheet of columns by rows quads, glued around in u, and in v too
// when `closed`; su and sv map units per quad.
struct Sheet {
    std::vector<Vector3> positions;
    std::vector<std::vector<size_t>> triangles;
    std::vector<std::int64_t> uv;

    Sheet(int columns, int rows, std::int64_t su, std::int64_t sv, bool closed)
    {
        const int height = closed ? rows : rows + 1;
        const auto id = [&](int i, int j) { return (size_t)((i % columns) * height + (closed ? j % rows : j)); };
        for (int i = 0; i < columns; ++i)
            for (int j = 0; j < height; ++j)
                positions.push_back(Vector3(i, j, 0)); // positions are not used
        const auto corner = [&](int i, int j) {
            triangles.back().push_back(id(i, j));
            uv.push_back(su * i);
            uv.push_back(sv * j);
        };
        for (int i = 0; i < columns; ++i)
            for (int j = 0; j < rows; ++j) {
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

QuantizationReport quantize(const char* name, const std::vector<Vector3>& positions,
    const std::vector<std::vector<size_t>>& triangles, const std::vector<std::int64_t>& uv, double unit)
{
    const SurfaceMesh mesh(positions, triangles);
    const std::vector<signed char> held(mesh.cornerCount(), 0);
    const TMeshReport traced = traceTMesh(mesh, uv, held, unit);
    expect(traced.reason == TMeshReport::Traced && traced.graph.complete, "traced");
    const QuantizationReport report = quantizeTMesh(traced.graph, true);
    std::vector<long> sorted = report.x;
    std::sort(sorted.begin(), sorted.end());
    std::printf("%s: failure %d, edges %zu, cells %zu, critical %zu, stage I steps %zu (zeros %zu), kept %zu, "
                "refused invalid %zu worse %zu, energy %.4g -> %.4g, quads ideal %.4g implied %.4g, x =",
        name, report.failure, report.edges, report.cells, report.criticalNodes, report.stageOneSteps, report.stageOneZeros,
        report.kept, report.refusedInvalid, report.refusedWorse, report.energyOne, report.energyTwo, report.idealQuads,
        report.impliedQuads);
    for (long x : sorted)
        std::printf(" %ld", x);
    std::printf("\n");
    expect(report.failure == QuantizationReport::None, "quantized");
    expect(report.stageOneZeros == 0, "C4: every edge at 1 or more after stage I");
    return report;
}

bool all(const QuantizationReport& report, std::vector<long> expected)
{
    std::vector<long> sorted = report.x;
    std::sort(sorted.begin(), sorted.end());
    std::sort(expected.begin(), expected.end());
    return sorted == expected;
}

}

int main()
{
    {
        const Blocks cube(1, 1, 1, 3, 16);
        const QuantizationReport report = quantize("cube, ideal 3", cube.positions, cube.triangles, cube.uv, 3.0 / 48);
        expect(all(report, std::vector<long>(12, 3)), "cube with ideal 3 per edge: 3 on all twelve");
    }
    {
        const Blocks box(2, 3, 5, 2, 16);
        const QuantizationReport report = quantize("box 2 x 3 x 5", box.positions, box.triangles, box.uv, 1.0 / 32);
        expect(all(report, { 2, 2, 2, 2, 3, 3, 3, 3, 5, 5, 5, 5 }), "box of 2 x 3 x 5: 2, 3 and 5");
    }
    {
        const Sheet torus(4, 4, 16, 16, true);
        const QuantizationReport report = quantize("torus 4 x 4", torus.positions, torus.triangles, torus.uv, 1.0 / 16);
        expect(all(report, { 4, 4 }), "flat torus of 4 x 4: periods 4 and 4");
    }
    {
        const Blocks cube(1, 1, 1, 3, 16);
        const QuantizationReport report = quantize("cube, ideal 0.4", cube.positions, cube.triangles, cube.uv, 0.4 / 48);
        expect(all(report, std::vector<long>(12, 1)), "cube with ideal 0.4 per edge: 1 on all twelve");
    }
    {
        const Sheet torus(4, 4, 12, 200, true);
        const QuantizationReport report = quantize("torus 0.3 x 5", torus.positions, torus.triangles, torus.uv, 0.3 / 48);
        expect(all(report, { 1, 5 }), "torus with ideal periods 0.3 and 5: 1 and 5 (M1)");
    }
    {
        const Sheet cylinder(6, 2, 80, 96, false);
        const QuantizationReport report = quantize("open cylinder 6 x 2.4", cylinder.positions, cylinder.triangles, cylinder.uv, 1.0 / 80);
        expect(all(report, { 2, 6, 6 }), "open cylinder, 6 around and 2.4 high: 6, 6 and 2");
    }
    if (failures == 0)
        std::printf("tmesh_quantize_test: all passed\n");
    return failures == 0 ? 0 : 1;
}
