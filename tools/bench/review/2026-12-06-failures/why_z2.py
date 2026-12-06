#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Quadami contributors
"""Why line Z2 fails on a solve that the reviewer's reader accepts (research, TODO 5.7).

    why_z2.py RUN_DIR SET NAME [--arm split]

Z2 tests the places that the reading gives each cell's nodes. A cell whose border reads the same after a half
turn (or a quarter turn, if it is square) can be given its places in more than one way, and the reading takes the
first that fits. Here every cell's places are turned in every way that keeps its corners on nodes, and Z2 is run
on every combination. If one combination passes, the cells on the mesh are the layout and the failure is the
reading's choice of turn, not step Z's result.
"""
import itertools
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
        print(f"{name} {arm}: stuck {zero.run()}")
        reading, bad1 = zero.read()
        print(f"  Z1 failures: {dict(bad1)}; cells read: {len(reading)}; Z2 as read: {dict(Z.z2(zero, dump, reading))}")
        options = {}
        for c, (cyc, at, places, w, h) in reading.items():
            around = 2 * (w + h)
            turns = [0, w + h] + ([w, w + h + w] if w == h else [])
            options[c] = [s for s in turns if {(q + s) % around for q in (0, w, w + h, 2 * w + h)} <= {(p + s) % around for p in places}]
            print(f"  cell {c}: {w} x {h}, {len(at)} nodes; turns of its places that keep its corners on nodes: {options[c]}")
        cells = sorted(options)
        passing = []
        for choice in itertools.product(*(options[c] for c in cells)):
            turned = {}
            for c, s in zip(cells, choice):
                cyc, at, places, w, h = reading[c]
                turned[c] = (cyc, at, [(p + s) % (2 * (w + h)) for p in places], w, h)
            bad = Z.z2(zero, dump, turned)
            print(f"    turns {dict(zip(cells, choice))}: Z2 {'holds' if not bad else dict(bad)}")
            if not bad:
                passing.append(choice)
        print(f"  combinations tried: {len(list(itertools.product(*(options[c] for c in cells))))}; passing Z2: {len(passing)}")
        return


if __name__ == "__main__":
    main(sys.argv)
