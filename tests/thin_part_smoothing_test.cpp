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

// Thin-part quad smoothing (QuadSmoothing::ThinPart, the default since
// interface 1.24).  The input is a unit sphere with a flange round its
// equator, a fifth of a quad thick and about one quad tall, like a fin or an
// ear rim.  Laplacian smoothing pulls the flange's rim in; thin-part smoothing
// slides the vertices there along the surface instead and keeps the rim
// nearer, like tangential smoothing.  Away from the flange it is Laplacian.
// Three targets, so that one lucky layout cannot decide it.

#include <AutoRemesher/Remesh>
#include <AutoRemesher/SurfaceProjector>
#include <algorithm>
#include <cmath>
#include <cstdio>
#include <limits>
#include <string>
#include <vector>

using AutoRemesher::Vector3;

namespace {

int failures = 0;

void check(bool condition, const char* what)
{
    if (!condition) {
        std::printf("FAIL: %s\n", what);
        ++failures;
    }
}

const double pi = 3.14159265358979323846;
const double flangeHeight = 0.1, flangeThickness = 0.02;

// Surface of revolution of a profile (r, z) from the north to the south pole:
// the sphere down to the flange, out along its top, down its rim, back in
// along its bottom, the sphere again.
AutoRemesher::RemeshRequest flangedSphere(uint32_t targetQuads, AutoRemesher::QuadSmoothing smoothing)
{
    const double step = 0.008, half = 0.5 * flangeThickness;
    std::vector<std::pair<double, double>> profile;
    const double thetaTop = std::acos(half), thetaBottom = pi - thetaTop;
    const auto arc = [&](double from, double to) {
        const size_t n = std::max<size_t>(1, (size_t)std::ceil((to - from) / step));
        for (size_t k = 0; k < n; ++k) {
            const double theta = from + (to - from) * k / n;
            profile.push_back({ std::sin(theta), std::cos(theta) });
        }
    };
    const auto line = [&](double r0, double z0, double r1, double z1) {
        const double length = std::hypot(r1 - r0, z1 - z0);
        const size_t n = std::max<size_t>(1, (size_t)std::ceil(length / step));
        for (size_t k = 0; k < n; ++k)
            profile.push_back({ r0 + (r1 - r0) * k / n, z0 + (z1 - z0) * k / n });
    };
    const double r = std::sin(thetaTop), rim = 1.0 + flangeHeight;
    arc(0.0, thetaTop);
    line(r, half, rim, half);
    line(rim, half, rim, -half);
    line(rim, -half, r, -half);
    arc(thetaBottom, pi);
    // profile[0] is the north pole; the south pole is added below
    const size_t segments = 256;
    AutoRemesher::RemeshRequest request;
    auto add = [&](double x, double y, double z) {
        request.positions.insert(request.positions.end(), { x, y, z });
    };
    add(0, 0, 1);
    for (size_t i = 1; i < profile.size(); ++i) {
        for (size_t s = 0; s < segments; ++s) {
            const double phi = 2.0 * pi * s / segments;
            add(profile[i].first * std::cos(phi), profile[i].first * std::sin(phi), profile[i].second);
        }
    }
    add(0, 0, -1);
    const size_t rings = profile.size() - 1;
    const uint32_t bottom = (uint32_t)(request.positions.size() / 3 - 1);
    const auto at = [&](size_t ring, size_t s) { return (uint32_t)(1 + ring * segments + s % segments); };
    auto triangle = [&](uint32_t a, uint32_t b, uint32_t c) {
        request.triangles.insert(request.triangles.end(), { a, b, c });
    };
    for (size_t s = 0; s < segments; ++s) {
        triangle(0, at(0, s), at(0, s + 1));
        triangle(at(rings - 1, s), bottom, at(rings - 1, s + 1));
    }
    for (size_t ring = 0; ring + 1 < rings; ++ring) {
        for (size_t s = 0; s < segments; ++s) {
            triangle(at(ring, s), at(ring + 1, s), at(ring + 1, s + 1));
            triangle(at(ring, s), at(ring + 1, s + 1), at(ring, s + 1));
        }
    }
    request.parameters.targetQuadCount = targetQuads;
    request.parameters.quadSmoothing = smoothing;
    return request;
}

// Mean distance from points on the flange's rim to the output faces (split
// into fans of triangles).
double rimDistance(const AutoRemesher::RemeshMesh& mesh)
{
    const auto vertex = [&](uint32_t i) {
        return Vector3(mesh.positions[3 * i], mesh.positions[3 * i + 1], mesh.positions[3 * i + 2]);
    };
    const size_t samples = 360;
    double sum = 0.0;
    for (size_t k = 0; k < samples; ++k) {
        const double phi = 2.0 * pi * (k + 0.5) / samples;
        const Vector3 p((1.0 + flangeHeight) * std::cos(phi), (1.0 + flangeHeight) * std::sin(phi), 0.0);
        double best = std::numeric_limits<double>::max();
        size_t first = 0;
        for (const uint32_t size : mesh.faceSizes) {
            for (uint32_t i = 1; i + 1 < size; ++i) {
                const Vector3 q = AutoRemesher::closestPointOnTriangle(p, vertex(mesh.faceIndices[first]),
                    vertex(mesh.faceIndices[first + i]), vertex(mesh.faceIndices[first + i + 1]));
                best = std::min(best, (q - p).length());
            }
            first += size;
        }
        sum += best;
    }
    return sum / samples;
}

}

int main()
{
    double laplacianSum = 0.0, thinPartSum = 0.0;
    AutoRemesher::RemeshResult thinPart;
    for (const uint32_t target : { 900u, 1000u, 1100u }) {
        const AutoRemesher::RemeshResult laplacian
            = AutoRemesher::remesh(flangedSphere(target, AutoRemesher::QuadSmoothing::Laplacian));
        thinPart = AutoRemesher::remesh(flangedSphere(target, AutoRemesher::QuadSmoothing::ThinPart));
        check(AutoRemesher::RemeshStatus::Ok == laplacian.status, "laplacian remeshes");
        check(AutoRemesher::RemeshStatus::Ok == thinPart.status, "thin-part remeshes");
        if (failures)
            return 1;
        check(0 == thinPart.report.nonQuadCount, "all quads");
        check(0 == thinPart.report.boundaryEdgeCount && 0 == thinPart.report.nonManifoldEdgeCount,
            "closed and manifold");
        const double before = rimDistance(laplacian.mesh), after = rimDistance(thinPart.mesh);
        std::printf("target %u: mean rim distance laplacian %.5f, thin-part %.5f (x%.2f)\n", target, before, after,
            after / before);
        laplacianSum += before;
        thinPartSum += after;
    }
    check(thinPartSum < 0.8 * laplacianSum, "thin-part smoothing keeps the output nearer to the flange's rim");
    check(std::string::npos != AutoRemesher::toJson(thinPart).find("\"quad_smoothing\": \"thin-part\""),
        "the report names the smoothing");
    if (failures) {
        std::printf("%d check(s) failed\n", failures);
        return 1;
    }
    std::printf("thin-part smoothing: ok\n");
    return 0;
}
