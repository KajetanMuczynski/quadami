#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Quadami contributors
"""Line separation (SEP, COLL, EMPTY) and the pinch (PINCH) on the quantizer's final numbers (track
separation-checks, docs/research/tracks/separation-checks.md). Read-only: reads the dump, changes nothing.

    separation_check.py RUN_DIR SET [--only NAME] [--runs]
    separation_check.py --controls          lines separation-checks-1, -2 and -5 (synthetic dumps)

SEP2 is SEP on the numbers times two (Brueckler & Campen 2026, 4.1.2: a stretch of length 1 has no lattice point
inside it, so two such stretches of one ring laid onto each other are invisible to SEP).

Written from Brueckler, Bommes, Campen 2022 (QGP3D) section 5.3 (conditions i to iii) and Brueckler & Campen
2023 appendices A.1 and B, transcribed to the 2D T-mesh. No code of QGP3D is used.

Lattice point: ("n", node) or ("e", edge, t), 0 < t < x_e, t counted from the edge's first node. A class is a
set of lattice points laid onto each other by the numbers (zero edges, rungs of zero cells, cells of size zero
both ways). Line edge: flagged critical in the dump, or on the border (on one cell side only). Entity: a
maximal chain of line edges through nodes that are not critical and have exactly two line-edge ends.
"""
import collections
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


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
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.up[ra] = rb


