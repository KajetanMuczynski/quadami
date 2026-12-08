/*
 *  This file adapts parts of Directional and SaddlePoint by Amir Vaxman:
 *
 *  Directional, a library for directional field processing.
 *  Copyright (C) 2021 Amir Vaxman <avaxman@gmail.com>
 *  (github.com/avaxman/Directional, commit 25738730,
 *  include/directional/Deprecated/iterative_rounding.h,
 *  IterativeRoundingTraits.h, SIInitialSolutionTraits.h)
 *
 *  SaddlePoint, a simple library for Eigen-based sparse nonlinear
 *  optimization. Copyright (C) 2021 Amir Vaxman <avaxman@gmail.com>
 *  (github.com/avaxman/SaddlePoint, commit b18b8652, LMSolver.h,
 *  DiagonalDamping.h)
 *
 *  Adapted to Quadami's quad cover (2026, Quadami contributors); see
 *  injectiverounding.h for what changed.
 *
 *  This Source Code Form is subject to the terms of the Mozilla Public
 *  License, v. 2.0. If a copy of the MPL was not distributed with this
 *  file, You can obtain one at http://mozilla.org/MPL/2.0/.
 *
 *  SPDX-License-Identifier: MPL-2.0
 */
#include <AutoRemesher/InjectiveRounding>
#include <Eigen/Sparse>
#include <Eigen/SparseCholesky>
#include <algorithm>
#include <chrono>
#include <cmath>
#include <limits>

