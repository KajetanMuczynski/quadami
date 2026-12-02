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
#ifndef AUTO_REMESHER_TMESH_H
#define AUTO_REMESHER_TMESH_H

#include <cstddef>
#include <cstdint>
#include <string>
#include <vector>

namespace AutoRemesher {

class SurfaceMesh;

// Research (TODO 5.7, part B of the quantization design): the T-mesh of a
// seamless map, a partition of the surface into cells that are rectangles
// in the map, with T-junctions on their sides. It is the motorcycle graph of
// Eppstein et al. 2008 as Campen et al. 2015 use it: from every cone one
// path per map direction, all advancing at the same speed along the map's
// isolines, each ending where it meets an earlier path, a held line, a
// border or a cone.
//
// The map must be exact: whole numbers per corner (two per corner, u then
// v) that satisfy the seam transitions exactly, every coordinate even. The
// tracer then works in whole numbers only: a path's line is a whole-number
// coordinate, two paths cross at a whole-number point, and the order of
// arrival is a comparison of whole numbers, so nothing depends on a
// tolerance. Vertices that are not start points are moved by one unit onto
// odd coordinates first, so that no path runs through a vertex or along an
// edge by coincidence.
// The traced T-mesh as a graph, for part C (quantization). Arcs are the
// pieces between any two nodes; nodes include the two-armed ones (mesh
// vertices along held lines, points where two paths met head-on), which the
// quantizer merges away. Filled only when every cell has four corners.
struct TMeshGraph {
    struct Node {
        // A cone, a corner, crossing or full end of held lines, or an added
        // start point. T-junctions, two-armed nodes and the ends of held
        // lines that send out one path only are not critical.
        bool critical = false;
        bool cyclic = true; // false on a border
        int quarters = 4; // map directions around the node
        // The arcs around the node counter-clockwise: arc, which of its ends
        // is here, and the direction's place among the map directions.
        struct Entry {
            size_t arc;
            int end, ordinal;
        };
        std::vector<Entry> entries;
    };
    struct Arc {
        size_t node[2];
        double length; // in the map before rounding, in cells
        bool critical; // a held or border edge on a map line
    };
    struct Cell {
        // The cell's border walked with the cell on the left: arc, direction
        // (0: node[0] to node[1]), and whether a corner follows.
        struct Step {
            size_t arc;
            int direction;
            bool cornerAfter;
        };
        std::vector<Step> steps;
    };
    std::vector<Node> nodes;
    std::vector<Arc> arcs;
    std::vector<Cell> cells;
    bool complete = false;
};

struct TMeshReport {
    enum Reason {
        Traced = 0,
        NotSeamless = 1, // an edge whose two sides differ by more than a quarter turn and a shift
        BadFaces = 2, // a face of zero or negative area in the exact map
        BadAfterShift = 3, // the one-unit move of the vertices inverted a face
        NonManifold = 4,
        Budget = 5, // a path did not end
        Anomaly = 6 // a case the construction says cannot happen
    };
    int reason = Traced;
    size_t badFaces = 0;
    size_t cones = 0, startPoints = 0, seeds = 0, traces = 0, segments = 0;
    size_t conedLineEnds = 0; // ends of held lines that have a cone: they send out one path only
    size_t nodes = 0, tJunctions = 0, headOn = 0, ties = 0, arcs = 0, cells = 0;
    // B1: cells that are not four-cornered rectangles, by cause.
    size_t cellsNotFourCorners = 0, cellsNonAxis = 0;
    // B2: nodes - arcs + cells minus the mesh's Euler characteristic.
    long eulerDefect = 0;
    // B3: four-cornered cells whose opposite sides differ by more than 1e-6
    // of the longest side, and the largest such difference seen (relative).
    size_t cellsUnequalSides = 0;
    double worstSideMismatch = 0.0;
    // B4: held and border edges, and those of them on no T-mesh arc.
    size_t flaggedEdges = 0, flaggedEdgesOffArcs = 0;
    size_t heldUnaligned = 0, borderEdges = 0, borderUnaligned = 0;
    size_t alignedNodeEdges = 0, anomalies = 0;
    double longestTrace = 0.0, totalTraceLength = 0.0; // in cells
    // A second route to B1 and B2: the map's area from its triangles, and
    // the sum of width times height over the four-cornered cells, both in
    // cells of the grid. The cells' sides come from the same walk as B1
    // (its corners split them), the map's area does not.
    // B4 below holds by construction (the flagged edges are made arcs); what
    // it rests on is heldUnaligned and borderUnaligned being zero.
    double mapArea = 0.0, cellArea = 0.0;
    double seconds = 0.0;
    // For part C: per path its arcs in order, and each arc's length in cells.
    std::vector<std::vector<size_t>> traceArcs;
    std::vector<double> arcLength;
    TMeshGraph graph;
    // Research, part D: mesh, exact map, paths, nodes, arcs and cells as text
    // for a second implementation; empty unless asked for.
    std::string geometry;
};

// uv: two whole numbers per corner, all even; held: per corner, non-zero
// where the edge to the next corner is held on a map line; unit: the size
// of one whole-number step in cells.
// dump: when not empty, the T-mesh is written there as an OBJ of line
// pieces on the surface (paths and the flagged mesh edges).
TMeshReport traceTMesh(const SurfaceMesh& mesh, std::vector<std::int64_t> uv,
    const std::vector<signed char>& held, double unit, const std::string& dump = std::string(), bool geometry = false);

}

#endif