def study(dump, scale=1):
    """scale 2 gives SEP2 (Brueckler & Campen 2026, 4.1.2): every number doubled, so every non-zero edge has a
    lattice point inside it."""
    edges, cells = dump["edges"], dump["cells"]
    x = [scale * int(e[6]) for e in edges]
    critical_node = {int(n) for n, v in dump["nodes"].items() if v[0]}
    out = collections.Counter()

    # Border edges: on exactly one cell side. Line edges: critical or border.
    occurrences = collections.Counter(e for cell in cells for side in cell for e in side[0])
    border = [occurrences[e] == 1 for e in range(len(edges))]
    line = [bool(edges[e][3]) or border[e] for e in range(len(edges))]
    border_node = set()
    for e, edge in enumerate(edges):
        if border[e]:
            border_node.update((edge[0], edge[1]))

    def point(e, t):
        if t == 0:
            return ("n", edges[e][0])
        if t == x[e]:
            return ("n", edges[e][1])
        return ("e", e, t)

    def on_border(p):
        return p[1] in border_node if p[0] == "n" else border[p[1]]

    def side(cell, s):
        """Positions along a side (sets of lattice points) and its units (edge, unit index along the edge)."""
        es, js = cell[s]
        places, units = [set()], []
        for e, j in zip(es, js):
            forward = edges[e][0] == j
            places[-1].add(("n", j))
            for k in range(1, x[e] + 1):
                places.append({point(e, k if forward else x[e] - k)})
                units.append((e, k - 1 if forward else x[e] - k))
            places[-1].add(("n", edges[e][1] if forward else edges[e][0]))
        return places, units

    # Classes.
    classes = Union()
    for e in range(len(edges)):
        for t in range(x[e] + 1):
            classes.find(point(e, t))
        if x[e] == 0:
            classes.join(("n", edges[e][0]), ("n", edges[e][1]))
    rungs = []          # (point set a, point set b, inner?) laid onto each other
    unit_pairs = []
    area = []
    for cell in cells:
        sides = [side(cell, s) for s in range(4)]
        w, h = len(sides[0][1]), len(sides[1][1])
        area.append(w * h)
        if len(sides[2][1]) != w or len(sides[3][1]) != h:
            out["cells with unequal opposite sides"] += 1
            continue
        for places, _ in sides:
            for ps in places:
                first = next(iter(ps))
                for p in ps:
                    classes.join(first, p)
        if w == 0 and h == 0:
            every = [p for places, _ in sides for ps in places for p in ps]
            for p in every:
                classes.join(every[0], p)
            out["cells of size zero both ways"] += 1
            continue
        if w == 0:
            a, b = sides[1], sides[3]
        elif h == 0:
            a, b = sides[0], sides[2]
        else:
            continue
        n = len(a[1])
        for k in range(n + 1):
            pa, pb = a[0][k], b[0][n - k]
            for p in pb:
                classes.join(next(iter(pa)), p)
            rungs.append((pa, pb, 0 < k < n))
        for k in range(n):
            unit_pairs.append((a[1][k], b[1][n - 1 - k]))

    # PINCH (Brueckler & Campen 2023, A.1): a zero element not on the border, both merged sides on the border.
    for e, edge in enumerate(edges):
        if x[e] == 0 and not border[e] and edge[0] != edge[1] and edge[0] in border_node and edge[1] in border_node:
            out["PE zero inner edges with both ends on the border"] += 1
    for pa, pb, inner in rungs:
        if inner and not (pa & pb) and any(map(on_border, pa)) and any(map(on_border, pb)):
            out["PR inner rungs of zero cells with both ends on the border"] += 1
    for (ea, _), (eb, _) in unit_pairs:
        if border[ea] and border[eb]:
            out["PU units of zero cells laid border onto border"] += 1

    # Entities: chains of line edges, split at critical nodes and at nodes without exactly two line-edge ends.
    ends = collections.Counter()
    for e, edge in enumerate(edges):
        if line[e]:
            ends[edge[0]] += 1
            ends[edge[1]] += 1
    stop = {n for n in ends if n in critical_node or ends[n] != 2}
    chains = Union()
    at = collections.defaultdict(list)
    for e, edge in enumerate(edges):
        if line[e]:
            chains.find(e)
            at[edge[0]].append(e)
            at[edge[1]].append(e)
    for n, es in at.items():
        if n not in stop:
            chains.join(es[0], es[-1])
    entity = {e: chains.find(e) for e in range(len(edges)) if line[e]}
    members = collections.defaultdict(list)
    for e, r in entity.items():
        members[r].append(e)
    border_entity = {r for r, es in members.items() if all(border[e] for e in es)}
    for r, es in members.items():
        stops = [n for e in es for n in edges[e][:2] if n in stop]
        ring = not stops
        loop = len(set(stops)) == 1 and len(stops) == 2
        if (ring or loop) and sum(x[e] for e in es) == 0:
            out["COLL rings or rooted loops of length zero"] += 1
    out["entities"] = len(members)
    out["rings (no end)"] = sum(1 for es in members.values()
                                if not any(n in stop for e in es for n in edges[e][:2]))

    # SEP (QGP3D condition ii): critical points of one class in more than one group.
    groups = Union()
    for e, edge in enumerate(edges):
        if line[e] and x[e] == 0:
            groups.join(("n", edge[0]), ("n", edge[1]))
    by_class = collections.defaultdict(set)
    entities_of = collections.defaultdict(set)
    for e in range(len(edges)):
        if not line[e]:
            continue
        for t in range(x[e] + 1):
            p = point(e, t)
            by_class[classes.find(p)].add(p)
            entities_of[p].add(entity[e])
    for n in critical_node:
        p = ("n", n)
        if p in classes.up:
            by_class[classes.find(p)].add(p)
    flagged = []
    for cls, points in by_class.items():
        parts = collections.defaultdict(set)
        for p in points:
            parts[groups.find(p)].add(p)
        if len(parts) < 2:
            continue
        info = []
        for ps in parts.values():
            ents = set().union(*(entities_of[p] for p in ps))
            info.append((any(p[0] == "n" and p[1] in critical_node for p in ps), ents))
        kinds = set()
        for i in range(len(info)):
            for j in range(i + 1, len(info)):
                (ca, ea), (cb, eb) = info[i], info[j]
                if ca and cb:
                    kinds.add("S1")
                elif ca or cb:
                    kinds.add("S2")
                else:
                    kinds.add("S3s" if ea & eb else "S3x")
                    if ea and eb and ea <= border_entity and eb <= border_entity:
                        kinds.add("border on border")
        for k in kinds:
            out[f"SEP classes {k}"] += 1
        flagged.append((sorted(points)[:6], sorted(kinds)))

    # EMPTY (S5): a connected part with no cell of non-zero size.
    by_edge = collections.defaultdict(list)
    for c, cell in enumerate(cells):
        for s in cell:
            for e in s[0]:
                by_edge[e].append(c)
    parts = Union()
    for cs in by_edge.values():
        for c in cs:
            parts.join(cs[0], c)
    has_area = collections.defaultdict(bool)
    for c in range(len(cells)):
        has_area[parts.find(c)] |= area[c] > 0
    out["EMPTY parts with no cell of non-zero size"] = sum(not v for v in has_area.values())
    out["border edges"] = sum(border)
    return out, flagged


