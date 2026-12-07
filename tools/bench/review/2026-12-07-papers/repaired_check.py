#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Quadami contributors
"""A second route for the cells step T repairs (addendum 13, risk d) (research, TODO 5.7).

    repaired_check.py RUN_DIR SET [--only NAME ...] [--floor X]

Each solve is mapped twice, with the repair off and on. For every cell this script, with code of its own
(numpy's singular values for the energy, fractions for the sign of the area; nothing of tmesh_repair.py),
says: whether the two maps have the same triangles and the same border places, how many inner vertices
moved, and how many triangles are above the limit before and after. A cell the repair did not touch must be
the same in both maps to the last bit.
"""
import collections
import json
import math
import os
import sys
from fractions import Fraction

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
import tmesh_embed as E  # noqa: E402
import tmesh_zero as Z  # noqa: E402


def own_energy(edge, a, b, c):
    """inf for an area of zero or less (exact, from the stored doubles); else the sum of s^2 + 1/s^2 over the
    singular values of the map from the equilateral triangle of edge `edge` to a, b, c."""
    x = [(Fraction(p[0]), Fraction(p[1])) for p in (a, b, c)]
    if (x[1][0] - x[0][0]) * (x[2][1] - x[0][1]) - (x[1][1] - x[0][1]) * (x[2][0] - x[0][0]) <= 0:
        return math.inf
    p = np.array([[edge, edge / 2], [0.0, edge * math.sqrt(3.0) / 2]])
    q = np.array([[b[0] - a[0], c[0] - a[0]], [b[1] - a[1], c[1] - a[1]]])
    s = np.linalg.svd(q @ np.linalg.inv(p), compute_uv=False)
    if s[-1] <= 0.0:
        return math.inf
    return float(np.sum(s * s) + np.sum(1.0 / (s * s)))


def maps_of(g, dump, arm, repair, floor):
    zero = Z.Zero(g, *Z.embeddings(g, arm), dump)
    if zero.run():
        return None, None
    reading, _ = zero.read()
    maps = Z.ZeroMaps(zero, g["unit"])
    maps.floor, maps.repair = floor, repair
    maps.run(reading)
    return reading, maps


def main(argv):
    run_dir, set_name = argv[1], argv[2]
    only = [argv[i + 1] for i, a in enumerate(argv) if a == "--only"]
    floor = float(argv[argv.index("--floor") + 1]) if "--floor" in argv else 1e20
    total = collections.Counter()
    for name, index, record in E.records(run_dir, set_name):
        if not record.get("tq_dump") or (only and not any(o in name for o in only)):
            continue
        g, dump = E.parse(record["tgeom"]), json.loads(record["tq_dump"])
        reading, plain = maps_of(g, dump, "split", False, floor)
        _, mended = maps_of(g, dump, "split", True, floor)
        if plain is None:
            print(f"{name}#{index}: stuck")
            continue
        total["solves"] += 1
        for before, after in zip(plain.out, mended.out):
            cell, uv0, local0, fixed0 = before[0], before[1], before[2], before[6]
            uv1, local1, fixed1 = after[1], after[2], after[6]
            total["cells"] += 1
            same_mesh = cell == after[0] and local0 == local1 and fixed0 == fixed1 and set(uv0) == set(uv1)
            total["cells whose triangles or border places differ between the two maps"] += not same_mesh
            moved = [v for v in uv0 if uv0[v] != uv1.get(v)]
            if not moved or not same_mesh:
                continue
            w, h = reading[cell][3], reading[cell][4]
            edge = math.sqrt(4.0 * (w * h / len(local0)) / math.sqrt(3.0))
            e0 = [own_energy(edge, *(uv0[x] for x in t)) for t in local0]
            e1 = [own_energy(edge, *(uv1[x] for x in t)) for t in local1]
            total["cells with vertices moved"] += 1
            total["border vertices moved"] += sum(v in fixed0 for v in moved)
            total["triangles above the limit before, in cells with vertices moved"] += sum(e > floor for e in e0)
            total["triangles above the limit after, in cells with vertices moved"] += sum(e > floor for e in e1)
            print(f"{name}#{index} cell {cell} ({w}x{h}, {len(local0)} triangles): {len(moved)} vertices moved, "
                  f"{sum(v in fixed0 for v in moved)} of them on the border; above {floor:g} before {sum(e > floor for e in e0)}, "
                  f"after {sum(e > floor for e in e1)}; highest before {max(e0):.3g}, after {max(e1):.3g}", flush=True)
    for k in sorted(total):
        print(f"  {k}: {total[k]}")


if __name__ == "__main__":
    main(sys.argv)
