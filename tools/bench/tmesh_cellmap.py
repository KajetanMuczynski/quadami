#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Quadami contributors
"""Step T of part D, as a reference in Python (research, TODO 5.7).

    tmesh_cellmap.py RUN_DIR SET [--numbers stage1|final] [--runs] [--limit N]

For both arms of tmesh_embed.py: every cell's border is laid on its W x H rectangle (nodes at whole
numbers, the mesh vertices between them in proportion to their distance along the arc on the surface),
inner edges that join two vertices of one side are split (rule P4), and the inside is a
convex-combination map with uniform weights (Tutte). Line T1: every triangle has positive area.
The solve is floating point; the smallest area is reported. Cells with a side of length 0 are
counted and left out (step Z is not built): with --numbers stage1 there are none.
"""
import collections
import json
import math
import sys

import numpy as np
import scipy.sparse
import scipy.sparse.linalg

import tmesh_embed as E
import tmesh_repair as R


def arc_paths(g, arc_of, node_vertex):
    by_arc = collections.defaultdict(list)
    for e, arc in arc_of.items():
        by_arc[arc].append(e)
    paths = {}
    for arc, (n0, n1, _, _) in enumerate(g["arcs"]):
        link = collections.defaultdict(list)
        for e in by_arc.get(arc, ()):
            a, b = tuple(e)
            link[a].append(b)
            link[b].append(a)
        path, previous, here = [node_vertex[n0]], None, node_vertex[n0]
        for _ in range(len(by_arc.get(arc, ()))):
            onward = [v for v in link[here] if v != previous] or list(link[here])
            previous, here = here, onward[0]
            path.append(here)
        paths[arc] = path
    return paths


