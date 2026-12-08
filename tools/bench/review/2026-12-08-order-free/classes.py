#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Quadami contributors
"""Probe for the design of an order-free step Z: what collapses onto what? (research, TODO 5.7)

    classes.py RUN_DIR SET [--only NAME] [--runs]

From the quantizer's dump alone (T-mesh cells, edges, nodes, whole numbers), with code of its own.
A lattice point is a T-mesh node or a whole place inside a T-mesh edge. Three things lay lattice points onto
each other: an edge of length zero (its two ends), a zero strip at every whole height (the point on one long
side and the point on the other: a rung), and a cell of size zero both ways (all of its border). A class is a
set of lattice points laid onto each other. The design's assumptions, counted here:
  A1  every class is a tree: its rungs and zero edges, with every cell of size zero both ways filled in,
      contain no closed path
  A2  no closed chain of zero unit quads (a unit of a zero strip, joined to the next across a unit of a long
      side): Myles 2014's zero loop
  A3  at most one critical node in a class
  A4  every fibre ends, at one end at least, on a cell of non-zero size (not on the mesh border at both ends)
Reported for the design: how many zero strips a fibre crosses between two cells of non-zero size (depth), how
often a fibre crosses the same strip twice (a fold), strips whose own line of lattice points meets a class
twice, classes that hold two or more nodes.
"""
import collections
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
import tmesh_embed as E  # noqa: E402


class Union:
    def __init__(self):
        self.up = {}

    def find(self, a):
        self.up.setdefault(a, a)
        while self.up[a] != a:
            self.up[a] = self.up[self.up[a]]
            a = self.up[a]
        return a

    def join(self, a, b):
        self.up[self.find(a)] = self.find(b)


