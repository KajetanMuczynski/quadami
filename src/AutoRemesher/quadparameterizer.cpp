/*
 *  Copyright (c) 2026 Jeremy HU <jeremy-at-dust3d dot org>. All rights reserved.
 *  Modifications Copyright (C) 2026 Quadami contributors, GPL-3.0-or-later (see LICENSE).
 *
 *  Permission is hereby granted, free of charge, to any person obtaining a copy
 *  of this software and associated documentation files (the "Software"), to deal
 *  in the Software without restriction, including without limitation the rights
 *  to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
 *  copies of the Software, and to permit persons to whom the Software is
 *  furnished to do so, subject to the following conditions:
 *
 *  The above copyright notice and this permission notice shall be included in all
 *  copies or substantial portions of the Software.
 *
 *  THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
 *  IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
 *  FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
 *  AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
 *  LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
 *  OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
 *  SOFTWARE.
 */
#include <AutoRemesher/ConstrainedLeastSquares>
#include <AutoRemesher/FrameField>
#include <AutoRemesher/MixedIntegerLeastSquares>
#include <AutoRemesher/Predicates>
#include <AutoRemesher/QuadParameterizer>
#include <AutoRemesher/SurfaceMesh>
#include <AutoRemesher/TMesh>
#include <AutoRemesher/TMeshQuantizer>
#include <AutoRemesher/InjectiveRounding>
#include <AutoRemesher/Untangler>

#include <algorithm>
#include <atomic>
#include <chrono>
#include <cmath>
#include <cstdlib>
#include <fstream>
#include <iostream>
#include <limits>
#include <map>
#include <memory>
#include <queue>
#include <sstream>
#include <string>
#include <tbb/blocked_range.h>
#include <tbb/parallel_for.h>

namespace AutoRemesher {
namespace {
    Vector3 unit(const Vector3& v, const Vector3& fallback)
    {
        return v.length() < 1e-12 ? fallback.normalized() : v.normalized();
    }

    int edgeQuarterTurn(const SurfaceMesh& mesh, size_t corner,
        const std::vector<Vector3>& field, const std::vector<Vector3>& normals)
    {
        const size_t opposite = mesh.oppositeCorner(corner);
        if (opposite == SurfaceMesh::npos)
            return 0;
        const size_t f = mesh.cornerFace(corner), g = mesh.cornerFace(opposite);
        if (f > g) {
            const int r = edgeQuarterTurn(mesh, opposite, field, normals);
            return (4 - r) % 4;
        }
        size_t v0 = mesh.cornerVertex(corner), v1 = mesh.cornerVertex(mesh.nextCorner(corner));
        if (v1 < v0)
            std::swap(v0, v1);
        const Vector3 e = unit(mesh.position(v1) - mesh.position(v0), Vector3(1, 0, 0));
        const Vector3 y0 = unit(Vector3::crossProduct(normals[f], e), Vector3(0, 1, 0));
        const Vector3 yg = unit(Vector3::crossProduct(normals[g], e), Vector3(0, 1, 0));
        const double a0 = std::atan2(Vector3::dotProduct(field[f], y0), Vector3::dotProduct(field[f], e));
        int best = 0;
        double bestError = 1e100;
        Vector3 candidate = field[g];
        for (int r = 0; r < 4; ++r) {
            const double ag = std::atan2(Vector3::dotProduct(candidate, yg), Vector3::dotProduct(candidate, e));
            double d = std::fabs(a0 - ag);
            while (d > M_PI)
                d = std::fabs(d - 2.0 * M_PI);
            if (d < bestError) {
                bestError = d;
                best = r;
            }
            candidate = Vector3::crossProduct(normals[g], candidate);
        }
        return best;
    }

    enum EdgeConstraint { ConstraintNone = 0,
        ConstraintU = 1,
        ConstraintV = 2 };
    // `guideDirection` (research, TODO 5.7, AUTOREMESHER_GUIDE_FIELD=smooth):
    // the guide's averaged direction at this corner, or null. The edge then
    // takes the isoline family of that direction, and none where it runs more
    // than 40 degrees off it (a stub across the guide is not a grid line).
    int edgeConstraint(const SurfaceMesh& mesh, size_t c, const std::vector<Vector3>& field,
        const std::vector<Vector3>& normals, const std::vector<char>& hardCorners, const Vector3* guideDirection = nullptr)
    {
        if (mesh.oppositeCorner(c) != SurfaceMesh::npos && !hardCorners[c])
            return ConstraintNone;
        const size_t f = mesh.cornerFace(c);
        Vector3 edge = unit(mesh.edgeVector(c), Vector3(1, 0, 0));
        if (nullptr != guideDirection) {
            const Vector3 along = unit(*guideDirection - normals[f] * Vector3::dotProduct(*guideDirection, normals[f]), edge);
            if (Vector3::dotProduct(edge, along) < std::cos(40.0 * M_PI / 180.0))
                return ConstraintNone;
            edge = along;
        }
        const Vector3 b = unit(field[f], edge);
        const Vector3 br = unit(Vector3::crossProduct(normals[f], b), Vector3(0, 1, 0));
        const bool alongB = std::acos(std::max(-1.0, std::min(1.0, std::fabs(Vector3::dotProduct(edge, b))))) < 10.0 * M_PI / 180.0;
        const bool alongBr = std::acos(std::max(-1.0, std::min(1.0, std::fabs(Vector3::dotProduct(edge, br))))) < 10.0 * M_PI / 180.0;
        if (alongB == alongBr)
            return ConstraintNone;
        return alongB ? ConstraintV : ConstraintU;
    }

    struct CoverContext {
        const SurfaceMesh& mesh;
        const std::vector<Vector3>& field;
        const std::vector<Vector3>& normals;
        const std::vector<int>& rotation;
        const std::vector<char>& seam;
        const std::vector<signed char>& cornerConstraints;
        const std::vector<double>& scalingU;
        const std::vector<double>& scalingV;
        const std::vector<double>* faceScaling;
        double scale;
        // Set in a plan: the first (continuous) solve's quad edge per face,
        // then the solve stops.
        std::vector<double>* planFaceEdges;
        // Per corner: on a user-marked hard edge (a guide), or null.
        const std::vector<char>* guideCorners;
        // Research (TODO 5.7): rows that must each come out at 1 or more
        // (cone separations found on the relaxed cover), or null.
        const std::vector<std::vector<std::pair<size_t, double>>>* coneSeparationRows = nullptr;
        // Research (TODO 5.7): a factor on each face's energy weight (the
        // stiffening of the faces around inverted ones), or null, and how
        // many times the cover was solved again for it.
        const std::vector<double>* faceStiffening = nullptr;
        size_t stiffenRound = 0;
        // Research (TODO 5.7): per corner, the uv step to the next corner the
        // energy asks for instead of the frame's (the repaired relaxed
        // cover's own steps, so that cover is the minimum), or null.
        const std::vector<Vector2>* cornerTargets = nullptr;
    };

    void initializeFieldAndNormals(const SurfaceMesh& mesh, const std::vector<Vector3>* guidance,
        std::vector<Vector3>* normals, std::vector<Vector3>* field)
    {
        const bool hasGuidance = guidance && guidance->size() == mesh.faceCount();
        normals->assign(mesh.faceCount(), Vector3());
        field->resize(mesh.faceCount());
        tbb::parallel_for(tbb::blocked_range<size_t>(0, mesh.faceCount()), [&](const tbb::blocked_range<size_t>& range) {
            for (size_t faceIndex = range.begin(); faceIndex != range.end(); ++faceIndex) {
                (*normals)[faceIndex] = unit(mesh.faceNormal(faceIndex), Vector3(0, 0, 1));
                Vector3 tangentAxis(1, 0, 0);
                if (std::fabs(Vector3::dotProduct(tangentAxis, (*normals)[faceIndex])) > .8)
                    tangentAxis = Vector3(0, 1, 0);
                Vector3 fieldDirection = hasGuidance ? (*guidance)[faceIndex] : tangentAxis;
                if (!hasGuidance)
                    fieldDirection = fieldDirection - (*normals)[faceIndex] * Vector3::dotProduct(fieldDirection, (*normals)[faceIndex]);
                (*field)[faceIndex] = unit(fieldDirection, mesh.edgeVector(3 * faceIndex));
            }
        });
    }

    void smoothCrossField(const SurfaceMesh& mesh, const std::vector<Vector3>& normals,
        const std::vector<char>& hardCorners, std::vector<Vector3>* field)
    {
        std::vector<double> alpha(2 * mesh.faceCount(), 0.0);
        std::vector<char> locked(mesh.faceCount(), 0);
        tbb::parallel_for(tbb::blocked_range<size_t>(0, mesh.faceCount()), [&](const tbb::blocked_range<size_t>& range) {
            for (size_t faceIndex = range.begin(); faceIndex != range.end(); ++faceIndex) {
                alpha[2 * faceIndex] = 1.0;
                for (size_t localCorner = 0; localCorner < 3; ++localCorner) {
                    const size_t cornerIndex = 3 * faceIndex + localCorner, oppositeCornerIndex = mesh.oppositeCorner(cornerIndex);
                    if (oppositeCornerIndex != SurfaceMesh::npos && !hardCorners[cornerIndex])
                        continue;
                    const Vector3 edge = unit(mesh.edgeVector(cornerIndex), Vector3(1, 0, 0));
                    const Vector3 fieldDirection = (*field)[faceIndex];
                    const Vector3 perpendicular = unit(Vector3::crossProduct(normals[faceIndex], fieldDirection), Vector3(0, 1, 0));
                    const double fieldAngle = std::atan2(Vector3::dotProduct(edge, perpendicular), Vector3::dotProduct(edge, fieldDirection));
                    alpha[2 * faceIndex] = std::cos(4.0 * fieldAngle);
                    alpha[2 * faceIndex + 1] = std::sin(4.0 * fieldAngle);
                    locked[faceIndex] = 1;
                }
            }
        });
        for (int iteration = 0; iteration < 40; ++iteration) {
            std::vector<double> next = alpha;
            tbb::parallel_for(tbb::blocked_range<size_t>(0, mesh.faceCount()), [&](const tbb::blocked_range<size_t>& range) {
                for (size_t f = range.begin(); f != range.end(); ++f)
                    if (!locked[f]) {
                        double x = alpha[2 * f], y = alpha[2 * f + 1];
                        const Vector3 bf = (*field)[f];
                        const Vector3 btf = unit(Vector3::crossProduct(normals[f], bf), Vector3(0, 1, 0));
                        for (size_t l = 0; l < 3; ++l) {
                            const size_t oc = mesh.oppositeCorner(3 * f + l);
                            if (oc == SurfaceMesh::npos)
                                continue;
                            const size_t g = mesh.cornerFace(oc);
                            Vector3 bg = (*field)[g];
                            bg = unit(bg - normals[f] * Vector3::dotProduct(bg, normals[f]), bf);
                            const double d = std::atan2(Vector3::dotProduct(bg, btf), Vector3::dotProduct(bg, bf));
                            const double cs = std::cos(4.0 * d), sn = std::sin(4.0 * d);
                            x += cs * alpha[2 * g] - sn * alpha[2 * g + 1];
                            y += sn * alpha[2 * g] + cs * alpha[2 * g + 1];
                        }
                        const double length = std::hypot(x, y);
                        if (length > 1e-12) {
                            next[2 * f] = x / length;
                            next[2 * f + 1] = y / length;
                        }
                    }
            });
            alpha.swap(next);
        }
        tbb::parallel_for(tbb::blocked_range<size_t>(0, mesh.faceCount()), [&](const tbb::blocked_range<size_t>& range) {
            for (size_t faceIndex = range.begin(); faceIndex != range.end(); ++faceIndex) {
                const double fieldAngle = .25 * std::atan2(alpha[2 * faceIndex + 1], alpha[2 * faceIndex]);
                const Vector3 fieldDirection = (*field)[faceIndex];
                const Vector3 perpendicular = unit(Vector3::crossProduct(normals[faceIndex], fieldDirection), Vector3(0, 1, 0));
                (*field)[faceIndex] = unit(fieldDirection * std::cos(fieldAngle) + perpendicular * std::sin(fieldAngle), fieldDirection);
            }
        });
    }

    void brushFieldAlongSpanningTree(const SurfaceMesh& mesh, const std::vector<Vector3>& normals,
        std::vector<Vector3>* field)
    {
        std::vector<char> seen(mesh.faceCount(), 0);
        if (mesh.faceCount() != 0) {
            std::queue<size_t> q;
            q.push(0);
            seen[0] = 1;
            while (!q.empty()) {
                size_t f = q.front();
                q.pop();
                for (size_t l = 0; l < 3; ++l) {
                    size_t c = 3 * f + l, oc = mesh.oppositeCorner(c);
                    if (oc == SurfaceMesh::npos)
                        continue;
                    size_t g = mesh.cornerFace(oc);
                    if (!seen[g]) {
                        int turns = edgeQuarterTurn(mesh, c, *field, normals);
                        Vector3 brushed = (*field)[g];
                        for (int k = 0; k < turns; ++k)
                            brushed = Vector3::crossProduct(normals[g], brushed);
                        (*field)[g] = unit(brushed, mesh.edgeVector(3 * g));
                        seen[g] = 1;
                        q.push(g);
                    }
                }
            }
        }
    }

    std::vector<int> computeCornerRotations(const SurfaceMesh& mesh,
        const std::vector<Vector3>& field, const std::vector<Vector3>& normals)
    {
        const size_t corners = mesh.cornerCount();
        std::vector<int> rotation(corners, 0);
        for (size_t c = 0; c < corners; ++c) {
            const size_t oc = mesh.oppositeCorner(c);
            if (oc == SurfaceMesh::npos)
                continue;
            rotation[c] = edgeQuarterTurn(mesh, c, field, normals);
        }
        return rotation;
    }

    // Smallest cone angle, in quarter turns, the cover is given: valence 2.
    // Valence 0 and 1 fold the whole map; raising valence 2 as well moved
    // cones at many hard-surface vertices and cost validity (corpus A/B).
    const int minimumConeQuarters = 2;

    // Rounding each edge's field turn to its nearest quarter turns can give
    // a vertex a cone angle below minimumConeQuarters: the needle tip of a
    // thin blade, where the field asks for a valence-0 or -1 cone. The cover
    // cannot follow either and folds over the whole island instead of only
    // near the tip (Kajetan's sword, 2026-10-21).
    // Round edges at such a vertex to their next quarter turn instead, each
    // adding pi / 2 to its angle and taking it from the neighbour across the
    // edge (a cone moves off the tip), until the vertex reaches the minimum.
    // Prefers edges that are not hard and whose turn is closest to rounding
    // that way; never takes a neighbour below the minimum. Marks the
    // re-rounded corners, which no longer follow the field, in `rerounded`.
    // Returns the number of re-rounded edges.
    size_t raiseSmallConeAngles(const SurfaceMesh& mesh, const std::vector<Vector3>& field,
        const std::vector<Vector3>& normals, const std::vector<signed char>& cornerConstraints,
        std::vector<int>* rotation, std::vector<char>* rerounded)
    {
        const double quarter = .5 * M_PI;
        const auto edgeAngle = [&](size_t face, const Vector3& edge) {
            const Vector3 u = field[face], v = Vector3::crossProduct(normals[face], u);
            return std::atan2(Vector3::dotProduct(edge, v), Vector3::dotProduct(edge, u));
        };
        // The field's turn across the edge net of the rotation's quarter
        // turns: within pi / 4 of 0 where the rotation is the nearest one.
        const auto residual = [&](size_t c) {
            const Vector3 edge = mesh.edgeVector(c);
            double turn = edgeAngle(mesh.cornerFace(c), edge) - edgeAngle(mesh.cornerFace(mesh.oppositeCorner(c)), edge)
                + quarter * (*rotation)[c];
            return std::remainder(turn, 2.0 * M_PI);
        };
        rerounded->assign(mesh.cornerCount(), 0);
        size_t count = 0;
        for (size_t vertex = 0; vertex < mesh.vertexCount(); ++vertex) {
            int quarters = minimumConeQuarters;
            if (!FrameField::coneQuarters(mesh, vertex, residual, &quarters))
                continue;
            while (quarters < minimumConeQuarters) {
                size_t best = SurfaceMesh::npos;
                bool bestHard = true;
                double bestCost = 0.0;
                for (const size_t c : mesh.cornersAroundVertex(vertex)) {
                    const size_t opposite = mesh.oppositeCorner(c);
                    if ((*rerounded)[c])
                        continue;
                    int neighbourQuarters = minimumConeQuarters + 1;
                    if (FrameField::coneQuarters(mesh, mesh.cornerVertex(opposite), residual, &neighbourQuarters)
                        && neighbourQuarters <= minimumConeQuarters)
                        continue;
                    const bool hard = ConstraintNone != cornerConstraints[c] || ConstraintNone != cornerConstraints[opposite];
                    const double cost = std::fabs(residual(c) + quarter);
                    if (best == SurfaceMesh::npos || (bestHard && !hard) || (bestHard == hard && cost < bestCost)) {
                        best = c;
                        bestHard = hard;
                        bestCost = cost;
                    }
                }
                if (best == SurfaceMesh::npos)
                    break;
                const size_t opposite = mesh.oppositeCorner(best);
                (*rotation)[best] = ((*rotation)[best] + 1) % 4;
                (*rotation)[opposite] = (4 - (*rotation)[best]) % 4;
                (*rerounded)[best] = (*rerounded)[opposite] = 1;
                ++count;
                ++quarters;
            }
        }
        return count;
    }

