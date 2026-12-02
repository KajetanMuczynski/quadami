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

// The guide report (measureGuides, GuideResult): on a quad sphere made from
// a cube, the equator is one closed edge loop, the ring along the top face's
// border stops at its four valence-3 corners, a guide that turns from the
// equator up a meridian stops at the turn, and a guide along a face diagonal
// is not followed.  remesh() fills QualityReport::guides and the JSON.

#include <AutoRemesher/GuideReport>
#include <AutoRemesher/Remesh>
#include <AutoRemesher/Vector3>
#include <cmath>
#include <cstdio>
#include <map>
#include <string>
#include <tuple>
#include <vector>

using AutoRemesher::GuideBreak;
using AutoRemesher::GuideResult;
using AutoRemesher::RemeshMesh;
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

const int N = 8;

// Cube [-N, N]^3 with N x N quads per face (lattice step 2), projected on
// the unit sphere; faces outwards.
RemeshMesh cubeSphere()
{
    RemeshMesh mesh;
    std::map<std::tuple<int, int, int>, uint32_t> index;
    const auto vertex = [&](int x, int y, int z) {
        const auto key = std::make_tuple(x, y, z);
        const auto it = index.find(key);
        if (index.end() != it)
            return it->second;
        const Vector3 p = Vector3(x, y, z).normalized();
        const uint32_t id = (uint32_t)(mesh.positions.size() / 3);
        mesh.positions.insert(mesh.positions.end(), { p.x(), p.y(), p.z() });
        index[key] = id;
        return id;
    };
    for (int axis = 0; axis < 3; ++axis) {
        for (int side = -1; side <= 1; side += 2) {
            for (int i = -N; i < N; i += 2) {
                for (int j = -N; j < N; j += 2) {
                    int corners[4][2] = { { i, j }, { i + 2, j }, { i + 2, j + 2 }, { i, j + 2 } };
                    uint32_t quad[4];
                    Vector3 points[4];
                    for (int k = 0; k < 4; ++k) {
                        int c[3];
                        c[axis] = side * N;
                        c[(axis + 1) % 3] = corners[k][0];
                        c[(axis + 2) % 3] = corners[k][1];
                        quad[k] = vertex(c[0], c[1], c[2]);
                        points[k] = Vector3(c[0], c[1], c[2]);
                    }
                    const Vector3 normal = Vector3::crossProduct(points[1] - points[0], points[2] - points[0]);
                    const bool outwards = Vector3::dotProduct(normal, points[0]) > 0.0;
                    mesh.faceSizes.push_back(4);
                    for (int k = 0; k < 4; ++k)
                        mesh.faceIndices.push_back(quad[outwards ? k : 3 - k]);
                }
            }
        }
    }
    return mesh;
}

// A guide through cube lattice points (projected on the sphere), each
// segment split in `split` straight pieces then projected: positions and
// edges, closed if `loop`.
void addGuide(const std::vector<std::tuple<int, int, int>>& corners, bool loop, std::vector<double>* positions,
    std::vector<uint32_t>* edges)
{
    const int split = 5;
    const uint32_t first = (uint32_t)(positions->size() / 3);
    const size_t segments = loop ? corners.size() : corners.size() - 1;
    for (size_t s = 0; s < segments; ++s) {
        const auto& a = corners[s];
        const auto& b = corners[(s + 1) % corners.size()];
        const Vector3 pa(std::get<0>(a), std::get<1>(a), std::get<2>(a));
        const Vector3 pb(std::get<0>(b), std::get<1>(b), std::get<2>(b));
        for (int k = 0; k < split; ++k) {
            const Vector3 p = (pa + (pb - pa) * ((double)k / split)).normalized();
            positions->insert(positions->end(), { p.x(), p.y(), p.z() });
        }
    }
    if (!loop) {
        const auto& b = corners.back();
        const Vector3 p = Vector3(std::get<0>(b), std::get<1>(b), std::get<2>(b)).normalized();
        positions->insert(positions->end(), { p.x(), p.y(), p.z() });
    }
    const uint32_t count = (uint32_t)(positions->size() / 3) - first;
    for (uint32_t k = 0; k + 1 < count; ++k)
        edges->insert(edges->end(), { first + k, first + k + 1 });
    if (loop)
        edges->insert(edges->end(), { first + count - 1, first });
}

