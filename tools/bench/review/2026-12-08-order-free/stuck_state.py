#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Quadami contributors
"""What does step Z look at when it gives up on "a strip whose ends are not two points"? (research, TODO 5.7)

    stuck_state.py RUN_DIR SET NAME ORDERS

Lane P, nothing of the pipeline changed. For ORDERS shuffled strip orders (receiver first off, one order each):
where read_strip gives up, print the strip, its line in the layout (layout points numbered as they first
appear), how often the strip's border passes a vertex pinned at each end's layout point and at how many
different vertices, and which strips were handled before it."""
import sys, json, collections, pathlib
HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1])); sys.path.insert(0, str(HERE / "reviewer"))
import tmesh_embed as E
import tmesh_zero as Z
import orders


class Look(orders.Plain):
    def read_strip(self, c, mine):
        try:
            return Z.Zero.read_strip(self, c, mine)
        except Z.Stuck as why:
            w, h = self.size[c]
            line = [self.find(p) for p in (self.sides[c][1] if w == 0 else self.sides[c][0])]
            names = {}
            short = [names.setdefault(p, len(names)) for p in line]
            cyc, halves = self.cycle(mine)
            nodes = self.nodes()
            ends = []
            for point in (line[0], line[-1]):
                found = [cyc[i][0] for i in range(len(cyc)) if self.lat.get(cyc[i][0]) == point]
                ends.append((len(found), len(set(found)), sum(v in nodes for v in found), sum(v in self.critical for v in set(found))))
            self.seen = {"strip": c, "why": str(why), "size": (w, h), "line": short, "ends (passages, vertices, at nodes, critical)": ends,
                         "handled before": list(self.finished)}
            self.stuck_reading = c
            raise


def main(argv):
    run_dir, set_name, only, n = argv[1], argv[2], argv[3], int(argv[4])
    for name, index, rec in E.records(run_dir, set_name):
        if not rec.get("tq_dump") or only not in name:
            continue
        g, dump = E.parse(rec["tgeom"]), json.loads(rec["tq_dump"])
        tally = collections.Counter()
        shown = 0
        for seed in range(n):
            zero = Look(g, *Z.embeddings(g, "split"), dump)
            zero.seed, zero.orders, zero.seen = seed, 1, None
            zero.current = zero.stuck_reading = None
            zero.order_used, zero.finished = [], []
            reason = zero.run()
            if not reason:
                tally["ends"] += 1
                continue
            s = zero.seen or {}
            key = (reason, s.get("strip"), tuple(s.get("line", ())), tuple(s.get("ends (passages, vertices, at nodes, critical)", ())))
            tally[key] += 1
            if shown < 3:
                shown += 1
                print(f"{name}#{index} seed {seed}: {json.dumps(s)}")
        for k, v in tally.most_common():
            print(v, k)


if __name__ == "__main__":
    main(sys.argv)