    // Makes the matchings follow the guides (TODO 5.7, research): at a
    // vertex on two guide edges the grid line that comes in along one must
    // leave along the other, on both sides, or the vertex is a cone on the
    // guide or the guide turns a corner of the grid there, and the edge
    // loop on it ends. Rounding each edge's field turn on its own does not
    // see that: where a guide turns by more than about 45 degrees within one
    // edge of T (the ends of a mouth, a ring of a few edges), the turns of
    // the fan's edges round to a quarter turn too few or too many.
    //
    // Per side of such a vertex: the faces from the one at the first guide
    // edge to the one at the second are joined by the fan's inner edges,
    // whose rotations must sum to the quarter turns between the guide's
    // direction in the two faces' frames. Where they do not, one inner edge
    // is re-rounded by the difference, which moves the cone from the guide
    // vertex to that edge's other end, a vertex off the guides: the edge
    // whose field turn is closest to rounding that way. A side of one face
    // (an ear, two guide edges on one triangle) has no inner edge and is
    // counted in `stuck`, like one whose inner edges all end on guides.
    // Marks the re-rounded corners in `rerounded` (sized by the caller).
    // Returns the number of re-rounded edges.
    // `guideDirections` (smoothedGuideDirections, empty when off): the guide's
    // direction read in place of each guide edge's own.
    size_t followGuides(const SurfaceMesh& mesh, const std::vector<Vector3>& field,
        const std::vector<Vector3>& normals, const std::vector<char>& guide, const std::vector<Vector3>& guideDirections,
        std::vector<int>* rotation, std::vector<char>* rerounded, size_t* guideVertices, size_t* stuck)
    {
        const auto along = [&](size_t corner) {
            return !guideDirections.empty() && guideDirections[corner].lengthSquared() > 0.0 ? guideDirections[corner] : mesh.edgeVector(corner);
        };
        const double quarter = .5 * M_PI;
        const size_t none = SurfaceMesh::npos;
        const auto edgeAngle = [&](size_t face, const Vector3& edge) {
            const Vector3 u = field[face], v = Vector3::crossProduct(normals[face], u);
            return std::atan2(Vector3::dotProduct(edge, v), Vector3::dotProduct(edge, u));
        };
        const auto residual = [&](size_t c) {
            const Vector3 edge = mesh.edgeVector(c);
            const double turn = edgeAngle(mesh.cornerFace(c), edge) - edgeAngle(mesh.cornerFace(mesh.oppositeCorner(c)), edge)
                + quarter * (*rotation)[c];
            return std::remainder(turn, 2.0 * M_PI);
        };
        // The frame axis of `face` nearest to `direction`: 0 u, 1 v, 2 -u, 3 -v.
        const auto axis = [&](size_t face, const Vector3& direction) {
            return (int)(std::lround(edgeAngle(face, direction) / quarter) % 4 + 4) % 4;
        };
        std::vector<unsigned char> guideDegree(mesh.vertexCount(), 0);
        for (size_t c = 0; c < mesh.cornerCount(); ++c)
            if (guide[c] && guideDegree[mesh.cornerVertex(c)] < 255)
                ++guideDegree[mesh.cornerVertex(c)];
        *guideVertices = 0;
        *stuck = 0;
        size_t count = 0;
        for (size_t vertex = 0; vertex < mesh.vertexCount(); ++vertex) {
            if (2 != guideDegree[vertex])
                continue;
            const auto& fan = mesh.cornersAroundVertex(vertex);
            size_t ends[2] = { none, none };
            bool boundary = false;
            for (const size_t c : fan) {
                boundary = boundary || none == mesh.oppositeCorner(c);
                if (guide[c])
                    ends[none == ends[0] ? 0 : 1] = c;
            }
            if (boundary || none == ends[1])
                continue;
            ++*guideVertices;
            for (size_t side = 0; side < 2; ++side) {
                const size_t first = ends[side], last = ends[1 - side];
                // The corners of this side's faces, from the face across
                // the first guide edge to the face at the second.
                std::vector<size_t> corners;
                size_t c = mesh.nextCorner(mesh.oppositeCorner(first));
                for (size_t step = 0; step <= fan.size(); ++step) {
                    corners.push_back(c);
                    if (c == last)
                        break;
                    c = mesh.nextCorner(mesh.oppositeCorner(c));
                }
                if (corners.back() != last)
                    continue;
                // The guide's direction through the vertex, in the frames of
                // the side's first and last face.
                const int in = axis(mesh.cornerFace(corners.front()), -along(first));
                const int out = axis(mesh.cornerFace(last), along(last));
                int sum = 0;
                for (size_t i = 0; i + 1 < corners.size(); ++i)
                    sum += (*rotation)[corners[i]];
                // A chart direction of axis k in a face is axis k - r in the
                // face before it (quarterTurn[r] turns by -r quarter turns).
                const int difference = ((out - in - sum) % 4 + 4) % 4;
                if (0 == difference)
                    continue;
                const int change = 3 == difference ? -1 : difference;
                size_t best = none;
                double bestCost = 0.0;
                for (size_t i = 0; i + 1 < corners.size(); ++i) {
                    const size_t inner = corners[i];
                    if ((*rerounded)[inner] || 0 != guideDegree[mesh.cornerVertex(mesh.nextCorner(inner))])
                        continue;
                    const double cost = std::fabs(residual(inner) + quarter * change);
                    if (none == best || cost < bestCost) {
                        best = inner;
                        bestCost = cost;
                    }
                }
                if (none == best) {
                    ++*stuck;
                    continue;
                }
                const size_t opposite = mesh.oppositeCorner(best);
                (*rotation)[best] = (((*rotation)[best] + change) % 4 + 4) % 4;
                (*rotation)[opposite] = (4 - (*rotation)[best]) % 4;
                (*rerounded)[best] = (*rerounded)[opposite] = 1;
                ++count;
                if (nullptr != std::getenv("AUTOREMESHER_GUIDE_SEPARATION_DEBUG")) {
                    const Vector3& p = mesh.position(vertex);
                    std::cerr << "guide follow: turned " << change << " cost " << bestCost << " at " << p.x() << " " << p.y() << " " << p.z() << std::endl;
                }
            }
        }
        return count;
    }

    // `guideDirections`: smoothedGuideDirections, empty when off.
    std::vector<signed char> computeCornerConstraints(const SurfaceMesh& mesh,
        const std::vector<Vector3>& field, const std::vector<Vector3>& normals, const std::vector<char>& hardCorners,
        const std::vector<Vector3>& guideDirections)
    {
        const size_t corners = mesh.cornerCount();
        std::vector<signed char> cornerConstraints(corners, ConstraintNone);
        tbb::parallel_for(tbb::blocked_range<size_t>(0, corners), [&](const tbb::blocked_range<size_t>& range) {
            for (size_t c = range.begin(); c != range.end(); ++c) {
                const bool smoothed = !guideDirections.empty() && guideDirections[c].lengthSquared() > 0.0;
                cornerConstraints[c] = static_cast<signed char>(edgeConstraint(mesh, c, field, normals, hardCorners,
                    smoothed ? &guideDirections[c] : nullptr));
            }
        });
        if (const char* release = std::getenv("AUTOREMESHER_RELEASE_WEDGES")) {
            // Research (TODO 5.7): two held edges (hard edges or border)
            // that meet under `release` degrees, measured over the faces
            // between them, are too close in direction to be two different
            // map directions, so they come out on one isoline and the
            // surface between them has nowhere to go. This lets both go
            // from the tip outwards, far enough for about a cell and a
            // half between them (AUTOREMESHER_RELEASE_WEDGE_REACH scales it).
            const double limit = std::atof(release) * M_PI / 180.0;
            const char* reachText = std::getenv("AUTOREMESHER_RELEASE_WEDGE_REACH");
            const double reach = nullptr != reachText && std::atof(reachText) > 0.0 ? std::atof(reachText) : 1.14;
            const size_t none = SurfaceMesh::npos;
            const auto held = [&](size_t c) {
                const size_t opposite = mesh.oppositeCorner(c);
                return ConstraintNone != cornerConstraints[c] || (none != opposite && ConstraintNone != cornerConstraints[opposite]);
            };
            // The half-edge from a to b, or the one from b to a at a border.
            const auto halfEdge = [&](size_t a, size_t b) {
                for (const size_t c : mesh.cornersAroundVertex(a))
                    if (mesh.cornerVertex(c) == a && mesh.cornerVertex(mesh.nextCorner(c)) == b)
                        return c;
                for (const size_t c : mesh.cornersAroundVertex(b))
                    if (mesh.cornerVertex(c) == b && mesh.cornerVertex(mesh.nextCorner(c)) == a)
                        return c;
                return none;
            };
            const auto heldNeighbours = [&](size_t v) {
                std::vector<size_t> neighbours;
                for (const size_t c : mesh.cornersAroundVertex(v)) {
                    if (mesh.cornerVertex(c) != v)
                        continue;
                    if (held(c))
                        neighbours.push_back(mesh.cornerVertex(mesh.nextCorner(c)));
                    const size_t before = mesh.previousCorner(c);
                    if (none == mesh.oppositeCorner(before) && held(before))
                        neighbours.push_back(mesh.cornerVertex(before));
                }
                return neighbours;
            };
            std::vector<size_t> toRelease;
            // (arm's first vertex after the tip is not needed for the
            // control: only how many edges each arm was given.)
            std::vector<size_t> armSteps;
            size_t wedges = 0;
            for (size_t v = 0; v < mesh.vertexCount(); ++v) {
                const auto& fan = mesh.cornersAroundVertex(v);
                for (const size_t first : fan) {
                    if (mesh.cornerVertex(first) != v || !held(first))
                        continue;
                    double angle = 0.0;
                    size_t c = first;
                    for (size_t step = 0; step < fan.size() && none != c; ++step) {
                        const size_t before = mesh.previousCorner(c);
                        const Vector3 a = unit(mesh.edgeVector(c), Vector3(1, 0, 0));
                        const Vector3 b = unit(-1.0 * mesh.edgeVector(before), Vector3(1, 0, 0));
                        angle += std::acos(std::max(-1.0, std::min(1.0, Vector3::dotProduct(a, b))));
                        if (angle >= limit)
                            break;
                        if (held(before)) {
                            ++wedges;
                            const size_t steps = (size_t)std::ceil(reach / std::max(1e-3, std::sin(.5 * angle)));
                            const size_t arms[2] = { mesh.cornerVertex(mesh.nextCorner(first)), mesh.cornerVertex(before) };
                            for (const size_t arm : arms) {
                                size_t from = v, at = arm;
                                armSteps.push_back(steps);
                                for (size_t k = 0; k < steps; ++k) {
                                    toRelease.push_back(halfEdge(from, at));
                                    const std::vector<size_t> next = heldNeighbours(at);
                                    if (2 != next.size())
                                        break;
                                    const size_t onward = next[0] == from ? next[1] : next[0];
                                    from = at;
                                    at = onward;
                                }
                            }
                            break;
                        }
                        c = mesh.oppositeCorner(before);
                    }
                }
            }
            if (nullptr != std::getenv("AUTOREMESHER_RELEASE_WEDGES_CONTROL")) {
                // The control: as many stretches of the same lengths, on
                // held lines somewhere else (never on an edge the wedges
                // would release).
                std::vector<char> atWedge(corners, 0);
                for (const size_t c : toRelease)
                    if (none != c) {
                        atWedge[c] = 1;
                        if (none != mesh.oppositeCorner(c))
                            atWedge[mesh.oppositeCorner(c)] = 1;
                    }
                std::vector<size_t> starts;
                for (size_t c = 0; c < corners; ++c)
                    if (held(c) && !atWedge[c] && (none == mesh.oppositeCorner(c) || c < mesh.oppositeCorner(c)))
                        starts.push_back(c);
                toRelease.clear();
                for (size_t arm = 0; arm < armSteps.size() && !starts.empty(); ++arm) {
                    const size_t start = starts[(size_t)((arm + 1) * 2654435761ull % starts.size())];
                    size_t from = mesh.cornerVertex(start), at = mesh.cornerVertex(mesh.nextCorner(start));
                    for (size_t k = 0; k < armSteps[arm]; ++k) {
                        const size_t c = halfEdge(from, at);
                        if (none == c || atWedge[c])
                            break;
                        toRelease.push_back(c);
                        const std::vector<size_t> next = heldNeighbours(at);
                        if (2 != next.size())
                            break;
                        const size_t onward = next[0] == from ? next[1] : next[0];
                        from = at;
                        at = onward;
                    }
                }
            }
            size_t released = 0;
            for (const size_t c : toRelease) {
                if (none == c)
                    continue;
                const size_t opposite = mesh.oppositeCorner(c);
                released += held(c);
                cornerConstraints[c] = ConstraintNone;
                if (none != opposite)
                    cornerConstraints[opposite] = ConstraintNone;
            }
            if (nullptr != std::getenv("AUTOREMESHER_RELEASE_WEDGES_DEBUG"))
                std::cerr << "release wedges: " << wedges << " wedges, " << released << " edges released" << std::endl;
        }
        return cornerConstraints;
    }

    // Corners (half edges) of T's hard edges that lie near a feature corner
    // narrower than 45 degrees: both ends within quadEdgeLength / sin(angle)
    // of its vertex, where the two edges are one quad edge apart (angles
    // under 30 degrees count as 30).  The field
    // meets the two edges of such a sector with the same isoline family (the
    // sector rule's round(2 angle / pi) is 0, a quad corner needs 1), so
    // isolines on both pinch the sector to a point and fold the map: on the
    // 30 degree wedge 412 of 4488 triangles of T flipped once the remesh kept
    // its creases (TODO 2.5).  These edges keep their field lock but get no
    // isoline constraint.
    //
    // `borders` (research, TODO 5.7): a border edge counts as an edge of the
    // sector too, so a sector between two border edges, or between a border
    // edge and a hard one, is found and its border edges are let go as well.
    //
    // `skip` (track acute-filter): sectors whose first hard corner is marked
    // there were given a quarter turn (quarterAcuteSectors) and make no apex.
    std::vector<char> acuteSectorCorners(const SurfaceMesh& mesh, const std::vector<char>& hardCorners,
        double quadEdgeLength, bool borders = false, const std::vector<char>* skip = nullptr)
    {
        constexpr double maximumAcuteAngle = 0.25 * M_PI;
        constexpr double minimumReachAngle = M_PI / 6.0;
        std::vector<char> acute(mesh.cornerCount(), 0);
        const auto cornerAngle = [&](size_t c) {
            const Vector3& p = mesh.position(mesh.cornerVertex(c));
            const Vector3 a = mesh.position(mesh.cornerVertex(mesh.nextCorner(c))) - p;
            const Vector3 b = mesh.position(mesh.cornerVertex(mesh.previousCorner(c))) - p;
            const double lengths = a.length() * b.length();
            if (lengths <= 0.0)
                return 0.0;
            return std::acos(std::max(-1.0, std::min(1.0, Vector3::dotProduct(a, b) / lengths)));
        };
        // Apex vertex and reach of each acute sector: walk from a hard edge
        // around its start vertex, face by face, to the next hard edge.
        std::vector<std::pair<size_t, double>> apexes;
        for (size_t c0 = 0; c0 < mesh.cornerCount(); ++c0) {
            if (borders ? !(hardCorners[c0] || mesh.isBoundaryCorner(c0)) : (!hardCorners[c0] || mesh.isBoundaryCorner(c0)))
                continue;
            double angle = 0.0;
            size_t c = c0;
            bool closed = false;
            for (size_t steps = 0; steps < mesh.cornerCount(); ++steps) {
                angle += cornerAngle(c);
                if (angle >= maximumAcuteAngle)
                    break;
                const size_t next = mesh.oppositeCorner(mesh.previousCorner(c));
                if (SurfaceMesh::npos == next) {
                    closed = borders;
                    break;
                }
                if (hardCorners[next]) {
                    closed = true;
                    break;
                }
                c = next;
            }
            // A sliver sector would reach far: no further than at 30 degrees.
            if (closed && !(nullptr != skip && (*skip)[c0]))
                apexes.emplace_back(mesh.cornerVertex(c0), quadEdgeLength / std::sin(std::max(angle, minimumReachAngle)));
        }
        if (apexes.empty())
            return acute;
        for (size_t c = 0; c < mesh.cornerCount(); ++c) {
            if (!(hardCorners[c] || (borders && mesh.isBoundaryCorner(c))))
                continue;
            const Vector3& a = mesh.position(mesh.cornerVertex(c));
            const Vector3& b = mesh.position(mesh.cornerVertex(mesh.nextCorner(c)));
            for (const auto& apex : apexes) {
                const Vector3& p = mesh.position(apex.first);
                if ((a - p).length() <= apex.second && (b - p).length() <= apex.second) {
                    acute[c] = 1;
                    break;
                }
            }
        }
        return acute;
    }