// The cube lattice ring at height z (cube coordinates) around the z axis.
std::vector<std::tuple<int, int, int>> ring(int z)
{
    std::vector<std::tuple<int, int, int>> points;
    for (int t = -N; t < N; t += 2)
        points.emplace_back(N, t, z);
    for (int t = -N; t < N; t += 2)
        points.emplace_back(-t, N, z);
    for (int t = -N; t < N; t += 2)
        points.emplace_back(-N, -t, z);
    for (int t = -N; t < N; t += 2)
        points.emplace_back(t, -N, z);
    return points;
}

GuideResult measureOne(const RemeshMesh& mesh, const std::vector<std::tuple<int, int, int>>& corners, bool loop)
{
    std::vector<double> positions;
    std::vector<uint32_t> edges;
    addGuide(corners, loop, &positions, &edges);
    const std::vector<GuideResult> results = AutoRemesher::measureGuides(positions, edges, mesh);
    check(1 == results.size(), "one guide in, one result out");
    return results.empty() ? GuideResult() : results.front();
}

void testCubeSphere()
{
    const RemeshMesh mesh = cubeSphere();

    const GuideResult equator = measureOne(mesh, ring(0), true);
    check(equator.loop, "equator is a loop");
    check(equator.unbroken, "equator: one closed edge loop");
    check(equator.breaks.empty(), "equator: no breaks");
    check(0 == equator.poleCount, "equator: no poles");
    check(equator.followedShare > 0.99, "equator followed");

    const GuideResult top = measureOne(mesh, ring(N), true);
    check(top.loop && !top.unbroken, "top face border: broken");
    check(4 == top.breaks.size(), "top face border: broken at its 4 corners");
    for (const GuideBreak& stop : top.breaks)
        check(GuideBreak::Kind::Pole == stop.kind, "top face border: the breaks are poles");
    check(4 == top.poleCount, "top face border: 4 poles");
    check(top.followedShare > 0.95, "top face border followed (only broken)");

    // Along the equator from the -y side to the +x face's centre, then up its
    // middle to the top edge: one turn, at (N, 0, 0).
    std::vector<std::tuple<int, int, int>> bend;
    for (int t = -N; t <= 0; t += 2)
        bend.emplace_back(N, t, 0);
    for (int t = 2; t < N; t += 2)
        bend.emplace_back(N, 0, t);
    const GuideResult turn = measureOne(mesh, bend, false);
    check(!turn.loop && !turn.unbroken, "bent guide: broken");
    check(1 == turn.breaks.size(), "bent guide: one break");
    if (1 == turn.breaks.size()) {
        check(GuideBreak::Kind::Turn == turn.breaks[0].kind, "bent guide: the break is a turn");
        check(std::abs(turn.breaks[0].position[0] - 1.0) < 1e-9 && std::abs(turn.breaks[0].position[1]) < 1e-9,
            "bent guide: the turn is at the +x face's centre");
    }

    // Straight open piece of the equator: unbroken from end to end.
    std::vector<std::tuple<int, int, int>> straight;
    for (int t = -N + 2; t <= N - 2; t += 2)
        straight.emplace_back(N, t, 0);
    const GuideResult open = measureOne(mesh, straight, false);
    check(!open.loop && open.unbroken && open.breaks.empty(), "straight open guide: unbroken");

    // Diagonal of the +x face: no edges along it.
    std::vector<std::tuple<int, int, int>> diagonal;
    for (int t = -N + 2; t <= N - 2; t += 2)
        diagonal.emplace_back(N, t, t);
    const GuideResult across = measureOne(mesh, diagonal, false);
    check(!across.unbroken && across.followedShare < AutoRemesher::GuideNotFollowedShare,
        "diagonal guide: not followed");

    // Two guides at once: the equator and the meridian ring in y = 0 (which
    // crosses the top and bottom faces' centres, valence 4), each unbroken.
    std::vector<std::tuple<int, int, int>> meridian;
    for (int t = -N; t < N; t += 2)
        meridian.emplace_back(N, 0, t);
    for (int t = -N; t < N; t += 2)
        meridian.emplace_back(-t, 0, N);
    for (int t = -N; t < N; t += 2)
        meridian.emplace_back(-N, 0, -t);
    for (int t = -N; t < N; t += 2)
        meridian.emplace_back(t, 0, -N);
    std::vector<double> positions;
    std::vector<uint32_t> edges;
    addGuide(ring(0), true, &positions, &edges);
    addGuide(meridian, true, &positions, &edges);
    const std::vector<GuideResult> both = AutoRemesher::measureGuides(positions, edges, mesh);
    check(2 == both.size(), "two guides, two results");
    for (const GuideResult& guide : both)
        check(guide.loop && guide.unbroken, "equator and meridian: each one closed edge loop");
}