class CellMaps:
    floor = R.LIMIT     # line T1s: the energy above which a map triangle fails (addendum 12)
    repair = True       # addendum 13, W1: a cell with a failing triangle is repaired after Shen 2019
    repaired = ()       # addendum 14, W4: per repaired cell (cell, own floor, limit kept, highest energy after)

    def __init__(self, g, pos, tris, tuv, arc_of, node_vertex, dump, which):
        self.g, self.pos, self.tris, self.tuv, self.arc_of = g, list(pos), tris, tuv, arc_of
        self.dump, self.which = dump, which
        self.paths = arc_paths(g, arc_of, node_vertex)
        self.count, self.repaired = collections.Counter(), []
        self.smallest = math.inf
        self.out = []  # per mapped cell: (cell, classes' uv, triangles as classes, reference corners, class -> vertex)
        directed, owner = {}, collections.defaultdict(list)
        for i, t in enumerate(tris):
            for k in range(3):
                directed[(t[k], t[(k + 1) % 3])] = (i, k)
                owner[frozenset((t[k], t[(k + 1) % 3]))].append((i, k))
        self.directed = directed
        root = list(range(3 * len(tris)))

        def find(x):
            while root[x] != x:
                root[x] = root[root[x]]
                x = root[x]
            return x

        comp = list(range(len(tris)))

        def cfind(x):
            while comp[x] != x:
                comp[x] = comp[comp[x]]
                x = comp[x]
            return x

        for e, sides in owner.items():
            if len(sides) == 2 and e not in arc_of:
                (i, _), (j, _) = sides
                comp[cfind(i)] = cfind(j)
                for v in e:
                    root[find(3 * i + tris[i].index(v))] = find(3 * j + tris[j].index(v))
        self.find, self.cfind = find, cfind
        self.members = collections.defaultdict(list)
        for i in range(len(tris)):
            self.members[cfind(i)].append(i)

    def run(self):
        for cell, steps in enumerate(self.g["cells"]):
            self.map_cell(cell, steps)
        return self

    def map_cell(self, cell, steps):
        edges, arc_edge = self.dump["edges"], self.dump["arcs"]
        corners = [i for i, s in enumerate(steps) if s[2]]
        if len(corners) != 4:
            self.count["cells without four corners"] += 1
            return
        steps = steps[corners[-1] + 1:] + steps[:corners[-1] + 1]
        sides, run = [], []
        for arc, direction, corner in steps:
            run.append((arc, direction))
            if corner:
                sides.append(run)
                run = []
        # Each side as a list of (directed mesh edge, place of its start, place of its end).
        placed, lengths = [], []
        for side in sides:
            chains = []
            for arc, direction in side:
                e = arc_edge[arc]
                if not chains or chains[-1][0] != e:
                    chains.append((e, []))
                path = self.paths[arc] if direction == 0 else self.paths[arc][::-1]
                chains[-1][1].extend(zip(path[:-1], path[1:]))
            at, row = 0.0, []
            for e, pieces in chains:
                x = edges[e][self.which]
                steps3 = [E.norm(E.v3(self.pos[a], self.pos[b])) for a, b in pieces]
                if min(steps3) <= 0.0:
                    # Rule P3's guard: two border vertices at one place on the surface would get one place
                    # in the map and flatten a triangle; such a chain is spaced evenly by count instead.
                    self.count["border chains with a step of length 0 (spaced evenly)"] += 1
                    steps3 = [1.0] * len(pieces)
                whole = sum(steps3)
                done = 0.0
                for (a, b), step in zip(pieces, steps3):
                    start = at + x * (done / whole if whole > 0 else 0.0)
                    done += step
                    row.append(((a, b), start, at + x * (done / whole if whole > 0 else 1.0)))
                at += x
            placed.append(row)
            lengths.append(at)
        if abs(lengths[0] - lengths[2]) > 1e-9 or abs(lengths[1] - lengths[3]) > 1e-9:
            self.count["cells whose opposite sides differ"] += 1
            return
        width, height = lengths[0], lengths[1]
        if width == 0 or height == 0:
            self.count["cells of zero size (left out)"] += 1
            return
        first = self.directed.get(placed[0][0][0])
        if first is None:
            self.count["cells whose border is not in the mesh"] += 1
            return
        component = self.cfind(first[0])

        def point(side, s):
            return [(s, 0.0), (width, s), (width - s, height), (0.0, height - s)][side]

        fixed, on_side = {}, collections.defaultdict(set)
        for side, row in enumerate(placed):
            for (a, b), start, end in row:
                where = self.directed.get((a, b))
                if where is None or self.cfind(where[0]) != component:
                    self.count["cells whose border is not in the mesh"] += 1
                    return
                i, k = where
                for corner, s in ((3 * i + k, start), (3 * i + (k + 1) % 3, end)):
                    c = self.find(corner)
                    p = point(side, s)
                    if c in fixed and (abs(fixed[c][0] - p[0]) > 1e-9 or abs(fixed[c][1] - p[1]) > 1e-9):
                        self.count["border vertices placed twice differently"] += 1
                    fixed[c] = p
                    on_side[c].add(side)
        self.finish(cell, component, fixed, on_side, width, height)

    def finish(self, cell, component, fixed, on_side, width, height):
        """The inside of one cell, its border classes already placed (fixed) on the sides they lie on."""
        # The cell's triangles in classes, with their reference corners and the classes' surface points.
        local, reference, vertex_of, place3 = [], [], {}, {}
        for i in self.members[component]:
            classes = tuple(self.find(3 * i + k) for k in range(3))
            local.append(classes)
            reference.append([tuple(float(x) * self.g["unit"] for x in p) for p in self.tuv[i]])  # in cells
            for k, c in enumerate(classes):
                vertex_of[c] = self.tris[i][k]
                place3[c] = self.pos[self.tris[i][k]]
        # P4 (addendum 11, S4): every inner edge with both ends on one side is split at its midpoint, all in
        # one round, and each triangle is cut by the midpoints on its edges with those midpoints joined. No
        # new inner edge then has both ends on the border.
        def chords_of(triangles):
            owner = collections.defaultdict(int)
            for tri in triangles:
                for k in range(3):
                    owner[frozenset((tri[k], tri[(k + 1) % 3]))] += 1
            return {e for e, n in owner.items() if n == 2 and len(e) == 2
                    and all(c in fixed for c in e) and set.intersection(*(on_side[c] for c in e))}

        chords = chords_of(local)
        if chords:
            fresh, mid = -1, {}
            for e in sorted(chords, key=sorted):
                a, b = tuple(e)
                mid[e] = fresh
                place3[fresh] = tuple((place3[a][n] + place3[b][n]) / 2 for n in range(3))
                vertex_of[fresh] = None
                fresh -= 1
                self.count["edges split by P4"] += 1
            cut_local, cut_reference = [], []
            for tri, ref in zip(local, reference):
                m = [mid.get(frozenset((tri[k], tri[(k + 1) % 3]))) for k in range(3)]
                rm = [((ref[k][0] + ref[(k + 1) % 3][0]) / 2, (ref[k][1] + ref[(k + 1) % 3][1]) / 2) for k in range(3)]
                n = sum(x is not None for x in m)
                if n == 0:
                    parts = [(tri, ref)]
                elif n == 3:
                    parts = [((tri[0], m[0], m[2]), [ref[0], rm[0], rm[2]]), ((m[0], tri[1], m[1]), [rm[0], ref[1], rm[1]]),
                             ((m[2], m[1], tri[2]), [rm[2], rm[1], ref[2]]), ((m[0], m[1], m[2]), [rm[0], rm[1], rm[2]])]
                elif n == 1:
                    k = next(x for x in range(3) if m[x] is not None)
                    p_, q_, o_ = k, (k + 1) % 3, (k + 2) % 3
                    parts = [((tri[p_], m[k], tri[o_]), [ref[p_], rm[k], ref[o_]]), ((m[k], tri[q_], tri[o_]), [rm[k], ref[q_], ref[o_]])]
                else:
                    k = next(x for x in range(3) if m[x] is None)       # the edge that is not split
                    p_, q_, o_ = k, (k + 1) % 3, (k + 2) % 3
                    m1, m2, r1, r2 = m[q_], m[o_], rm[q_], rm[o_]       # on q-o and on o-p
                    parts = [((tri[p_], tri[q_], m1), [ref[p_], ref[q_], r1]), ((tri[p_], m1, m2), [ref[p_], r1, r2]),
                             ((m2, m1, tri[o_]), [r2, r1, ref[o_]])]
                for a_, b_ in parts:
                    cut_local.append(tuple(a_))
                    cut_reference.append(list(b_))
            local[:], reference[:] = cut_local, cut_reference
            if chords_of(local):
                self.count["cells where P4 did not end"] += 1
        # Tutte: every inner class at the mean of its neighbours.
        neighbours = collections.defaultdict(set)
        for t in local:
            for k in range(3):
                neighbours[t[k]].update((t[(k + 1) % 3], t[(k + 2) % 3]))
        inner = [c for c in neighbours if c not in fixed]
        uv = dict(fixed)
        if inner:
            index = {c: n for n, c in enumerate(inner)}
            rows, cols, values = [], [], []
            rhs = np.zeros((len(inner), 2))
            for c in inner:
                n = index[c]
                rows.append(n)
                cols.append(n)
                values.append(float(len(neighbours[c])))
                for other in neighbours[c]:
                    if other in index:
                        rows.append(n)
                        cols.append(index[other])
                        values.append(-1.0)
                    else:
                        rhs[n] += fixed[other]
            matrix = scipy.sparse.csc_matrix((values, (rows, cols)), shape=(len(inner), len(inner)))
            solved = scipy.sparse.linalg.splu(matrix).solve(rhs)
            for c in inner:
                uv[c] = (float(solved[index[c]][0]), float(solved[index[c]][1]))
        # Addendum 13, W1: a cell with a triangle that fails T1s is repaired; the repaired map is taken only
        # if every triangle of the cell passes then.
        edge = R.reference_edge(width * height, len(local))
        failing = sum(1 for t in local if R.shen_energy(edge, *(uv[x] for x in t)) > self.floor)
        if failing:
            self.count["cells with a triangle that fails T1s after Tutte's map"] += 1
            self.count["triangles that fail T1s after Tutte's map"] += failing
            if self.repair:
                repaired, why, report = R.repair_down(local, uv, fixed, width * height, self.floor, self.count)
                if repaired is not None:
                    self.repaired.append((cell,) + report)
                if repaired is None:
                    self.count["cells not repaired (W1)"] += 1
                    self.count["cells not repaired: " + why] += 1
                else:
                    uv = repaired
                    self.count["cells repaired (W1)"] += 1
        for t in local:
            a, b, c = (uv[x] for x in t)
            area = 0.5 * ((b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]))
            self.smallest = min(self.smallest, area)
            self.count["triangles"] += 1
            self.count["triangles not positive"] += area <= 0.0
            self.count["triangles under 1e-12 cells"] += 0.0 < area < 1e-12
        self.count["cells mapped"] += 1
        self.count["quads"] += int(round(width * height))
        self.out.append((cell, uv, local, reference, vertex_of, place3, fixed, on_side))


