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

// Island raise (RemeshParameters::raiseIslands, TODO G18).  A separate part
// thinner than a quad (here a leaf: a closed ellipsoid 0.6 x 0.24 x 0.02
// beside a unit sphere, at 600 quads) comes out as a flat pillow at its
// island's share of the quads.  An island of at most a quarter of the area
// that lost input is run again at more quads, and a raised result is kept
// only if it loses less.
//
// Which runs collapse differs between platforms, so the test checks what
// must hold either way: off, no island is raised; on, a kept raise covers
// more of the input by the report's own measure and by the pass's and adds
// at most a quarter of the request, and a raise that is not kept leaves the
// output as it is without the pass; the sphere (all of the main island) is
// never raised; a sphere alone comes out the same with the pass on or off;
// and the result does not depend on the run.

#include <AutoRemesher/Remesh>
#include <algorithm>
#include <cmath>
#include <cstdio>
#include <string>
#include <vector>

namespace {

int failures = 0;

void check(bool condition, const char* what)
{
    if (!condition) {
        std::printf("FAIL: %s\n", what);
        ++failures;
    }
}

// A closed ellipsoid with half-axes a, b, c centred at (cx, 0, 0), as
// `rings` rings of `segments` vertices between two poles.
void addEllipsoid(AutoRemesher::RemeshRequest* request, double cx, double a, double b, double c, size_t segments, size_t rings)
{
    const double pi = std::acos(-1.0);
    const uint32_t first = (uint32_t)(request->positions.size() / 3);
    request->positions.insert(request->positions.end(), { cx, 0.0, c });
    for (size_t i = 1; i < rings; ++i) {
        const double polar = pi * (double)i / (double)rings;
        for (size_t j = 0; j < segments; ++j) {
            const double turn = 2.0 * pi * (double)j / (double)segments;
            request->positions.insert(request->positions.end(),
                { cx + a * std::sin(polar) * std::cos(turn), b * std::sin(polar) * std::sin(turn), c * std::cos(polar) });
        }
    }
    request->positions.insert(request->positions.end(), { cx, 0.0, -c });
    const uint32_t last = (uint32_t)(request->positions.size() / 3 - 1);
    const auto ring = [&](size_t i, size_t j) { return (uint32_t)(first + 1 + (i - 1) * segments + j % segments); };
    for (size_t j = 0; j < segments; ++j)
        request->triangles.insert(request->triangles.end(), { first, ring(1, j), ring(1, j + 1) });
    for (size_t i = 1; i + 1 < rings; ++i) {
        for (size_t j = 0; j < segments; ++j) {
            request->triangles.insert(request->triangles.end(), { ring(i, j), ring(i + 1, j), ring(i + 1, j + 1) });
            request->triangles.insert(request->triangles.end(), { ring(i, j), ring(i + 1, j + 1), ring(i, j + 1) });
        }
    }
    for (size_t j = 0; j < segments; ++j)
        request->triangles.insert(request->triangles.end(), { ring(rings - 1, j), last, ring(rings - 1, j + 1) });
}

// The largest value of `key` over the island records, or `missing`.
double largestIslandValue(const AutoRemesher::RemeshResult& result, const std::string& key, double missing)
{
    double largest = missing;
    bool found = false;
    for (const auto& record : result.stageDiagnostics) {
        if (record.stage != "island")
            continue;
        for (const auto& value : record.values) {
            if (value.first == key) {
                largest = found ? std::max(largest, value.second) : value.second;
                found = true;
            }
        }
    }
    return largest;
}

bool sameMesh(const AutoRemesher::RemeshResult& a, const AutoRemesher::RemeshResult& b)
{
    return a.mesh.positions == b.mesh.positions && a.mesh.faceSizes == b.mesh.faceSizes
        && a.mesh.faceIndices == b.mesh.faceIndices;
}

}

int main()
{
    {
        AutoRemesher::RemeshRequest request;
        addEllipsoid(&request, 0.0, 1.0, 1.0, 1.0, 64, 32);
        addEllipsoid(&request, 2.0, 0.3, 0.12, 0.01, 48, 24);
        request.parameters.targetQuadCount = 600;
        const auto on = AutoRemesher::remesh(request);
        const auto again = AutoRemesher::remesh(request);
        request.parameters.raiseIslands = false;
        const auto off = AutoRemesher::remesh(request);
        const bool kept = 1 == on.report.islandRaiseKeptIslandCount;
        const double before = largestIslandValue(on, "island_raise_lost_quads", -1.0);
        const double after = largestIslandValue(on, "island_raise_lost_quads_after", -1.0);
        std::printf("sphere and leaf: raised %zu, kept %zu, added %zu quads, lost quads %.2f -> %.2f, uncovered %.5f (off) -> %.5f (on)\n",
            on.report.islandRaiseTriedIslandCount, on.report.islandRaiseKeptIslandCount, on.report.islandRaiseAddedQuads,
            before, after, off.report.uncoveredAreaShare, on.report.uncoveredAreaShare);
        check(AutoRemesher::RemeshStatus::Ok == on.status && AutoRemesher::RemeshStatus::Ok == off.status, "sphere and leaf remesh");
        check(0 == off.report.islandRaiseTriedIslandCount && 0 == off.report.islandRaiseKeptIslandCount, "off: no island is raised");
        check(0.0 == largestIslandValue(off, "island_raise", -1.0), "off: the island records say so");
        check(on.report.islandRaiseTriedIslandCount <= 1, "on: only the leaf can be raised, not the sphere");
        if (kept) {
            check(after <= 0.75 * before, "kept: the raised result loses at most 3/4 of the first");
            check(on.report.uncoveredAreaShare < off.report.uncoveredAreaShare, "kept: the report's uncovered share is lower");
            check(largestIslandValue(on, "island_raise_factor", 1.0) > 1.0, "kept: the island record names the raise");
            check((double)on.report.islandRaiseAddedQuads <= 0.25 * 600.0 + 1.0, "kept: the raise adds at most a quarter of the request");
        } else {
            check(sameMesh(on, off), "not kept: the output is the one without the pass");
        }
        check(sameMesh(on, again), "on: two runs give the same output");
    }
    {
        AutoRemesher::RemeshRequest request;
        addEllipsoid(&request, 0.0, 1.0, 1.0, 1.0, 64, 32);
        request.parameters.targetQuadCount = 600;
        const auto on = AutoRemesher::remesh(request);
        request.parameters.raiseIslands = false;
        const auto off = AutoRemesher::remesh(request);
        std::printf("sphere: raised %zu\n", on.report.islandRaiseTriedIslandCount);
        check(AutoRemesher::RemeshStatus::Ok == on.status, "sphere remeshes");
        check(0 == on.report.islandRaiseTriedIslandCount, "sphere: not raised");
        check(sameMesh(on, off), "sphere: same output with the pass on and off");
    }
    return 0 == failures ? 0 : 1;
}
