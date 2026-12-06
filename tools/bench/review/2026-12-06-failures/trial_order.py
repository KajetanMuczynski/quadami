#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Quadami contributors
"""Trial, not a rule: does a stuck solve pass when its zero cells are handled in another order? (research, TODO 5.7)

    trial_order.py RUN_DIR SET NAME [--orders N] [--watch CELL,CELL,...]

Step Z handles zero cells by index. Here the same solve is run with them in reverse order and in N random
orders (seeds 1..N), and each run is judged by the author's Z1, Z2 and T1 and by the reviewer's own reader. If
some order passes, the failure belongs to the order of handling and not to the numbers. With --watch, the
verdicts are also counted by the order in which the watched zero cells are handled. With --arcs-first the solve
is run once, by index, with the stretches of length zero contracted before the zero cells are handled, which is
the order of Lyon 2019 (a zero patch is collapsed after its zero arcs).
"""
import collections
import json
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", ".."))
sys.path.insert(0, os.path.join(HERE, "..", "2026-12-03-step-z-review"))
import tmesh_embed as E   # noqa: E402
import tmesh_zero as Z    # noqa: E402
import a_check            # noqa: E402


def contract_to_point(zero, stretch):
    """Step Z's contraction, and then the stretch's walls take the T-mesh edge of the wall that took the stretch
    over, so that no wall of length zero is left where the paper has a point. The node the wall now reaches gets
    the place the moved node had on that edge."""
    walls = [frozenset(e) for e in zip(stretch[:-1], stretch[1:])]
    ends = (stretch[0], stretch[-1])
    zero.contract(stretch)
    for a, b in (ends, ends[::-1]):
        if zero.wdeg[a] != 2 or a in zero.critical:
            continue
        mine = [e for e in zero.wall if a in e]
        taker = [e for e in mine if e not in walls]
        if len(taker) != 1 or zero.is_zero(taker[0]):
            continue
        kind = zero.wall[taker[0]][0]
        for e in walls:
            if e in zero.wall:
                zero.wall[e][0] = kind
        if (a, kind) in zero.off:
            zero.off[(b, kind)] = zero.off[(a, kind)]
        zero.count["trial: stretches whose walls took over a positive edge"] += 1
        return
    zero.count["trial: stretches left with walls of length zero"] += 1


def ordered(order, arcs_first=False):
    def prepare(zero):
        def run():
            try:
                if arcs_first:      # the paper's order: zero arcs are collapsed before zero cells
                    for _ in range(len(zero.wall) + 1):
                        stretch = zero.zero_stretch()
                        if stretch is None:
                            break
                        contract_to_point(zero, stretch)
                        zero.count["trial: zero stretches contracted before the zero cells"] += 1
                for c in order:
                    if 0 in zero.size[c]:
                        zero.strip(c)
                for _ in range(len(zero.wall) + 1):
                    stretch = zero.zero_stretch()
                    if stretch is None:
                        return None
                    zero.contract(stretch)
                raise Z.Stuck("zero stretches that do not end")
            except Z.Stuck as reason:
                return str(reason)
        zero.run = run
    return prepare


def main(argv):
    run_dir, set_name, wanted = argv[1], argv[2], argv[3]
    count = int(argv[argv.index("--orders") + 1]) if "--orders" in argv else 20
    watch = [int(x) for x in argv[argv.index("--watch") + 1].split(",")] if "--watch" in argv else []
    by_watch = collections.Counter()
    for name, index, record in E.records(run_dir, set_name):
        if wanted not in name or not record.get("tq_dump"):
            continue
        g, dump = E.parse(record["tgeom"]), json.loads(record["tq_dump"])
        cells = list(range(len(dump["cells"])))
        orders = [("by index", cells), ("reverse", cells[::-1])]
        if "--arcs-first" in argv:
            orders = [("by index, zero arcs first", cells)]
            count = 0
        for seed in range(1, count + 1):
            shuffled = cells[:]
            random.Random(seed).shuffle(shuffled)
            orders.append((f"random {seed}", shuffled))
        table = collections.Counter()
        for label, order in orders:
            prepare = ordered(order, "--arcs-first" in argv)
            zero = Z.Zero(g, *Z.embeddings(g, "split"), dump)
            prepare(zero)
            reason = zero.run()
            if reason:
                verdict = "stuck: " + reason
            else:
                reading, bad1 = zero.read()
                whole = len(reading) == sum(0 not in s for s in zero.size)
                bad2 = Z.z2(zero, dump, reading) if whole else {"not every cell read": 1}
                maps = Z.ZeroMaps(zero, g["unit"])
                if whole:
                    maps.run(reading)
                out = a_check.check(f"{name}#{index}", g, dump, "split", False, prepare)
                out = out[0] if isinstance(out, tuple) else out
                reviewer = {k: v for k, v in out.items() if v and not k.startswith(("info", "heldinfo"))}
                fine = not bad1 and not bad2 and whole and maps.count["triangles not positive"] == 0 and not reviewer
                verdict = "passes Z1, Z2, T1 and the reviewer's reader" if fine else \
                    f"fails: Z1 {dict(bad1)}, Z2 {dict(bad2)}, not positive {maps.count['triangles not positive']}, reviewer {reviewer}"
            table[verdict] += 1
            if watch:
                seen = " ".join(str(c) for c in order if c in watch)
                by_watch[(seen, "passes" if verdict.startswith("passes") else "stuck" if verdict.startswith("stuck") else "fails")] += 1
            if label in ("by index", "reverse", "by index, zero arcs first"):
                print(f"  {label}: {verdict}")
        print(f"{name}: {len(orders)} orders")
        for verdict, n in table.most_common():
            print(f"  {n:3d}  {verdict}")
        for (seen, verdict), n in sorted(by_watch.items()):
            print(f"  watched cells handled in the order {seen}: {verdict} {n}")
        return


if __name__ == "__main__":
    main(sys.argv)
