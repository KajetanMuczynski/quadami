// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Quadami contributors
//
// Research (TODO 5.7, part D, rule P6): runs the repair class from a valid
// start with one of its keep-valid step rules and prints what happened.
//
//   untangle_steps PROBLEM RULE [STOP]   RULE: 1 halve until valid, 2 the same and
//                                    Armijo, 3 first-inversion bound
//
// PROBLEM is written by tools/bench/tmesh_cellmap.py --problems: the number
// of unknowns and their start; the number of triangles; per triangle its
// target (six numbers), its weight, and per corner coordinate a constant and
// an unknown's index (-1: the constant alone).
//
//   g++ -O2 -std=c++14 -Iinclude -Isrc -Ithirdparty/eigen \
//       tools/bench/bench/untangle_steps.cpp src/AutoRemesher/untangler.cpp -ltbb -o untangle_steps
#include <AutoRemesher/Untangler>
#include <array>
#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <vector>

using namespace AutoRemesher;

int main(int argc, char** argv)
{
    if (argc < 3)
        return 2;
    std::ifstream in(argv[1]);
    size_t variables = 0, triangles = 0;
    in >> variables;
    std::vector<double> x(variables);
    for (double& value : x)
        in >> value;
    in >> triangles;
    Untangler::Options options;
    options.keepValid = std::atoi(argv[2]);
    options.maximumIterations = 75;
    options.newtonStepsPerIteration = 4;
    if (argc > 3)
        options.stopTolerance = std::atof(argv[3]); // a diagnostic: how far the energy falls with a later stop
    Untangler untangler(variables, options);
    for (size_t t = 0; t < triangles; ++t) {
        std::array<Vector2, 3> target;
        double weight = 0.0;
        for (Vector2& corner : target) {
            double u, v;
            in >> u >> v;
            corner = Vector2(u, v);
        }
        in >> weight;
        std::array<Untangler::Coordinate, 6> corners;
        for (Untangler::Coordinate& coordinate : corners) {
            long index = -1;
            in >> coordinate.constant >> index;
            if (index >= 0)
                coordinate.terms.push_back({ (size_t)index, 1.0 });
        }
        untangler.addTriangle(target, weight, corners);
    }
    if (!in)
        return 3;
    Untangler::Stats stats;
    untangler.untangle(&x, &stats);
    std::printf("{\"rule\":%d,\"triangles\":%zu,\"variables\":%zu,\"rounds\":%zu,\"updates\":%zu,\"small_steps\":%zu,\"cut_by_validity\":%zu,"
                "\"energy_start\":%.9g,\"energy_end\":%.9g,\"inverted_before\":%zu,\"inverted_after\":%zu,\"min_det_before\":%.6g,"
                "\"min_det_after\":%.6g,\"converged\":%d,\"seconds\":%.3f}\n",
        options.keepValid, stats.triangles, stats.variables, stats.newtonSteps, stats.iterations, stats.smallSteps, stats.cutByValidity,
        stats.startEnergy, stats.endEnergy, stats.invertedBefore, stats.invertedAfter, stats.minimumDeterminantBefore,
        stats.minimumDeterminantAfter, stats.converged ? 1 : 0, stats.seconds);
    return 0;
}