    // Track acute-filter (research, docs/research/tracks/acute-filter.md, rule
    // acute-filter-1; --experiment acute_filter=quarter). An acute sector (the
    // walk of acuteSectorCorners, without borders) of at least 15 degrees gets
    // the quarter-turn count of a 90 degree sector: where its count differs,
    // one inner edge of the sector's fan is re-rounded by the difference (the
    // one whose field turn is closest to rounding that way, not re-rounded yet,
    // far end on no hard edge), which moves a cone from the apex to that far
    // end. Returns, per corner, 1 at the first hard corner of each sector that
    // now has the count (those sectors make no apex for the reach test).
    std::vector<char> quarterAcuteSectors(const SurfaceMesh& mesh, const std::vector<Vector3>& field,
        const std::vector<Vector3>& normals, const std::vector<char>& hardCorners, std::vector<int>* rotation,
        std::vector<char>* rerounded, DiagnosticRecord* record)
    {
        constexpr double maximumAcuteAngle = 0.25 * M_PI;
        constexpr double minimumAngle = M_PI / 12.0;
        const double quarter = .5 * M_PI;
        const size_t none = SurfaceMesh::npos;
        const size_t corners = mesh.cornerCount();
        // Read on the cube's right-angle sectors (AUTOREMESHER_ACUTE_DEBUG,
        // 14 of 14 print 1), before any result of the arm.
        constexpr int targetCount = 1;
        const bool debug = nullptr != std::getenv("AUTOREMESHER_ACUTE_DEBUG");
        const auto cornerAngle = [&](size_t c) {
            const Vector3& p = mesh.position(mesh.cornerVertex(c));
            const Vector3 a = mesh.position(mesh.cornerVertex(mesh.nextCorner(c))) - p;
            const Vector3 b = mesh.position(mesh.cornerVertex(mesh.previousCorner(c))) - p;
            const double lengths = a.length() * b.length();
            if (lengths <= 0.0)
                return 0.0;
            return std::acos(std::max(-1.0, std::min(1.0, Vector3::dotProduct(a, b) / lengths)));
        };
        const auto edgeAngle = [&](size_t face, const Vector3& edge) {
            const Vector3 u = field[face], v = Vector3::crossProduct(normals[face], u);
            return std::atan2(Vector3::dotProduct(edge, v), Vector3::dotProduct(edge, u));
        };
        const auto residual = [&](size_t c) {
            const Vector3 edge = mesh.edgeVector(c);
            const double turn = edgeAngle(mesh.cornerFace(c), edge) - edgeAngle(mesh.cornerFace(mesh.oppositeCorner(c)), edge)
                + quarter * (*rotation)[c];
            return std::remainder(turn, 2.0 * M_PI);
        };
        const auto axis = [&](size_t face, const Vector3& direction) {
            return (int)(std::lround(edgeAngle(face, direction) / quarter) % 4 + 4) % 4;
        };
        std::vector<char> onHard(mesh.vertexCount(), 0);
        for (size_t c = 0; c < corners; ++c)
            if (hardCorners[c]) {
                onHard[mesh.cornerVertex(c)] = 1;
                onHard[mesh.cornerVertex(mesh.nextCorner(c))] = 1;
            }
        std::vector<char> fixed(corners, 0);
        size_t sectors = 0, alreadyQuarter = 0, turned = 0, under = 0, noInner = 0, noAllowed = 0;
        for (size_t c0 = 0; c0 < corners; ++c0) {
            if (!hardCorners[c0] || mesh.isBoundaryCorner(c0))
                continue;
            // The same walk as acuteSectorCorners: faces of c0 .. c, closed
            // by the hard edge of previousCorner(c).
            std::vector<size_t> walk;
            double angle = 0.0;
            size_t c = c0;
            bool closed = false;
            for (size_t steps = 0; steps < corners; ++steps) {
                angle += cornerAngle(c);
                walk.push_back(c);
                const size_t next = mesh.oppositeCorner(mesh.previousCorner(c));
                if (debug && angle >= maximumAcuteAngle && angle > 0.44 * M_PI && angle < 0.56 * M_PI && none != next && hardCorners[next]) {
                    // Right-angle sectors (cube corners): print their count, the
                    // way the target count was read (plan, section 1).
                    int sum = 0;
                    for (size_t i = 0; i + 1 < walk.size(); ++i)
                        sum += (*rotation)[mesh.previousCorner(walk[i])];
                    const int in = axis(mesh.cornerFace(c0), mesh.edgeVector(c0));
                    const int out = axis(mesh.cornerFace(c), -mesh.edgeVector(mesh.previousCorner(c)));
                    std::cerr << "acute filter: right sector count " << ((out - in - sum) % 4 + 4) % 4 << std::endl;
                }
                if (angle >= maximumAcuteAngle)
                    break;
                if (none == next)
                    break;
                if (hardCorners[next]) {
                    closed = true;
                    break;
                }
                c = next;
            }
            if (!closed || angle >= maximumAcuteAngle)
                continue;
            ++sectors;
            if (angle < minimumAngle) {
                ++under;
                continue;
            }
            int sum = 0;
            for (size_t i = 0; i + 1 < walk.size(); ++i)
                sum += (*rotation)[mesh.previousCorner(walk[i])];
            const int in = axis(mesh.cornerFace(c0), mesh.edgeVector(c0));
            const int out = axis(mesh.cornerFace(c), -mesh.edgeVector(mesh.previousCorner(c)));
            const int count = ((out - in - sum) % 4 + 4) % 4;
            const int difference = ((targetCount - count) % 4 + 4) % 4;
            if (0 == difference) {
                ++alreadyQuarter;
                fixed[c0] = 1;
                continue;
            }
            if (walk.size() < 2) {
                ++noInner;
                continue;
            }
            const int change = 3 == difference ? -1 : difference;
            size_t best = none;
            double bestCost = 0.0;
            for (size_t i = 0; i + 1 < walk.size(); ++i) {
                const size_t inner = mesh.previousCorner(walk[i]);
                if ((*rerounded)[inner] || onHard[mesh.cornerVertex(inner)])
                    continue;
                const double cost = std::fabs(residual(inner) + quarter * change);
                if (none == best || cost < bestCost) {
                    best = inner;
                    bestCost = cost;
                }
            }
            if (none == best) {
                ++noAllowed;
                continue;
            }
            const size_t opposite = mesh.oppositeCorner(best);
            (*rotation)[best] = (((*rotation)[best] + change) % 4 + 4) % 4;
            (*rotation)[opposite] = (4 - (*rotation)[best]) % 4;
            (*rerounded)[best] = (*rerounded)[opposite] = 1;
            fixed[c0] = 1;
            ++turned;
            if (debug)
                std::cerr << "acute filter: sector " << angle * 180.0 / M_PI << " deg, count " << count << ", turned "
                          << change << ", cost " << bestCost << std::endl;
        }
        record->set("sectors", (double)sectors);
        record->set("already_quarter", (double)alreadyQuarter);
        record->set("turned", (double)turned);
        record->set("under_15_deg", (double)under);
        record->set("no_inner_edge", (double)noInner);
        record->set("no_allowed_edge", (double)noAllowed);
        return fixed;
    }

    // What became of T's hard edges (`hardCorners`, the FeatureEdgeSet): an isoline
    // constraint, none because the field is more than 10 deg off the edge, none
    // because the edge was re-rounded, or none because it lies at an acute corner
    // (acuteSectorCorners). Lengths relative to T's mean edge (`features` diagnostics,
    // research/crease-preservation-2026-10-26.md).
    DiagnosticRecord creaseConstraintRecord(const SurfaceMesh& mesh, const std::vector<char>& hardCorners,
        const std::vector<signed char>& cornerConstraints, const std::vector<char>& rerounded,
        const std::vector<char>& acute, const char* stage = "crease_constraints")
    {
        double hard = 0.0, constrained = 0.0, misaligned = 0.0, droppedRerounded = 0.0, droppedAcute = 0.0;
        size_t hardEdges = 0;
        for (size_t c = 0; c < mesh.cornerCount(); ++c) {
            const size_t opposite = mesh.oppositeCorner(c);
            if (opposite == SurfaceMesh::npos || opposite < c || !hardCorners[c])
                continue;
            const double length = mesh.edgeVector(c).length();
            ++hardEdges;
            hard += length;
            if (acute[c] || acute[opposite])
                droppedAcute += length;
            else if (cornerConstraints[c] == ConstraintNone && cornerConstraints[opposite] == ConstraintNone)
                misaligned += length;
            else if (rerounded[c] || rerounded[opposite])
                droppedRerounded += length;
            else
                constrained += length;
        }
        const double edge = mesh.averageEdgeLength() > 0.0 ? mesh.averageEdgeLength() : 1.0;
        DiagnosticRecord record(stage);
        record.set("hard_edges", (double)hardEdges);
        record.set("hard_rel_edge", hard / edge);
        record.set("constrained_rel_edge", constrained / edge);
        record.set("misaligned_rel_edge", misaligned / edge);
        record.set("rerounded_rel_edge", droppedRerounded / edge);
        record.set("acute_rel_edge", droppedAcute / edge);
        return record;
    }

    void applyDirectionalSwaps(const SurfaceMesh& mesh, const std::vector<Vector3>& fieldBeforeBrush,
        const std::vector<Vector3>& field, const std::vector<Vector3>& normals,
        std::vector<double>* scalingU, std::vector<double>* scalingV)
    {
        size_t directionalSwaps = 0;
        for (size_t f = 0; f < mesh.faceCount(); ++f) {
            const Vector3 before = unit(fieldBeforeBrush[f], field[f]);
            const Vector3 after = unit(field[f], before);
            const Vector3 perpendicular = unit(Vector3::crossProduct(normals[f], after), before);
            if (std::fabs(Vector3::dotProduct(before, after)) < std::fabs(Vector3::dotProduct(before, perpendicular)))
                std::swap((*scalingU)[f], (*scalingV)[f]), ++directionalSwaps;
        }
    }

    const double quarterTurn[4][2][2] = {
        { { 1, 0 }, { 0, 1 } },
        { { 0, 1 }, { -1, 0 } },
        { { -1, 0 }, { 0, -1 } },
        { { 0, -1 }, { 1, 0 } }
    };

    void applyCurlCorrection(const SurfaceMesh& mesh, const std::vector<Vector3>& normals,
        const std::vector<int>& rotation, const std::vector<signed char>& cornerConstraints,
        const std::vector<double>* faceScaling, double scale, double regularization,
        std::vector<double>* scalingU, std::vector<double>* scalingV,
        std::vector<Vector3>* field, DiagnosticRecord* diagnostics)
    {
        const size_t faceCount = mesh.faceCount();
        const bool hasFaceScaling = faceScaling && faceScaling->size() == faceCount;
        std::vector<double> su(faceCount), sv(faceCount);
        std::vector<Vector3> perpendicular(faceCount);
        for (size_t f = 0; f < faceCount; ++f) {
            const double faceScale = hasFaceScaling ? std::max(1e-12, (*faceScaling)[f]) : 1.0;
            su[f] = scale * faceScale * std::max(1e-12, (*scalingU)[f]);
            sv[f] = scale * faceScale * std::max(1e-12, (*scalingV)[f]);
            perpendicular[f] = unit(Vector3::crossProduct(normals[f], (*field)[f]),
                mesh.edgeVector(3 * f));
        }

        std::vector<char> anchored(faceCount, 0);
        for (size_t c = 0; c < mesh.cornerCount(); ++c)
            if (cornerConstraints[c] != ConstraintNone)
                anchored[mesh.cornerFace(c)] = 1;

        const auto request = [&](size_t corner, size_t face, double* constant,
                                 double* turnGradient, double* alongGradient, double* acrossGradient) {
            const Vector3 e = mesh.edgeVector(corner);
            const double along = Vector3::dotProduct((*field)[face], e);
            const double across = Vector3::dotProduct(perpendicular[face], e);
            constant[0] = along / su[face];
            constant[1] = across / sv[face];
            turnGradient[0] = across / su[face];
            turnGradient[1] = -along / sv[face];
            alongGradient[0] = -along / su[face];
            alongGradient[1] = 0.0;
            acrossGradient[0] = 0.0;
            acrossGradient[1] = -across / sv[face];
        };

        ConstrainedLeastSquares system(3 * faceCount);
        {
            // Three unknowns per face; large systems are ordered by where
            // the faces are (nested dissection).
            std::vector<Vector3> centroids(faceCount);
            for (size_t f = 0; f < faceCount; ++f)
                centroids[f] = (mesh.position(mesh.cornerVertex(3 * f)) + mesh.position(mesh.cornerVertex(3 * f + 1))
                                   + mesh.position(mesh.cornerVertex(3 * f + 2)))
                    / 3.0;
            system.setVariableLocations(centroids, 3);
        }
        size_t edgeCount = 0;
        for (size_t c = 0; c < mesh.cornerCount(); ++c) {
            const size_t oc = mesh.oppositeCorner(c);
            if (oc == SurfaceMesh::npos || oc < c)
                continue;
            const size_t f = mesh.cornerFace(c), g = mesh.cornerFace(oc);
            const int r = (rotation[c] % 4 + 4) % 4;
            double here[2], hereTurn[2], hereAlong[2], hereAcross[2];
            double across[2], acrossTurn[2], acrossAlong[2], acrossAcross[2];
            request(c, f, here, hereTurn, hereAlong, hereAcross);
            request(oc, g, across, acrossTurn, acrossAlong, acrossAcross);
            const auto turned = [&](const double* value, size_t k) {
                return quarterTurn[r][k][0] * value[0] + quarterTurn[r][k][1] * value[1];
            };
            for (size_t k = 0; k < 2; ++k) {
                const double residual = here[k] + turned(across, k);
                system.addEnergy({ { 3 * f, hereTurn[k] },
                                     { 3 * f + 1, hereAlong[k] },
                                     { 3 * f + 2, hereAcross[k] },
                                     { 3 * g, turned(acrossTurn, k) },
                                     { 3 * g + 1, turned(acrossAlong, k) },
                                     { 3 * g + 2, turned(acrossAcross, k) } },
                    -residual, 1.0);
            }
            ++edgeCount;
        }
        if (0 == edgeCount)
            return;
        for (size_t f = 0; f < faceCount; ++f) {
            if (anchored[f])
                system.addConstraint({ { 3 * f, 1.0 } }, 0.0);
            else
                system.addEnergy({ { 3 * f, 1.0 } }, 0.0, regularization);
            system.addEnergy({ { 3 * f + 1, 1.0 } }, 0.0, regularization);
            system.addEnergy({ { 3 * f + 2, 1.0 } }, 0.0, regularization);
        }

        std::vector<double> correction;
        const bool solved = system.solve(&correction);
        appendSolveStats(diagnostics, "solve", system.lastSolveStats());
        if (!solved || correction.size() != 3 * faceCount)
            return;

        const double limit = .3, scaleLimit = std::log(1.5);
        size_t clampedAngles = 0, clampedScales = 0;
        for (size_t f = 0; f < faceCount; ++f) {
            if (std::fabs(correction[3 * f]) > limit)
                ++clampedAngles;
            if (std::fabs(correction[3 * f + 1]) > scaleLimit || std::fabs(correction[3 * f + 2]) > scaleLimit)
                ++clampedScales;
        }
        diagnostics->set("clamped_angles", (double)clampedAngles);
        diagnostics->set("clamped_scales", (double)clampedScales);
        for (size_t f = 0; f < faceCount; ++f) {
            const double angle = std::max(-limit, std::min(limit, correction[3 * f]));
            (*field)[f] = unit(std::cos(angle) * (*field)[f] + std::sin(angle) * perpendicular[f],
                (*field)[f]);
            (*scalingU)[f] *= std::exp(std::max(-scaleLimit, std::min(scaleLimit, correction[3 * f + 1])));
            (*scalingV)[f] *= std::exp(std::max(-scaleLimit, std::min(scaleLimit, correction[3 * f + 2])));
        }
        double areaBefore = 0.0, areaAfter = 0.0;
        for (size_t f = 0; f < faceCount; ++f) {
            const double faceScale = hasFaceScaling ? std::max(1e-12, (*faceScaling)[f]) : 1.0;
            const double area = Vector3::crossProduct(mesh.edgeVector(3 * f),
                -mesh.edgeVector(3 * f + 2))
                                    .length();
            areaBefore += area / (su[f] * sv[f]);
            su[f] = scale * faceScale * std::max(1e-12, (*scalingU)[f]);
            sv[f] = scale * faceScale * std::max(1e-12, (*scalingV)[f]);
            areaAfter += area / (su[f] * sv[f]);
        }
        if (areaBefore > 0.0 && areaAfter > 0.0) {
            const double factor = std::sqrt(areaAfter / areaBefore);
            for (size_t f = 0; f < faceCount; ++f) {
                (*scalingU)[f] *= factor;
                (*scalingV)[f] *= factor;
            }
        }
    }

    std::vector<char> computeSeam(const SurfaceMesh& mesh, const std::vector<int>& rotation)
    {
        const size_t corners = mesh.cornerCount();
        std::vector<char> insideBall(corners, 0), ballSeen(mesh.faceCount(), 0);
        if (mesh.faceCount() != 0) {
            std::queue<size_t> q;
            q.push(0);
            ballSeen[0] = 1;
            while (!q.empty()) {
                const size_t f = q.front();
                q.pop();
                for (size_t l = 0; l < 3; ++l) {
                    const size_t c = 3 * f + l, oc = mesh.oppositeCorner(c);
                    if (oc == SurfaceMesh::npos || rotation[c] != 0)
                        continue;
                    const size_t g = mesh.cornerFace(oc);
                    if (!ballSeen[g]) {
                        ballSeen[g] = 1;
                        q.push(g);
                        insideBall[c] = insideBall[oc] = 1;
                    }
                }
            }
        }
        std::vector<char> seam(corners, 0);
        for (size_t c = 0; c < corners; ++c)
            seam[c] = (mesh.oppositeCorner(c) == SurfaceMesh::npos || !insideBall[c]);
        std::vector<size_t> borderDegree(mesh.vertexCount(), 0);
        for (size_t c = 0; c < corners; ++c)
            if (seam[c])
                ++borderDegree[mesh.cornerVertex(c)];
        bool changed = true;
        while (changed) {
            changed = false;
            for (size_t c = 0; c < corners; ++c) {
                const size_t oc = mesh.oppositeCorner(c);
                if (oc == SurfaceMesh::npos || !seam[c] || rotation[c] != 0)
                    continue;
                const size_t v0 = mesh.cornerVertex(c);
                if (borderDegree[v0] != 1)
                    continue;
                const size_t v1 = mesh.cornerVertex(mesh.nextCorner(c));
                seam[c] = seam[oc] = 0;
                insideBall[c] = insideBall[oc] = 1;
                if (borderDegree[v0] > 0)
                    --borderDegree[v0];
                if (borderDegree[v1] > 0)
                    --borderDegree[v1];
                changed = true;
            }
        }
        return seam;
    }

    // Face f is mapped into the plane of its cross field direction u and the
    // quarter turn v of it about the normal, one quad edge being su long
    // along u and sv along v.
    struct FaceFrame {
        Vector3 u, v;
        double su = 1.0, sv = 1.0;
        Vector2 map(const Vector3& e) const
        {
            return Vector2(Vector3::dotProduct(u, e) / su, Vector3::dotProduct(v, e) / sv);
        }
    };

    std::vector<FaceFrame> computeFaceFrames(const CoverContext& ctx)
    {
        const SurfaceMesh& mesh = ctx.mesh;
        const bool hasFaceScaling = ctx.faceScaling && ctx.faceScaling->size() == mesh.faceCount();
        std::vector<FaceFrame> frames(mesh.faceCount());
        for (size_t f = 0; f < mesh.faceCount(); ++f) {
            FaceFrame& frame = frames[f];
            frame.u = ctx.field[f];
            frame.v = unit(Vector3::crossProduct(ctx.normals[f], frame.u), mesh.edgeVector(3 * f));
            const double faceScale = hasFaceScaling ? std::max(1e-12, (*ctx.faceScaling)[f]) : 1.0;
            frame.su = ctx.scale * faceScale * std::max(1e-12, ctx.scalingU[f]);
            frame.sv = ctx.scale * faceScale * std::max(1e-12, ctx.scalingV[f]);
        }
        return frames;
    }

    // The angle that turns `from` onto `to`, counter-clockwise positive.
    double signedAngle(const Vector2& from, const Vector2& to)
    {
        return std::atan2(from.x() * to.y() - from.y() * to.x(), from.x() * to.x() + from.y() * to.y());
    }

    // `v` turned by r quarter turns counter-clockwise.
    Vector2 turnedQuarters(const Vector2& v, int r)
    {
        switch ((r % 4 + 4) % 4) {
        case 1:
            return Vector2(-v.y(), v.x());
        case 2:
            return Vector2(-v.x(), -v.y());
        case 3:
            return Vector2(v.y(), -v.x());
        default:
            return v;
        }
    }

