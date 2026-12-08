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
#include <AutoRemesher/FrameField>

#include <AutoRemesher/ConstrainedLeastSquares>
#include <AutoRemesher/SurfaceMesh>
#include <Eigen/Eigenvalues>
#include <algorithm>
#include <array>
#include <cmath>
#include <cstdlib>
#include <utility>
#include <tbb/blocked_range.h>
#include <tbb/parallel_for.h>

namespace AutoRemesher {
namespace {
    constexpr double kSymmetry = 4.0;

    // Radius, in mean edges of the mesh, around a conical tip within which
    // curvature does not guide the field. Without it, quads fold next to the
    // tip of open cones; 2, 4 and 16 keep the tip as well. The radius moves
    // singularities far from the tip, which changes folds elsewhere either
    // way: 8 had the fewest over all bench sets (2 had 2 % more).
    constexpr double kTipUnguidedEdges = 8.0;

    struct FacetTangentBasis {
        Vector3 tangent;
        Vector3 perpendicularTangent;
        Vector3 normal;
    };

    Vector3 normalizedOrFallback(const Vector3& vector, const Vector3& fallback)
    {
        return vector.length() <= 1e-12 ? fallback.normalized() : vector.normalized();
    }

    FacetTangentBasis createFacetTangentBasis(const SurfaceMesh& mesh, size_t face)
    {
        const Vector3 normal = normalizedOrFallback(mesh.faceNormal(face), Vector3(0, 0, 1));
        Vector3 tangent = mesh.edgeVector(3 * face);
        tangent = tangent - Vector3::dotProduct(tangent, normal) * normal;
        if (tangent.length() <= 1e-12) {
            tangent = std::fabs(normal.x()) < .9 ? Vector3(1, 0, 0) : Vector3(0, 1, 0);
            tangent = tangent - Vector3::dotProduct(tangent, normal) * normal;
        }
        tangent = normalizedOrFallback(tangent, Vector3(1, 0, 0));
        return { tangent, Vector3::crossProduct(normal, tangent), normal };
    }

    double tangentAngle(const Vector3& vector, const FacetTangentBasis& basis)
    {
        return std::atan2(Vector3::dotProduct(vector, basis.perpendicularTangent), Vector3::dotProduct(vector, basis.tangent));
    }

    void accumulateCurvatureTensor(std::array<double, 6>* tensor, const Vector3& edge, double dihedral)
    {
        const Vector3 unitEdge = normalizedOrFallback(edge, Vector3(1, 0, 0));
        const double weightedDihedral = edge.length() * dihedral;
        (*tensor)[0] += weightedDihedral * unitEdge.x() * unitEdge.x();
        (*tensor)[1] += weightedDihedral * unitEdge.x() * unitEdge.y();
        (*tensor)[2] += weightedDihedral * unitEdge.y() * unitEdge.y();
        (*tensor)[3] += weightedDihedral * unitEdge.x() * unitEdge.z();
        (*tensor)[4] += weightedDihedral * unitEdge.y() * unitEdge.z();
        (*tensor)[5] += weightedDihedral * unitEdge.z() * unitEdge.z();
    }

