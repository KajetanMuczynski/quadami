#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Quadami contributors
"""How far each cell's own size ratio is from its solve's (track step-o, a read-only count; research, TODO 5.7).

    tmesh_cellscale.py RUN_DIR SET [--runs]

Step O's reference (brief `step-o.md`) is the surface triangle laid flat, scaled by one factor per solve,
sqrt(map area / surface area) over all cells (`tmesh_floor.py`). A cell's map area is fixed by its border (w times h
cells), so its own ratio q = (cell's map area / cell's surface area) / (the solve's ratio) is what no placement of its
inner vertices can change. At q = 1 the lowest energy of a triangle is 4 (a rotation); a cell with q != 1 has on
area-weighted mean energy of at least 2q + 2/q (since sigma1^2 + sigma2^2 >= 2 det and 2x + 2/x is convex) (the map scaled by sqrt(q)), and the optimum trades shape for area there.
This script counts cells and triangles by q. Nothing is changed.
"""
import collections
import json
import math
import sys

import tmesh_embed as E
import tmesh_zero as Z
from tmesh_floor import flat

BINS = (1.25, 1.5, 2.0, 4.0)


def cells(maps):
    """Per cell: (map area, surface area of its triangles laid flat, triangles)."""
    out = []
    for cell, uv, local, _, _, place3, _, _ in maps.out:
        mapped = surface = 0.0
        for t in local:
            a, b, c = (uv[x] for x in t)
            mapped += 0.5 * ((b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]))
            f = flat(*(place3[x] for x in t))
            if f is not None:
                surface += 0.5 * f[0][0] * f[1][1]
        out.append((mapped, surface, len(local)))
    return out


def label(q):
    k = max(q, 1.0 / q) if q > 0 else math.inf
    for b in BINS:
        if k <= b:
            return f"within {b}x"
    return f"over {BINS[-1]}x"


def main(argv):
    run_dir, set_name = argv[1], argv[2]
    by_cells, by_tris, solves, extreme = collections.Counter(), collections.Counter(), 0, []
    for name, index, record in E.records(run_dir, set_name):
        if not record.get("tq_dump"):
            continue
        g, dump = E.parse(record["tgeom"]), json.loads(record["tq_dump"])
        zero = Z.Zero(g, *Z.embeddings(g, "split"), dump)
        if zero.run():
            continue
        reading, _ = zero.read()
        maps = Z.ZeroMaps(zero, g["unit"])
        maps.run(reading)
        rows = cells(maps)
        mapped, surface = sum(r[0] for r in rows), sum(r[1] for r in rows)
        if surface <= 0 or mapped <= 0:
            continue
        solves += 1
        ratio = mapped / surface
        here = collections.Counter()
        for m, s, n in rows:
            q = (m / s) / ratio if s > 0 else math.inf
            by_cells[label(q)] += 1
            by_tris[label(q)] += n
            here[label(q)] += 1
            extreme.append((max(q, 1 / q) if q > 0 else math.inf, f"{name}#{index}"))
        if "--runs" in argv:
            print(f"{name}#{index}: {len(rows)} cells", dict(sorted(here.items())))
    order = [f"within {b}x" for b in BINS] + [f"over {BINS[-1]}x"]
    total_c, total_t = sum(by_cells.values()), sum(by_tris.values())
    print(f"{run_dir}/{set_name}: {solves} solves, {total_c} cells, {total_t} triangles")
    print("| cell's ratio against its solve's (either way) | cells | % | triangles | % | area-weighted mean energy at least (2q + 2/q at the bin's lower edge) |")
    print("|---|---|---|---|---|---|")
    for n_, k in enumerate(order):
        b = 1.0 if n_ == 0 else (list(BINS) + [BINS[-1]])[n_ - 1]
        print(f"| {k} | {by_cells[k]} | {100 * by_cells[k] / total_c:.1f} | {by_tris[k]} | {100 * by_tris[k] / total_t:.1f} | "
              f"{2 * b + 2 / b:.2f} |")
    extreme.sort(reverse=True)
    print("largest:", ", ".join(f"{k:.3g} ({s})" for k, s in extreme[:5]))


if __name__ == "__main__":
    main(sys.argv)