    // How the map winds around interior vertices compared with what the cross
    // field asks for. Walking around a vertex, the direction of an edge out of
    // it turns by minus the corner angle inside each face and by rotation[c]
    // quarter turns across each edge (the cover maps face f to Q g + t, with
    // Q the quarter turn by -rotation[c]), and returns to itself. So the
    // map's angle sum is 2 pi w + R pi / 2 for an integer w and the fan's
    // rotation sum R. The target triangles (each face in its frame) give the
    // field's own sum in the same way, where the frames also turn a little
    // across edges besides the quarter turns. A vertex whose two sums differ,
    // necessarily by a multiple of 2 pi, is wound wrongly: a cone at -pi / 2
    // instead of 3 pi / 2 is one turn short, a regular vertex at 0 is folded
    // over. Boundary vertices are skipped.
    struct Winding {
        size_t interiorVertices = 0;
        size_t cones = 0;
        size_t miswoundCones = 0;
        // Cones whose map angle is smaller than the field's (one turn or more).
        size_t shortCones = 0;
        size_t miswoundRegular = 0;
        // Cones the field asks to have an angle other than 3 pi / 2 or 5 pi / 2.
        size_t unusualCones = 0;
        size_t conesWithFlips = 0;
        // Vertices with an edge of zero length in the map: their winding is
        // not defined, so they are not classified.
        size_t degenerateFans = 0;
        size_t flipped = 0;
        size_t flippedNearCones = 0;
        size_t flippedNearMiswound = 0;
        size_t flippedNearUnusual = 0;
        // The largest turn of a mapped edge across a seam besides its quarter
        // turns: zero up to rounding while the transitions hold.
        double transitionError = 0.0;
    };

    // Research (TODO 5.7): with AUTOREMESHER_WINDING_DUMP=<prefix> and a
    // stage name, writes one line per classified interior vertex to
    // <prefix>.<solve>.<stage>.winding: vertex, rotation sum, the map's and
    // the field's angle sums, their turn counts, and whether the vertex is
    // a cone, has a zero-length map edge, or a flipped face in its fan.
    Winding measureWinding(const SurfaceMesh& mesh, const std::vector<int>& rotation,
        const std::vector<FaceFrame>& frames, const std::vector<double>& uvs, const char* stage = nullptr)
    {
        Winding winding;
        std::ofstream dump;
        if (const char* prefix = nullptr == stage ? nullptr : std::getenv("AUTOREMESHER_WINDING_DUMP")) {
            static int solve = 0;
            if (std::string("continuous") == stage)
                ++solve;
            dump.open(std::string(prefix) + "." + std::to_string(solve) + "." + stage + ".winding");
            dump.precision(10);
        }
        const auto uvOf = [&](size_t c) { return Vector2(uvs[2 * c], uvs[2 * c + 1]); };
        std::vector<char> flipped(mesh.faceCount(), 0), nearCone(mesh.faceCount(), 0), nearMiswound(mesh.faceCount(), 0),
            nearUnusual(mesh.faceCount(), 0);
        for (size_t f = 0; f < mesh.faceCount(); ++f)
            if (Predicates::orient2d(uvOf(3 * f), uvOf(3 * f + 1), uvOf(3 * f + 2)) < 0) {
                flipped[f] = 1;
                ++winding.flipped;
            }
        const double quarter = .5 * M_PI;
        for (size_t vertex = 0; vertex < mesh.vertexCount(); ++vertex) {
            const auto& incident = mesh.cornersAroundVertex(vertex);
            if (incident.empty())
                continue;
            const size_t start = incident.front();
            size_t c = start, steps = 0;
            int rotationSum = 0;
            double mapSum = 0.0, fieldSum = 0.0;
            bool closed = true, degenerate = false, starFlipped = false;
            do {
                const size_t oc = mesh.oppositeCorner(c);
                if (oc == SurfaceMesh::npos) {
                    closed = false;
                    break;
                }
                const size_t f = mesh.cornerFace(c), g = mesh.cornerFace(oc), other = mesh.nextCorner(oc);
                const size_t n = mesh.nextCorner(c), p = mesh.previousCorner(c);
                const int r = (rotation[c] % 4 + 4) % 4;
                const Vector2 out = uvOf(n) - uvOf(c), in = uvOf(p) - uvOf(c);
                if (out.lengthSquared() == 0.0 || in.lengthSquared() == 0.0)
                    degenerate = true;
                starFlipped = starFlipped || flipped[f];
                // Angle sums net of the extra turn across the edge, so that
                // each is exactly 2 pi w + R pi / 2.
                const double mapTurn = signedAngle(turnedQuarters(out, r), uvOf(oc) - uvOf(other));
                winding.transitionError = std::max(winding.transitionError, std::fabs(mapTurn));
                mapSum += signedAngle(out, in) - mapTurn;
                const Vector3 e = mesh.edgeVector(c);
                const Vector2 fieldOut = frames[f].map(e), fieldIn = frames[f].map(-mesh.edgeVector(p));
                fieldSum += signedAngle(fieldOut, fieldIn) - signedAngle(turnedQuarters(fieldOut, r), frames[g].map(e));
                rotationSum += r;
                c = other;
            } while (c != start && ++steps <= incident.size());
            if (!closed || c != start)
                continue;
            ++winding.interiorVertices;
            const bool cone = rotationSum % 4 != 0;
            const double base = quarter * rotationSum;
            const long mapTurns = std::lround((mapSum - base) / (2.0 * M_PI));
            const long fieldTurns = std::lround((fieldSum - base) / (2.0 * M_PI));
            const double fieldAngle = base + 2.0 * M_PI * fieldTurns;
            if (dump.is_open())
                dump << vertex << " " << rotationSum % 4 << " " << mapSum << " " << fieldSum << " " << mapTurns << " " << fieldTurns
                     << " " << (cone ? 1 : 0) << " " << (degenerate ? 1 : 0) << " " << (starFlipped ? 1 : 0) << " " << incident.size() << "\n";
            if (cone) {
                ++winding.cones;
                if (std::fabs(fieldAngle - 3.0 * quarter) > 1.0 && std::fabs(fieldAngle - 5.0 * quarter) > 1.0) {
                    ++winding.unusualCones;
                    for (size_t corner : incident)
                        nearUnusual[mesh.cornerFace(corner)] = 1;
                }
                if (starFlipped)
                    ++winding.conesWithFlips;
            }
            if (degenerate) {
                ++winding.degenerateFans;
                continue;
            }
            const bool miswound = mapTurns != fieldTurns;
            if (miswound) {
                if (cone) {
                    ++winding.miswoundCones;
                    if (mapTurns < fieldTurns)
                        ++winding.shortCones;
                } else {
                    ++winding.miswoundRegular;
                }
            }
            if (cone || miswound)
                for (size_t corner : incident) {
                    if (cone)
                        nearCone[mesh.cornerFace(corner)] = 1;
                    if (miswound)
                        nearMiswound[mesh.cornerFace(corner)] = 1;
                }
        }
        for (size_t f = 0; f < mesh.faceCount(); ++f)
            if (flipped[f]) {
                winding.flippedNearCones += nearCone[f];
                winding.flippedNearMiswound += nearMiswound[f];
                winding.flippedNearUnusual += nearUnusual[f];
            }
        return winding;
    }

    // Research (TODO 5.7, --experiment flip_dump=1): where the map's flipped
    // triangles lie on the surface, one line per measured stage on stderr,
    // headed by the count the stage record gives so the two can be matched.
    void dumpFlips(const SurfaceMesh& mesh, const std::vector<double>& uvs, const char* stage)
    {
        if (nullptr == std::getenv("AUTOREMESHER_FLIP_DUMP"))
            return;
        std::ostringstream line;
        size_t count = 0;
        for (size_t f = 0; f < mesh.faceCount(); ++f) {
            const auto uvOf = [&](size_t c) { return Vector2(uvs[2 * c], uvs[2 * c + 1]); };
            if (Predicates::orient2d(uvOf(3 * f), uvOf(3 * f + 1), uvOf(3 * f + 2)) >= 0)
                continue;
            const Vector3 centre = (mesh.position(mesh.cornerVertex(3 * f)) + mesh.position(mesh.cornerVertex(3 * f + 1))
                                       + mesh.position(mesh.cornerVertex(3 * f + 2)))
                / 3.0;
            line << " " << centre.x() << "," << centre.y() << "," << centre.z();
            ++count;
        }
        std::cerr << "cover flips: " << stage << " " << count << line.str() << std::endl;
    }

    // Research (TODO 5.7): AUTOREMESHER_COVER_DUMP=<path prefix> writes the
    // map at each measured stage as <prefix>.<solve>.<stage>: "v x y z" per
    // vertex, then per face "f a b c  u v u v u v  k k k" (uv and the edge
    // constraint of its three corners: 0 none, 1 u constant, 2 v constant).
    void dumpCover(const SurfaceMesh& mesh, const std::vector<double>& uvs,
        const std::vector<signed char>& cornerConstraints, const char* stage)
    {
        const char* prefix = std::getenv("AUTOREMESHER_COVER_DUMP");
        if (nullptr == prefix)
            return;
        static int solve = 0;
        if (std::string("continuous") == stage)
            ++solve;
        std::ofstream out(std::string(prefix) + "." + std::to_string(solve) + "." + stage);
        out.precision(10);
        for (size_t v = 0; v < mesh.vertexCount(); ++v)
            out << "v " << mesh.position(v).x() << " " << mesh.position(v).y() << " " << mesh.position(v).z() << "\n";
        for (size_t f = 0; f < mesh.faceCount(); ++f) {
            out << "f";
            for (size_t c = 3 * f; c < 3 * f + 3; ++c)
                out << " " << mesh.cornerVertex(c);
            for (size_t c = 3 * f; c < 3 * f + 3; ++c)
                out << " " << uvs[2 * c] << " " << uvs[2 * c + 1];
            for (size_t c = 3 * f; c < 3 * f + 3; ++c)
                out << " " << (int)cornerConstraints[c];
            out << "\n";
        }
    }

    // Research (TODO 5.7, part B): the cover as whole numbers that satisfy
    // every constraint exactly. The kernel values are put on a fine binary
    // grid and each uv is built from them with the elimination's own
    // coefficients in whole-number arithmetic; all results are even. False
    // when a coefficient is not a small binary fraction or the map is too
    // large for the grid.
    bool exactCoverCopy(const MixedIntegerLeastSquares& s, size_t uvVariables,
        std::vector<std::int64_t>* exact, double* unit)
    {
        std::vector<std::pair<size_t, double>> terms;
        int denominator = 1;
        double largest = 1.0;
        for (size_t i = 0; i < uvVariables; ++i) {
            s.kernelTerms(i, &terms);
            for (const auto& term : terms)
                while (denominator <= 64 && std::fabs(term.second * denominator - std::round(term.second * denominator)) > 1e-9)
                    denominator *= 2;
            largest = std::max(largest, std::fabs(s.value(i)));
        }
        if (denominator > 64)
            return false;
        const int power = std::min(20, (int)std::floor(std::log2(std::ldexp(1.0, 27) / (2.0 * denominator * largest))));
        if (power < 6)
            return false;
        const double scale = std::ldexp(1.0, power);
        std::vector<std::int64_t> kernel(s.kernelSize());
        for (size_t k = 0; k < kernel.size(); ++k)
            kernel[k] = std::llround(s.kernelValue(k) * scale);
        exact->assign(uvVariables, 0);
        for (size_t i = 0; i < uvVariables; ++i) {
            s.kernelTerms(i, &terms);
            std::int64_t sum = 0;
            for (const auto& term : terms)
                sum += (std::int64_t)std::llround(term.second * denominator) * kernel[term.first];
            (*exact)[i] = 2 * sum;
        }
        *unit = 1.0 / (2.0 * denominator * scale);
        return true;
    }

    void appendWinding(DiagnosticRecord* record, const std::string& prefix, const Winding& winding)
    {
        record->set(prefix + "_interior_vertices", (double)winding.interiorVertices);
        record->set(prefix + "_cones", (double)winding.cones);
        record->set(prefix + "_miswound_cones", (double)winding.miswoundCones);
        record->set(prefix + "_short_cones", (double)winding.shortCones);
        record->set(prefix + "_miswound_regular", (double)winding.miswoundRegular);
        record->set(prefix + "_unusual_cones", (double)winding.unusualCones);
        record->set(prefix + "_cones_with_flips", (double)winding.conesWithFlips);
        record->set(prefix + "_degenerate_fans", (double)winding.degenerateFans);
        record->set(prefix + "_flipped_near_cones", (double)winding.flippedNearCones);
        record->set(prefix + "_flipped_near_miswound", (double)winding.flippedNearMiswound);
        record->set(prefix + "_flipped_near_unusual", (double)winding.flippedNearUnusual);
        record->set(prefix + "_transition_error", winding.transitionError);
    }

    void addRotationConstraints(MixedIntegerLeastSquares& s, size_t ax, size_t bx, int r, double sign)
    {
        r = (r % 4 + 4) % 4;
        if (r == 0) {
            s.addConstraint(ax, 1, bx, sign);
            s.addConstraint(ax + 1, 1, bx + 1, sign);
        } else if (r == 1) {
            s.addConstraint(ax, 1, bx + 1, sign);
            s.addConstraint(ax + 1, 1, bx, -sign);
        } else if (r == 2) {
            s.addConstraint(ax, 1, bx, -sign);
            s.addConstraint(ax + 1, 1, bx + 1, -sign);
        } else {
            s.addConstraint(ax, 1, bx + 1, -sign);
            s.addConstraint(ax + 1, 1, bx, sign);
        }
    }

    // Net uv area of the cover in grid cells (one cell is one quad); faces
    // mapped with the opposite orientation count negative.
    double coverCellArea(const SurfaceMesh& mesh, const MixedIntegerLeastSquares& s)
    {
        double area = 0.0;
        for (size_t f = 0; f < mesh.faceCount(); ++f) {
            const size_t a = 3 * f, b = 3 * f + 1, c = 3 * f + 2;
            const double ax = s.value(2 * a), ay = s.value(2 * a + 1);
            area += .5 * ((s.value(2 * b) - ax) * (s.value(2 * c + 1) - ay) - (s.value(2 * c) - ax) * (s.value(2 * b + 1) - ay));
        }
        return std::fabs(area);
    }

    // Rescales the continuous cover so it spans as many cells as the face
    // sizes ask for. Least squares projects the sized frame onto integrable
    // maps and loses the part of it that has curl, so the map came out with
    // 40-97 % of the requested cells on the baseline corpus, the least on
    // hard-surface parts. The continuous solution is linear in 1 / size, so
    // the rescale is exact there; rounding afterwards moves the count by a
    // few percent.
    // Returns expected / actual cells, the factor the cover's area was (or,
    // beyond the limit, would have been) scaled by; 0 if either is empty.
    // How far it is from 1 measures how much of the requested sizing was not
    // integrable (REFERENCE M3).
    double matchCellCount(const SurfaceMesh& mesh, double expectedCells, MixedIntegerLeastSquares* s)
    {
        const double cells = coverCellArea(mesh, *s);
        if (!(expectedCells > 0.0) || !(cells > 0.0))
            return 0.0;
        const double ratio = expectedCells / cells;
        // Beyond this the map is broken rather than shrunk, and growing it
        // would only multiply the extraction work on a bad map.
        // Research (TODO 5.7): AUTOREMESHER_CELL_RATIO_MAX=<ratio> moves the
        // bound, and AUTOREMESHER_FLIP_DUMP prints the ratio of every solve
        // (a superseded run leaves no record).
        const char* bound = std::getenv("AUTOREMESHER_CELL_RATIO_MAX");
        const double maximumRatio = nullptr != bound && std::atof(bound) > 1.0 ? std::atof(bound) : 4.0;
        if (nullptr != std::getenv("AUTOREMESHER_FLIP_DUMP"))
            std::cerr << "cover cells: expected " << expectedCells << " continuous " << cells << " ratio " << ratio << std::endl;
        if (ratio > maximumRatio || ratio < 1.0 / maximumRatio)
            return ratio;
        s->scaleSolution(std::sqrt(ratio));
        return ratio;
    }

    // How closely the map follows the requested quad sizes. Per face,
    // a = log of the edge the map gives it (sqrt of 3D area over uv area) and
    // r = log of the requested edge, both area weighted and centred. Records
    // the RMS of a - r and the slope of a against r: 1 when every requested
    // size change is realised, 0 for uniform quads. Flipped faces count with
    // their absolute uv area; degenerate ones are skipped. The spread of
    // the requested sizes and the measured area, which do not depend on the
    // map much, are recorded only for the continuous map.
    void appendSizeFidelity(DiagnosticRecord* record, const std::string& prefix, const SurfaceMesh& mesh,
        const MixedIntegerLeastSquares& s, const std::vector<double>* faceScaling, double scale)
    {
        const bool hasFaceScaling = faceScaling && faceScaling->size() == mesh.faceCount();
        std::vector<double> realised(mesh.faceCount(), 0.0), requested(mesh.faceCount(), 0.0), weight(mesh.faceCount(), 0.0);
        double totalWeight = 0.0, meanRealised = 0.0, meanRequested = 0.0;
        for (size_t f = 0; f < mesh.faceCount(); ++f) {
            const size_t a = 3 * f, b = 3 * f + 1, c = 3 * f + 2;
            const double ax = s.value(2 * a), ay = s.value(2 * a + 1);
            const double uvArea = .5 * std::fabs((s.value(2 * b) - ax) * (s.value(2 * c + 1) - ay) - (s.value(2 * c) - ax) * (s.value(2 * b + 1) - ay));
            const double area = .5 * Vector3::crossProduct(mesh.edgeVector(a), -mesh.edgeVector(c)).length();
            if (!(uvArea > 0.0) || !(area > 0.0))
                continue;
            weight[f] = area;
            realised[f] = .5 * std::log(area / uvArea);
            requested[f] = std::log(scale * (hasFaceScaling ? std::max(1e-12, (*faceScaling)[f]) : 1.0));
            totalWeight += area;
            meanRealised += area * realised[f];
            meanRequested += area * requested[f];
        }
        if (!(totalWeight > 0.0))
            return;
        meanRealised /= totalWeight;
        meanRequested /= totalWeight;
        double error = 0.0, covariance = 0.0, variance = 0.0;
        for (size_t f = 0; f < mesh.faceCount(); ++f) {
            const double da = realised[f] - meanRealised, dr = requested[f] - meanRequested;
            error += weight[f] * (da - dr) * (da - dr);
            covariance += weight[f] * da * dr;
            variance += weight[f] * dr * dr;
        }
        record->set(prefix + "_size_error_rms", std::sqrt(error / totalWeight));
        record->set(prefix + "_size_slope", variance > 0.0 ? covariance / variance : 0.0);
        if (prefix != "continuous")
            return;
        record->set("requested_size_spread", std::sqrt(variance / totalWeight));
        record->set("size_measured_area", totalWeight);
    }

    // The corner uvs of the current solution, laid out as measureUvOrientation
    // expects.
    std::vector<double> cornerUvs(const MixedIntegerLeastSquares& s, size_t uvVariables)
    {
        std::vector<double> uvs(uvVariables);
        for (size_t i = 0; i < uvVariables; ++i)
            uvs[i] = s.value(i);
        return uvs;
    }

