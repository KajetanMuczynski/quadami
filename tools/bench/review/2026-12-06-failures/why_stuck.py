#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Quadami contributors
"""What a strip looks like at the moment step Z is stuck on it (research, TODO 5.7).

    why_stuck.py RUN_DIR SET NAME [--arm split]

Prints, for the strip step Z stops at: its size, the numbers of its four sides' T-mesh edges, its corner nodes,
the runs of zero walls on its border with the T-mesh edges in each, and, if the sides could be read, each side's
pinned heights and held units. Nothing is changed.
"""
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
import tmesh_embed as E   # noqa: E402
import tmesh_zero as Z    # noqa: E402


def main(argv):
    run_dir, set_name, wanted = argv[1], argv[2], argv[3]
    arm = argv[argv.index("--arm") + 1] if "--arm" in argv else "split"
    for name, index, record in E.records(run_dir, set_name):
        if wanted not in name or not record.get("tq_dump"):
            continue
        g, dump = E.parse(record["tgeom"]), json.loads(record["tq_dump"])
        zero = Z.Zero(g, *Z.embeddings(g, arm), dump)
        last, sides = [], []
        strip, held = zero.strip, zero.held_units

        def my_strip(c):
            last.append(c)
            del sides[:]
            return strip(c)

        def my_held(side, top):
            units, nodes = held(side, top)
            sides.append(("up" if side.up else "down", "vertices", len(side.v), "pinned heights", sorted(set(side.ht.values())),
                          "held units", sorted(units), "critical at", sorted(nodes)))
            return units, nodes

        zero.strip, zero.held_units = my_strip, my_held
        print(f"{name} {arm}: stuck: {zero.run()}")
        c = last[-1]
        w, h = zero.size[c]
        x = zero.x
        print(f"  strip: cell {c}, size {w} x {h}, {len(zero.members(c))} triangles, strips handled before it: {len(last) - 1}")
        print(f"  its four sides, T-mesh edges (number): {[[(e, x[e]) for e in zero.cells[c][s][0]] for s in range(4)]}")
        print(f"  its four sides start at nodes: {[zero.cells[c][s][1][0] for s in range(4)]}")
        cyc, _ = zero.cycle(zero.members(c))
        z = [zero.is_zero(frozenset(e)) for e in cyc]
        n = len(cyc)
        runs = []
        for i in range(n):
            if z[i] and not z[i - 1]:
                j = i
                while z[(j + 1) % n] and j - i < n:
                    j += 1
                runs.append(sorted({zero.wall[frozenset(cyc[k % n])][0] for k in range(i, j + 1)}))
        print(f"  border: {n} walls, {sum(z)} of length zero in {len(runs)} runs; T-mesh edges in each run (-1 is a cut): {runs}")
        for row in sides:
            print("  side:", row)
        return


if __name__ == "__main__":
    main(sys.argv)
