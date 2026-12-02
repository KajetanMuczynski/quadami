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
#ifndef AUTO_REMESHER_TMESH_QUANTIZER_H
#define AUTO_REMESHER_TMESH_QUANTIZER_H

#include <AutoRemesher/TMesh>
#include <cstddef>
#include <string>
#include <vector>

namespace AutoRemesher {

// Research (TODO 5.7, part C of the quantization design): whole-number
// lengths for the edges of a T-mesh, after Campen, Bommes, Kobbelt 2015
// (sections 5.2, 5.3, 6 and 9).
//
// Every edge gets a whole number x >= 0 such that the opposite sides of
// every cell sum to the same number (consistent), no two critical points
// and no critical point and marked line fall together (valid), and x stays
// close to the edge's length in the map before rounding.
//
// Stage I starts from all zeros and adds, for every edge still at zero, the
// cheapest "strip": a closed run of cells entered and left through opposite
// sides (or one from border to border), +1 on every edge it crosses. Stage
// II adds or subtracts one strip at a time and keeps the step only when the
// result is valid and the sum over edges of (x / ideal - 1)^2 went down.
//
// Rules that are ours, not the paper's (plan of 2 December, M1 to M4): an
// added start point is critical and a straight run of zero edges from a
// critical point to a critical point, itself included, is invalid; a strip
// that would take an edge below zero is searched again with that edge
// barred; a T-mesh with a cell that is no rectangle is not quantized; stage
// II stops after 200 kept steps per edge.
struct QuantizationReport {
    enum Failure {
        None = 0,
        NotComplete = 1, // the T-mesh has a cell that is no rectangle (M3)
        MergeFailed = 2, // a closed chain without a node, or an edge on other than one or two cell sides
        StageOneStuck = 3, // no strip through an edge at zero
        Capped = 4 // stage II reached the cap (M4)
    };
    int failure = None;
    size_t edges = 0, cells = 0, criticalNodes = 0, criticalEdges = 0;
    size_t stageOneSteps = 0, stageOneZeros = 0;
    double energyOne = 0.0, energyTwo = 0.0;
    size_t kept = 0, refusedInvalid = 0, refusedWorse = 0, noStrip = 0;
    size_t twiceRefused = 0, twiceRecovered = 0; // M2
    double idealQuads = 0.0, impliedQuadsOne = 0.0, impliedQuads = 0.0;
    size_t zeroEdges = 0;
    double largestRatio = 0.0;
    size_t loops = 0, loopsUnderThree = 0;
    double seconds = 0.0;
    std::vector<long> x; // per merged edge
    std::string dump; // the merged T-mesh with the numbers, as JSON, for tools/bench/tmesh_check.py
};

QuantizationReport quantizeTMesh(const TMeshGraph& graph, bool dump);

}

#endif
