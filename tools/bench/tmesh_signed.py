#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Quadami contributors
"""Is the quantizer's system the system of a balanced signed graph? (research, TODO 5.7)

    tmesh_signed.py RUN_DIR SET [--runs]

The quantizer's equations (opposite sides of every cell have the same length) are A x = 0 with one row
per cell and direction and one column per T-mesh edge; a column has at most two entries, +1 on sides 0
and 1 of a cell and -1 on sides 2 and 3. That is the incidence matrix of a signed graph (rows =
vertices, columns = edges; Zaslavsky, "Signed Graphs and Geometry", sections 2.6 and 3.2). The graph is
balanced if no closed walk is odd-signed; then the matrix is a directed graph's and the Graver basis is
its cycles (Huh, Kim, Park, arXiv 1810.02082, theorems 2.2 and 3.1). An edge with one entry (a border
edge, a "half edge") makes its component unbalanced by definition.

Per solve: rows, columns, columns with one entry, with none (both entries in one row cancel), pairs of
rows joined by several columns, components, balanced components without and with the half edges
counted, the rank by proposition 3.3 of the paper and the dimension of the solution space, and the
number of cones (inner nodes whose quarters are not 4).
"""
import collections
import json
import sys

import tmesh_embed as E


def signed(dump):
    cells, edges, nodes = dump["cells"], dump["edges"], dump["nodes"]
    at = collections.defaultdict(list)                       # edge -> [(row, sign)]
    for c, cell in enumerate(cells):
        for side in range(4):
            for e in cell[side][0]:
                at[e].append((2 * c + side % 2, 1 if side < 2 else -1))
    up, turn = {}, {}                                        # union-find with the sign of the way to the root

    def find(v):
        if up.setdefault(v, v) == v:
            turn.setdefault(v, 1)
            return v, 1
        root, s = find(up[v])
        up[v], turn[v] = root, turn[v] * s
        return root, turn[v]

    count = collections.Counter(rows=2 * len(cells), columns=len(edges))
    odd, half, pairs = set(), set(), collections.Counter()
    sys.setrecursionlimit(100000)
    for v in range(2 * len(cells)):
        find(v)
    for e in range(len(edges)):
        ends = at.get(e, [])
        if len(ends) == 1:
            count["columns with one entry (border edges)"] += 1
            half.add(find(ends[0][0])[0])
        elif len(ends) == 2:
            (u, a), (v, b) = ends
            if u == v:
                count["columns whose two entries are in one row" + (" and cancel" if a != b else " and add")] += 1
                if a == b:
                    odd.add(find(u)[0])
                continue
            pairs[(min(u, v), max(u, v))] += 1
            (ru, su), (rv, sv) = find(u), find(v)
            want = -a * b                                    # the edge's sign: + if it runs like a directed edge
            if ru != rv:
                up[ru], turn[ru] = rv, su * sv * want
            elif su * sv != want:
                odd.add(ru)
        else:
            count["columns with no entry or more than two"] += 1
    roots = {find(v)[0] for v in range(2 * len(cells))}
    odd = {find(v)[0] for v in odd}
    half = {find(v)[0] for v in half}
    count["pairs of rows joined by several columns"] = sum(n > 1 for n in pairs.values())
    count["components"] = len(roots)
    count["components with an odd-signed closed walk"] = len(odd)
    count["components with a border edge"] = len(half)
    count["balanced components (half edges counted)"] = len(roots - odd - half)
    rank = 2 * len(cells) - len(roots - odd - half)
    count["rank"], count["dimension of the solution space"] = rank, len(edges) - rank
    count["cones"] = sum(1 for n in nodes.values() if n[2] and n[1] != 4)
    count["critical nodes"] = sum(1 for n in nodes.values() if n[0])
    return count


def main(argv):
    run_dir, set_name = argv[1], argv[2]
    total, kinds, solves = collections.Counter(), collections.Counter(), 0
    for name, index, record in E.records(run_dir, set_name):
        if not record.get("tq_dump"):
            continue
        solves += 1
        count = signed(json.loads(record["tq_dump"]))
        total.update(count)
        balanced = count["components with an odd-signed closed walk"] == 0
        kinds[("no odd-signed closed walk" if balanced else "odd-signed closed walk",
               "cones" if count["cones"] else "no cone",
               "border" if count["columns with one entry (border edges)"] else "closed")] += 1
        if "--runs" in argv:
            print(f"{name}#{index}: {dict(count)}", flush=True)
    print(f"\n{run_dir}/{set_name}: {solves} quantized solves")
    for kind, n in sorted(kinds.items()):
        print(f"  {n:4d}  {', '.join(kind)}")
    print(f"  {dict(total)}")


if __name__ == "__main__":
    main(sys.argv)