SEP_KEYS = ("SEP classes S1", "SEP classes S2", "SEP classes S3x", "SEP classes S3s", "SEP classes border on border")
PINCH_KEYS = ("PE zero inner edges with both ends on the border",
              "PR inner rungs of zero cells with both ends on the border",
              "PU units of zero cells laid border onto border")
OTHER_KEYS = ("COLL rings or rooted loops of length zero", "EMPTY parts with no cell of non-zero size",
              "cells with unequal opposite sides")


SEP2_KEYS = tuple("SEP2" + k[3:] for k in SEP_KEYS)


def flags(out):
    return {k: out[k] for k in SEP_KEYS + SEP2_KEYS + PINCH_KEYS + OTHER_KEYS if out.get(k)}


# Synthetic dumps for the controls. Edge: [node0, node1, ideal, critical, line, stage one, x].
def pinch_dump(neck):
    """The step Z reviewer's Z-shaped sheet (review/2026-12-08-order-free/reviewer/synth_pinch.py), same numbers,
    with the neck's width as a parameter: P = [1,5]x[3,6], M = [5,5+neck]x[0,6], Q = [5+neck,9+neck]x[0,3]."""
    E = [(0, 1, 4), (1, 2, 3), (2, 3, 4), (3, 0, 3), (4, 5, neck), (5, 7, 3), (7, 6, 3), (6, 2, neck), (4, 1, 3),
         (5, 8, 4), (8, 9, 3), (9, 7, 4)]
    edges = [[a, b, float(v), 0, i, v, v] for i, (a, b, v) in enumerate(E)]
    cells = [
        [[[0], [0]], [[1], [1]], [[2], [2]], [[3], [3]]],
        [[[4], [4]], [[5, 6], [5, 7]], [[7], [6]], [[1, 8], [2, 1]]],
        [[[9], [5]], [[10], [8]], [[11], [9]], [[5], [7]]],
    ]
    return {"nodes": {str(n): [0, 4, 0, []] for n in range(10)}, "edges": edges, "cells": cells, "arcs": []}


def ring_dump(gap, rows=2):
    """A torus of 4 x 4 cells (rows and columns wrap), column widths 1, gap, 1, 1, row heights 1. One marked ring
    with no critical node runs round the `rows` cells of column 1 from row 1: up column line 1, along the row line
    above, down column line 2, back along row line 1. With gap = 0 and rows = 2 the ring's two vertical stretches
    are laid onto each other at the middle (row line 2) by a zero edge that is not on the ring: the ring touches
    itself away from itself. With rows = 1 the two stretches have length 1 and their ends are joined along the ring
    by its zero edges: Brueckler & Campen 2026's inset (4.1.2), seen only on doubled numbers. The torus has no
    border, so only the marked ring is a line."""
    R, C, widths = 4, 4, [1, gap, 1, 1]
    nid = lambda r, c: (r % R) * C + (c % C)  # noqa: E731
    edges, H, V = [], {}, {}

    def add(a, b, v, crit):
        edges.append([a, b, float(v), crit, len(edges), v, v])
        return len(edges) - 1
    for r in range(R):
        for c in range(C):
            H[(r, c)] = add(nid(r, c), nid(r, c + 1), widths[c], 1 if c == 1 and r in (1, 1 + rows) else 0)
            V[(r, c)] = add(nid(r, c), nid(r + 1, c), 1, 1 if c in (1, 2) and 1 <= r <= rows else 0)
    cells = []
    for r in range(R):
        for c in range(C):
            cells.append([[[H[(r, c)]], [nid(r, c)]], [[V[(r, (c + 1) % C)]], [nid(r, c + 1)]],
                          [[H[((r + 1) % R, c)]], [nid(r + 1, c + 1)]], [[V[(r, c)]], [nid(r + 1, c)]]])
    return {"nodes": {str(n): [0, 4, 0, []] for n in range(R * C)}, "edges": edges, "cells": cells, "arcs": []}


