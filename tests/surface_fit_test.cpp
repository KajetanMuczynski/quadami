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

// Surface fit (RemeshParameters::surfaceFit, TODO 2.8).  The input is a unit
// sphere with a ridge round its equator, about a quarter of a quad wide and
// half a quad high.  Without the fit every output vertex lies on the input,
// so the flat quads cut the inside of the sphere and of the ridge; with it
// the vertices move along their normals and the quads straddle the input.
// The faces must stay the same (count, all quads, closed), no face may fold
// that did not fold before, and the input must come nearer the output: its
// 99th-percentile distance falls at each of three targets.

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
const double ridgeHeight = 0.05, ridgeWidth = 0.03;

AutoRemesher::RemeshRequest ridgedSphere(uint32_t targetQuads, bool surfaceFit)
{
    const size_t rings = 160, segments = 320;
    AutoRemesher::RemeshRequest request;
    auto add = [&](double x, double y, double z) {
        request.positions.insert(request.positions.end(), { x, y, z });
    };
    add(0, 0, 1);
    for (size_t r = 1; r < rings; ++r) {
        const double theta = pi * r / rings, z = std::cos(theta);
        const double radius = 1.0 + ridgeHeight * std::exp(-(z / ridgeWidth) * (z / ridgeWidth));
        for (size_t s = 0; s < segments; ++s) {
            const double phi = 2.0 * pi * s / segments;
            add(radius * std::sin(theta) * std::cos(phi), radius * std::sin(theta) * std::sin(phi), radius * z);
        }
    }
    add(0, 0, -1);
    const uint32_t bottom = (uint32_t)(request.positions.size() / 3 - 1);
    const auto at = [&](size_t r, size_t s) { return (uint32_t)(1 + (r - 1) * segments + s % segments); };
    auto triangle = [&](uint32_t a, uint32_t b, uint32_t c) {
        request.triangles.insert(request.triangles.end(), { a, b, c });
    };
    for (size_t s = 0; s < segments; ++s) {
        triangle(0, at(1, s), at(1, s + 1));
        triangle(at(rings - 1, s), bottom, at(rings - 1, s + 1));
    }
    for (size_t r = 1; r + 1 < rings; ++r) {
        for (size_t s = 0; s < segments; ++s) {
            triangle(at(r, s), at(r + 1, s), at(r + 1, s + 1));
            triangle(at(r, s), at(r + 1, s + 1), at(r, s + 1));
        }
    }
    request.parameters.targetQuadCount = targetQuads;
    request.parameters.surfaceFit = surfaceFit;
    return request;
}

Vector3 vertex(const std::vector<double>& positions, uint32_t i)
{
    return Vector3(positions[3 * i], positions[3 * i + 1], positions[3 * i + 2]);
}

// 99th percentile of the distance from every 7th input vertex to the output
// faces (split into fans of triangles).
double inputToOutputP99(const AutoRemesher::RemeshRequest& request, const AutoRemesher::RemeshMesh& mesh)
{
    std::vector<double> distances;
    const size_t inputVertices = request.positions.size() / 3;
    for (size_t k = 0; k < inputVertices; k += 7) {
        const Vector3 p = vertex(request.positions, (uint32_t)k);
        double best = std::numeric_limits<double>::max();
        size_t first = 0;
        for (const uint32_t size : mesh.faceSizes) {
            for (uint32_t i = 1; i + 1 < size; ++i) {
                const Vector3 q = AutoRemesher::closestPointOnTriangle(p, vertex(mesh.positions, mesh.faceIndices[first]),
                    vertex(mesh.positions, mesh.faceIndices[first + i]),
                    vertex(mesh.positions, mesh.faceIndices[first + i + 1]));
                best = std::min(best, (q - p).length());
            }
            first += size;
        }
        distances.push_back(best);
    }
    std::sort(distances.begin(), distances.end());
    return distances[(size_t)(0.99 * (distances.size() - 1))];
}

