#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Quadami contributors
"""Does line Z1/Z2 of step Z notice a wrong result? The author's own damages (not a review).

    damage.py RUN_DIR SET [--limit N]

Each damage makes step Z wrong in one way on every solve; a damage is caught if the solve is stuck or
Z1's reading or Z2 fails. "undamaged" must pass apart from Z1's held clause.
"""
import collections
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
import tmesh_embed as E
import tmesh_zero as Z

HELD = {"held walls removed", "held walls' length changed"}


def verdict(zero, dump, reason, turn=None, numbers=None, swap=False):
    if reason:
        return "stuck: " + reason
    if swap:
        cells = [c for c, s in enumerate(zero.size) if 0 not in s][:2]
        zero.label = [cells[1] if x == cells[0] else cells[0] if x == cells[1] else x for x in zero.label]
    reading, bad1 = zero.read()
    bad1 = {k: v for k, v in bad1.items() if k not in HELD}
    if bad1:
        return "Z1: " + ", ".join(sorted(bad1))
    if turn:
        c = sorted(reading)[len(reading) // 2]
        cyc, at, places, w, h = reading[c]
        reading[c] = (cyc, at, [(p + 1) % (2 * (w + h)) for p in places], w, h)
    if numbers:
        zero.x = numbers
    bad2 = Z.z2(zero, dump, reading)
    return "Z2: " + ", ".join(sorted(bad2)) if bad2 else "passes"


def run_until(zero, left):
    """The number of zero stretches step Z contracts on this solve, or the reason it is stuck.
    Changed with addendum 12 (2026-12-07): the stretches are now contracted between the other steps, so they
    are counted inside the run itself instead of in a copy of the old order."""
    contract, done = zero.contract, [0]

    def counting(stretch):
        done[0] += 1
        contract(stretch)
    zero.contract = counting
    reason = zero.run()
    return reason if reason else done[0]


def main(argv):
    run_dir, set_name = argv[1], argv[2]
    limit = int(argv[argv.index("--limit") + 1]) if "--limit" in argv else 3
    table = collections.defaultdict(collections.Counter)
    solves = 0
    for name, index, record in E.records(run_dir, set_name):
        if not record.get("tq_dump") or solves >= limit:
            continue
        solves += 1
        g, dump = E.parse(record["tgeom"]), json.loads(record["tq_dump"])
        def build():
            zero = Z.Zero(g, *Z.embeddings(g, "split"), dump)
            zero.orders = 1     # addendum 14, V2: a second order would start from a state without the damage
            return zero

        zero = build()
        table["undamaged"][verdict(zero, dump, zero.run())] += 1

        zero = build()
        total = run_until(zero, 0)
        if isinstance(total, int) and total:
            zero = build()
            contract, done = zero.contract, [0]

            def some(stretch, contract=contract, done=done, total=total):
                done[0] += 1
                if done[0] == total:
                    raise Z.Stuck("stop")
                contract(stretch)
            zero.contract = some
            reason = zero.run()
            table["the last zero stretch not contracted"][verdict(zero, dump, None if reason == "stop" else reason)] += 1

        zero = build()
        table["checked against the numbers of stage I"][verdict(zero, dump, zero.run(), numbers=[e[5] for e in dump["edges"]])] += 1

        zero = build()
        table["one cell's places turned by one unit"][verdict(zero, dump, zero.run(), turn=True)] += 1

        zero = build()
        reason = zero.run()
        if reason or sum(0 not in s for s in zero.size) >= 2:
            table["two cells' names exchanged"][verdict(zero, dump, reason, swap=True)] += 1
        else:
            table["(fewer than two cells to exchange)"][verdict(zero, dump, reason)] += 1

        zero = build()
        spots, used = zero.spots, [0]

        for pinned_only in (True, False):
            zero = build()
            spots, used = zero.spots, [0]

            def high(side, h, floor, whole, spots=spots, used=used, pinned_only=pinned_only):
                # pinned_only: the cut is sent to a node of the next height. Otherwise the first cut is
                # sent to "the next height" whatever is there, which is no damage if the side has no
                # pin at either height (the vertex found lies in the stretch that spans both).
                there = any(q == h + 1 for q in side.ht.values())
                if whole and not used[0] and h + 1 < max(side.ht.values()) and (there or not pinned_only):
                    used[0] = 1
                    return spots(side, h + 1, floor, whole)
                return spots(side, h, floor, whole)
            zero.spots = high
            reason = zero.run()
            label = "one cut ends at a node one unit too high" if pinned_only else "one cut sent one unit too high, node or not"
            table[label if used[0] else "(no cut to damage)"][verdict(zero, dump, reason)] += 1

        zero = build()
        hand, used2 = zero.hand_over, [0]

        def wrong(c, piece, side, hand=hand, used2=used2, zero=zero):
            used2[0] += 1
            if used2[0] == 3:
                # the third piece keeps its walls and goes to an arbitrary other cell
                target = next(x for x in zero.label if x is not None and x != c)
                for i in piece:
                    zero.label[i] = target
                return
            hand(c, piece, side)
        zero.hand_over = wrong
        reason = zero.run()
        # Added with the research gate (2026-12-06): a damage that was never applied is not counted as "passes".
        label = "one piece of a strip given to a far cell, its walls kept" if used2[0] >= 3 else "(fewer than three strip pieces to damage)"
        table[label][verdict(zero, dump, reason)] += 1

        zero = build()
        carry, used3 = zero.carry, [0]

        def lazy(a, first, b, last, walls, left, carry=carry, used3=used3, zero=zero):
            if walls and not used3[0]:
                before = list(zero.label)
                carry(a, first, b, last, walls, left)
                if zero.label[:len(before)] != before:   # only a carry that moves triangles can be damaged
                    used3[0] = 1
                    zero.label[:len(before)] = before    # the triangles between do not change cell
                return
            carry(a, first, b, last, walls, left)
        zero.carry = lazy
        reason = zero.run()
        label = "one carried wall whose triangles keep their cell" if used3[0] else "(no carried wall that moves triangles)"
        table[label][verdict(zero, dump, reason)] += 1

        zero = build()
        reason = zero.run()
        forgotten = False
        if not reason:
            for e in sorted(zero.wall, key=sorted):
                p, q = tuple(e)
                i, j = zero.directed.get((p, q)), zero.directed.get((q, p))
                if i is not None and j is not None and zero.label[i] != zero.label[j] and not zero.wall[e][1]:
                    zero.remove_wall(e)
                    forgotten = True
                    break
        label = "one wall between two cells forgotten" if forgotten or reason else "(no wall between two cells that is not held)"
        table[label][verdict(zero, dump, reason)] += 1

        zero = build()
        reason = zero.run()
        nodes, b = [], None
        if not reason:
            # a T-joint slid along its bar: the pin of one node with three walls exchanged with a neighbour node's
            nodes = sorted(v for v in zero.nodes() if zero.wdeg[v] == 3 and v in zero.lat)
            others = sorted(v for v in zero.nodes() if v in zero.lat)
            b = next((v for v in others if nodes and zero.lat[v] != zero.lat[nodes[len(nodes) // 2]]), None)
            if b is not None:
                a = nodes[len(nodes) // 2]
                zero.lat[a], zero.lat[b] = zero.lat[b], zero.lat[a]
        label = "the pins of two nodes exchanged" if reason or (nodes and b is not None) else "(no node with three walls and another pin to exchange)"
        table[label][verdict(zero, dump, reason)] += 1
    print(f"{run_dir}/{set_name}: {solves} solves")
    for damage, results in table.items():
        caught = sum(n for r, n in results.items() if r != "passes")
        print(f"  {damage}: caught on {caught} of {sum(results.values())}   {dict(results)}")


if __name__ == "__main__":
    main(sys.argv)
