#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Quadami contributors
"""Is the quad complex of the whole numbers a mesh? Second route (track numbers-are-a-mesh, point 1).

    numbers_mesh.py RUN_DIR SET [--only NAME] [--runs] [--detail]

Written without the probe's gluing (review/2026-12-08-slice/complex.py), from the quantizer's dump alone.
The probe joins lattice points (union of points, zero edges joined at their ends). This one joins unit
segments instead: every unit quad side lies on one unit of one T-mesh edge; the two quad sides on the same
unit are twins; a cell of width or height zero lays the units of its two long sides onto each other (with
orientation tracked). Vertices are then the orbits of corners round the twins (a combinatorial map), so
zero edges need no rule of their own. The counts asked for, on that map:
  quads with a corner twice, pairs of quads with the same four corners, pairs of points joined by more than
  one edge, edges from a point to itself (counted as points, as the probe does, and as edges);
and, as checks of the map itself: units not on exactly two quad sides, units glued the same way round
(not orientable), T-mesh nodes whose corners fall into more than one vertex, nodes joined by zero edges that fall into
different vertices (a pinch the map itself does not see), vertices of valence 2 and 1, and V - E + F against the Euler number of the input triangles.
"""
import collections
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tmesh_embed as E  # noqa: E402


class Parity:
    """Union-find over units with the orientation of each unit relative to its class."""

    def __init__(self):
        self.up = {}

    def find(self, a):
        self.up.setdefault(a, (a, 1))
        b, s = self.up[a]
        if b == a:
            return a, 1
        r, t = self.find(b)
        self.up[a] = (r, s * t)
        return r, s * t

    def join(self, a, b, sign):
        """Unit a, read in its own direction, equals unit b read in sign times its direction."""
        ra, sa = self.find(a)
        rb, sb = self.find(b)
        if ra == rb:
            return sa == sign * sb
        self.up[ra] = (rb, sa * sign * sb)
        return True


def side_units(edges, x, chain):
    """For one cell side: per unit along it (in the side's direction), (edge, unit, +1 or -1 along the edge),
    and per lattice position along it, the T-mesh node there or None."""
    units, nodes = [], {}
    pos = 0
    for e, j in zip(*chain):
        forward = edges[e][0] == j
        nodes.setdefault(pos, set()).add(j)
        for k in range(x[e]):
            units.append((e, k if forward else x[e] - 1 - k, 1 if forward else -1))
        pos += x[e]
        nodes.setdefault(pos, set()).add(edges[e][1] if forward else edges[e][0])
    return units, nodes