    // How far around an inverted face untangling moves the map, in vertex
    // rings, and how strongly it holds the map to the frames' rotation
    // (Untangler::Options::alignment). On 20 corpus runs (2k and 10k quads,
    // Quality) 1, 2 and 4 rings without alignment left 0.24, 0.16 and 0.08
    // times the final flips but did not lower folded quads and SJ <= 0; with
    // alignment 10, 2 rings gave flips x0.29, non-quads x0.64, folded quads
    // x0.80 and SJ <= 0 x0.79 (geometric means) for about 4 % of the run.
    // How far from a guide, in faces of T, a cone gets a separation.
    const size_t guideSeparationReach = 8;

    const size_t untangleRings = 2;
    // untangleCover()'s `rings` for the whole island instead of the faces
    // around the bad ones.
    const size_t untangleWholeMap = std::numeric_limits<size_t>::max();
    const double untangleAlignment = 10.0;

    // Untangles the rounded cover where it is inverted. The faces within
    // `rings` vertex rings of an inverted or degenerate face give the
    // continuous kernel variables that move; every integer stays fixed, and
    // so do the variables of faces farther out. Every face that depends on a
    // moving variable enters Untangler's energy, with itself in its frame as
    // the target. The result is kept only if fewer faces end up inverted or
    // degenerate.
    //
    // Faces whose three corners share a coordinate whatever the free
    // variables are (all three on one hard-feature isoline, say) are
    // degenerate by the constraints alone; they are counted, and left out.
    void untangleCover(const SurfaceMesh& mesh, const std::vector<FaceFrame>& frames, size_t rings,
        MixedIntegerLeastSquares* s, DiagnosticRecord* result, const std::string& prefix = "untangle",
        size_t patience = 0, size_t mostIterations = 0)
    {
        const size_t faceCount = mesh.faceCount();
        const size_t coordinates = 2 * mesh.cornerCount();
        const auto badFace = [&](size_t f) {
            const auto uv = [&](size_t c) { return Vector2(s->value(2 * c), s->value(2 * c + 1)); };
            return Predicates::orient2d(uv(3 * f), uv(3 * f + 1), uv(3 * f + 2)) <= 0;
        };
        std::vector<char> bad(faceCount, 0);
        size_t badCount = 0;
        for (size_t f = 0; f < faceCount; ++f)
            if (badFace(f)) {
                bad[f] = 1;
                ++badCount;
            }
        if (0 == badCount)
            return;

        // Every uv coordinate in kernel terms.
        std::vector<size_t> termOffset(coordinates + 1, 0);
        std::vector<std::pair<size_t, double>> terms, line;
        for (size_t i = 0; i < coordinates; ++i) {
            s->kernelTerms(i, &line);
            terms.insert(terms.end(), line.begin(), line.end());
            termOffset[i + 1] = terms.size();
        }
        // Whether coordinates i and j are the same affine function of the
        // free kernel variables.
        const auto sameCoordinate = [&](size_t i, size_t j) {
            std::vector<std::pair<size_t, double>> difference;
            double constant = 0.0, magnitude = 0.0;
            const auto collect = [&](size_t coordinate, double sign) {
                for (size_t k = termOffset[coordinate]; k < termOffset[coordinate + 1]; ++k) {
                    const size_t variable = terms[k].first;
                    const double a = sign * terms[k].second;
                    magnitude = std::max(magnitude, std::fabs(a));
                    if (s->kernelVariableFixed(variable))
                        constant += a * s->kernelValue(variable);
                    else
                        difference.push_back({ variable, a });
                }
            };
            collect(i, 1.0);
            collect(j, -1.0);
            if (std::fabs(constant) > 1e-9)
                return false;
            std::sort(difference.begin(), difference.end());
            for (size_t k = 0; k < difference.size();) {
                double sum = 0.0;
                size_t next = k;
                for (; next < difference.size() && difference[next].first == difference[k].first; ++next)
                    sum += difference[next].second;
                if (std::fabs(sum) > 1e-12 * magnitude)
                    return false;
                k = next;
            }
            return true;
        };
        std::vector<char> pinned(faceCount, 0), region(faceCount, 0);
        size_t pinnedCount = 0, seeds = 0;
        for (size_t f = 0; f < faceCount; ++f) {
            if (!bad[f])
                continue;
            for (size_t row = 0; row < 2 && !pinned[f]; ++row)
                pinned[f] = sameCoordinate(6 * f + row, 6 * f + 2 + row) && sameCoordinate(6 * f + row, 6 * f + 4 + row);
            pinnedCount += pinned[f];
            if (!pinned[f]) {
                region[f] = 1;
                ++seeds;
            }
        }
        result->set(prefix + "_seed_faces", (double)seeds);
        result->set(prefix + "_pinned_faces", (double)pinnedCount);
        if (0 == seeds)
            return;
        if (rings == untangleWholeMap) {
            // Every face that is not degenerate by the constraints alone.
            region.assign(faceCount, 1);
            rings = 0;
        }
        std::vector<char> marked(mesh.vertexCount(), 0);
        for (size_t ring = 0; ring <= rings; ++ring) {
            for (size_t f = 0; f < faceCount; ++f)
                if (region[f])
                    for (size_t l = 0; l < 3; ++l)
                        marked[mesh.cornerVertex(3 * f + l)] = 1;
            if (ring == rings)
                break;
            for (size_t f = 0; f < faceCount; ++f)
                for (size_t l = 0; l < 3 && !region[f]; ++l)
                    if (marked[mesh.cornerVertex(3 * f + l)])
                        region[f] = 1;
        }

        // The kernel variables that move: the free ones of the region.
        const size_t none = std::numeric_limits<size_t>::max();
        std::vector<size_t> moving(s->kernelSize(), none);
        size_t variableCount = 0, regionFaces = 0;
        for (size_t f = 0; f < faceCount; ++f) {
            if (!region[f] || pinned[f])
                continue;
            ++regionFaces;
            for (size_t i = 6 * f; i < 6 * f + 6; ++i)
                for (size_t k = termOffset[i]; k < termOffset[i + 1]; ++k) {
                    const size_t variable = terms[k].first;
                    if (moving[variable] == none && !s->kernelVariableFixed(variable))
                        moving[variable] = variableCount++;
                }
        }
        std::vector<size_t> faces;
        for (size_t f = 0; f < faceCount; ++f) {
            bool depends = false;
            for (size_t k = termOffset[6 * f]; k < termOffset[6 * f + 6] && !depends; ++k)
                depends = moving[terms[k].first] != none;
            if (depends && !pinned[f])
                faces.push_back(f);
        }
        result->set(prefix + "_region_faces", (double)regionFaces);
        result->set(prefix + "_faces", (double)faces.size());
        result->set(prefix + "_variables", (double)variableCount);
        if (0 == variableCount)
            return;

        // Faces linked by a moving variable form a component, and each
        // component is untangled on its own, with its own eps: a spot where
        // no inversion-free map exists keeps eps up, and would hold back the
        // others if they shared it. Components are numbered by their first
        // face, so the result does not depend on the threads.
        std::vector<size_t> parent(variableCount);
        for (size_t i = 0; i < variableCount; ++i)
            parent[i] = i;
        const auto root = [&](size_t i) {
            while (parent[i] != i)
                i = parent[i] = parent[parent[i]];
            return i;
        };
        const auto faceVariable = [&](size_t f) {
            for (size_t k = termOffset[6 * f]; k < termOffset[6 * f + 6]; ++k)
                if (moving[terms[k].first] != none)
                    return moving[terms[k].first];
            return none;
        };
        for (size_t f : faces) {
            const size_t first = root(faceVariable(f));
            for (size_t k = termOffset[6 * f]; k < termOffset[6 * f + 6]; ++k)
                if (moving[terms[k].first] != none) {
                    const size_t other = root(moving[terms[k].first]);
                    if (other != first)
                        parent[other] = first;
                }
        }
        std::vector<size_t> componentOf(variableCount, none);
        std::vector<std::vector<size_t>> componentFaces;
        for (size_t f : faces) {
            const size_t r = root(faceVariable(f));
            if (componentOf[r] == none) {
                componentOf[r] = componentFaces.size();
                componentFaces.emplace_back();
            }
            componentFaces[componentOf[r]].push_back(f);
        }
        // Variables of each component, numbered from 0 within it.
        std::vector<std::vector<size_t>> componentVariables(componentFaces.size());
        std::vector<size_t> local(s->kernelSize(), none);
        for (size_t variable = 0; variable < moving.size(); ++variable)
            if (moving[variable] != none) {
                std::vector<size_t>& list = componentVariables[componentOf[root(moving[variable])]];
                local[variable] = list.size();
                list.push_back(variable);
            }

        std::vector<std::vector<double>> solutions(componentFaces.size());
        std::vector<Untangler::Stats> stats(componentFaces.size());
        tbb::parallel_for(tbb::blocked_range<size_t>(0, componentFaces.size()), [&](const tbb::blocked_range<size_t>& range) {
            for (size_t component = range.begin(); component != range.end(); ++component) {
                const std::vector<size_t>& variables = componentVariables[component];
                Untangler::Options options;
                options.alignment = untangleAlignment;
                // Research (TODO 5.7): how long the untangler keeps trying.
                if (const char* patience = std::getenv("AUTOREMESHER_UNTANGLE_PATIENCE"))
                    options.patience = (size_t)std::max(1, std::atoi(patience));
                if (const char* most = std::getenv("AUTOREMESHER_UNTANGLE_ITERATIONS"))
                    options.maximumIterations = (size_t)std::max(1, std::atoi(most));
                if (patience > 0)
                    options.patience = patience;
                if (mostIterations > 0)
                    options.maximumIterations = mostIterations;
                Untangler untangler(variables.size(), options);
                for (size_t f : componentFaces[component]) {
                    const FaceFrame& frame = frames[f];
                    const std::array<Vector2, 3> target = { Vector2(0.0, 0.0), frame.map(mesh.edgeVector(3 * f)),
                        -1.0 * frame.map(mesh.edgeVector(3 * f + 2)) };
                    const double area = .5 * (target[1].x() * target[2].y() - target[1].y() * target[2].x());
                    std::array<Untangler::Coordinate, 6> corners;
                    for (size_t i = 0; i < 6; ++i)
                        for (size_t k = termOffset[6 * f + i]; k < termOffset[6 * f + i + 1]; ++k) {
                            const size_t variable = terms[k].first;
                            if (moving[variable] != none)
                                corners[i].terms.push_back({ local[variable], terms[k].second });
                            else
                                corners[i].constant += terms[k].second * s->kernelValue(variable);
                        }
                    untangler.addTriangle(target, area, corners);
                }
                std::vector<double>& x = solutions[component];
                x.resize(variables.size());
                for (size_t i = 0; i < variables.size(); ++i)
                    x[i] = s->kernelValue(variables[i]);
                untangler.untangle(&x, &stats[component]);
            }
        });

        // Keeps a component's result only if fewer of its faces are bad.
        size_t badBefore = 0, badAfter = 0, accepted = 0, solved = 0;
        size_t iterations = 0, newtonSteps = 0, factorizations = 0, largest = 0;
        double minimumDeterminant = std::numeric_limits<double>::infinity();
        for (size_t component = 0; component < componentFaces.size(); ++component) {
            const std::vector<size_t>& variables = componentVariables[component];
            std::vector<double> previous(variables.size());
            size_t before = 0, after = 0;
            for (size_t f : componentFaces[component])
                before += badFace(f);
            for (size_t i = 0; i < variables.size(); ++i) {
                previous[i] = s->kernelValue(variables[i]);
                s->setKernelValue(variables[i], solutions[component][i]);
            }
            for (size_t f : componentFaces[component])
                after += badFace(f);
            if (after < before) {
                ++accepted;
            } else {
                for (size_t i = 0; i < variables.size(); ++i)
                    s->setKernelValue(variables[i], previous[i]);
                after = before;
            }
            badBefore += before;
            badAfter += after;
            solved += 0 == after;
            const Untangler::Stats& st = stats[component];
            iterations = std::max(iterations, st.iterations);
            newtonSteps += st.newtonSteps;
            factorizations += st.factorizations;
            largest = std::max(largest, variables.size());
            minimumDeterminant = std::min(minimumDeterminant, st.minimumDeterminantAfter);
        }
        {
            std::vector<char> nearPinned(mesh.vertexCount(), 0);
            for (size_t f = 0; f < faceCount; ++f)
                if (pinned[f])
                    for (size_t l = 0; l < 3; ++l)
                        nearPinned[mesh.cornerVertex(3 * f + l)] = 1;
            size_t leftNearPinned = 0;
            for (size_t f = 0; f < faceCount; ++f) {
                if (pinned[f] || !badFace(f))
                    continue;
                bool near = false;
                for (size_t l = 0; l < 3; ++l)
                    near = near || nearPinned[mesh.cornerVertex(3 * f + l)];
                leftNearPinned += near;
            }
            result->set(prefix + "_left_near_pinned", (double)leftNearPinned);
        }
        result->set(prefix + "_components", (double)componentFaces.size());
        result->set(prefix + "_components_accepted", (double)accepted);
        result->set(prefix + "_components_solved", (double)solved);
        result->set(prefix + "_largest_component", (double)largest);
        result->set(prefix + "_inverted_before", (double)badBefore);
        result->set(prefix + "_inverted_after", (double)badAfter);
        result->set(prefix + "_min_det_after", minimumDeterminant);
        result->set(prefix + "_iterations_max", (double)iterations);
        result->set(prefix + "_newton_steps", (double)newtonSteps);
        result->set(prefix + "_factorizations", (double)factorizations);
    }

    // Research (track injective-rounding): the whole relaxed cover is
    // untangled (as continuous_retarget does), then every integer is rounded
    // by InjectiveRounding with the faces positive at that point guarded.
    void injectiveRounding(const SurfaceMesh& mesh, const std::vector<FaceFrame>& frames, double rescale, bool oneAtATime,
        MixedIntegerLeastSquares* s, DiagnosticRecord* result)
    {
        untangleCover(mesh, frames, untangleWholeMap, s, result, "ir_start_untangle", 60, 300);
        InjectiveRounding::Options options;
        options.oneAtATime = oneAtATime;
        // Diagnostic only, not an arm: the LM iteration cap (Directional: 100).
        if (const char* most = std::getenv("AUTOREMESHER_INJECTIVE_ROUNDING_ITERATIONS"))
            options.maximumIterations = (size_t)std::max(1, std::atoi(most));
        const size_t n = s->kernelSize();
        InjectiveRounding rounding(n, options);
        for (size_t k = 0; k < n; ++k)
            if (s->kernelPeriod(k) > 0)
                rounding.setInteger(k, s->kernelPeriod(k), s->kernelLowerBound(k));
        std::vector<std::pair<size_t, double>> coefficients;
        for (size_t r = 0; r < s->energyRowCount(); ++r) {
            double rhs = 0.0, weight = 0.0;
            s->energyRow(r, &coefficients, &rhs, &weight);
            rounding.addEnergyRow(coefficients, rhs, weight);
        }
        const auto positive = [&](size_t f) {
            const auto uv = [&](size_t c) { return Vector2(s->value(2 * c), s->value(2 * c + 1)); };
            return Predicates::orient2d(uv(3 * f), uv(3 * f + 1), uv(3 * f + 2)) > 0;
        };
        std::vector<char> startPositive(mesh.faceCount(), 0);
        for (size_t f = 0; f < mesh.faceCount(); ++f) {
            const FaceFrame& frame = frames[f];
            const Vector2 a = rescale * frame.map(mesh.edgeVector(3 * f));
            const Vector2 b = -rescale * frame.map(mesh.edgeVector(3 * f + 2));
            const double targetCross = a.x() * b.y() - a.y() * b.x();
            std::array<InjectiveRounding::Coordinate, 6> corners;
            for (size_t i = 0; i < 6; ++i)
                s->kernelTerms(6 * f + i, &corners[i].terms);
            startPositive[f] = positive(f);
            rounding.addTriangle(corners, targetCross, startPositive[f]);
        }
        std::vector<double> x(n);
        for (size_t k = 0; k < n; ++k)
            x[k] = s->kernelValue(k);
        std::vector<std::pair<size_t, double>> rounded;
        InjectiveRounding::Stats stats;
        const bool success = rounding.round(&x, &rounded, &stats);
        std::vector<char> isRounded(n, 0);
        for (const auto& item : rounded) {
            isRounded[item.first] = 1;
            s->fixKernelValue(item.first, item.second);
        }
        for (size_t k = 0; k < n; ++k)
            if (!isRounded[k])
                s->setKernelValue(k, x[k]);
        // Line IR-1: a face still guarded must be positive.
        size_t newFolds = 0, startFolds = 0;
        for (size_t f = 0; f < mesh.faceCount(); ++f) {
            startFolds += !startPositive[f];
            newFolds += rounding.guarded(f) && !positive(f);
        }
        result->set("ir_mode", oneAtATime ? 1.0 : 2.0);
        result->set("ir_success", success ? 1.0 : 0.0);
        result->set("ir_failures", (double)stats.failures);
        result->set("ir_integers", (double)stats.integers);
        result->set("ir_variables", (double)stats.variables);
        result->set("ir_steps", (double)stats.steps);
        result->set("ir_fixed_without_solve", (double)stats.fixedWithoutSolve);
        result->set("ir_solves", (double)stats.solves);
        result->set("ir_iterations", (double)stats.iterations);
        result->set("ir_factorizations", (double)stats.factorizations);
        result->set("ir_accepted_steps", (double)stats.acceptedSteps);
        result->set("ir_guarded", (double)stats.guardedFaces);
        result->set("ir_unguarded", (double)stats.unguardedFaces);
        result->set("ir_start_folds", (double)startFolds);
        result->set("ir_released", (double)stats.releasedFaces);
        result->set("ir_raised_to_bound", (double)stats.raisedToBound);
        result->set("ir_new_folds", (double)newFolds);
        result->set("ir_largest_miss", stats.largestMiss);
        result->set("ir_seconds", stats.seconds);
    }

    // How many rows of quads lie between a guide and a cone next to it
    // (TODO 5.7, research). A guide edge with an isoline constraint lies on
    // an integer grid line, and so does every cone, so in the chart of the
    // face at the guide the cone's coordinate across the guide differs
    // from the guide's by an integer d: the rows between them. d = 0 puts
    // the cone on the guide's grid line although it is not on the guide,
    // which collapses the triangles between them, and the extracted edge
    // loop on the guide then runs into a pole; d < 0 folds them. A valid
    // map has d >= 1 on the side the face is on.
    //
    // d is linear in the unknowns: the cone's uv at one of its corners,
    // carried into the guide face's chart by the transitions of the faces
    // between (quarter turns and translations), minus the guide's
    // coordinate. `row` is that expression, sign included.
    struct GuideSeparation {
        size_t cone = 0;
        size_t guideCorner = 0;
        size_t faces = 0;
        std::vector<std::pair<size_t, double>> row;
    };