// remesh() measures the guides it is given and writes them to the JSON.
void testRemesh()
{
    AutoRemesher::RemeshRequest request;
    const size_t rings = 24, segments = 48;
    request.positions = { 0, 0, 1 };
    for (size_t i = 1; i < rings; ++i) {
        const double theta = M_PI * i / rings;
        for (size_t j = 0; j < segments; ++j) {
            const double phi = 2.0 * M_PI * j / segments;
            request.positions.insert(request.positions.end(),
                { std::sin(theta) * std::cos(phi), std::sin(theta) * std::sin(phi), std::cos(theta) });
        }
    }
    request.positions.insert(request.positions.end(), { 0, 0, -1 });
    const uint32_t south = (uint32_t)(request.positions.size() / 3 - 1);
    const auto at = [&](size_t i, size_t j) { return (uint32_t)(1 + (i - 1) * segments + j % segments); };
    for (size_t j = 0; j < segments; ++j) {
        request.triangles.insert(request.triangles.end(), { 0, at(1, j), at(1, j + 1) });
        for (size_t i = 1; i + 1 < rings; ++i) {
            request.triangles.insert(request.triangles.end(), { at(i, j), at(i + 1, j), at(i + 1, j + 1) });
            request.triangles.insert(request.triangles.end(), { at(i, j), at(i + 1, j + 1), at(i, j + 1) });
        }
        request.triangles.insert(request.triangles.end(), { at(rings - 1, j), south, at(rings - 1, j + 1) });
    }
    for (size_t j = 0; j < segments; ++j)
        request.guideEdges.insert(request.guideEdges.end(), { at(rings / 2, j), at(rings / 2, j + 1) });
    request.featureEdges = request.guideEdges;
    request.parameters.targetQuadCount = 600;
    const AutoRemesher::RemeshResult result = AutoRemesher::remesh(request);
    check(AutoRemesher::RemeshStatus::Ok == result.status, "remesh ok");
    check(1 == result.report.guides.size(), "remesh reports the one guide");
    if (1 == result.report.guides.size()) {
        const GuideResult& guide = result.report.guides[0];
        check(guide.loop && segments == guide.inputEdgeCount, "the guide is the equator loop");
        check(guide.followedShare > AutoRemesher::GuideNotFollowedShare, "remesh follows the equator");
        check(guide.unbroken == guide.breaks.empty(), "unbroken exactly when there are no breaks");
        std::printf("remesh equator: unbroken %d, breaks %zu, poles %zu, followed %.3f, %.1f quads long\n",
            (int)guide.unbroken, guide.breaks.size(), guide.poleCount, guide.followedShare, guide.lengthQuads);
    }
    const std::string json = AutoRemesher::toJson(result);
    check(std::string::npos != json.find("\"guides\": ["), "JSON has the guides");
    check(std::string::npos != json.find("\"followed_share\""), "JSON has followed_share");

    // Mirror symmetry remeshes a cut half: the guide is measured on the whole
    // mirrored result, against the whole input.
    AutoRemesher::RemeshRequest mirrored = request;
    mirrored.parameters.symmetryAxes = 1;
    const AutoRemesher::RemeshResult symmetric = AutoRemesher::remesh(mirrored);
    check(AutoRemesher::RemeshStatus::Ok == symmetric.status, "symmetric remesh ok");
    check(1 == symmetric.report.guides.size() && symmetric.report.guides[0].loop
            && symmetric.report.guides[0].followedShare > AutoRemesher::GuideNotFollowedShare,
        "symmetric remesh reports the whole equator");

    request.guideEdges.clear();
    const AutoRemesher::RemeshResult without = AutoRemesher::remesh(request);
    check(without.report.guides.empty(), "no guide edges, no guide report");
    check(std::string::npos == AutoRemesher::toJson(without).find("\"guides\""), "no guides key without guides");
    check(without.mesh.faceIndices == result.mesh.faceIndices && without.mesh.positions == result.mesh.positions,
        "guide edges alone do not change the output");
}

}

int main()
{
    testCubeSphere();
    testRemesh();
    if (failures)
        std::printf("%d check(s) failed\n", failures);
    else
        std::printf("guide report: all checks passed\n");
    return failures ? 1 : 0;
}
