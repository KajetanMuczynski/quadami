#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Quadami contributors
"""Probe: is the quad complex the numbers describe a mesh a file can hold? (research, TODO 5.7)

    complex.py RUN_DIR SET [--only NAME] [--runs]

From the quantizer's dump alone (T-mesh cells, edges, whole numbers): the unit squares of every cell, with
the lattice points on the cells' sides glued as the T-mesh glues them and zero edges joining their ends.
Counted per solve: quads with a corner twice; pairs of quads with the same four corners; pairs of points
joined by more than one edge (two different grid edges between the same two points); edges from a point to
itself. A mesh stored by vertex indices (OBJ, OpenMesh) cannot hold any of these, whatever the map is like.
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


def degeneracies(dump):
    edges, cells = dump["edges"], dump["cells"]
    x = [e[6] for e in edges]       # the final whole numbers (stage II), as step Z reads them
    union = Union()

    def point(e, t):
        if t == 0:
            return ("n", edges[e][0])
        if t == x[e]:
            return ("n", edges[e][1])
        return ("e", e, t)

    for e, edge in enumerate(edges):
        if x[e] == 0:
            union.join(("n", edge[0]), ("n", edge[1]))
    grids = []
    for c, cell in enumerate(cells):
        sides = []
        for side in range(4):
            points = []
            for e, j in zip(*cell[side]):
                row = [point(e, k if edges[e][0] == j else x[e] - k) for k in range(x[e] + 1)]
                if points:
                    union.join(points[-1], row[0])
                    points += row[1:]
                else:
                    points = row
            sides.append(points)
        w, h = len(sides[0]) - 1, len(sides[1]) - 1
        if w == 0 or h == 0 or len(sides[2]) - 1 != w or len(sides[3]) - 1 != h:
            if w == 0 and h > 0:        # a zero strip lays its two long sides onto each other
                for a, b in zip(sides[1], reversed(sides[3])):
                    union.join(a, b)
            elif h == 0 and w > 0:
                for a, b in zip(sides[0], reversed(sides[2])):
                    union.join(a, b)
            continue
        for a, b in ((sides[0][-1], sides[1][0]), (sides[1][-1], sides[2][0]), (sides[2][-1], sides[3][0]), (sides[3][-1], sides[0][0])):
            union.join(a, b)
        grids.append((c, w, h, sides))
    quads = []
    for c, w, h, sides in grids:
        def at(i, j, c=c, w=w, h=h, sides=sides):
            if j == 0:
                return union.find(sides[0][i])
            if i == w:
                return union.find(sides[1][j])
            if j == h:
                return union.find(sides[2][w - i])
            if i == 0:
                return union.find(sides[3][h - j])
            return ("in", c, i, j)
        for i in range(w):
            for j in range(h):
                quads.append((at(i, j), at(i + 1, j), at(i + 1, j + 1), at(i, j + 1)))
    out = collections.Counter()
    out["quads"] = len(quads)
    out["quads with a corner twice"] = sum(len(set(q)) < 4 for q in quads)
    same = collections.Counter(frozenset(q) for q in quads if len(set(q)) == 4)
    out["pairs of quads with the same four corners"] = sum(n - 1 for n in same.values() if n > 1)
    pair = collections.Counter()
    for q in quads:
        for k in range(4):
            pair[frozenset((q[k], q[(k + 1) % 4]))] += 1
    out["edges from a point to itself"] = sum(1 for p in pair if len(p) == 1)
    out["pairs of points joined by more than one edge"] = sum(1 for p, n in pair.items() if len(p) == 2 and n > 2)
    return out


def main(argv):
    only = [argv[i + 1] for i, a in enumerate(argv) if a == "--only"]
    solves = bad = 0
    total = collections.Counter()
    for name, index, record in E.records(argv[1], argv[2]):
        if not record.get("tq_dump") or (only and not any(o in name for o in only)):
            continue
        out = degeneracies(json.loads(record["tq_dump"]))
        solves += 1
        wrong = {k: v for k, v in out.items() if k != "quads" and v}
        bad += bool(wrong)
        total.update(wrong)
        differ = out["quads"] != int(round(float(record["tq_implied_quads"])))
        if "--runs" in argv or wrong or differ:
            print(f"{name}#{index}: quads {out['quads']}{' (the quantizer says ' + record['tq_implied_quads'] + ')' if differ else ''} {wrong or 'a mesh'}")
    print(f"{solves} solves; the numbers describe a mesh a file can hold on {solves - bad}; {dict(total)}")


if __name__ == "__main__":
    main(sys.argv)
