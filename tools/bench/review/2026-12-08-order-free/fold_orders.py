#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Quadami contributors
"""Probe: in which orders of its strips is a solve with a fold stuck, and on which strip? (research, TODO 5.7)

    fold_orders.py RUN_DIR SET NAME ORDERS FOLDED_STRIP [OTHER_STRIP ...]

Step Z is run ORDERS times on the one solve, each time with another shuffle of its strips, once (no second
order), with rule V1 and without. Printed: how often it is stuck, on which strip and why, and for the strips
named how their place in the order goes with being stuck. FOLDED_STRIP is the strip the fold's fibre crosses
twice (`classes.py` finds the solve; the strips are read off the dump).
"""
import collections
import json
import os
import random
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
import tmesh_embed as E  # noqa: E402
import tmesh_zero as Z  # noqa: E402


class Shuffled(Z.Zero):
    seed, receiver_first = 0, True

    def strip_order(self):
        strips = [c for c in range(len(self.cells)) if 0 in self.size[c] and self.size[c] != (0, 0)]
        random.Random(self.seed).shuffle(strips)
        self.order_used, self.done, self.reading = strips, [], None
        return strips

    def handle(self, c, waiting=()):
        if not self.receiver_first:
            if c not in self.handled:
                self.handled.add(c)
                self.reading = c
                self.strip(c)
                self.done.append(c)
                self.settle()
            return
        return super().handle(c, waiting)

    def strip(self, c):
        self.reading = c
        out = super().strip(c)
        if self.receiver_first:
            self.done.append(c)
        return out


def main(argv):
    run_dir, set_name, only, orders = argv[1], argv[2], argv[3], int(argv[4])
    folded, others = int(argv[5]), [int(a) for a in argv[6:]]
    for name, index, record in E.records(run_dir, set_name):
        if not record.get("tq_dump") or only not in name:
            continue
        g, dump = E.parse(record["tgeom"]), json.loads(record["tq_dump"])
        for rule in (False, True):
            stuck_on, table = collections.Counter(), collections.Counter()
            for seed in range(orders):
                zero = Shuffled(g, *Z.embeddings(g, "split"), dump)
                zero.seed, zero.receiver_first, zero.orders = seed, rule, 1
                reason = zero.run()
                first = [c for c in zero.done if c in [folded] + others][:1]
                key = ("the folded strip" if first == [folded] else "another strip of the fold" if first else "none of them handled") + " handled first"
                table[key, "stuck" if reason else "ends"] += 1
                if reason:
                    stuck_on[zero.reading, reason] += 1
            print(f"{name}#{index}, {orders} shuffled orders, V1 {'on' if rule else 'off'}:")
            for key in sorted({k for k, _ in table}):
                print(f"    {key}: ends {table[key, 'ends']}, stuck {table[key, 'stuck']}")
            for (c, reason), n in stuck_on.most_common():
                print(f"    stuck {n} times while strip {c} was read or handled: {reason}")


if __name__ == "__main__":
    main(sys.argv)