    // The separations of the cones within `reach` faces of a constrained
    // guide edge, each from the nearest guide face (breadth first over the
    // faces, never across a constrained edge, so always on one side).
    // `conesOnGuides` counts the cones that are guide vertices: they have
    // no separation, the guide turns there.
    std::vector<GuideSeparation> guideSeparations(const CoverContext& ctx, const std::vector<FaceFrame>& frames,
        size_t uvVariables, size_t reach, size_t* conesOnGuides)
    {
        std::vector<GuideSeparation> separations;
        *conesOnGuides = 0;
        if (nullptr == ctx.guideCorners)
            return separations;
        const SurfaceMesh& mesh = ctx.mesh;
        const std::vector<char>& guide = *ctx.guideCorners;
        const size_t none = SurfaceMesh::npos;
        struct Chart {
            size_t source = SurfaceMesh::npos;
            size_t depth = 0;
            // The coordinate across the guide, in the source face's chart,
            // of a point with uv (u, v) in this face's chart:
            // weight[0] u + weight[1] v + terms.
            double weight[2] = { 0.0, 0.0 };
            std::vector<std::pair<size_t, double>> terms;
        };
        std::vector<Chart> charts(mesh.faceCount());
        std::vector<char> onGuide(mesh.vertexCount(), 0);
        std::queue<size_t> queue;
        for (size_t c = 0; c < mesh.cornerCount(); ++c) {
            if (!guide[c] || none == mesh.oppositeCorner(c))
                continue;
            onGuide[mesh.cornerVertex(c)] = onGuide[mesh.cornerVertex(mesh.nextCorner(c))] = 1;
            const size_t f = mesh.cornerFace(c);
            if (ConstraintNone == ctx.cornerConstraints[c] || none != charts[f].source)
                continue;
            charts[f].source = c;
            charts[f].weight[ConstraintV == ctx.cornerConstraints[c] ? 1 : 0] = 1.0;
            queue.push(f);
        }
        while (!queue.empty()) {
            const size_t f = queue.front();
            queue.pop();
            if (charts[f].depth >= reach)
                continue;
            for (size_t l = 0; l < 3; ++l) {
                const size_t c = 3 * f + l, oc = mesh.oppositeCorner(c);
                if (none == oc || guide[c] || ConstraintNone != ctx.cornerConstraints[c]
                    || ConstraintNone != ctx.cornerConstraints[oc])
                    continue;
                const size_t g = mesh.cornerFace(oc);
                if (none != charts[g].source)
                    continue;
                // uv in f = quarterTurn[r] (uv in g) + t(c), as the cover's
                // transition constraints have it.
                const int r = (ctx.rotation[c] % 4 + 4) % 4;
                Chart& next = charts[g];
                const Chart& here = charts[f];
                next.source = here.source;
                next.depth = here.depth + 1;
                for (size_t j = 0; j < 2; ++j)
                    next.weight[j] = here.weight[0] * quarterTurn[r][0][j] + here.weight[1] * quarterTurn[r][1][j];
                next.terms = here.terms;
                for (size_t i = 0; i < 2; ++i)
                    if (0.0 != here.weight[i])
                        next.terms.push_back({ uvVariables + 2 * c + i, here.weight[i] });
                queue.push(g);
            }
        }
        for (size_t vertex = 0; vertex < mesh.vertexCount(); ++vertex) {
            const auto& fan = mesh.cornersAroundVertex(vertex);
            int sum = 0;
            bool boundary = false;
            for (size_t c : fan) {
                sum = (sum + ctx.rotation[c]) % 4;
                boundary = boundary || none == mesh.oppositeCorner(c);
            }
            if (boundary || 0 == sum)
                continue;
            if (onGuide[vertex]) {
                ++*conesOnGuides;
                if (nullptr != std::getenv("AUTOREMESHER_GUIDE_SEPARATION_DEBUG")) {
                    const Vector3& p = mesh.position(vertex);
                    std::cerr << "guide cone: index " << sum << " on the guide at " << p.x() << " " << p.y() << " " << p.z() << std::endl;
                }
                continue;
            }
            size_t best = none;
            for (size_t c : fan) {
                const Chart& chart = charts[mesh.cornerFace(c)];
                if (none == chart.source)
                    continue;
                if (none == best || chart.depth < charts[mesh.cornerFace(best)].depth)
                    best = c;
            }
            if (none == best)
                continue;
            const Chart& chart = charts[mesh.cornerFace(best)];
            const size_t source = chart.source, f0 = mesh.cornerFace(source);
            const size_t across = ConstraintV == ctx.cornerConstraints[source] ? 1 : 0;
            // The side the guide's face is on: its third vertex has a larger
            // or smaller coordinate across the guide than the guide.
            const Vector2 inward = frames[f0].map(-mesh.edgeVector(mesh.previousCorner(source)));
            const double sign = (0 == across ? inward.x() : inward.y()) < 0.0 ? -1.0 : 1.0;
            GuideSeparation separation;
            separation.cone = vertex;
            separation.guideCorner = source;
            separation.faces = chart.depth;
            for (size_t j = 0; j < 2; ++j)
                if (0.0 != chart.weight[j])
                    separation.row.push_back({ 2 * best + j, sign * chart.weight[j] });
            for (const auto& term : chart.terms)
                separation.row.push_back({ term.first, sign * term.second });
            separation.row.push_back({ 2 * source + across, -sign });
            separations.push_back(std::move(separation));
        }
        return separations;
    }

    // Research (TODO 5.7), AUTOREMESHER_CONE_SEPARATION=1. Cones that lie
    // closer than one cell to each other in the relaxed cover snap onto each
    // other when their coordinates are rounded, which no later step can
    // undo. After the singularity separation of Bommes, Campen, Ebke, Alliez
    // and Kobbelt, "Integer-Grid Maps for Reliable Quad Meshing" (2013,
    // section 3.3), re-implemented from the paper: for each pair of cones
    // whose coordinates, brought into one chart along a shortest path of
    // faces, differ by less than 1 in both, the larger difference is asked to
    // be at least 1 with the sign it has in the relaxed cover.
    const size_t coneSeparationReach = 8;

    struct ConeSeparation {
        size_t first = 0, second = 0;
        // Coefficients of the cover's variables whose sum is the separated
        // difference; `relaxed` is its value on the relaxed cover (0..1).
        std::vector<std::pair<size_t, double>> row;
        double relaxed = 0.0;
    };

    std::vector<ConeSeparation> coneSeparations(const CoverContext& ctx, size_t uvVariables,
        const MixedIntegerLeastSquares& s, size_t reach)
    {
        std::vector<ConeSeparation> separations;
        const SurfaceMesh& mesh = ctx.mesh;
        const size_t none = SurfaceMesh::npos;
        std::vector<char> cone(mesh.vertexCount(), 0);
        for (size_t vertex = 0; vertex < mesh.vertexCount(); ++vertex) {
            int sum = 0;
            bool boundary = false;
            for (size_t c : mesh.cornersAroundVertex(vertex)) {
                sum = (sum + ctx.rotation[c]) % 4;
                boundary = boundary || none == mesh.oppositeCorner(c);
            }
            cone[vertex] = !boundary && 0 != sum && !mesh.cornersAroundVertex(vertex).empty();
        }
        // uv in the first cone's chart of a point with uv (u, v) in a face's
        // chart: weight * (u, v) + terms, per coordinate.
        struct Chart {
            size_t depth = 0;
            double weight[2][2] = { { 1.0, 0.0 }, { 0.0, 1.0 } };
            std::vector<std::pair<size_t, double>> terms[2];
        };
        for (size_t first = 0; first < mesh.vertexCount(); ++first) {
            if (!cone[first])
                continue;
            const size_t firstCorner = mesh.cornersAroundVertex(first).front();
            std::map<size_t, Chart> charts;
            std::map<size_t, size_t> found;
            std::queue<size_t> queue;
            charts[mesh.cornerFace(firstCorner)] = Chart();
            queue.push(mesh.cornerFace(firstCorner));
            while (!queue.empty()) {
                const size_t f = queue.front();
                queue.pop();
                const Chart here = charts[f];
                for (size_t l = 0; l < 3; ++l) {
                    const size_t c = 3 * f + l, vertex = mesh.cornerVertex(c);
                    if (cone[vertex] && vertex > first && 0 == found.count(vertex))
                        found[vertex] = c;
                }
                if (here.depth >= reach)
                    continue;
                for (size_t l = 0; l < 3; ++l) {
                    const size_t c = 3 * f + l, oc = mesh.oppositeCorner(c);
                    if (none == oc || 0 != charts.count(mesh.cornerFace(oc)))
                        continue;
                    // uv in f = quarterTurn[r] (uv in g) + t(c), as the cover's
                    // transition constraints have it.
                    const int r = (ctx.rotation[c] % 4 + 4) % 4;
                    Chart next;
                    next.depth = here.depth + 1;
                    for (size_t a = 0; a < 2; ++a) {
                        for (size_t j = 0; j < 2; ++j)
                            next.weight[a][j] = here.weight[a][0] * quarterTurn[r][0][j] + here.weight[a][1] * quarterTurn[r][1][j];
                        next.terms[a] = here.terms[a];
                        for (size_t k = 0; k < 2; ++k)
                            if (0.0 != here.weight[a][k])
                                next.terms[a].push_back({ uvVariables + 2 * c + k, here.weight[a][k] });
                    }
                    charts[mesh.cornerFace(oc)] = next;
                    queue.push(mesh.cornerFace(oc));
                }
            }
            for (const auto& item : found) {
                const size_t corner = item.second;
                const Chart& chart = charts[mesh.cornerFace(corner)];
                std::vector<std::pair<size_t, double>> rows[2];
                double difference[2] = { 0.0, 0.0 };
                for (size_t a = 0; a < 2; ++a) {
                    rows[a].push_back({ 2 * firstCorner + a, 1.0 });
                    for (size_t j = 0; j < 2; ++j)
                        if (0.0 != chart.weight[a][j])
                            rows[a].push_back({ 2 * corner + j, -chart.weight[a][j] });
                    for (const auto& term : chart.terms[a])
                        rows[a].push_back({ term.first, -term.second });
                    for (const auto& term : rows[a])
                        difference[a] += term.second * s.value(term.first);
                }
                if (std::max(std::fabs(difference[0]), std::fabs(difference[1])) >= 1.0)
                    continue;
                const size_t a = std::fabs(difference[0]) >= std::fabs(difference[1]) ? 0 : 1;
                const double sign = difference[a] < 0.0 ? -1.0 : 1.0;
                ConeSeparation separation;
                separation.first = first;
                separation.second = item.first;
                separation.relaxed = sign * difference[a];
                for (const auto& term : rows[a])
                    separation.row.push_back({ term.first, sign * term.second });
                separations.push_back(std::move(separation));
            }
        }
        return separations;
    }