def study(dump):
    edges, cells = dump["edges"], dump["cells"]
    x = [e[6] for e in edges]
    critical = {int(n) for n, node in dump["nodes"].items() if node[0]}

    def point(e, t):
        if t == 0:
            return ("n", edges[e][0])
        if t == x[e]:
            return ("n", edges[e][1])
        return ("e", e, t)

    def side_points(cell, side):
        points = []
        for e, j in zip(*cell[side]):
            row = [point(e, k if edges[e][0] == j else x[e] - k) for k in range(x[e] + 1)]
            points = points + row[1:] if points else row
        return points

    def side_units(cell, side):
        """The unit pieces of a side in order: (T-mesh edge, its unit counted in the edge's own direction)."""
        out = []
        for e, j in zip(*cell[side]):
            units = [(e, k) for k in range(x[e])]
            out += units if edges[e][0] == j else units[::-1]
        return out

    union, links = Union(), []          # links: the rungs and zero edges, as pairs of lattice points
    for e, edge in enumerate(edges):
        union.find(("n", edge[0])), union.find(("n", edge[1]))
        if x[e] == 0:
            links.append((("n", edge[0]), ("n", edge[1])))
    out = collections.Counter()
    filled = collections.Counter()      # class -> cells of size zero both ways in it (found after the unions)
    point_cells, strips, quad_of = [], [], collections.defaultdict(list)
    solid = set()                       # units of sides of cells of non-zero size
    for c, cell in enumerate(cells):
        sides = [side_points(cell, s) for s in range(4)]
        w, h = len(sides[0]) - 1, len(sides[1]) - 1
        if len(sides[2]) - 1 != w or len(sides[3]) - 1 != h:
            out["cells whose opposite sides differ"] += 1
            continue
        if w == 0 and h == 0:
            point_cells.append(sides[0][0])
            out["cells of size zero both ways"] += 1
        elif w and h:
            solid.update(unit for s in range(4) for unit in side_units(cell, s))
        elif w == 0 or h == 0:
            a, d = (1, 3) if w == 0 else (0, 2)
            n = max(w, h)
            for q in range(1, n):
                links.append((sides[a][q], sides[d][n - q]))
            strips.append((c, sides[a], sides[d][::-1]))
            ua, ud = side_units(cell, a), side_units(cell, d)[::-1]
            for u in range(n):
                quad_of[ua[u]].append((c, u))
                quad_of[ud[u]].append((c, u))
            out["zero strips"] += 1
            out["zero unit quads"] += n
    for a, b in links:
        union.join(a, b)
    # A1: per class, links - points + 1 - filled cells must be 0
    members, edges_in = collections.Counter(), collections.Counter()
    for p in list(union.up):
        members[union.find(p)] += 1
    for a, b in links:
        edges_in[union.find(a)] += 1
    for p in point_cells:
        filled[union.find(p)] += 1
    nodes_in, critical_in = collections.Counter(), collections.Counter()
    for p in list(union.up):
        if p[0] == "n":
            nodes_in[union.find(p)] += 1
            critical_in[union.find(p)] += p[1] in critical
    for k in members:
        if members[k] == 1:
            continue
        out["classes of more than one lattice point"] += 1
        loops = edges_in[k] - members[k] + 1 - filled[k]
        out["classes that are not trees (A1)"] += loops != 0
        out["classes with two or more critical nodes (A3)"] += critical_in[k] > 1
        out["classes with two or more nodes"] += nodes_in[k] > 1
        out["classes with a critical node and another node"] += critical_in[k] == 1 and nodes_in[k] > 1
    # A2 and the fibres: chains of zero unit quads joined across units of long sides
    near = collections.defaultdict(list)
    for unit, quads in quad_of.items():
        if len(quads) > 2:
            out["units of a side with more than two zero quads on them"] += 1
        for q in quads:
            near[q].append(unit)
    seen = set()
    for start in sorted(near):
        if start in seen:
            continue
        chain, front = [start], collections.deque([start])
        seen.add(start)
        while front:
            q = front.popleft()
            for unit in near[q]:
                for other in quad_of[unit]:
                    if other not in seen:
                        seen.add(other)
                        chain.append(other)
                        front.append(other)
        shared = sum(1 for unit in {u for q in chain for u in near[q]} if len([o for o in quad_of[unit] if o in set(chain)]) == 2)
        out["fibres"] += 1
        ends = [unit for unit in {u for q in chain for u in near[q]} if len(quad_of[unit]) == 1]
        out["fibres with no end on a cell of non-zero size (A4)"] += not any(unit in solid for unit in ends) and shared < len(chain)
        out["fibres with one end on the mesh border"] += any(unit not in solid for unit in ends)
        out["closed chains of zero unit quads (A2)"] += shared >= len(chain)
        out[f"fibres that cross {min(len(chain), 4)}{'+' if len(chain) >= 4 else ''} zero strips"] += 1
        out["fibres that cross one strip twice (a fold)"] += len({c for c, _ in chain}) < len(chain)
        out["deepest fibre"] = max(out["deepest fibre"], len(chain))
    for c, a, d in strips:
        line = [union.find(p) for p in a]
        out["zero strips whose own line meets a class twice"] += len(set(line)) < len(line)
    return out


def main(argv):
    only = [argv[i + 1] for i, a in enumerate(argv) if a == "--only"]
    total, solves, clean = collections.Counter(), 0, 0
    for name, index, record in E.records(argv[1], argv[2]):
        if not record.get("tq_dump") or (only and not any(o in name for o in only)):
            continue
        out = study(json.loads(record["tq_dump"]))
        solves += 1
        bad = {k: v for k, v in out.items() if "(A" in k and v}
        clean += not bad
        for k, v in out.items():
            total[k] = max(total[k], v) if k == "deepest fibre" else total[k] + v
        for k in ("zero strips whose own line meets a class twice", "fibres that cross one strip twice (a fold)"):
            total["solves with " + k] += out[k] > 0
        if "--runs" in argv or bad:
            print(f"{name}#{index}: {bad or 'A1, A2, A3 hold'}; strips {out['zero strips']}, deepest fibre {out['deepest fibre']}, "
                  f"folds {out['fibres that cross one strip twice (a fold)']}, lines that meet a class twice {out['zero strips whose own line meets a class twice']}")
    print(f"{solves} solves; A1, A2 and A3 hold on {clean}")
    for k in sorted(total):
        print(f"  {k}: {total[k]}")


if __name__ == "__main__":
    main(sys.argv)
