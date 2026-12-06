#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Quadami contributors
"""Trials, not rules: is a solve that is stuck today fixable by one change? (research, TODO 5.7)

    trial_fixes.py RUN_DIR SET NAME inner|switch

inner:  after a strip's piece is handed over, a wall that is not held and now has one cell on both of its sides is
        removed (it is no cell border any more).
switch: where the kept side must change at a whole height and a side has no vertex pinned there, one is made, as
        a cut's end is made (Lyon 2019, operator 2: "a new node is inserted by splitting an arc").
The solve is then judged by the author's Z1, Z2 and T1 and by the reviewer's own reader. Nothing is written to
`tmesh_zero.py`; the change is put on one object in memory.
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", ".."))
sys.path.insert(0, os.path.join(HERE, "..", "2026-12-03-step-z-review"))
import tmesh_embed as E   # noqa: E402
import tmesh_zero as Z    # noqa: E402
import a_check            # noqa: E402


def inner(zero):
    hand = zero.hand_over
    zero.trial = 0

    def patched(c, piece, side):
        hand(c, piece, side)
        for i in piece:
            t = zero.tris[i]
            for k in range(3):
                a, b = t[k], t[(k + 1) % 3]
                e, j = frozenset((a, b)), zero.directed.get((b, a))
                if e in zero.wall and not zero.wall[e][1] and j is not None and zero.label[j] == zero.label[i]:
                    zero.remove_wall(e)
                    zero.trial += 1
    zero.hand_over = patched


def switch(zero):
    spots, read_strip, state = zero.spots, zero.read_strip, {}
    zero.trial = 0

    def my_read(c, mine):
        a, d, line = read_strip(c, mine)
        state["line"] = line
        return a, d, line

    def patched(side, h, floor, whole):
        found, pinned = spots(side, h, floor, whole)
        if whole and not pinned:
            v = found[0]
            zero.lat[v] = state["line"][h]
            side.ht[v] = h
            zero.place_on_run(side, v, h)
            zero.trial += 1
            return [v], True
        return found, pinned
    zero.read_strip, zero.spots = my_read, patched


def main(argv):
    run_dir, set_name, wanted, which = argv[1], argv[2], argv[3], argv[4]
    change = {"inner": inner, "switch": switch}[which]
    for name, index, record in E.records(run_dir, set_name):
        if wanted not in name or not record.get("tq_dump"):
            continue
        g, dump = E.parse(record["tgeom"]), json.loads(record["tq_dump"])
        for label, prepare in (("as the rules stand", None), ("with the trial change", change)):
            zero = Z.Zero(g, *Z.embeddings(g, "split"), dump)
            if prepare:
                prepare(zero)
            reason = zero.run()
            line = f"{label}: "
            if reason:
                print(line + f"stuck ({reason})")
                continue
            reading, bad1 = zero.read()
            whole = len(reading) == sum(0 not in s for s in zero.size)
            bad2 = Z.z2(zero, dump, reading) if whole else {"not every cell read": 1}
            maps = Z.ZeroMaps(zero, g["unit"])
            if whole:
                maps.run(reading)
            out = a_check.check(f"{name}#{index}", g, dump, "split", False, prepare)
            out = out[0] if isinstance(out, tuple) else out
            reviewer = {k: v for k, v in out.items() if v and not k.startswith(("info", "heldinfo"))}
            print(line + f"not stuck; places the change acted: {getattr(zero, 'trial', 0)}; Z1 {dict(bad1) or 'holds'}; Z2 {dict(bad2) or 'holds'}; "
                  f"T1 triangles not positive {maps.count['triangles not positive'] if whole else 'no map'}; "
                  f"quads {maps.count['quads'] if whole else '-'} against the quantizer's {record.get('tq_implied_quads')}; reviewer's reader {reviewer or 'HOLDS'}")
        return


if __name__ == "__main__":
    main(sys.argv)
