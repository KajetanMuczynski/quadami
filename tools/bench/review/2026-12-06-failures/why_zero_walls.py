#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Quadami contributors
"""Are the thin map triangles where step Z leaves a wall of layout length zero with length on the surface? (research, TODO 5.7)

    why_zero_walls.py RUN_DIR SET [NAMES] [--arm split] [--runs]

Lyon 2019, section 6.1, ends with every arc of quantized length zero embedded onto a point. Our step Z can
leave such a wall with length on the surface: a cut or switch (kind -1) or a wall of a T-mesh edge of length
zero whose two ends are no nodes, so that no contraction sees it. The map then spreads the border vertices of a
stretch between two nodes in proportion to surface distance, the zero wall included.

For every mapped cell the script counts the walls of layout length zero on its border (held ones apart, since
those are kept on purpose) and says whether the cell fails line T1f, and prints the two-by-two table.
"""
import collections
import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", ".."))
import tmesh_embed as E   # noqa: E402
import tmesh_floor as F   # noqa: E402
import tmesh_zero as Z    # noqa: E402
import why_thin as W      # noqa: E402


def main(argv):
    run_dir, set_name = argv[1], argv[2]
    wanted = argv[3].split(",") if len(argv) > 3 and not argv[3].startswith("--") else [""]
    arm = argv[argv.index("--arm") + 1] if "--arm" in argv else "split"
    table, total = collections.Counter(), collections.Counter()
    for name, index, record in E.records(run_dir, set_name):
        if not any(x in name for x in wanted) or not record.get("tq_dump"):
            continue
        g, dump = E.parse(record["tgeom"]), json.loads(record["tq_dump"])
        zero = Z.Zero(g, *Z.embeddings(g, arm), dump)
        if zero.run():
            continue
        reading, _ = zero.read()
        if len(reading) != sum(0 not in s for s in zero.size):
            continue
        maps = Z.ZeroMaps(zero, g["unit"])
        maps.run(reading)
        scale = W.scale_of(maps)
        mean = sum(zero.length(*e) for e in zero.wall) / max(1, len(zero.wall))
        total["solves with a map"] += 1
        fails = False
        for cell, uv, local, reference, vertex_of, place3, fixed, on_side in maps.out:
            e = W.energies(local, place3, uv, scale)
            thin = sum(1 for x in e if x is not None and (x == math.inf or x > F.LIMIT))
            cyc = reading[cell][0]
            free = [(p, q) for p, q in cyc if zero.is_zero(frozenset((p, q))) and not zero.wall[frozenset((p, q))][1]]
            held = [(p, q) for p, q in cyc if zero.is_zero(frozenset((p, q))) and zero.wall[frozenset((p, q))][1]]
            length = sum(zero.length(p, q) for p, q in free)
            cuts = sum(1 for p, q in free if zero.wall[frozenset((p, q))][0] < 0)
            table[("fails T1f" if thin else "passes T1f", "zero walls on its border" if free else "none")] += 1
            total["cells mapped"] += 1
            total["free zero walls on cell borders (each counted from both cells)"] += len(free)
            total["  of them cuts or switches (kind -1)"] += cuts
            total["held zero walls on cell borders"] += len(held)
            fails |= bool(thin)
            if thin or "--runs" in argv and free:
                print(f"{name}#{index} cell {cell} {zero.size[cell]}: {thin} thin triangles; free zero walls on its border {len(free)} "
                      f"({cuts} of kind -1), their surface length {length / mean:.2f} mean wall lengths; held zero walls {len(held)}; "
                      f"switches in this solve {zero.count['switches of the kept side']}", flush=True)
        total["solves that fail T1f"] += fails
    print(f"\n{set_name}, arm {arm}")
    for k, v in total.items():
        print(f"  {k}: {v}")
    for k in sorted(table):
        print(f"  cells that {k[0]}, {k[1]}: {table[k]}")


if __name__ == "__main__":
    main(sys.argv)