namespace AutoRemesher {

InjectiveRounding::InjectiveRounding(size_t variableCount, const Options& options)
    : m_variableCount(variableCount)
    , m_options(options)
    , m_period(variableCount, 0)
    , m_lower(variableCount, -std::numeric_limits<double>::infinity())
    , m_rowStart(1, 0)
{
}

void InjectiveRounding::setInteger(size_t variable, int period, double lowerBound)
{
    if (variable >= m_variableCount || period <= 0)
        return;
    m_period[variable] = period;
    m_lower[variable] = lowerBound;
}

void InjectiveRounding::addEnergyRow(const std::vector<std::pair<size_t, double>>& coefficients, double rhs, double weight)
{
    for (const auto& term : coefficients)
        if (term.first < m_variableCount && 0.0 != term.second)
            m_rowTerms.push_back(term);
    m_rowStart.push_back(m_rowTerms.size());
    m_rowRhs.push_back(rhs);
    m_rowWeight.push_back(weight);
}

void InjectiveRounding::addTriangle(const std::array<Coordinate, 6>& corners, double targetCross, bool guarded)
{
    Face face;
    face.firstVariable = m_faceVariables.size();
    face.targetCross = targetCross;
    face.guarded = guarded && targetCross > 0.0;
    std::vector<size_t> variables;
    for (const Coordinate& c : corners)
        for (const auto& term : c.terms)
            variables.push_back(term.first);
    std::sort(variables.begin(), variables.end());
    variables.erase(std::unique(variables.begin(), variables.end()), variables.end());
    face.variableCount = variables.size();
    std::array<double, 6> constants;
    for (size_t i = 0; i < 6; ++i)
        constants[i] = corners[i].constant;
    m_faceConstants.push_back(constants);
    for (size_t v : variables) {
        m_faceVariables.push_back(v);
        std::array<double, 6> coefficients = { 0.0, 0.0, 0.0, 0.0, 0.0, 0.0 };
        for (size_t i = 0; i < 6; ++i)
            for (const auto& term : corners[i].terms)
                if (term.first == v)
                    coefficients[i] += term.second;
        m_faceCoefficients.push_back(coefficients);
    }
    m_faces.push_back(face);
}

// t = cross(p1 - p0, p2 - p0) / targetCross and, if asked, dt/dx over the
// face's variables in their order.
double InjectiveRounding::determinant(size_t f, const std::vector<double>& x, std::vector<double>* gradient) const
{
    const Face& face = m_faces[f];
    std::array<double, 6> p = m_faceConstants[f];
    for (size_t k = 0; k < face.variableCount; ++k) {
        const double value = x[m_faceVariables[face.firstVariable + k]];
        const std::array<double, 6>& a = m_faceCoefficients[face.firstVariable + k];
        for (size_t i = 0; i < 6; ++i)
            p[i] += a[i] * value;
    }
    const double x0 = p[0], y0 = p[1], x1 = p[2], y1 = p[3], x2 = p[4], y2 = p[5];
    const double cross = (x1 - x0) * (y2 - y0) - (x2 - x0) * (y1 - y0);
    if (nullptr != gradient) {
        // d cross / d (x0, y0, x1, y1, x2, y2)
        const double d[6] = { y1 - y2, x2 - x1, y2 - y0, x0 - x2, y0 - y1, x1 - x0 };
        gradient->assign(face.variableCount, 0.0);
        for (size_t k = 0; k < face.variableCount; ++k) {
            const std::array<double, 6>& a = m_faceCoefficients[face.firstVariable + k];
            double sum = 0.0;
            for (size_t i = 0; i < 6; ++i)
                sum += a[i] * d[i];
            (*gradient)[k] = sum / face.targetCross;
        }
    }
    return cross / face.targetCross;
}

// Directional's barrier residual 1 / g(t) - 1 and its derivative.
double InjectiveRounding::barrier(double t, double* derivative) const
{
    const double s = m_options.barrierStart;
    if (t <= 0.0) {
        if (nullptr != derivative)
            *derivative = -std::numeric_limits<double>::infinity();
        return std::numeric_limits<double>::infinity();
    }
    if (t >= s) {
        if (nullptr != derivative)
            *derivative = 0.0;
        return 0.0;
    }
    const double q = t / s;
    const double g = q * q * q - 3.0 * q * q + 3.0 * q;
    if (nullptr != derivative) {
        const double dg = 3.0 * t * t / (s * s * s) - 6.0 * t / (s * s) + 3.0 / s;
        *derivative = -dg / (g * g);
    }
    return 1.0 / g - 1.0;
}

double InjectiveRounding::energy(const std::vector<double>& x) const
{
    double total = 0.0;
    for (size_t r = 0; r + 1 < m_rowStart.size(); ++r) {
        double residual = -m_rowRhs[r];
        for (size_t k = m_rowStart[r]; k < m_rowStart[r + 1]; ++k)
            residual += m_rowTerms[k].second * x[m_rowTerms[k].first];
        residual *= m_rowScale[r];
        total += residual * residual;
    }
    const double wc = m_options.closeWeight, wk = m_options.constWeight, wb = m_options.barrierWeight;
    for (size_t i = 0; i < m_variableCount; ++i) {
        const double close = wc * (x[i] - m_previous[i]);
        total += close * close;
        if (m_fixed[i]) {
            const double miss = wk * (x[i] - m_target[i]) / m_period[i];
            total += miss * miss;
        }
    }
    for (size_t f = 0; f < m_faces.size(); ++f) {
        if (!m_faces[f].guarded)
            continue;
        const double b = barrier(determinant(f, x, nullptr), nullptr);
        if (std::isinf(b))
            return std::numeric_limits<double>::infinity();
        total += wb * wb * b * b;
    }
    return total;
}

bool InjectiveRounding::round(std::vector<double>* xOut, std::vector<std::pair<size_t, double>>* rounded, Stats* stats)
{
    const auto start = std::chrono::steady_clock::now();
    std::vector<double>& x = *xOut;
    *stats = Stats();
    stats->variables = m_variableCount;
    stats->faces = m_faces.size();
    rounded->clear();

    // Row scale: sqrt(w / mean w) / l, l the root mean square of the targets.
    const size_t rows = m_rowRhs.size();
    m_rowScale.assign(rows, 0.0);
    {
        double meanWeight = 0.0, meanSquare = 0.0;
        for (size_t r = 0; r < rows; ++r) {
            meanWeight += m_rowWeight[r];
            meanSquare += m_rowRhs[r] * m_rowRhs[r];
        }
        meanWeight = rows > 0 ? meanWeight / rows : 1.0;
        meanSquare = rows > 0 ? meanSquare / rows : 1.0;
        const double l = meanSquare > 0.0 ? std::sqrt(meanSquare) : 1.0;
        for (size_t r = 0; r < rows; ++r)
            m_rowScale[r] = meanWeight > 0.0 ? std::sqrt(m_rowWeight[r] / meanWeight) / l : 0.0;
    }

    // Faces positive at the start are guarded (the caller's exact test and
    // a positive determinant in floating point).
    for (size_t f = 0; f < m_faces.size(); ++f) {
        if (m_faces[f].guarded && !(determinant(f, x, nullptr) > 0.0))
            m_faces[f].guarded = false;
        if (m_faces[f].guarded)
            ++stats->guardedFaces;
        else
            ++stats->unguardedFaces;
    }

    // Lower-triangular pattern of the Gauss-Newton matrix: the rows, the
    // diagonal, and every face's variables with each other.
    typedef Eigen::SparseMatrix<double> Matrix;
    Matrix h(m_variableCount, m_variableCount);
    {
        std::vector<Eigen::Triplet<double>> pattern;
        for (size_t i = 0; i < m_variableCount; ++i)
            pattern.push_back({ (int)i, (int)i, 0.0 });
        for (size_t r = 0; r < rows; ++r)
            for (size_t a = m_rowStart[r]; a < m_rowStart[r + 1]; ++a)
                for (size_t b = m_rowStart[r]; b < m_rowStart[r + 1]; ++b)
                    if (m_rowTerms[a].first >= m_rowTerms[b].first)
                        pattern.push_back({ (int)m_rowTerms[a].first, (int)m_rowTerms[b].first, 0.0 });
        for (const Face& face : m_faces)
            for (size_t a = 0; a < face.variableCount; ++a)
                for (size_t b = 0; b <= a; ++b)
                    pattern.push_back({ (int)m_faceVariables[face.firstVariable + a], (int)m_faceVariables[face.firstVariable + b], 0.0 });
        h.setFromTriplets(pattern.begin(), pattern.end());
        h.makeCompressed();
    }
    const auto slot = [&](size_t row, size_t column) -> size_t {
        // Lower triangle: row >= column; column-major.
        const int* inner = h.innerIndexPtr();
        const int begin = h.outerIndexPtr()[column], end = h.outerIndexPtr()[column + 1];
        return (size_t)(std::lower_bound(inner + begin, inner + end, (int)row) - inner);
    };
    // Constant part (rows and closeness) and the slots of each face.
    std::vector<double> constant(h.nonZeros(), 0.0);
    std::vector<size_t> diagonal(m_variableCount);
    for (size_t i = 0; i < m_variableCount; ++i) {
        diagonal[i] = slot(i, i);
        constant[diagonal[i]] += m_options.closeWeight * m_options.closeWeight;
    }
    for (size_t r = 0; r < rows; ++r) {
        const double s2 = m_rowScale[r] * m_rowScale[r];
        for (size_t a = m_rowStart[r]; a < m_rowStart[r + 1]; ++a)
            for (size_t b = m_rowStart[r]; b < m_rowStart[r + 1]; ++b) {
                const size_t i = m_rowTerms[a].first, j = m_rowTerms[b].first;
                if (i >= j)
                    constant[slot(i, j)] += s2 * m_rowTerms[a].second * m_rowTerms[b].second;
            }
    }
    std::vector<size_t> faceSlotStart(m_faces.size() + 1, 0), faceSlots;
    for (size_t f = 0; f < m_faces.size(); ++f) {
        const Face& face = m_faces[f];
        for (size_t a = 0; a < face.variableCount; ++a)
            for (size_t b = 0; b <= a; ++b) {
                size_t i = m_faceVariables[face.firstVariable + a], j = m_faceVariables[face.firstVariable + b];
                if (i < j)
                    std::swap(i, j);
                faceSlots.push_back(slot(i, j));
            }
        faceSlotStart[f + 1] = faceSlots.size();
    }
    Eigen::SimplicialLLT<Matrix, Eigen::Lower> solver;
    solver.analyzePattern(h);

    m_fixed.assign(m_variableCount, 0);
    m_target.assign(m_variableCount, 0.0);
    m_previous = x;
    const auto lattice = [&](size_t i) {
        const double p = m_period[i];
        const double nearest = p * std::round(x[i] / p);
        if (nearest >= m_lower[i])
            return nearest;
        return p * std::ceil(m_lower[i] / p - 1e-9);
    };
    const auto fraction = [&](size_t i) {
        const double q = x[i] / m_period[i];
        return std::fabs(q - std::round(q));
    };
    size_t integers = 0;
    for (size_t i = 0; i < m_variableCount; ++i)
        integers += m_period[i] > 0;
    stats->integers = integers;
    size_t batchSize = 0;

    // One Levenberg-Marquardt solve from x (SaddlePoint's LMSolver with
    // DiagonalDamping).
    std::vector<double> gradient(m_variableCount), faceGradient, candidate(m_variableCount);
    Eigen::VectorXd rhs(m_variableCount), direction;
    const auto solve = [&]() {
        ++stats->solves;
        double lambda = m_options.initialLambda;
        double current = energy(x);
        bool moved = true;
        std::vector<double> undamped;
        for (size_t iteration = 0; iteration < m_options.maximumIterations; ++iteration) {
            ++stats->iterations;
            Eigen::Map<Eigen::VectorXd> hv(h.valuePtr(), h.nonZeros());
            if (!moved) {
                // A refused step: same point, only lambda changed.
                for (size_t k = 0; k < undamped.size(); ++k)
                    hv[k] = undamped[k];
            } else {
            // Gradient J^T r and Gauss-Newton matrix J^T J.
            const std::vector<double>& values = constant;
            for (size_t k = 0; k < values.size(); ++k)
                hv[k] = values[k];
            std::fill(gradient.begin(), gradient.end(), 0.0);
            for (size_t r = 0; r < rows; ++r) {
                double residual = -m_rowRhs[r];
                for (size_t k = m_rowStart[r]; k < m_rowStart[r + 1]; ++k)
                    residual += m_rowTerms[k].second * x[m_rowTerms[k].first];
                const double s2 = m_rowScale[r] * m_rowScale[r];
                for (size_t k = m_rowStart[r]; k < m_rowStart[r + 1]; ++k)
                    gradient[m_rowTerms[k].first] += s2 * residual * m_rowTerms[k].second;
            }
            const double wc = m_options.closeWeight, wk = m_options.constWeight, wb = m_options.barrierWeight;
            for (size_t i = 0; i < m_variableCount; ++i) {
                gradient[i] += wc * wc * (x[i] - m_previous[i]);
                if (m_fixed[i]) {
                    const double c = wk / m_period[i];
                    gradient[i] += c * c * (x[i] - m_target[i]);
                    hv[diagonal[i]] += c * c;
                }
            }
            for (size_t f = 0; f < m_faces.size(); ++f) {
                const Face& face = m_faces[f];
                if (!face.guarded)
                    continue;
                const double t = determinant(f, x, &faceGradient);
                double derivative = 0.0;
                const double b = barrier(t, &derivative);
                if (0.0 == b)
                    continue;
                const double scale = wb * derivative;
                size_t s = faceSlotStart[f];
                for (size_t a = 0; a < face.variableCount; ++a) {
                    gradient[m_faceVariables[face.firstVariable + a]] += wb * b * scale * faceGradient[a];
                    for (size_t c = 0; c <= a; ++c)
                        hv[faceSlots[s++]] += scale * scale * faceGradient[a] * faceGradient[c];
                }
            }
            undamped.assign(hv.data(), hv.data() + hv.size());
            moved = false;
            double largest = 0.0;
            for (size_t i = 0; i < m_variableCount; ++i)
                largest = std::max(largest, std::fabs(gradient[i]));
            if (largest < m_options.gradientTolerance)
                break;
            }
            // Damping: lambda times the diagonal of J^T J.
            for (size_t i = 0; i < m_variableCount; ++i)
                hv[diagonal[i]] *= 1.0 + lambda;
            for (size_t i = 0; i < m_variableCount; ++i)
                rhs[i] = -gradient[i];
            solver.factorize(h);
            ++stats->factorizations;
            if (Eigen::Success != solver.info())
                return;
            direction = solver.solve(rhs);
            if (direction.norm() < m_options.functionTolerance)
                break;
            for (size_t i = 0; i < m_variableCount; ++i)
                candidate[i] = x[i] + direction[i];
            const double next = energy(candidate);
            if (next < current) {
                ++stats->acceptedSteps;
                x.swap(candidate);
                moved = true;
                const bool small = std::fabs(current - next) < m_options.functionTolerance;
                current = next;
                lambda /= 10.0;
                if (small)
                    break;
            } else {
                lambda *= 10.0;
            }
        }
    };

    bool success = true;
    for (;;) {
        // The step's integers.
        std::vector<std::pair<double, size_t>> candidates;
        std::vector<size_t> step;
        for (size_t i = 0; i < m_variableCount; ++i) {
            if (m_period[i] <= 0 || m_fixed[i])
                continue;
            const double p = m_period[i];
            const bool raised = lattice(i) != p * std::round(x[i] / p);
            // A variable whose nearest lattice value is below its bound
            // goes first (the product's rule).
            candidates.push_back({ raised ? -1.0 : fraction(i), i });
        }
        if (candidates.empty())
            break;
        std::sort(candidates.begin(), candidates.end());
        if (m_options.oneAtATime) {
            step.push_back(candidates[0].second);
        } else {
            size_t nearly = 0;
            for (const auto& c : candidates)
                nearly += c.first >= 0.0 && c.first <= m_options.nearlyIntegral;
            if (0 == batchSize)
                batchSize = std::max<size_t>(1, (candidates.size() - nearly + m_options.batches - 1) / m_options.batches);
            for (const auto& c : candidates)
                if (c.first < 0.0 || c.first <= m_options.nearlyIntegral)
                    step.push_back(c.second);
            size_t taken = 0;
            for (const auto& c : candidates)
                if (c.first > m_options.nearlyIntegral && taken < batchSize) {
                    step.push_back(c.second);
                    ++taken;
                }
        }
        ++stats->steps;
        bool needsSolve = false;
        for (size_t i : step) {
            m_fixed[i] = 1;
            m_target[i] = lattice(i);
            if (m_target[i] != m_period[i] * std::round(x[i] / m_period[i]))
                ++stats->raisedToBound;
            if (std::fabs(x[i] - m_target[i]) / m_period[i] > m_options.integralTolerance)
                needsSolve = true;
        }
        if (!needsSolve) {
            stats->fixedWithoutSolve += step.size();
            continue;
        }
        m_previous = x;
        solve();
        // Directional's post-check, over every fixed integer.
        bool held = true;
        for (size_t i = 0; i < m_variableCount; ++i)
            if (m_fixed[i]) {
                const double miss = std::fabs(x[i] - m_target[i]) / m_period[i];
                stats->largestMiss = std::max(stats->largestMiss, miss);
                held = held && miss <= m_options.integralTolerance;
            }
        if (!held) {
            ++stats->failures;
            success = false;
            for (size_t i = 0; i < m_variableCount; ++i)
                if (m_fixed[i])
                    x[i] = m_target[i];
            for (size_t f = 0; f < m_faces.size(); ++f)
                if (m_faces[f].guarded && !(determinant(f, x, nullptr) > 0.0)) {
                    m_faces[f].guarded = false;
                    ++stats->releasedFaces;
                }
        }
    }
    for (size_t i = 0; i < m_variableCount; ++i)
        if (m_fixed[i]) {
            x[i] = m_target[i];
            rounded->push_back({ i, m_target[i] });
        }
    stats->seconds = std::chrono::duration<double>(std::chrono::steady_clock::now() - start).count();
    return success;
}

}