    Eigen::Matrix3d curvatureTensorMatrix(const std::array<double, 6>& coefficients)
    {
        Eigen::Matrix3d matrix;
        matrix << coefficients[0], coefficients[1], coefficients[3], coefficients[1], coefficients[2], coefficients[4], coefficients[3], coefficients[4], coefficients[5];
        return matrix;
    }
}

bool FrameField::create(const SurfaceMesh& mesh, const FeatureEdgeSet& sharpEdges,
    std::vector<Vector3>* field, std::vector<DiagnosticRecord>* diagnostics,
    const std::vector<size_t>* tipVertices)
{
    if (nullptr == field || mesh.faceCount() == 0)
        return false;
    const size_t faces = mesh.faceCount();
    std::vector<FacetTangentBasis> facetBases(faces);
    tbb::parallel_for(tbb::blocked_range<size_t>(0, faces), [&](const tbb::blocked_range<size_t>& range) {
        for (size_t faceIndex = range.begin(); faceIndex != range.end(); ++faceIndex)
            facetBases[faceIndex] = createFacetTangentBasis(mesh, faceIndex);
    });

    std::vector<double> periodic(2 * faces, 0.0), certainty(faces, 0.0);
    std::vector<char> locked(faces, 0);
    const std::vector<char> sharpCorners = featureCornerFlags(mesh, sharpEdges);
    // Research (TODO 5.7): empty unless AUTOREMESHER_GUIDE_FIELD asks for it.
    const std::vector<Vector3> guideDirections = smoothedGuideDirections(mesh, sharpEdges);
    for (size_t faceIndex = 0; faceIndex < faces; ++faceIndex)
        for (size_t cornerIndex = 3 * faceIndex; cornerIndex < 3 * faceIndex + 3; ++cornerIndex) {
            const size_t oppositeCornerIndex = mesh.oppositeCorner(cornerIndex);
            if (oppositeCornerIndex != SurfaceMesh::npos && !sharpCorners[cornerIndex])
                continue;
            const bool smoothed = !guideDirections.empty() && guideDirections[cornerIndex].lengthSquared() > 0.0;
            const double fieldAngle = kSymmetry * tangentAngle(smoothed ? guideDirections[cornerIndex] : mesh.edgeVector(cornerIndex), facetBases[faceIndex]);
            periodic[2 * faceIndex] = std::cos(fieldAngle);
            periodic[2 * faceIndex + 1] = std::sin(fieldAngle);
            locked[faceIndex] = 1;
        }

    std::vector<std::array<double, 6>> vertexTensor(mesh.vertexCount());
    tbb::parallel_for(tbb::blocked_range<size_t>(0, vertexTensor.size()), [&](const tbb::blocked_range<size_t>& range) {
        for (size_t vertexIndex = range.begin(); vertexIndex != range.end(); ++vertexIndex)
            vertexTensor[vertexIndex].fill(0.0);
    });
    for (size_t cornerIndex = 0; cornerIndex < mesh.cornerCount(); ++cornerIndex) {
        const size_t oppositeCornerIndex = mesh.oppositeCorner(cornerIndex);
        if (oppositeCornerIndex == SurfaceMesh::npos || oppositeCornerIndex < cornerIndex)
            continue;
        accumulateCurvatureTensor(&vertexTensor[mesh.cornerVertex(cornerIndex)], mesh.edgeVector(cornerIndex), mesh.normalAngle(cornerIndex));
        accumulateCurvatureTensor(&vertexTensor[mesh.cornerVertex(mesh.nextCorner(cornerIndex))], mesh.edgeVector(cornerIndex), mesh.normalAngle(cornerIndex));
    }
    double maximumCertainty = 0.0;
    tbb::parallel_for(tbb::blocked_range<size_t>(0, faces), [&](const tbb::blocked_range<size_t>& range) {
        for (size_t faceIndex = range.begin(); faceIndex != range.end(); ++faceIndex)
            if (!locked[faceIndex]) {
                std::array<double, 6> total {};
                for (size_t cornerIndex = 3 * faceIndex; cornerIndex < 3 * faceIndex + 3; ++cornerIndex)
                    for (size_t coefficientIndex = 0; coefficientIndex < 6; ++coefficientIndex)
                        total[coefficientIndex] += vertexTensor[mesh.cornerVertex(cornerIndex)][coefficientIndex];
                Eigen::Matrix3d tensor = curvatureTensorMatrix(total);
                double trace = tensor(0, 0) + tensor(1, 1) + tensor(2, 2);
                const double regularizer = trace == 0.0 ? 1e-6 : 1e-6 * trace;
                tensor(0, 0) += regularizer;
                tensor(1, 1) += regularizer;
                tensor(2, 2) += regularizer;
                Eigen::SelfAdjointEigenSolver<Eigen::Matrix3d> eig(tensor);
                if (eig.info() != Eigen::Success)
                    continue;
                std::array<int, 3> ordered = { 0, 1, 2 };
                std::sort(ordered.begin(), ordered.end(), [&](int a, int b) {
                    return std::fabs(eig.eigenvalues()[a]) > std::fabs(eig.eigenvalues()[b]);
                });
                const int primaryEigenvectorIndex = ordered[0], secondaryEigenvectorIndex = ordered[1];
                const Eigen::Vector3d direction = eig.eigenvectors().col(primaryEigenvectorIndex);
                const Vector3 principalDirection(direction.x(), direction.y(), direction.z());
                const double fieldAngle = kSymmetry * tangentAngle(principalDirection, facetBases[faceIndex]);
                periodic[2 * faceIndex] = std::cos(fieldAngle);
                periodic[2 * faceIndex + 1] = std::sin(fieldAngle);
                certainty[faceIndex] = std::fabs(eig.eigenvalues()[primaryEigenvectorIndex] - eig.eigenvalues()[secondaryEigenvectorIndex]);
            }
    });
    for (double certaintyValue : certainty)
        maximumCertainty = std::max(maximumCertainty, certaintyValue);
    if (maximumCertainty > 0.0)
        for (double& certaintyValue : certainty)
            certaintyValue /= maximumCertainty;

    // Around a conical tip the principal directions run radially and around
    // the apex, a field of index 1: four quarter turns where the tip asks for
    // round(deficit / 90 degrees), two at a cone. Guided there, the field
    // keeps the two quarter turns the tip does not take right next to it, and
    // the quads between them fold. Without guidance near the tip the smooth
    // field moves them away.
    // Research (track field-curvature-diffuse, --experiment field_diffuse=T,
    // T >= 0): the curvature target as a 4th-power vector of length
    // certainty is diffused for time T mean face areas, then the field is
    // solved once against it (T = 0: once against the raw target). Unset: the
    // five solves below, whose later ones aim at the previous solution.
    double diffuseTime = -1.0;
    if (const char* diffuseText = std::getenv("AUTOREMESHER_FIELD_DIFFUSE")) {
        char* end = nullptr;
        const double value = std::strtod(diffuseText, &end);
        if (end != diffuseText && *end == '\0' && std::isfinite(value) && value >= 0.0)
            diffuseTime = value;
    }

    // Faces within the tip radius of a conical tip, which curvature does not
    // guide.
    std::vector<char> tipBall(faces, 0);
    if (nullptr != tipVertices && !tipVertices->empty()) {
        const double radius = kTipUnguidedEdges * mesh.averageEdgeLength();
        std::vector<size_t> stamp(mesh.vertexCount(), SurfaceMesh::npos);
        std::vector<size_t> ball;
        for (const size_t tip : *tipVertices) {
            if (tip >= mesh.vertexCount())
                continue;
            ball.assign(1, tip);
            stamp[tip] = tip;
            for (size_t i = 0; i < ball.size(); ++i)
                for (const size_t c : mesh.cornersAroundVertex(ball[i])) {
                    tipBall[mesh.cornerFace(c)] = 1;
                    const size_t u = mesh.cornerVertex(mesh.nextCorner(c));
                    if (stamp[u] == tip || (mesh.position(u) - mesh.position(tip)).length() > radius)
                        continue;
                    stamp[u] = tip;
                    ball.push_back(u);
                }
        }
    }
    // The raw target before the tip rule, for the diffusion.
    const std::vector<double> rawCertainty = certainty;
    size_t unguidedFaces = 0;
    for (size_t f = 0; f < faces; ++f)
        if (tipBall[f] && !locked[f] && certainty[f] > 0.0) {
            certainty[f] = 0.0;
            ++unguidedFaces;
        }

    const auto normalizePeriodic = [&]() {
        tbb::parallel_for(tbb::blocked_range<size_t>(0, faces), [&](const tbb::blocked_range<size_t>& range) {
            for (size_t faceIndex = range.begin(); faceIndex != range.end(); ++faceIndex) {
                const double periodicLength = std::hypot(periodic[2 * faceIndex], periodic[2 * faceIndex + 1]);
                if (periodicLength > 1e-30) {
                    periodic[2 * faceIndex] /= periodicLength;
                    periodic[2 * faceIndex + 1] /= periodicLength;
                }
            }
        });
    };

    normalizePeriodic();

    // The rotation, as 4th powers, that carries face f's field into face g's
    // frame across the edge of corner c (f the face of c, g the other one).
    const auto edgeTransport = [&](size_t c, size_t f, size_t g) {
        const double transport = -kSymmetry * (tangentAngle(mesh.edgeVector(c), facetBases[g]) - tangentAngle(mesh.edgeVector(c), facetBases[f]));
        return std::make_pair(std::cos(transport), std::sin(transport));
    };
    const auto faceArea = [&](size_t f) {
        return 0.5 * Vector3::crossProduct(mesh.edgeVector(3 * f), mesh.edgeVector(3 * f + 1)).length();
    };

    // What the measures compare against: the raw target and its weight
    // after the tip rule, before any diffusion.
    const std::vector<double> rawTarget = periodic;
    std::vector<double> alignWeight(faces, 0.0);
    for (size_t f = 0; f < faces; ++f)
        if (!locked[f] && certainty[f] > 0.0)
            alignWeight[f] = certainty[f] * faceArea(f);

    size_t diffusedFaces = 0;
    if (diffuseTime > 0.0) {
        // min sum_f A_f |x_f - D_f|^2 + T * meanArea * sum_edges |R x_f - x_g|^2,
        // i.e. (M + T * meanArea * L) x = M D.
        double totalArea = 0.0;
        for (size_t f = 0; f < faces; ++f)
            totalArea += faceArea(f);
        const double edgeWeight = diffuseTime * totalArea / (double)faces;
        ConstrainedLeastSquares diffusion(2 * faces);
        for (size_t f = 0; f < faces; ++f) {
            const double area = faceArea(f);
            if (!(area > 0.0))
                continue;
            const double length = locked[f] ? 0.0 : rawCertainty[f];
            diffusion.addEnergy({ { 2 * f, 1.0 } }, length * periodic[2 * f], area);
            diffusion.addEnergy({ { 2 * f + 1, 1.0 } }, length * periodic[2 * f + 1], area);
        }
        if (edgeWeight > 0.0)
            for (size_t c = 0; c < mesh.cornerCount(); ++c) {
                const size_t other = mesh.oppositeCorner(c);
                if (other == SurfaceMesh::npos)
                    continue;
                const size_t f = mesh.cornerFace(c), g = mesh.cornerFace(other);
                if (f < g)
                    continue;
                const auto rotation = edgeTransport(c, f, g);
                diffusion.addEnergy({ { 2 * f, rotation.first }, { 2 * f + 1, rotation.second }, { 2 * g, -1.0 } }, 0.0, edgeWeight);
                diffusion.addEnergy({ { 2 * f, -rotation.second }, { 2 * f + 1, rotation.first }, { 2 * g + 1, -1.0 } }, 0.0, edgeWeight);
            }
        std::vector<double> diffused;
        if (!diffusion.solve(&diffused)) {
            if (nullptr != diagnostics) {
                DiagnosticRecord failed("frame_field");
                failed.set("ok", 0.0).set("field_diffuse", diffuseTime);
                appendSolveStats(&failed, "diffuse", diffusion.lastSolveStats());
                diagnostics->push_back(std::move(failed));
            }
            return false;
        }
        double longest = 0.0;
        for (size_t f = 0; f < faces; ++f)
            if (!locked[f])
                longest = std::max(longest, std::hypot(diffused[2 * f], diffused[2 * f + 1]));
        for (size_t f = 0; f < faces; ++f) {
            if (locked[f])
                continue;
            const double length = std::hypot(diffused[2 * f], diffused[2 * f + 1]);
            if (!(longest > 0.0) || !(length > 1e-30 * longest) || tipBall[f]) {
                certainty[f] = 0.0;
                continue;
            }
            periodic[2 * f] = diffused[2 * f] / length;
            periodic[2 * f + 1] = diffused[2 * f + 1] / length;
            certainty[f] = length / longest;
            ++diffusedFaces;
        }
    }

    ConstrainedLeastSquares system(2 * faces);
    for (size_t f = 0; f < faces; ++f)
        if (locked[f]) {
            system.addConstraint({ { 2 * f, 1.0 } }, periodic[2 * f]);
            system.addConstraint({ { 2 * f + 1, 1.0 } }, periodic[2 * f + 1]);
        }
    for (size_t c = 0; c < mesh.cornerCount(); ++c) {
        const size_t other = mesh.oppositeCorner(c);
        if (other == SurfaceMesh::npos)
            continue;
        const size_t f = mesh.cornerFace(c), g = mesh.cornerFace(other);
        if (f < g)
            continue;
        const auto rotation = edgeTransport(c, f, g);
        const double co = rotation.first, si = rotation.second;
        system.addEnergy({ { 2 * f, co }, { 2 * f + 1, si }, { 2 * g, -1.0 } }, 0.0);
        system.addEnergy({ { 2 * f, -si }, { 2 * f + 1, co }, { 2 * g + 1, -1.0 } }, 0.0);
    }
    std::vector<std::pair<size_t, size_t>> certaintyRows;
    certaintyRows.reserve(faces);
    for (size_t f = 0; f < faces; ++f)
        if (certainty[f] > 0.0) {
            const double weight = certainty[f] * certainty[f];
            const size_t rowU = system.addEnergy({ { 2 * f, 1.0 } }, periodic[2 * f], weight);
            const size_t rowV = system.addEnergy({ { 2 * f + 1, 1.0 } }, periodic[2 * f + 1], weight);
            certaintyRows.push_back({ rowU, rowV });
        }

    DiagnosticRecord record("frame_field");
    size_t lockedFaces = 0;
    for (size_t f = 0; f < faces; ++f)
        if (locked[f])
            ++lockedFaces;
    record.set("faces", (double)faces).set("locked_faces", (double)lockedFaces).set("tip_unguided_faces", (double)unguidedFaces);
    // Faces whose solved periodic vector was (near) zero, so the
    // normalisation had to leave it as is: an undefined direction.
    size_t zeroPeriodic = 0;
    const auto finishRecord = [&](bool succeeded) {
        if (nullptr == diagnostics)
            return;
        record.set("ok", succeeded ? 1.0 : 0.0).set("zero_periodic_faces", (double)zeroPeriodic);
        appendSolveStats(&record, "solve", system.lastSolveStats());
        diagnostics->push_back(std::move(record));
    };

    std::vector<double> solved;
    // Round 2 of the track (--experiment field_diffuse_solves=N, 1 to 5):
    // with field_diffuse, N solves, the later ones aiming at the previous
    // solution as without it.
    size_t diffuseSolves = 1;
    if (const char* solvesText = std::getenv("AUTOREMESHER_FIELD_DIFFUSE_SOLVES")) {
        const int value = std::atoi(solvesText);
        if (value >= 1 && value <= 5)
            diffuseSolves = (size_t)value;
    }
    const size_t iterations = diffuseTime >= 0.0 ? diffuseSolves : 5;
    for (size_t iteration = 0; iteration < iterations; ++iteration) {
        size_t rowIndex = 0;
        for (size_t f = 0; f < faces; ++f)
            if (certainty[f] > 0.0) {
                system.setEnergyRightHandSide(certaintyRows[rowIndex].first, periodic[2 * f]);
                system.setEnergyRightHandSide(certaintyRows[rowIndex].second, periodic[2 * f + 1]);
                ++rowIndex;
            }
        if (!system.solve(&solved)) {
            finishRecord(false);
            return false;
        }
        periodic.swap(solved);
        for (size_t f = 0; f < faces; ++f)
            if (std::hypot(periodic[2 * f], periodic[2 * f + 1]) <= 1e-30)
                ++zeroPeriodic;
        normalizePeriodic();
    }
    // Measures (track field-curvature-diffuse): the final cross against the
    // raw curvature target, weighted by raw certainty times area, in degrees
    // in [0, 45]; and the mean squared jump of the unit 4th-power field
    // across interior edges.
    double alignSum = 0.0, alignWeightSum = 0.0, jumpSum = 0.0;
    size_t interiorEdges = 0;
    for (size_t f = 0; f < faces; ++f)
        if (alignWeight[f] > 0.0) {
            const double difference = std::atan2(rawTarget[2 * f] * periodic[2 * f + 1] - rawTarget[2 * f + 1] * periodic[2 * f],
                rawTarget[2 * f] * periodic[2 * f] + rawTarget[2 * f + 1] * periodic[2 * f + 1]);
            alignSum += alignWeight[f] * std::fabs(difference) / kSymmetry * 180.0 / M_PI;
            alignWeightSum += alignWeight[f];
        }
    for (size_t c = 0; c < mesh.cornerCount(); ++c) {
        const size_t other = mesh.oppositeCorner(c);
        if (other == SurfaceMesh::npos)
            continue;
        const size_t f = mesh.cornerFace(c), g = mesh.cornerFace(other);
        if (f < g)
            continue;
        const auto rotation = edgeTransport(c, f, g);
        const double u = rotation.first * periodic[2 * f] + rotation.second * periodic[2 * f + 1] - periodic[2 * g];
        const double v = -rotation.second * periodic[2 * f] + rotation.first * periodic[2 * f + 1] - periodic[2 * g + 1];
        jumpSum += u * u + v * v;
        ++interiorEdges;
    }
    record.set("field_diffuse", diffuseTime).set("diffused_faces", (double)diffusedFaces).set("solves", (double)iterations);
    record.set("align_deg", alignWeightSum > 0.0 ? alignSum / alignWeightSum : 0.0);
    record.set("dirichlet", interiorEdges > 0 ? jumpSum / (double)interiorEdges : 0.0);
    finishRecord(true);
    field->resize(faces);
    tbb::parallel_for(tbb::blocked_range<size_t>(0, faces), [&](const tbb::blocked_range<size_t>& range) {
        for (size_t faceIndex = range.begin(); faceIndex != range.end(); ++faceIndex) {
            const double fieldAngle = std::atan2(periodic[2 * faceIndex + 1], periodic[2 * faceIndex]) / kSymmetry;
            (*field)[faceIndex] = std::cos(fieldAngle) * facetBases[faceIndex].tangent + std::sin(fieldAngle) * facetBases[faceIndex].perpendicularTangent;
        }
    });
    return true;
}

}