def build(dump, detail=False):
    edges, cells = dump["edges"], dump["cells"]
    x = [e[6] for e in edges]
    out = collections.Counter()
    out["T-mesh edges from a node to itself"] = sum(e[0] == e[1] for e in edges)
    glue = Parity()
    quads = []          # per quad: its four half-edges' unit attachments are kept separately
    half_unit = {}      # half-edge (q, k) -> (unit key, direction along the edge)
    corner_node = collections.defaultdict(set)   # (q, k) corner -> T-mesh nodes at that corner
    for c, cell in enumerate(cells):
        sides = [side_units(edges, x, cell[s]) for s in range(4)]
        n = [len(s[0]) for s in sides]
        if n[0] != n[2] or n[1] != n[3]:
            out["cells with unequal opposite sides"] += 1
            continue
        w, h = n[0], n[1]
        if w == 0 or h == 0:
            if w == 0 and h > 0:
                pairs = zip(sides[1][0], reversed(sides[3][0]))
            elif h == 0 and w > 0:
                pairs = zip(sides[0][0], reversed(sides[2][0]))
            else:
                pairs = ()
            for (e1, u1, d1), (e2, u2, d2) in pairs:
                # same segment, the two sides run opposite ways along it
                if not glue.join((e1, u1), (e2, u2), -d1 * d2):
                    out["zero cells glued inconsistently"] += 1
            continue
        base = len(quads)
        for i in range(w):
            for j in range(h):
                quads.append((c, i, j))
        index = lambda i, j: base + i * h + j  # noqa: E731
        for i in range(w):
            q = index(i, 0)
            half_unit[(q, 0)] = sides[0][0][i]
            q = index(i, h - 1)
            half_unit[(q, 2)] = sides[2][0][w - 1 - i]
        for j in range(h):
            q = index(w - 1, j)
            half_unit[(q, 1)] = sides[1][0][j]
            q = index(0, j)
            half_unit[(q, 3)] = sides[3][0][h - 1 - j]
        # nodes at the corners of the cell boundary: corner k of quad is its point k (0:(i,j) 1:(i+1,j) 2:(i+1,j+1) 3:(i,j+1))
        def mark(pi, pj, nodes):
            for (qi, qj, k) in ((pi, pj, 0), (pi - 1, pj, 1), (pi - 1, pj - 1, 2), (pi, pj - 1, 3)):
                if 0 <= qi < w and 0 <= qj < h:
                    corner_node[(index(qi, qj), k)] |= nodes
        for p, nodes in sides[0][1].items():
            mark(p, 0, nodes)
        for p, nodes in sides[1][1].items():
            mark(w, p, nodes)
        for p, nodes in sides[2][1].items():
            mark(w - p, h, nodes)
        for p, nodes in sides[3][1].items():
            mark(0, h - p, nodes)
    # twins: inner half-edges of a cell are glued directly; boundary ones through their unit class
    twin = {}
    by_class = collections.defaultdict(list)
    for (q, k), (e, u, d) in half_unit.items():
        r, s = glue.find((e, u))
        by_class[r].append(((q, k), s * d))
    for r, members in by_class.items():
        if len(members) == 1:
            out["border units"] += 1
            continue
        if len(members) != 2:
            out["units not on one or two quad sides"] += 1
            continue
        (a, sa), (b, sb) = members
        if sa == sb:
            out["units glued the same way round"] += 1
        twin[a], twin[b] = b, a
    cell_of = {}
    for q, (c, i, j) in enumerate(quads):
        cell_of[(c, i, j)] = q
    for q, (c, i, j) in enumerate(quads):
        for k, (di, dj, back) in enumerate(((0, -1, 2), (1, 0, 3), (0, 1, 0), (-1, 0, 1))):
            if (q, k) in half_unit:
                continue
            other = cell_of[(c, i + di, j + dj)]
            twin[(q, k)] = (other, back)
    # vertices: corners joined across twins (start of a = end of its twin), so open borders need no rule
    up = {}

    def find(a):
        up.setdefault(a, a)
        while up[a] != a:
            up[a] = up[up[a]]
            a = up[a]
        return a
    for (q, k), (q2, k2) in twin.items():
        up[find((q, k))] = find((q2, (k2 + 1) % 4))
    roots, vertex = {}, {}
    for q in range(len(quads)):
        for k in range(4):
            vertex[(q, k)] = roots.setdefault(find((q, k)), len(roots))
    count = len(roots)
    corners_at = collections.Counter(vertex.values())
    border_at = collections.Counter()
    for (q, k) in half_unit:
        if (q, k) not in twin:
            border_at[vertex[(q, k)]] += 1
            border_at[vertex[(q, (k + 1) % 4)]] += 1
    for v, n in corners_at.items():
        valence = n + (1 if border_at[v] else 0)
        if border_at[v] and border_at[v] != 2:
            out["border vertices not on exactly two border edges"] += 1
        if valence == 2 and not border_at[v]:
            out["vertices of valence 2"] += 1
        elif valence == 2:
            out["border vertices in one quad"] += 1
        elif valence == 1:
            out["vertices of valence 1"] += 1
    V, F = count, len(quads)
    out["quads"] = F
    corners = [tuple(vertex[(q, k)] for k in range(4)) for q in range(F)]
    out["quads with a corner twice"] = sum(len(set(c)) < 4 for c in corners)
    same = collections.Counter(frozenset(c) for c in corners if len(set(c)) == 4)
    out["pairs of quads with the same four corners"] = sum(n - 1 for n in same.values() if n > 1)
    seen, pair_edges, loops_points = set(), collections.Counter(), set()
    edge_sides = {}
    halves = list(twin.items()) + [(h, h) for h in half_unit if h not in twin]
    for (q, k), t in halves:
        key = min((q, k), t)
        if key in seen:
            continue
        seen.add(key)
        a, b = vertex[(q, k)], vertex[(q, (k + 1) % 4)]
        pair_edges[frozenset((a, b))] += 1
        edge_sides.setdefault(frozenset((a, b)), []).append(((q, k), t))
        if a == b:
            out["edges from a point to itself (edges)"] += 1
            loops_points.add(a)
    Ecount = len(seen)
    out["edges from a point to itself"] = len(loops_points)
    out["pairs of points joined by more than one edge"] = sum(1 for p, n in pair_edges.items() if len(p) == 2 and n > 1)
    node_vertices = collections.defaultdict(set)
    for corner, nodes in corner_node.items():
        for n in nodes:
            node_vertices[n].add(vertex[corner])
    out["T-mesh nodes split over several vertices"] = sum(len(v) > 1 for v in node_vertices.values())
    # a pinch: nodes that a zero edge puts on one point, but that lie in different vertices of the map
    nup = {}

    def nfind(a):
        nup.setdefault(a, a)
        while nup[a] != a:
            nup[a] = nup[nup[a]]
            a = nup[a]
        return a
    for e, edge in enumerate(edges):
        if x[e] == 0:
            nup[nfind(edge[0])] = nfind(edge[1])
    class_vertices = collections.defaultdict(set)
    for n, vs in node_vertices.items():
        class_vertices[nfind(n)] |= vs
    out["points made of several vertices (pinch)"] = sum(len(v) > 1 for v in class_vertices.values())
    out["V"], out["E"] = V, Ecount
    out["short cycles"] = short_cycles(len(quads), twin, vertex, corners_at, border_at, edge_sides)
    out["euler"] = V - Ecount + F
    out.update(separation(edges, dump["nodes"], x, half_unit, vertex, node_vertices))
    comp = {}
    for start in range(len(quads)):
        if start in comp:
            continue
        comp[start] = start
        stack = [start]
        while stack:
            q = stack.pop()
            for k in range(4):
                t = twin.get((q, k))
                if t is not None and t[0] not in comp:
                    comp[t[0]] = start
                    stack.append(t[0])
    sizes = collections.Counter(comp.values())
    out["components"] = len(sizes)
    out["components with 2 quads or fewer"] = sum(n <= 2 for n in sizes.values())
    if detail:
        return out, corners, vertex, {"quads": quads, "half_unit": half_unit, "edge_sides": edge_sides}
    return out, corners, vertex


