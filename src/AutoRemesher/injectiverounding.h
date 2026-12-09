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
 *  Adapted to Quadami's quad cover (2026, Quadami contributors): one
 *  determinant per face against its target triangle, the cover's own
 *  energy rows and lattice periods, a scalar energy assembled directly,
 *  and a rounding that goes on after a failed step.
 *
 *  This Source Code Form is subject to the terms of the Mozilla Public
 *  License, v. 2.0. If a copy of the MPL was not distributed with this
 *  file, You can obtain one at http://mozilla.org/MPL/2.0/.
 *
 *  SPDX-License-Identifier: MPL-2.0
 */
#ifndef AUTO_REMESHER_INJECTIVE_ROUNDING_H
#define AUTO_REMESHER_INJECTIVE_ROUNDING_H

#include <array>
#include <cstddef>
#include <utility>
#include <vector>

namespace AutoRemesher {

// Research (track injective-rounding, docs/research/tracks/injective-rounding.md).
// Rounds the integers of a linear parameterisation one at a time (or in
// batches), each step a Levenberg-Marquardt solve of
//
//   |integration rows|^2 + 0.01^2 |x - x_prev|^2 + 1e5^2 sum_fixed ((x_i - r_i) / p_i)^2
//     + 1e-4^2 sum_guarded (1 / g(t_f) - 1)^2,
//
// g(t) = (t/s)^3 - 3 (t/s)^2 + 3 t/s for 0 < t < s, s = 0.5, the barrier
// term 0 for t >= s and infinite for t <= 0; t_f is the face's determinant
// against its target triangle. A step that would turn a guarded face over
// has infinite energy and is refused, so a guarded face never turns over
// while the solves succeed. A step fails when the penalty cannot bring its
// integers within 1e-6 p of their lattice values; they are then set there
// anyway, the faces this turns over are no longer guarded, and rounding
// goes on.
class InjectiveRounding {
public:
    // constant + sum of coefficient * x[variable] over terms.
    struct Coordinate {
        double constant = 0.0;
        std::vector<std::pair<size_t, double>> terms;
    };

    struct Options {
        // false: the product's batches (everything within nearlyIntegral,
        // plus the closest 1/batches of the rest, counted at the first pass).
        bool oneAtATime = true;
        size_t batches = 10;
        double nearlyIntegral = 1e-3;
        double integralTolerance = 1e-6;
        size_t maximumIterations = 100;
        double functionTolerance = 1e-7;
        double gradientTolerance = 1e-7;
        double initialLambda = 0.01;
        double closeWeight = 0.01;
        double constWeight = 1e5;
        double barrierWeight = 1e-4;
        double barrierStart = 0.5;
    };

    struct Stats {
        size_t variables = 0;
        size_t integers = 0;
        size_t faces = 0;
        size_t guardedFaces = 0;
        // Faces not guarded at the start (not positive there).
        size_t unguardedFaces = 0;
        // Faces dropped from the barrier after a failed step.
        size_t releasedFaces = 0;
        size_t steps = 0;
        size_t fixedWithoutSolve = 0;
        size_t solves = 0;
        size_t iterations = 0;
        size_t factorizations = 0;
        size_t acceptedSteps = 0;
        size_t failures = 0;
        size_t raisedToBound = 0;
        double largestMiss = 0.0;
        double seconds = 0.0;
    };

    InjectiveRounding(size_t variableCount, const Options& options);

    // An integer variable with lattice period * Z, rounded to the nearest
    // lattice value not below lowerBound (-infinity: none).
    void setInteger(size_t variable, int period, double lowerBound);
    // weight * (a . x - rhs)^2; rows are scaled together so that one row is
    // about one (see the track file).
    void addEnergyRow(const std::vector<std::pair<size_t, double>>& coefficients, double rhs, double weight);
    // u, v of corners 0, 1, 2; targetCross = twice the target triangle's
    // area (> 0); guarded: the caller found the face positive (exact test).
    void addTriangle(const std::array<Coordinate, 6>& corners, double targetCross, bool guarded);

    // Starts from x and overwrites it; every integer ends at its lattice
    // value, listed in rounded (variable, value). Returns true when no step
    // failed.
    bool round(std::vector<double>* x, std::vector<std::pair<size_t, double>>* rounded, Stats* stats);
    // Whether a face is still guarded (after round(): guarded at the start
    // and not dropped after a failed step).
    bool guarded(size_t face) const
    {
        return m_faces[face].guarded;
    }

private:
    struct Face {
        size_t firstVariable = 0;
        size_t variableCount = 0;
        double targetCross = 1.0;
        bool guarded = false;
    };

    double determinant(size_t face, const std::vector<double>& x, std::vector<double>* gradient) const;
    double barrier(double t, double* derivative) const;
    double energy(const std::vector<double>& x) const;

    size_t m_variableCount;
    Options m_options;
    std::vector<int> m_period;
    std::vector<double> m_lower;
    std::vector<size_t> m_rowStart;
    std::vector<std::pair<size_t, double>> m_rowTerms;
    std::vector<double> m_rowRhs, m_rowWeight;
    // Row scale sqrt(w / mean w) / l, set in round().
    std::vector<double> m_rowScale;
    std::vector<Face> m_faces;
    // Per face, its variables and, per variable, its coefficient in each of
    // the 6 coordinates; and the 6 constants.
    std::vector<size_t> m_faceVariables;
    std::vector<std::array<double, 6>> m_faceCoefficients;
    std::vector<std::array<double, 6>> m_faceConstants;
    // State of the current solve.
    std::vector<double> m_previous;
    std::vector<char> m_fixed;
    std::vector<double> m_target;
};

}

#endif