    // Appends "cover_system" and one "rounding_iteration" per pass to
    // `diagnostics`, and fills `result` with the residuals and map validity.
    bool solveQuadCover(const CoverContext& ctx, std::vector<double>* values,
        const ProgressHandler* progressHandler,
        std::vector<DiagnosticRecord>* diagnostics, DiagnosticRecord* result)
    {
        const SurfaceMesh& mesh = ctx.mesh;
        const std::vector<int>& rotation = ctx.rotation;
        const std::vector<char>& seam = ctx.seam;
        const std::vector<signed char>& cornerConstraints = ctx.cornerConstraints;
        const std::vector<double>* faceScaling = ctx.faceScaling;
        const double scale = ctx.scale;
        const size_t corners = mesh.cornerCount();
        const size_t uvVariables = 2 * corners;
        const size_t variables = 2 * uvVariables;
        const auto report = [progressHandler](float fraction, const char* name) {
            if (nullptr != progressHandler && *progressHandler)
                (*progressHandler)(fraction, name);
        };
        report(0.0f, "Building cover system");
        const std::vector<FaceFrame> frames = computeFaceFrames(ctx);
        // Rows of quads between guides and the cones next to them:
        // measured always; with AUTOREMESHER_GUIDE_SEPARATION=1 each is an
        // integer variable of its own with the lower bound 1 (research).
        size_t conesOnGuides = 0;
        const std::vector<GuideSeparation> separations = guideSeparations(ctx, frames, uvVariables,
            guideSeparationReach, &conesOnGuides);
        const char* separationMode = std::getenv("AUTOREMESHER_GUIDE_SEPARATION");
        const bool separate = nullptr != separationMode && std::string("1") == separationMode && !separations.empty();
        const size_t coneSeparationCount = nullptr != ctx.coneSeparationRows ? ctx.coneSeparationRows->size() : 0;
        MixedIntegerLeastSquares s(variables + (separate ? separations.size() : 0) + coneSeparationCount);
        // Research (TODO 5.7): AUTOREMESHER_COVER_PERIOD=<p> replaces the
        // period 2 of the translations (1: any integer; 4: an extreme).
        const char* coverPeriod = std::getenv("AUTOREMESHER_COVER_PERIOD");
        // Research (TODO 5.7): AUTOREMESHER_COVER_LATTICE=points asks for what
        // an integer grid map needs and no more (Bommes, Zimmer and Kobbelt
        // 2009): translations in Z and every cone on an integer point. Even
        // translations put the cones on integer points as well, but a
        // quarter-turn cone x = R x + T, T = (2a, 2b), lands on (a - b, a + b):
        // only on the points with u + v even
        // (docs/sessions/2026-11-30-cover-lattice-parity.md).
        const char* coverLattice = std::getenv("AUTOREMESHER_COVER_LATTICE");
        // "cones" is the same lattice with the cone coordinates kept as the
        // integers the rounding works on: with "points" the elimination kept
        // translations and expressed the cones through them, which changed
        // the relaxed solve itself (ridge 700 times larger, continuous energy
        // up to 17 % off; docs/sessions/2026-12-01-results-cover-lattice.md).
        const bool latticeCones = nullptr != coverLattice && std::string("cones") == coverLattice;
        const bool latticePoints = latticeCones || (nullptr != coverLattice && std::string("points") == coverLattice);
        const int translationPeriod = latticePoints ? 1 : (nullptr != coverPeriod && std::atoi(coverPeriod) > 0 ? std::atoi(coverPeriod) : 2);
        size_t conePoints = 0;
        for (size_t t = 0; t < 2 * corners; ++t)
            s.setVariablePeriod(uvVariables + t, translationPeriod);
        const auto separationValue = [&](const GuideSeparation& separation) {
            double value = 0.0;
            for (const auto& term : separation.row)
                value += term.second * s.value(term.first);
            return value;
        };
        // Count, smallest value, and how many are below half a row (they
        // round to no row at all) or below 0.99.
        const auto appendSeparations = [&](const std::string& prefix) {
            if (separations.empty())
                return;
            double smallest = std::numeric_limits<double>::max();
            size_t belowHalf = 0, belowOne = 0;
            for (const GuideSeparation& separation : separations) {
                const double value = separationValue(separation);
                smallest = std::min(smallest, value);
                belowHalf += value < 0.5;
                belowOne += value < 0.99;
            }
            if (nullptr != std::getenv("AUTOREMESHER_GUIDE_SEPARATION_DEBUG"))
                for (const GuideSeparation& separation : separations) {
                    const Vector3& p = mesh.position(separation.cone);
                    int sum = 0;
                    for (size_t c : mesh.cornersAroundVertex(separation.cone))
                        sum = (sum + rotation[c]) % 4;
                    std::cerr << prefix << " separation: cone " << separation.cone << " index " << sum << " at " << p.x() << " " << p.y() << " " << p.z()
                              << " faces " << separation.faces << " rows " << separationValue(separation) << std::endl;
                }
            result->set(prefix + "_guide_separation_min", smallest);
            result->set(prefix + "_guide_separation_below_half", (double)belowHalf);
            result->set(prefix + "_guide_separation_below_one", (double)belowOne);
        };
        double expectedCells = 0.0;
        for (size_t f = 0; f < mesh.faceCount(); ++f) {
            const FaceFrame& frame = frames[f];
            const double faceArea = .5 * Vector3::crossProduct(mesh.edgeVector(3 * f), -mesh.edgeVector(3 * f + 2)).length();
            expectedCells += faceArea / (frame.su * frame.sv);
            for (size_t l = 0; l < 3; ++l) {
                size_t c = 3 * f + l, n = mesh.nextCorner(c);
                const Vector2 target = nullptr != ctx.cornerTargets ? (*ctx.cornerTargets)[c] : frame.map(mesh.edgeVector(c));
                const double weight = frame.su * frame.sv * (nullptr != ctx.faceStiffening ? (*ctx.faceStiffening)[f] : 1.0);
                s.addEnergy(2 * n, 1, 2 * c, -1, target.x(), weight);
                s.addEnergy(2 * n + 1, 1, 2 * c + 1, -1, target.y(), weight);
            }
        }
        s.addConstraint(0, 1);
        s.addConstraint(1, 1);
        size_t hardCoordinateCount = 0;
        for (size_t c = 0; c < corners; ++c) {
            size_t oc = mesh.oppositeCorner(c);
            if (oc == SurfaceMesh::npos)
                continue;
            const size_t tc = uvVariables + 2 * c;
            const size_t toc = uvVariables + 2 * oc;
            int r = rotation[c];
            if (seam[c]) {
                addRotationConstraints(s, tc, toc, r, 1.0);
            } else {
                s.addConstraint(tc, 1);
                s.addConstraint(tc + 1, 1);
            }
        }
        for (size_t c = 0; c < corners; ++c) {
            const size_t oc = mesh.oppositeCorner(c);
            if (oc == SurfaceMesh::npos)
                continue;
            const size_t other = mesh.nextCorner(oc);
            const size_t tc = uvVariables + 2 * c;
            const int r = (rotation[c] % 4 + 4) % 4;
            if (r == 0) {
                s.addConstraint(2 * c, 1, 2 * other, -1, tc, -1);
                s.addConstraint(2 * c + 1, 1, 2 * other + 1, -1, tc + 1, -1);
            } else if (r == 1) {
                s.addConstraint(2 * c, 1, 2 * other + 1, -1, tc, -1);
                s.addConstraint(2 * c + 1, 1, 2 * other, 1, tc + 1, -1);
            } else if (r == 2) {
                s.addConstraint(2 * c, 1, 2 * other, 1, tc, -1);
                s.addConstraint(2 * c + 1, 1, 2 * other + 1, 1, tc + 1, -1);
            } else {
                s.addConstraint(2 * c, 1, 2 * other + 1, 1, tc, -1);
                s.addConstraint(2 * c + 1, 1, 2 * other, -1, tc + 1, -1);
            }
        }
        for (size_t vertex = 0; vertex < mesh.vertexCount(); ++vertex) {
            const auto& incident = mesh.cornersAroundVertex(vertex);
            if (incident.empty())
                continue;
            size_t start = incident.front(), c = start;
            int accumulated = 0;
            bool closed = true;
            std::vector<std::pair<size_t, int>> wheel;
            do {
                if (mesh.oppositeCorner(c) == SurfaceMesh::npos) {
                    closed = false;
                    break;
                }
                wheel.push_back({ c, accumulated });
                accumulated = (accumulated + rotation[c]) % 4;
                c = mesh.nextCorner(mesh.oppositeCorner(c));
            } while (c != start && wheel.size() <= incident.size() + 1);
            if (latticePoints && closed && c == start && accumulated != 0) {
                // One corner is enough: the others are its images under
                // quarter turns and integer translations.
                s.setVariablePeriod(2 * start, 1);
                s.setVariablePeriod(2 * start + 1, 1);
                if (latticeCones) {
                    s.setVariableKept(2 * start);
                    s.setVariableKept(2 * start + 1);
                }
                ++conePoints;
            }
            if (!closed || c != start || accumulated != 0)
                continue;
            for (int coord = 0; coord < 2; ++coord) {
                std::vector<std::pair<size_t, double>> row;
                for (const auto& item : wheel) {
                    const size_t t = uvVariables + 2 * item.first;
                    const int r = item.second;
                    if (coord == 0) {
                        if (r == 0)
                            row.push_back({ t, 1 });
                        else if (r == 1)
                            row.push_back({ t + 1, 1 });
                        else if (r == 2)
                            row.push_back({ t, -1 });
                        else
                            row.push_back({ t + 1, -1 });
                    } else {
                        if (r == 0)
                            row.push_back({ t + 1, 1 });
                        else if (r == 1)
                            row.push_back({ t, -1 });
                        else if (r == 2)
                            row.push_back({ t + 1, -1 });
                        else
                            row.push_back({ t, 1 });
                    }
                }
                s.addConstraint(row);
            }
        }
        for (size_t c = 0; c < corners; ++c) {
            const size_t n = mesh.nextCorner(c);
            const int constraint = cornerConstraints[c];
            if (constraint == ConstraintV) {
                s.setVariablePeriod(2 * c + 1, 1);
                s.setVariablePeriod(2 * n + 1, 1);
                hardCoordinateCount += 2;
                s.addConstraint(2 * c + 1, 1, 2 * n + 1, -1);
            } else if (constraint == ConstraintU) {
                s.setVariablePeriod(2 * c, 1);
                s.setVariablePeriod(2 * n, 1);
                hardCoordinateCount += 2;
                s.addConstraint(2 * c, 1, 2 * n, -1);
            }
        }
        if (separate)
            for (size_t i = 0; i < separations.size(); ++i) {
                const size_t variable = variables + i;
                std::vector<std::pair<size_t, double>> row = { { variable, 1.0 } };
                for (const auto& term : separations[i].row)
                    row.push_back({ term.first, -term.second });
                s.setVariablePeriod(variable, 1);
                s.setVariableLowerBound(variable, 1.0);
                s.addConstraint(row);
            }
        for (size_t i = 0; i < coneSeparationCount; ++i) {
            const size_t variable = variables + (separate ? separations.size() : 0) + i;
            std::vector<std::pair<size_t, double>> row = { { variable, 1.0 } };
            for (const auto& term : (*ctx.coneSeparationRows)[i])
                row.push_back({ term.first, -term.second });
            s.setVariablePeriod(variable, 1);
            s.setVariableLowerBound(variable, 1.0);
            s.addConstraint(row);
        }
        report(0.2f, "Eliminating cover constraints");
        s.finalizeConstraints();
        if (coneSeparationCount > 0) {
            result->set("cone_separations", (double)coneSeparationCount);
            result->set("cone_separations_bounded", (double)s.boundedKernelVariableCount());
        }
        if (nullptr != ctx.guideCorners) {
            result->set("guide_separations", (double)separations.size());
            result->set("guide_separations_bounded", (double)s.boundedKernelVariableCount());
            result->set("cones_on_guides", (double)conesOnGuides);
        }
        {
            DiagnosticRecord record("cover_system");
            record.set("faces", (double)mesh.faceCount());
            record.set("variables", (double)variables);
            record.set("kernel_size", (double)s.kernelSize());
            record.set("original_integers", (double)s.originalIntegerVariableCount());
            record.set("kernel_integers", (double)s.integerKernelVariableCount());
            record.set("hard_coordinates", (double)hardCoordinateCount);
            if (latticePoints)
                record.set("cone_points", (double)conePoints);
            record.set("dropped_constraints", (double)s.droppedConstraintCount());
            record.set("elimination_nonzeros", (double)s.eliminationNonZeros());
            record.set("elimination_over_budget", s.eliminationOverBudget() ? 1.0 : 0.0);
            diagnostics->push_back(std::move(record));
        }
        if (s.eliminationOverBudget())
            return false;
        // Rounding converges well short of the cap, so spread the fraction over
        // the passes it is expected to take and clamp instead of pacing it
        // against the cap and barely moving.
        // Research: AUTOREMESHER_ROUND_BATCHES may ask for more passes than 100.
        const char* roundBatches = std::getenv("AUTOREMESHER_ROUND_BATCHES");
        const size_t maximumIterations = std::max<size_t>(100, nullptr != roundBatches ? 4 * (size_t)std::max(0, std::atoi(roundBatches)) + 8 : 0);
        const size_t expectedIterations = 1 + MixedIntegerLeastSquares::expectedRoundingPasses();
        size_t iterations = 0;
        double continuousRescale = 1.0;
        // Research (track injective-rounding): AUTOREMESHER_INJECTIVE_ROUNDING
        // = one | batch rounds with InjectiveRounding instead of the batches
        // below (docs/research/tracks/injective-rounding.md).
        const char* injective = std::getenv("AUTOREMESHER_INJECTIVE_ROUNDING");
        for (size_t iteration = 0; iteration < maximumIterations; ++iteration) {
            report(0.3f + 0.65f * std::min(1.0f, (float)iteration / expectedIterations),
                "Rounding cover to integers");
            const bool solved = s.solveIteration();
            ++iterations;
            const MixedIntegerLeastSquares::IterationStats& stats = s.lastIterationStats();
            DiagnosticRecord record("rounding_iteration");
            record.set("iteration", (double)stats.iteration);
            record.set("kernel_integers", (double)stats.integerVariables);
            record.set("fixed_before", (double)stats.fixedBefore);
            record.set("newly_fixed", (double)stats.newlyFixed);
            record.set("max_rounding_shift", stats.maximumRoundingShift);
            record.set("mean_rounding_shift", stats.meanRoundingShift);
            if (stats.lookaheadTried > 0) {
                record.set("lookahead_tried", (double)stats.lookaheadTried);
                record.set("lookahead_switched", (double)stats.lookaheadSwitched);
            }
            appendSolveStats(&record, "solve", stats.solve);
            diagnostics->push_back(std::move(record));
            result->set("iterations", (double)iterations);
            if (!solved)
                return false;
            if (0 == iteration) {
                continuousRescale = matchCellCount(mesh, expectedCells, &s);
                result->set("continuous_rescale", continuousRescale);
                if (const char* stiffen = std::getenv("AUTOREMESHER_CONTINUOUS_STIFFEN")) {
                    // Research (TODO 5.7): local stiffening of the relaxed
                    // cover (Bommes et al. 2009, section 5.1, in its
                    // simplest form). The faces at a vertex of an inverted
                    // or degenerate face weigh `factor` times more and the
                    // cover is built and solved again, up to `rounds` times.
                    const size_t rounds = (size_t)std::max(0, std::atoi(stiffen));
                    const char* factorText = std::getenv("AUTOREMESHER_CONTINUOUS_STIFFEN_FACTOR");
                    const double factor = nullptr != factorText && std::atof(factorText) > 1.0 ? std::atof(factorText) : 4.0;
                    std::vector<char> badVertex(mesh.vertexCount(), 0);
                    size_t badFaces = 0;
                    for (size_t f = 0; f < mesh.faceCount(); ++f) {
                        const auto uv = [&](size_t c) { return Vector2(s.value(2 * c), s.value(2 * c + 1)); };
                        if (Predicates::orient2d(uv(3 * f), uv(3 * f + 1), uv(3 * f + 2)) <= 0) {
                            ++badFaces;
                            for (size_t l = 0; l < 3; ++l)
                                badVertex[mesh.cornerVertex(3 * f + l)] = 1;
                        }
                    }
                    result->set("stiffen_bad_faces_round" + std::to_string(ctx.stiffenRound), (double)badFaces);
                    result->set("stiffen_rounds", (double)ctx.stiffenRound);
                    if (ctx.stiffenRound < rounds && badFaces > 0) {
                        std::vector<double> stiffening = nullptr != ctx.faceStiffening ? *ctx.faceStiffening : std::vector<double>(mesh.faceCount(), 1.0);
                        size_t stiffened = 0;
                        for (size_t f = 0; f < mesh.faceCount(); ++f) {
                            bool near = false;
                            for (size_t l = 0; l < 3; ++l)
                                near = near || badVertex[mesh.cornerVertex(3 * f + l)];
                            if (near) {
                                stiffening[f] *= factor;
                                ++stiffened;
                            }
                        }
                        result->set("stiffen_faces", (double)stiffened);
                        CoverContext stiffer = ctx;
                        stiffer.faceStiffening = &stiffening;
                        stiffer.stiffenRound = ctx.stiffenRound + 1;
                        return solveQuadCover(stiffer, values, progressHandler, diagnostics, result);
                    }
                }
                if (nullptr == ctx.cornerTargets && nullptr != std::getenv("AUTOREMESHER_CONTINUOUS_RETARGET")) {
                    // Research (TODO 5.7): the relaxed cover is untangled
                    // over the whole island (patience 60, up to 300 rounds),
                    // and the cover is built again with that map's own uv
                    // steps as the energy's targets: the repaired map is then
                    // the minimum the rounding starts from and is pulled to.
                    untangleCover(mesh, frames, untangleWholeMap, &s, result, "retarget_untangle", 60, 300);
                    const std::vector<double> repaired = cornerUvs(s, uvVariables);
                    size_t badFaces = 0;
                    for (size_t f = 0; f < mesh.faceCount(); ++f) {
                        const auto uv = [&](size_t c) { return Vector2(repaired[2 * c], repaired[2 * c + 1]); };
                        badFaces += Predicates::orient2d(uv(3 * f), uv(3 * f + 1), uv(3 * f + 2)) <= 0;
                    }
                    result->set("retarget_bad_faces", (double)badFaces);
                    std::vector<Vector2> targets(mesh.cornerCount());
                    for (size_t c = 0; c < mesh.cornerCount(); ++c) {
                        const size_t n = mesh.nextCorner(c);
                        targets[c] = Vector2(repaired[2 * n] - repaired[2 * c], repaired[2 * n + 1] - repaired[2 * c + 1]);
                    }
                    CoverContext retargeted = ctx;
                    retargeted.cornerTargets = &targets;
                    return solveQuadCover(retargeted, values, progressHandler, diagnostics, result);
                }
                if (nullptr == ctx.coneSeparationRows && nullptr != std::getenv("AUTOREMESHER_CONE_SEPARATION")) {
                    // The pairs are known only from the relaxed cover, so the
                    // system is built a second time with their rows. A
                    // version meant to stay would build it once in two steps.
                    const std::vector<ConeSeparation> pairs = coneSeparations(ctx, uvVariables, s, coneSeparationReach);
                    result->set("cone_separations", (double)pairs.size());
                    if (!pairs.empty()) {
                        std::vector<std::vector<std::pair<size_t, double>>> rows;
                        for (const ConeSeparation& pair : pairs)
                            rows.push_back(pair.row);
                        CoverContext separated = ctx;
                        separated.coneSeparationRows = &rows;
                        return solveQuadCover(separated, values, progressHandler, diagnostics, result);
                    }
                }
                result->set("continuous_energy", s.energy());
                appendSizeFidelity(result, "continuous", mesh, s, faceScaling, scale);
                // Nothing is fixed in the first pass, so its solution is the
                // continuous relaxation: flips there are not caused by
                // rounding.
                const std::vector<double> uvs = cornerUvs(s, uvVariables);
                appendUvOrientation(result, "continuous", measureUvOrientation(uvs));
                appendWinding(result, "continuous", measureWinding(mesh, rotation, frames, uvs, "continuous"));
                dumpFlips(mesh, uvs, "continuous");
                dumpCover(mesh, uvs, cornerConstraints, "continuous");
                if (nullptr != std::getenv("AUTOREMESHER_TMESH")) {
                    // Research (TODO 5.7, part B), a measurement only: the
                    // T-mesh (motorcycle graph) of the map before rounding,
                    // traced on an exact whole-number copy. Nothing of the
                    // solve is touched. Reasons 7 and 8 are this side's: the
                    // winding contract is not met, or no exact copy exists.
                    const Winding winding = measureWinding(mesh, rotation, frames, uvs, nullptr);
                    const bool wound = 0 == winding.miswoundCones && 0 == winding.shortCones && 0 == winding.miswoundRegular;
                    std::vector<std::int64_t> exact;
                    double unit = 0.0;
                    TMeshReport tmesh;
                    if (!wound)
                        tmesh.reason = 7;
                    else if (!exactCoverCopy(s, uvVariables, &exact, &unit))
                        tmesh.reason = 8;
                    else {
                        static std::atomic<int> dumps { 0 };
                        const char* prefix = std::getenv("AUTOREMESHER_TMESH_DUMP");
                        // Research (TODO 5.7, part D): AUTOREMESHER_TMESH_GEOMETRY
                        // adds the partition's geometry to the record, for
                        // tools/bench/tmesh_embed.py.
                        tmesh = traceTMesh(mesh, exact, cornerConstraints, unit,
                            nullptr == prefix ? std::string() : std::string(prefix) + "." + std::to_string(dumps++) + ".obj",
                            nullptr != std::getenv("AUTOREMESHER_TMESH_GEOMETRY"));
                        if (!tmesh.geometry.empty())
                            result->label("tgeom", tmesh.geometry);
                    }
                    result->set("tmesh_traced", TMeshReport::Traced == tmesh.reason ? 1.0 : 0.0);
                    result->set("tmesh_reason", (double)tmesh.reason);
                    result->set("tmesh_unit", unit);
                    result->set("tmesh_bad_faces", (double)tmesh.badFaces);
                    result->set("tmesh_cones", (double)tmesh.cones);
                    result->set("tmesh_start_points", (double)tmesh.startPoints);
                    result->set("tmesh_seeds", (double)tmesh.seeds);
                    result->set("tmesh_coned_line_ends", (double)tmesh.conedLineEnds);
                    result->set("tmesh_traces", (double)tmesh.traces);
                    result->set("tmesh_segments", (double)tmesh.segments);
                    result->set("tmesh_nodes", (double)tmesh.nodes);
                    result->set("tmesh_t_junctions", (double)tmesh.tJunctions);
                    result->set("tmesh_head_on", (double)tmesh.headOn);
                    result->set("tmesh_ties", (double)tmesh.ties);
                    result->set("tmesh_arcs", (double)tmesh.arcs);
                    result->set("tmesh_cells", (double)tmesh.cells);
                    result->set("tmesh_b1_not_four_corners", (double)tmesh.cellsNotFourCorners);
                    result->set("tmesh_b1_non_axis", (double)tmesh.cellsNonAxis);
                    result->set("tmesh_b2_euler_defect", (double)tmesh.eulerDefect);
                    result->set("tmesh_b3_unequal_sides", (double)tmesh.cellsUnequalSides);
                    result->set("tmesh_b3_worst", tmesh.worstSideMismatch);
                    result->set("tmesh_b4_off_arcs", (double)tmesh.flaggedEdgesOffArcs);
                    result->set("tmesh_flagged_edges", (double)tmesh.flaggedEdges);
                    result->set("tmesh_held_unaligned", (double)tmesh.heldUnaligned);
                    result->set("tmesh_border_edges", (double)tmesh.borderEdges);
                    result->set("tmesh_border_unaligned", (double)tmesh.borderUnaligned);
                    result->set("tmesh_aligned_node_edges", (double)tmesh.alignedNodeEdges);
                    result->set("tmesh_anomalies", (double)tmesh.anomalies);
                    result->set("tmesh_longest_trace", tmesh.longestTrace);
                    result->set("tmesh_trace_length", tmesh.totalTraceLength);
                    result->set("tmesh_faces", (double)mesh.faceCount());
                    result->set("tmesh_map_area", tmesh.mapArea);
                    result->set("tmesh_cell_area", tmesh.cellArea);
                    result->set("tmesh_seconds", tmesh.seconds);
                    if (TMeshReport::Traced == tmesh.reason && nullptr != std::getenv("AUTOREMESHER_TMESH_QUANTIZE")) {
                        // Research (TODO 5.7, part C), a measurement only:
                        // whole-number lengths for the T-mesh's edges.
                        const QuantizationReport q = quantizeTMesh(tmesh.graph, true);
                        result->set("tq_failure", (double)q.failure);
                        result->set("tq_edges", (double)q.edges);
                        result->set("tq_cells", (double)q.cells);
                        result->set("tq_critical_nodes", (double)q.criticalNodes);
                        result->set("tq_critical_edges", (double)q.criticalEdges);
                        result->set("tq_stage_one_steps", (double)q.stageOneSteps);
                        result->set("tq_stage_one_zeros", (double)q.stageOneZeros);
                        result->set("tq_energy_one", q.energyOne);
                        result->set("tq_energy_two", q.energyTwo);
                        result->set("tq_kept", (double)q.kept);
                        result->set("tq_refused_invalid", (double)q.refusedInvalid);
                        result->set("tq_refused_worse", (double)q.refusedWorse);
                        result->set("tq_no_strip", (double)q.noStrip);
                        result->set("tq_twice_refused", (double)q.twiceRefused);
                        result->set("tq_twice_recovered", (double)q.twiceRecovered);
                        result->set("tq_ideal_quads", q.idealQuads);
                        result->set("tq_implied_quads_one", q.impliedQuadsOne);
                        result->set("tq_implied_quads", q.impliedQuads);
                        result->set("tq_zero_edges", (double)q.zeroEdges);
                        result->set("tq_largest_ratio", q.largestRatio);
                        result->set("tq_loops", (double)q.loops);
                        result->set("tq_loops_under_three", (double)q.loopsUnderThree);
                        result->set("tq_seconds", q.seconds);
                        result->label("tq_dump", q.dump);
                    }
                }
                appendSeparations("continuous");
                if (nullptr != std::getenv("AUTOREMESHER_CONTINUOUS_REPAIR")) {
                    // Research (TODO 5.7), a measurement only: can the
                    // untangler make the relaxed cover free of folds, with
                    // every integer still free? Once around the bad faces
                    // as after rounding, once over the whole island. The
                    // cover is put back each time, so the run's result is
                    // the same with and without the switch.
                    std::vector<double> relaxed(s.kernelSize());
                    for (size_t k = 0; k < relaxed.size(); ++k)
                        relaxed[k] = s.kernelValue(k);
                    const auto measure = [&](size_t rings, const std::string& name) {
                        const auto start = std::chrono::steady_clock::now();
                        untangleCover(mesh, frames, rings, &s, result, name + "_untangle");
                        result->set(name + "_seconds", std::chrono::duration<double>(std::chrono::steady_clock::now() - start).count());
                        const std::vector<double> repaired = cornerUvs(s, uvVariables);
                        appendUvOrientation(result, name, measureUvOrientation(repaired));
                        appendWinding(result, name, measureWinding(mesh, rotation, frames, repaired, name.c_str()));
                        for (size_t k = 0; k < relaxed.size(); ++k)
                            s.setKernelValue(k, relaxed[k]);
                    };
                    measure(untangleRings, "repaired_local");
                    measure(untangleWholeMap, "repaired_whole");
                }
                if (nullptr != ctx.planFaceEdges) {
                    // sqrt(3D area / uv area): the edge of a unit cell on the face.
                    ctx.planFaceEdges->assign(mesh.faceCount(), 0.0);
                    for (size_t f = 0; f < mesh.faceCount(); ++f) {
                        const size_t a = 3 * f, b = 3 * f + 1, c = 3 * f + 2;
                        const double ax = s.value(2 * a), ay = s.value(2 * a + 1);
                        const double uvArea = .5 * std::fabs((s.value(2 * b) - ax) * (s.value(2 * c + 1) - ay) - (s.value(2 * c) - ax) * (s.value(2 * b + 1) - ay));
                        const double area = .5 * Vector3::crossProduct(mesh.edgeVector(a), -mesh.edgeVector(c)).length();
                        (*ctx.planFaceEdges)[f] = uvArea > 0.0 && area > 0.0 ? std::sqrt(area / uvArea) : 0.0;
                    }
                    return true;
                }
            }
            if (0 == iteration && nullptr != injective)
                injectiveRounding(mesh, frames, continuousRescale, std::string("batch") != injective, &s, result);
            if (s.converged())
                break;
        }
        // Nothing below solves again; the factorisation was the largest
        // thing alive during the untangling that follows.
        s.releaseSystem();
        report(0.96f, "Rounding cover to integers");
        size_t violatedConstraints = 0;
        const double constraintResidual = s.constraintResidual(1e-6, &violatedConstraints);
        result->set("converged", s.converged() ? 1.0 : 0.0);
        result->set("integrality_residual", s.integralityResidual());
        result->set("rounded_energy", s.energy());
        result->set("constraint_residual", constraintResidual);
        result->set("violated_constraints", (double)violatedConstraints);
        {
            const std::vector<double> uvs = cornerUvs(s, uvVariables);
            appendUvOrientation(result, "rounded", measureUvOrientation(uvs));
            appendSizeFidelity(result, "rounded", mesh, s, faceScaling, scale);
            result->set("rounded_cells", coverCellArea(mesh, s));
            appendWinding(result, "rounded", measureWinding(mesh, rotation, frames, uvs, "rounded"));
            dumpFlips(mesh, uvs, "rounded");
            dumpCover(mesh, uvs, cornerConstraints, "rounded");
            appendSeparations("rounded");
            if (separate)
                result->set("guide_separations_raised", (double)s.raisedToBoundCount());
        }
        report(0.97f, "Untangling cover");
        {
            const auto untangleStart = std::chrono::steady_clock::now();
            // Research (TODO 5.7): AUTOREMESHER_UNTANGLE_WHOLE untangles
            // the whole island after rounding, not two rings around the
            // bad faces.
            untangleCover(mesh, frames, nullptr != std::getenv("AUTOREMESHER_UNTANGLE_WHOLE") ? untangleWholeMap : untangleRings, &s, result);
            result->set("untangle_seconds", std::chrono::duration<double>(std::chrono::steady_clock::now() - untangleStart).count());
            const std::vector<double> uvs = cornerUvs(s, uvVariables);
            appendUvOrientation(result, "untangled", measureUvOrientation(uvs));
            appendSizeFidelity(result, "untangled", mesh, s, faceScaling, scale);
            result->set("untangled_cells", coverCellArea(mesh, s));
            appendWinding(result, "untangled", measureWinding(mesh, rotation, frames, uvs, "untangled"));
            dumpFlips(mesh, uvs, "untangled");
            dumpCover(mesh, uvs, cornerConstraints, "untangled");
            result->set("untangled_energy", s.energy());
        }
        values->resize(variables);
        for (size_t i = 0; i < variables; ++i)
            (*values)[i] = s.value(i);
        return s.converged();
    }