// An output far smaller than its input (one tiny patch over a large plane,
// as a collapsed part can leave): the fit must bound its samples by the
// output's faces, not ask for area / edge^2 of them (that took 11 GB on
// a multi-part mesh).
void tinyOutputOverLargeInput()
{
    std::vector<Vector3> input;
    std::vector<std::vector<size_t>> triangles;
    const size_t n = 20;
    for (size_t j = 0; j <= n; ++j)
        for (size_t i = 0; i <= n; ++i)
            input.push_back(Vector3((double)i, (double)j, 0.0));
    for (size_t j = 0; j < n; ++j)
        for (size_t i = 0; i < n; ++i) {
            const size_t a = j * (n + 1) + i;
            triangles.push_back({ a, a + 1, a + n + 2 });
            triangles.push_back({ a, a + n + 2, a + n + 1 });
        }
    const AutoRemesher::SurfaceProjector projector(&input, &triangles);
    // 3 x 3 quads of edge 1e-3 over an area of 400: 1.2e10 samples unbounded.
    std::vector<Vector3> points;
    std::vector<std::vector<size_t>> quads;
    for (size_t j = 0; j <= 3; ++j)
        for (size_t i = 0; i <= 3; ++i)
            points.push_back(Vector3(5.0 + 1e-3 * (double)i, 5.0 + 1e-3 * (double)j, 0.0));
    for (size_t j = 0; j < 3; ++j)
        for (size_t i = 0; i < 3; ++i) {
            const size_t a = j * 4 + i;
            quads.push_back({ a, a + 1, a + 5, a + 4 });
        }
    const auto result = projector.fit(&points, quads, 3);
    std::printf("tiny output: %zu samples for %zu quads\n", result.samples, quads.size());
    check(result.samples <= 200 * quads.size(), "samples bounded by the output's faces");
}

}

int main()
{
    tinyOutputOverLargeInput();
    double plainSum = 0.0, fittedSum = 0.0;
    AutoRemesher::RemeshResult fitted;
    for (const uint32_t target : { 400u, 500u, 600u }) {
        const auto plainRequest = ridgedSphere(target, false);
        const auto fittedRequest = ridgedSphere(target, true);
        const AutoRemesher::RemeshResult plain = AutoRemesher::remesh(plainRequest);
        fitted = AutoRemesher::remesh(fittedRequest);
        check(AutoRemesher::RemeshStatus::Ok == plain.status, "plain remeshes");
        check(AutoRemesher::RemeshStatus::Ok == fitted.status, "fitted remeshes");
        if (failures)
            return 1;
        check(plain.mesh.faceSizes == fitted.mesh.faceSizes && plain.mesh.faceIndices == fitted.mesh.faceIndices,
            "the fit keeps the faces");
        check(plain.mesh.positions != fitted.mesh.positions, "the fit moves vertices");
        check(0 == fitted.report.nonQuadCount, "all quads");
        check(0 == fitted.report.boundaryEdgeCount && 0 == fitted.report.nonManifoldEdgeCount, "closed and manifold");
        check(fitted.report.foldedFaceCount <= plain.report.foldedFaceCount, "no new folded faces");
        const double before = inputToOutputP99(plainRequest, plain.mesh);
        const double after = inputToOutputP99(fittedRequest, fitted.mesh);
        std::printf("target %u: p99 input->output plain %.5f, fitted %.5f (x%.2f)\n", target, before, after,
            after / before);
        check(after < before, "the input comes nearer the output");
        plainSum += before;
        fittedSum += after;
    }
    check(fittedSum < 0.9 * plainSum, "the fit brings the input at least 10 % nearer");
    check(std::string::npos != AutoRemesher::toJson(fitted).find("\"surface_fit\": true"),
        "the report names the fit");
    if (failures) {
        std::printf("%d check(s) failed\n", failures);
        return 1;
    }
    std::printf("surface fit: ok\n");
    return 0;
}