def separation(edges, nodes, x, half_unit, vertex, node_vertices):
    """S1 to S3 of docs/research/tracks/order-free-z-for-other-tracks.md, read on this map: a vertex is a class.
    S1: two critical nodes at one vertex. S2: a critical node and a point of a critical line it is not on.
    S3: points of two different critical lines, with no node at that vertex on both."""
    critical_node = {int(n) for n, v in nodes.items() if v[0]}
    lines_of_node = collections.defaultdict(set)
    for e, edge in enumerate(edges):
        if edge[3]:
            lines_of_node[edge[0]].add(edge[4])
            lines_of_node[edge[1]].add(edge[4])
    at_nodes = collections.defaultdict(set)
    for n, vs in node_vertices.items():
        for v in vs:
            at_nodes[v].add(n)
    at_lines = collections.defaultdict(set)
    for (q, k), (e, u, d) in half_unit.items():
        if not edges[e][3]:
            continue
        for corner, t in (((q, k), u if d > 0 else u + 1), ((q, (k + 1) % 4), u + 1 if d > 0 else u)):
            if 0 < t < x[e]:
                at_lines[vertex[corner]].add(edges[e][4])
    for v, ns in at_nodes.items():
        for n in ns:
            at_lines[v] |= lines_of_node[n]
    out = collections.Counter()
    for v in set(at_nodes) | set(at_lines):
        ns, ls = at_nodes.get(v, set()), at_lines.get(v, set())
        crit = ns & critical_node
        if len(crit) > 1:
            out["S1 vertices with two critical nodes"] += 1
        if any(l not in lines_of_node[n] for n in crit for l in ls):
            out["S2 vertices with a critical node and a line it is not on"] += 1
        ls = sorted(ls)
        if any(not any(a in lines_of_node[n] and b in lines_of_node[n] for n in ns)
               for i, a in enumerate(ls) for b in ls[i + 1:]):
            out["S3 vertices where two lines touch away from a shared node"] += 1
    out["critical lines"] = len({edge[4] for edge in edges if edge[3]})
    return out