    void buildResultUv(const SurfaceMesh& mesh, const std::vector<int>& rotation,
        const std::vector<double>& allValues,
        size_t uvVariables, QuadParameterizer::Result* result, DiagnosticRecord* diagnostics)
    {
        const std::vector<double> unsnapped(allValues.begin(), allValues.begin() + uvVariables);
        std::vector<double> uv = unsnapped;
        for (double& coordinate : uv) {
            const double integer = std::round(coordinate);
            if (std::fabs(coordinate - integer) < 0.01)
                coordinate = integer;
        }
        // A snap moves a corner by up to 0.01, enough to invert a thin
        // triangle the map had right (untangling leaves some), though it
        // also rights some that were inverted by less. A vertex next to a
        // triangle the snap inverted keeps its unsnapped uv, at all its
        // corners so that the charts stay consistent, where that leaves
        // fewer of its triangles inverted; repeated until nothing changes,
        // which ends because each change lowers the count.
        {
            const auto bad = [&](size_t f) {
                const auto at = [&](size_t c) { return Vector2(uv[2 * c], uv[2 * c + 1]); };
                return Predicates::orient2d(at(3 * f), at(3 * f + 1), at(3 * f + 2)) <= 0;
            };
            const auto badUnsnapped = [&](size_t f) {
                const auto at = [&](size_t c) { return Vector2(unsnapped[2 * c], unsnapped[2 * c + 1]); };
                return Predicates::orient2d(at(3 * f), at(3 * f + 1), at(3 * f + 2)) <= 0;
            };
            const auto setVertex = [&](size_t vertex, const std::vector<double>& from, std::vector<double>* to) {
                for (size_t c : mesh.cornersAroundVertex(vertex)) {
                    (*to)[2 * c] = from[2 * c];
                    (*to)[2 * c + 1] = from[2 * c + 1];
                }
            };
            const auto badAround = [&](size_t vertex) {
                size_t count = 0;
                for (size_t c : mesh.cornersAroundVertex(vertex))
                    count += bad(mesh.cornerFace(c));
                return count;
            };
            std::vector<char> kept(mesh.vertexCount(), 0);
            const std::vector<double> snapped = uv;
            size_t keptCount = 0;
            for (bool changed = true; changed;) {
                changed = false;
                for (size_t f = 0; f < mesh.faceCount(); ++f) {
                    if (!bad(f) || badUnsnapped(f))
                        continue;
                    for (size_t l = 0; l < 3 && bad(f); ++l) {
                        const size_t vertex = mesh.cornerVertex(3 * f + l);
                        if (kept[vertex])
                            continue;
                        const size_t before = badAround(vertex);
                        setVertex(vertex, unsnapped, &uv);
                        if (badAround(vertex) < before) {
                            kept[vertex] = 1;
                            ++keptCount;
                            changed = true;
                        } else {
                            setVertex(vertex, snapped, &uv);
                        }
                    }
                }
            }
            diagnostics->set("snap_kept_vertices", (double)keptCount);
        }
        // The map quad extraction actually sees, after the snap above.
        appendUvOrientation(diagnostics, "snapped", measureUvOrientation(uv));
        result->singularVertices.clear();
        for (size_t vertex = 0; vertex < mesh.vertexCount(); ++vertex) {
            const auto& fan = mesh.cornersAroundVertex(vertex);
            int sum = 0;
            bool boundary = false;
            for (size_t c : fan) {
                sum = (sum + rotation[c]) % 4;
                if (mesh.oppositeCorner(c) == SurfaceMesh::npos)
                    boundary = true;
            }
            if (!boundary && sum != 0)
                result->singularVertices.push_back(vertex);
        }
        result->triangleUvs.assign(mesh.faceCount(), std::vector<Vector2>(3));
        for (size_t f = 0; f < mesh.faceCount(); ++f)
            for (size_t l = 0; l < 3; ++l) {
                size_t c = 3 * f + l;
                result->triangleUvs[f][l] = Vector2(uv[2 * c], uv[2 * c + 1]);
            }
    }

}

bool QuadParameterizer::parameterize(const std::vector<Vector3>& vertices,
    const std::vector<std::vector<size_t>>& triangles,
    const std::vector<Vector3>* guidance, double quadEdgeLength,
    const FeatureEdgeSet& hardEdges, Result* result,
    const std::vector<double>* faceScaling,
    const std::vector<double>* faceScalingU,
    const std::vector<double>* faceScalingV,
    const ProgressHandler* progressHandler,
    const SurfaceMesh* surfaceMesh,
    std::vector<double>* planFaceEdges)
{
    const auto report = [progressHandler](float fraction, const char* name) {
        if (nullptr != progressHandler && *progressHandler)
            (*progressHandler)(fraction, name);
    };

    if (vertices.empty() || triangles.empty() || !(quadEdgeLength > 0.0))
        return false;
    report(0.0f, "Initializing cover field");
    std::unique_ptr<SurfaceMesh> ownMesh;
    if (nullptr == surfaceMesh) {
        ownMesh.reset(new SurfaceMesh(vertices, triangles));
        surfaceMesh = ownMesh.get();
    }
    const SurfaceMesh& mesh = *surfaceMesh;
    if (mesh.faceCount() != triangles.size())
        return false;
    const size_t corners = mesh.cornerCount();
    const size_t uvVariables = 2 * corners;
    const std::vector<char> hardCorners = featureCornerFlags(mesh, hardEdges);
    const double scale = std::max(1e-12, quadEdgeLength);

    std::vector<Vector3> normals;
    initializeFieldAndNormals(mesh, guidance, &normals, &result->field);
    {
        // Faces where unit() had to fall back because a normal or a projected
        // guidance direction had (near) zero length.
        const bool hasGuidance = guidance && guidance->size() == mesh.faceCount();
        size_t zeroNormals = 0, zeroGuidance = 0;
        for (size_t f = 0; f < mesh.faceCount(); ++f) {
            const Vector3 normal = mesh.faceNormal(f);
            if (normal.length() < 1e-12)
                ++zeroNormals;
            if (hasGuidance) {
                const Vector3 projected = (*guidance)[f] - normals[f] * Vector3::dotProduct((*guidance)[f], normals[f]);
                if (projected.length() < 1e-12)
                    ++zeroGuidance;
            }
        }
        {
            DiagnosticRecord record("cover_input");
            record.set("faces", (double)mesh.faceCount());
            record.set("vertices", (double)mesh.vertexCount());
            record.set("scale", scale);
            record.set("zero_normal_faces", (double)zeroNormals);
            record.set("zero_guidance_faces", (double)zeroGuidance);
            result->diagnostics.push_back(std::move(record));
        }
    }
    const std::vector<Vector3> fieldBeforeBrush = result->field;

    std::vector<double> activeScalingU(mesh.faceCount(), 1.0), activeScalingV(mesh.faceCount(), 1.0);
    const bool trackDirectionalScale = faceScalingU && faceScalingV
        && faceScalingU->size() == mesh.faceCount() && faceScalingV->size() == mesh.faceCount();
    if (trackDirectionalScale) {
        activeScalingU = *faceScalingU;
        activeScalingV = *faceScalingV;
    }

    report(0.04f, "Smoothing cross field");
    if (!(guidance && guidance->size() == mesh.faceCount()))
        smoothCrossField(mesh, normals, hardCorners, &result->field);
    brushFieldAlongSpanningTree(mesh, normals, &result->field);

    report(0.14f, "Computing corner rotations");
    std::vector<int> rotation = computeCornerRotations(mesh, result->field, normals);
    const std::vector<char> guideCorners = featureCornerFlags(mesh, hardEdges, FeatureEdgeSet::Hard);
    // Research (TODO 5.7): empty unless AUTOREMESHER_GUIDE_FIELD=smooth.
    const std::vector<Vector3> guideDirections = smoothedGuideDirections(mesh, hardEdges);
    std::vector<signed char> cornerConstraints = computeCornerConstraints(mesh, result->field,
        normals, hardCorners, guideDirections);
    const bool hasGuides = std::find(guideCorners.begin(), guideCorners.end(), 1) != guideCorners.end();
    std::vector<char> followed(corners, 0);
    if (hasGuides) {
        const char* follow = std::getenv("AUTOREMESHER_GUIDE_FOLLOW");
        if (nullptr != follow && std::string("1") == follow) {
            size_t guideVertices = 0, stuck = 0;
            const size_t turned = followGuides(mesh, result->field, normals, guideCorners, guideDirections, &rotation, &followed,
                &guideVertices, &stuck);
            DiagnosticRecord record("guide_follow");
            record.set("guide_vertices", (double)guideVertices);
            record.set("rerounded_edges", (double)turned);
            record.set("stuck_sides", (double)stuck);
            result->diagnostics.push_back(std::move(record));
        }
    }
    std::vector<char> rerounded;
    const size_t reroundedEdges = raiseSmallConeAngles(mesh, result->field, normals, cornerConstraints,
        &rotation, &rerounded);
    for (size_t c = 0; c < corners; ++c)
        rerounded[c] = rerounded[c] || followed[c];
    // Track acute-filter (research): unset as before; `quarter` gives acute
    // sectors a quarter turn first (rule acute-filter-1); `off` drops no edge
    // as acute (control arm K).
    const char* acuteFilter = std::getenv("AUTOREMESHER_ACUTE_FILTER");
    const std::string acuteMode = nullptr != acuteFilter ? acuteFilter : "";
    std::vector<char> quarterFixed;
    if ("quarter" == acuteMode) {
        DiagnosticRecord record("acute_sectors");
        quarterFixed = quarterAcuteSectors(mesh, result->field, normals, hardCorners, &rotation, &rerounded, &record);
        result->diagnostics.push_back(std::move(record));
    }
    std::vector<char> acute = "off" == acuteMode ? std::vector<char>(corners, 0)
        : acuteSectorCorners(mesh, hardCorners, scale, nullptr != std::getenv("AUTOREMESHER_ACUTE_BORDERS"),
            quarterFixed.empty() ? nullptr : &quarterFixed);
    {
        size_t acuteBorder = 0;
        for (size_t c = 0; c < corners; ++c)
            acuteBorder += acute[c] && mesh.isBoundaryCorner(c) && ConstraintNone != cornerConstraints[c];
        DiagnosticRecord record("acute_borders");
        record.set("border_edges_released", (double)acuteBorder);
        result->diagnostics.push_back(std::move(record));
    }
    if (hasGuides) {
        // What became of the guides' edges alone (research, TODO 5.7), as
        // the rule stands; then, with AUTOREMESHER_GUIDE_ACUTE=keep, a guide
        // edge keeps its isoline next to an acute corner of other edges.
        result->diagnostics.push_back(creaseConstraintRecord(mesh, guideCorners, cornerConstraints, rerounded, acute,
            "guide_constraints"));
        const char* keep = std::getenv("AUTOREMESHER_GUIDE_ACUTE");
        if (nullptr != keep && std::string("keep") == keep)
            for (size_t c = 0; c < corners; ++c)
                if (guideCorners[c])
                    acute[c] = 0;
    }
    result->diagnostics.push_back(creaseConstraintRecord(mesh, hardCorners, cornerConstraints, rerounded, acute));
    // A hard edge's constraint follows the field, which a re-rounded edge
    // no longer does: on that edge the two faces could ask for different
    // isolines and collapse it.
    for (size_t c = 0; c < corners; ++c)
        if (rerounded[c] || acute[c])
            cornerConstraints[c] = ConstraintNone;
    result->cornerRotations = rotation;
    if (trackDirectionalScale)
        applyDirectionalSwaps(mesh, fieldBeforeBrush, result->field, normals,
            &activeScalingU, &activeScalingV);
    report(0.20f, "Correcting field curl");
    DiagnosticRecord curlDiagnostics("curl_correction");
    curlDiagnostics.set("rerounded_edges", (double)reroundedEdges);
    applyCurlCorrection(mesh, normals, rotation, cornerConstraints,
        faceScaling, scale, 1e-4, &activeScalingU, &activeScalingV, &result->field,
        &curlDiagnostics);
    result->diagnostics.push_back(std::move(curlDiagnostics));
    const std::vector<char> seam = computeSeam(mesh, rotation);

    const CoverContext ctx { mesh, result->field, normals, rotation, seam, cornerConstraints,
        activeScalingU, activeScalingV, faceScaling, scale, planFaceEdges, hasGuides ? &guideCorners : nullptr };

    // The cover solve reports on its own 0..1, so remap it into the tail of this
    // function's range and keep the fractions monotonic end to end.
    ProgressHandler coverProgress;
    if (nullptr != progressHandler && *progressHandler) {
        coverProgress = [progressHandler](float fraction, const char* name) {
            (*progressHandler)(0.35f + 0.63f * fraction, name);
        };
    }
    std::vector<double> allValues;
    DiagnosticRecord coverResult("cover_result");
    if (!solveQuadCover(ctx, &allValues, coverProgress ? &coverProgress : nullptr,
            &result->diagnostics, &coverResult)) {
        coverResult.set("ok", 0.0);
        result->diagnostics.push_back(std::move(coverResult));
        return false;
    }
    if (nullptr != planFaceEdges) {
        result->diagnostics.push_back(std::move(coverResult));
        return true;
    }

    report(0.99f, "Building cover uvs");
    buildResultUv(mesh, rotation, allValues, uvVariables, result, &coverResult);
    coverResult.set("ok", 1.0);
    result->diagnostics.push_back(std::move(coverResult));
    return true;
}
}