def controls():
    ok = True
    for name, dump, want in (("pinch, neck 0", pinch_dump(0), True), ("pinch, neck 1", pinch_dump(1), False),
                             ("marked ring, gap 0", ring_dump(0), True), ("marked ring, gap 1", ring_dump(1), False)):
        out, flagged = study(dump)
        f = flags(out)
        if name.startswith("pinch"):
            hit = any(out[k] for k in PINCH_KEYS) and out["SEP classes border on border"] > 0
        else:
            hit = out["SEP classes S3s"] > 0
        clean = not f
        good = hit if want else clean
        ok &= good
        print(f"{name}: {'flagged' if hit else 'not flagged'}; {f or 'nothing'} -> {'as required' if good else 'FAILS'}")
    for name, dump, want in (("two-stretch ring (BC26 inset), joins 0", ring_dump(0, rows=1), True),
                             ("two-stretch ring (BC26 inset), joins 1", ring_dump(1, rows=1), False)):
        one, _ = study(dump)
        two, _ = study(dump, scale=2)
        if want:
            good = two["SEP classes S3s"] > 0 and not any(one[k] for k in SEP_KEYS)
        else:
            good = not any(one[k] for k in SEP_KEYS) and not any(two[k] for k in SEP_KEYS)
        ok &= good
        print(f"{name}: SEP {flags(one) or 'nothing'}, SEP2 {flags(two) or 'nothing'} -> {'as required' if good else 'FAILS'}")
    print("controls", "hold" if ok else "FAIL")
    return ok


def main(argv):
    if "--controls" in argv:
        return 0 if controls() else 1
    import tmesh_embed as E
    only = [argv[i + 1] for i, a in enumerate(argv) if a == "--only"]
    solves = 0
    total, solves_with = collections.Counter(), collections.Counter()
    for name, index, record in E.records(argv[1], argv[2]):
        if not record.get("tq_dump") or (only and not any(o in name for o in only)):
            continue
        dump = json.loads(record["tq_dump"])
        out, flagged = study(dump)
        two, _ = study(dump, scale=2)
        for k in SEP_KEYS:
            if two.get(k):
                out["SEP2" + k[3:]] = two[k]
        solves += 1
        f = flags(out)
        total.update(f)
        solves_with.update(f.keys())
        sep = any(out[k] for k in SEP_KEYS)
        pinch = any(out[k] for k in PINCH_KEYS)
        solves_with["any SEP"] += sep
        solves_with["any SEP2"] += any(out.get(k) for k in SEP2_KEYS)
        solves_with["any PINCH"] += pinch
        if "--runs" in argv or f:
            print(f"{name}#{index}: {f or 'separated, no pinch'} (entities {out['entities']}, rings {out['rings (no end)']}, "
                  f"border edges {out['border edges']})")
            if f and "--runs" in argv:
                for points, kinds in flagged[:5]:
                    print(f"    class {kinds}: {points}")
    print(f"{solves} solves; solves flagged per check: {dict(sorted(solves_with.items()))}")
    print(f"  counts summed: {dict(sorted(total.items()))}")


if __name__ == "__main__":
    sys.exit(main(sys.argv))
