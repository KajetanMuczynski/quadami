#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Quadami contributors
"""Probe, no rule: how far down can the repair of a cell be taken, and what does it cost? (research, TODO 5.7)

    repair_ladder.py nested LEVELS ...
    repair_ladder.py RUN_DIR SET --only NAME [--only NAME ...]

For every cell whose Tutte map fails the line (1e20) it prints the cell's own floor (the highest energy the
border alone forces on a triangle with two or three border vertices: no map of the cell can be under it) and
three ways to choose the repair's working limit:
  once     the repair at 1e20, as addendum 13 has it
  smooth   the same, then the whole cell smoothed until no vertex moves (at most 200 rounds)
  ladder   the repair at 1e20, 1e18, ... each from Tutte's map, down to the cell's floor; the lowest limit at
           which it ends is kept, then smoothed as above
Energies are the repair module's (T1s). Times are of this Python code.
"""
import collections
import json
import math
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
import tmesh_repair as R  # noqa: E402


def highest(edge, local, uv):
    return max(R.shen_energy(edge, *(uv[x] for x in t)) for t in local)


def smoothed(local, uv, fixed, edge, limit):
    cell = R.Cell(local, uv, fixed, edge, limit, collections.Counter())
    cell.smooth(sorted(v for v in cell.star if v not in fixed), 200)
    return cell.uv


def probe(name, local, uv, fixed, area):
    edge = R.reference_edge(area, len(local))
    floor = max(R.border_bound(edge, uv, fixed, t) for t in local)
    line = f"{name}: {len(local)} triangles, Tutte's highest {highest(edge, local, uv):.3g}, the cell's own floor {floor:.3g}"
    started = time.time()
    once, why = R.repair(local, uv, fixed, area, R.LIMIT, collections.Counter())
    if once is None:
        print(line + f"; not repaired at 1e20: {why}")
        return
    line += f"\n    once: {highest(edge, local, once):.3g} ({time.time() - started:.1f} s)"
    started = time.time()
    line += f"; smooth: {highest(edge, local, smoothed(local, once, fixed, edge, R.LIMIT)):.3g} (+{time.time() - started:.1f} s)"
    started, best, at, tried = time.time(), once, R.LIMIT, 0
    limit = R.LIMIT
    while limit / 100 > floor:
        limit /= 100
        tried += 1
        got, _ = R.repair(local, uv, fixed, area, limit, collections.Counter())
        if got is None:
            break
        best, at = got, limit
    best = smoothed(local, best, fixed, edge, at)
    print(line + f"; ladder: {highest(edge, local, best):.3g} at the limit {at:g}, {tried} more repairs ({time.time() - started:.1f} s)", flush=True)


def main(argv):
    if argv[1] == "nested":
        for levels in argv[2:]:
            local, uv, fixed, area = R.nested(int(levels))
            probe(f"nested {levels}", local, uv, fixed, area)
        return
    import tmesh_embed as E
    import tmesh_zero as Z
    only = [argv[i + 1] for i, a in enumerate(argv) if a == "--only"]
    for name, index, record in E.records(argv[1], argv[2]):
        if not record.get("tq_dump") or not any(o in name for o in only):
            continue
        g, dump = E.parse(record["tgeom"]), json.loads(record["tq_dump"])
        zero = Z.Zero(g, *Z.embeddings(g, "split"), dump)
        if zero.run():
            continue
        reading, _ = zero.read()
        maps = Z.ZeroMaps(zero, g["unit"])
        maps.repair = False
        maps.run(reading)
        for cell, uv, local, _, _, _, fixed, _ in maps.out:
            w, h = reading[cell][3], reading[cell][4]
            if highest(R.reference_edge(w * h, len(local)), local, uv) > R.LIMIT:
                probe(f"{name.split('/', 1)[-1]}#{index} cell {cell} ({w}x{h})", local, uv, fixed, w * h)


if __name__ == "__main__":
    main(sys.argv)