def short_cycles(F, twin, vertex, corners_at, border_at, edge_sides):
    """Each closed grid path of length 1 (an edge from a point to itself) or 2 (two different edges between the
    same two points): does it cut the surface in two (on an orientable surface: is it null-homologous), and
    what is the sum of (4 - valence) over the inner vertices on each side (4 x the enclosed curvature / 2 pi)."""
    found = []
    for pair, sides in edge_sides.items():
        cycles = [[s] for s in sides] if len(pair) == 1 else ([sides] if len(sides) > 1 else [])
        for cycle in cycles:
            cut = set()
            for h, t in cycle:
                cut.add(h)
                cut.add(t)
            label = {}
            for start in range(F):
                if start in label:
                    continue
                label[start] = start
                stack = [start]
                while stack:
                    q = stack.pop()
                    for k in range(4):
                        h = (q, k)
                        if h in cut or h not in twin:
                            continue
                        r = twin[h][0]
                        if r not in label:
                            label[r] = start
                            stack.append(r)
            parts = sorted(set(label.values()))
            on_cycle = set(pair)
            defect = []
            for p in parts:
                vs = {vertex[(q, k)] for q in range(F) if label[q] == p for k in range(4)} - on_cycle
                defect.append(sum(4 - corners_at[v] for v in vs if not border_at[v]))
            found.append({"length": 1 if len(pair) == 1 else 2, "edges in pair": len(cycle) if len(pair) == 2 else 1,
                          "separating": len(parts) > 1, "inner valence defect per side": defect})
    return found


FOUR = ("quads with a corner twice", "pairs of quads with the same four corners",
        "pairs of points joined by more than one edge", "edges from a point to itself")
SEPARATION = ("S1 vertices with two critical nodes", "S2 vertices with a critical node and a line it is not on",
              "S3 vertices where two lines touch away from a shared node")
CHECKS = ("T-mesh edges from a node to itself", "points made of several vertices (pinch)", "cells with unequal opposite sides", "zero cells glued inconsistently",
          "units not on one or two quad sides", "border vertices not on exactly two border edges", "units glued the same way round", "T-mesh nodes split over several vertices",
          "vertices of valence 1", "euler differs", "components with 2 quads or fewer")


def input_euler(record):
    g = E.parse(record["tgeom"])
    faces = g["faces"]
    verts = {v for f in faces for v in f}
    es = {frozenset((f[a], f[(a + 1) % 3])) for f in faces for a in range(3)}
    return len(verts) - len(es) + len(faces)


def main(argv):
    only = [argv[i + 1] for i, a in enumerate(argv) if a == "--only"]
    solves = bad = 0
    total = collections.Counter()
    for name, index, record in E.records(argv[1], argv[2]):
        if not record.get("tq_dump") or (only and not any(o in name for o in only)):
            continue
        out, _, _ = build(json.loads(record["tq_dump"]))
        chi = input_euler(record)
        if out["euler"] != chi:
            out["euler differs"] = 1
        solves += 1
        wrong = {k: out[k] for k in FOUR + CHECKS + SEPARATION if out.get(k)}
        bad += any(out.get(k) for k in FOUR)
        total.update(wrong)
        total["vertices of valence 2"] += out["vertices of valence 2"]
        differ = out["quads"] != int(round(float(record["tq_implied_quads"])))
        if "--runs" in argv or wrong or differ:
            for cyc in out["short cycles"]:
                print("    short cycle:", cyc)
            extra = f" V-E+F {out['euler']} (input {chi}), valence-2 vertices {out['vertices of valence 2']}" if "--detail" in argv else ""
            print(f"{name}#{index}: quads {out['quads']}{' (the quantizer says ' + str(record['tq_implied_quads']) + ')' if differ else ''} "
                  f"{wrong or 'a mesh'}{extra}")
    print(f"{solves} solves; the numbers describe a mesh a file can hold on {solves - bad}; {dict(total)}")


if __name__ == "__main__":
    main(sys.argv)