def write_problem(maps, path):
    """The cells' maps as a problem for tools/bench/bench/untangle_steps.cpp: the unknowns are the
    classes inside the cells, the classes on arcs are constants."""
    variable, start, rows = {}, [], []
    for cell, uv, local, reference, vertex_of, place3, fixed, on_side in maps.out:
        for t, r in zip(local, reference):
            area = 0.5 * ((r[1][0] - r[0][0]) * (r[2][1] - r[0][1]) - (r[1][1] - r[0][1]) * (r[2][0] - r[0][0]))
            row = [x for p in r for x in p] + [area]
            for c in t:
                if c in fixed:
                    row += [uv[c][0], -1, uv[c][1], -1]
                else:
                    if (cell, c) not in variable:
                        variable[(cell, c)] = len(start)
                        start += [uv[c][0], uv[c][1]]
                    row += [0.0, variable[(cell, c)], 0.0, variable[(cell, c)] + 1]
            rows.append(row)
    with open(path, "w") as out:
        out.write(f"{len(start)}\n" + " ".join(repr(x) for x in start) + f"\n{len(rows)}\n")
        for row in rows:
            out.write(" ".join(repr(x) for x in row) + "\n")


def main(argv):
    run_dir, set_name = argv[1], argv[2]
    which = 6 if "--numbers" in argv and argv[argv.index("--numbers") + 1] == "final" else 5
    limit = int(argv[argv.index("--limit") + 1]) if "--limit" in argv else None
    total = {"split": collections.Counter(), "snap": collections.Counter()}
    smallest = {"split": math.inf, "snap": math.inf}
    clean = collections.Counter()
    solves = 0
    for name, index, record in E.records(run_dir, set_name):
        if not record.get("tq_dump") or (limit is not None and solves >= limit):
            continue
        g, dump = E.parse(record["tgeom"]), json.loads(record["tq_dump"])
        solves += 1
        mesh = E.Split(g).build()
        tris, parent, arc_of, node_vertex, left, refusals, largest = E.snap(mesh)
        for arm, maps in (("split", CellMaps(g, mesh.pos, mesh.tris, mesh.tuv, mesh.arc_of, mesh.node_vertex, dump, which).run()),
                          ("snap", CellMaps(g, mesh.pos, tris, E.snap.tuv, arc_of, node_vertex, dump, which).run())):
            total[arm].update(maps.count)
            smallest[arm] = min(smallest[arm], maps.smallest)
            clean[arm] += maps.count["triangles not positive"] == 0 and maps.count["cells mapped"] == len(g["cells"])
            reported = record.get("tq_implied_quads" if which == 6 else "tq_implied_quads_one")
            total[arm]["solves whose quads differ from the quantizer's"] += reported is not None and which == 5 and int(round(reported)) != maps.count["quads"]
            if "--problems" in argv:
                write_problem(maps, f"{argv[argv.index('--problems') + 1]}/{name.replace('/', '_')}_{index}_{arm}.txt")
            if "--runs" in argv:
                print(f"{name}#{index} {arm}: {dict(maps.count)} smallest area {maps.smallest:.3g}", flush=True)
    print(f"\n{run_dir}/{set_name}: {solves} quantized solves, numbers {'after stage II' if which == 6 else 'after stage I'}")
    for arm in ("split", "snap"):
        print(f"  {arm}: T1 holds on {clean[arm]} of {solves} solves (every cell mapped, no triangle of area <= 0); smallest area {smallest[arm]:.3g} cells")
        print(f"    {dict(total[arm])}")


if __name__ == "__main__":
    main(sys.argv)
