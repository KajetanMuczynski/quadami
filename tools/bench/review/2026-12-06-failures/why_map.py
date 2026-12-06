#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Quadami contributors
"""Why a cell's map has triangles of area zero or less: the same system solved exactly (research, TODO 5.7).

    why_map.py RUN_DIR SET NAME [--arm split]

Step T solves, per cell, "every inner vertex at the mean of its neighbours" with the border at fixed places, in
double precision. Here the same system (same triangles, same border places, taken as the exact rational numbers
the doubles are) is solved in exact rational arithmetic, and every triangle's area is taken exactly. If the exact
solution has no triangle of area zero or less, the failure is the floating-point solve. If it has, the cause is
in the system itself, and the script says which triangles and why (all three corners on the border; two border
vertices at one place).
"""
import collections
import json
import os
import sys
from fractions import Fraction

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
import tmesh_embed as E   # noqa: E402
import tmesh_zero as Z    # noqa: E402


def solve_exact(local, fixed):
    neighbours = collections.defaultdict(set)
    for t in local:
        for k in range(3):
            neighbours[t[k]].update((t[(k + 1) % 3], t[(k + 2) % 3]))
    inner = [c for c in neighbours if c not in fixed]
    index = {c: n for n, c in enumerate(inner)}
    n = len(inner)
    rows = []
    for c in inner:
        row = {index[c]: Fraction(len(neighbours[c]))}
        bu = bv = Fraction(0)
        for o in neighbours[c]:
            if o in index:
                row[index[o]] = Fraction(-1)
            else:
                bu += Fraction(fixed[o][0])
                bv += Fraction(fixed[o][1])
        rows.append([row, bu, bv])
    # Gaussian elimination on sparse rows, exact
    for i in range(n):
        p = next(r for r in range(i, n) if rows[r][0].get(i))
        rows[i], rows[p] = rows[p], rows[i]
        row, bu, bv = rows[i]
        inv = 1 / row[i]
        for r in range(i + 1, n):
            f = rows[r][0].get(i)
            if not f:
                continue
            f *= inv
            target = rows[r][0]
            for k, val in row.items():
                new = target.get(k, 0) - f * val
                if new:
                    target[k] = new
                else:
                    target.pop(k, None)
            rows[r][1] -= f * bu
            rows[r][2] -= f * bv
    u, v = [Fraction(0)] * n, [Fraction(0)] * n
    for i in range(n - 1, -1, -1):
        row, bu, bv = rows[i]
        su = bu - sum(val * u[k] for k, val in row.items() if k != i)
        sv = bv - sum(val * v[k] for k, val in row.items() if k != i)
        u[i], v[i] = su / row[i], sv / row[i]
    uv = {c: (Fraction(p[0]), Fraction(p[1])) for c, p in fixed.items()}
    for c in inner:
        uv[c] = (u[index[c]], v[index[c]])
    return uv, len(inner)


def area(a, b, c):
    return ((b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])) / 2


def main(argv):
    run_dir, set_name, wanted = argv[1], argv[2], argv[3]
    arm = argv[argv.index("--arm") + 1] if "--arm" in argv else "split"
    for name, index, record in E.records(run_dir, set_name):
        if wanted not in name or not record.get("tq_dump"):
            continue
        g, dump = E.parse(record["tgeom"]), json.loads(record["tq_dump"])
        zero = Z.Zero(g, *Z.embeddings(g, arm), dump)
        print(f"{name} {arm}: stuck {zero.run()}")
        reading, _ = zero.read()
        maps = Z.ZeroMaps(zero, g["unit"])
        maps.run(reading)
        for cell, uv, local, reference, vertex_of, place3, fixed, on_side in maps.out:
            bad = [t for t in local if area(*(uv[x] for x in t)) <= 0.0]
            if not bad:
                continue
            w, h = zero.size[cell]
            exact, inner = solve_exact(local, fixed)
            areas = [area(*(exact[x] for x in t)) for t in local]
            wrong = [(t, a) for t, a in zip(local, areas) if a <= 0]
            print(f"  cell {cell} ({w} x {h}): {len(local)} triangles, {inner} inner vertices, {len(fixed)} on the border")
            print(f"    in double precision: {len(bad)} triangles of area zero or less; smallest {min(area(*(uv[x] for x in t)) for t in local):.3g}")
            print(f"    solved exactly:      {len(wrong)} triangles of area zero or less ({sum(a == 0 for t, a in wrong)} exactly zero, {sum(a < 0 for t, a in wrong)} negative); "
                  f"smallest positive area {float(min(a for a in areas if a > 0)):.3g}")
            places = collections.Counter(fixed.values())
            print(f"    border vertices that share a place with another: {sum(n for n in places.values() if n > 1)}")
            for t, a in wrong[:6]:
                corners = [("border" if x in fixed else "inner") for x in t]
                sides = [sorted(on_side[x]) if x in on_side else None for x in t] if isinstance(on_side, dict) else None
                print(f"      triangle {t}: exact area {float(a):.3g}; corners {corners}; sides of its border corners {sides}; "
                      f"places {[tuple(float(q) for q in exact[x]) for x in t]}")
        return


if __name__ == "__main__":
    main(sys.argv)
