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

// Symmetry's hole retry (remeshSymmetric): the half is run again only when
// the mirrored result has more boundary loops than the input.  Holes the
// input has, here two mirror images off the plane, are no reason for it.

#include <AutoRemesher/Remesh>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <string>
#include <vector>

namespace {

int failures = 0;

void check(bool ok, const std::string& what)
{
    if (!ok) {
        std::printf("FAIL: %s\n", what.c_str());
        ++failures;
    }
}

// A UV sphere, columns turned by half a column so that x = 0 cuts through
// triangles; with `holes`, the triangles within 0.5 of (+-0.6, 0, 0.8) are
// left out: two holes, mirror images of each other, off the plane.
AutoRemesher::RemeshRequest sphere(bool holes)
{
    AutoRemesher::RemeshRequest request;
    const uint32_t around = 48, rows = 24;
    std::vector<std::vector<uint32_t>> rings;
    for (uint32_t i = 0; i <= rows; ++i) {
        rings.emplace_back();
        const bool pole = 0 == i || rows == i;
        for (uint32_t j = 0; j < (pole ? 1 : around); ++j) {
            const double phi = 2.0 * M_PI * (j + 0.5) / around;
            const double theta = M_PI * i / rows;
            rings.back().push_back((uint32_t)(request.positions.size() / 3));
            request.positions.insert(request.positions.end(),
                { std::sin(theta) * std::cos(phi), std::sin(theta) * std::sin(phi), std::cos(theta) });
        }
    }
    const auto add = [&](uint32_t a, uint32_t b, uint32_t c) {
        if (holes) {
            double centroid[3] = { 0.0, 0.0, 0.0 };
            for (uint32_t v : { a, b, c })
                for (int k = 0; k < 3; ++k)
                    centroid[k] += request.positions[3 * v + k] / 3.0;
            for (double x : { 0.6, -0.6 }) {
                const double dx = centroid[0] - x, dy = centroid[1], dz = centroid[2] - 0.8;
                if (dx * dx + dy * dy + dz * dz < 0.5 * 0.5)
                    return;
            }
        }
        request.triangles.insert(request.triangles.end(), { a, b, c });
    };
    for (uint32_t i = 0; i < rows; ++i) {
        const auto& upper = rings[i];
        const auto& lower = rings[i + 1];
        for (uint32_t j = 0; j < around; ++j) {
            const uint32_t k = (j + 1) % around;
            if (1 == upper.size()) {
                add(upper[0], lower[j], lower[k]);
            } else if (1 == lower.size()) {
                add(upper[j], lower[0], upper[k]);
            } else {
                add(upper[j], lower[j], lower[k]);
                add(upper[j], lower[k], upper[k]);
            }
        }
    }
    return request;
}

void noRetry(const std::string& name, AutoRemesher::RemeshRequest request, size_t inputLoops)
{
    request.parameters.targetQuadCount = 800;
    request.parameters.symmetryAxes = 1;
    const AutoRemesher::RemeshResult result = AutoRemesher::remesh(request);
    check(AutoRemesher::RemeshStatus::Ok == result.status, name + ": status " + result.message);
    const auto& report = result.report;
    check(report.boundaryLoopCount <= inputLoops, name + ": boundary loops " + std::to_string(report.boundaryLoopCount));
    check(0 == report.symmetryHoleRetryCount, name + ": hole retries " + std::to_string(report.symmetryHoleRetryCount));
    check(0 == report.symmetryHoleRetryTargetQuadCount, name + ": retry target");
    std::printf("%s: %zu quads, %zu boundary loops, %zu hole retries\n", name.c_str(), report.quadCount,
        report.boundaryLoopCount, report.symmetryHoleRetryCount);
}

}

int main()
{
    noRetry("closed sphere", sphere(false), 0);
    noRetry("sphere with two holes", sphere(true), 2);
    if (failures)
        std::printf("%d failure(s)\n", failures);
    return failures ? 1 : 0;
}
