#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Quadami contributors
"""Intervention: choose a strip's ends by distance along its sides, as Lyon 2019 does (research, TODO 5.7).

    read_by_distance.py solve RUN_DIR SET NAME ORDERS
    read_by_distance.py draws RUN_DIR SET ROWS.jsonl ORDERS     (rows of confirm_stuck.py that store "x")

Lane P: a probe class, nothing of the pipeline changed. Step Z (addendum 12, N4) takes a strip's end to be
the passage of its border through a vertex pinned at the end's layout point. Lyon 2019 section 6.1,
operator 2, places things on a zero patch by their quantized distance to its ends. The two differ when the
strip's own line passes the end's layout point a second time. Here, only where step Z would give up on "a
strip whose ends are not two points", every pair of passages (one at each end's layout point) is tried, and
a pair is taken if it is the only one whose two sides read (read_heights: distances along the sides, checked
against the layout). A second arm also lets a side pass one vertex twice, as a cell glued to itself does
(Brueckler, Campen 2023 section 3.2 allows such cells). Each strip order is run twice, plain and with this, receiver first off, one order each;
ended runs are judged by lines Z1, Z2 and Z4 as tmesh_runs.py does. A third arm changes only the order: the
strips that one fibre crosses twice (found by the reviewer's model from the dump alone) go first."""
import sys, json, collections, pathlib
HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1])); sys.path.insert(0, str(HERE / "reviewer"))
import tmesh_embed as E
import tmesh_zero as Z
import orders, rev


class ByDistance(orders.Plain):
    used = 0
    touching = False      # second arm: a side may pass one vertex twice (a strip glued to itself along a side)

    def read_strip(self, c, mine):
        try:
            return Z.Zero.read_strip(self, c, mine)
        except Z.Stuck as why:
            if str(why) != "a strip whose ends are not two points":
                self.stuck_reading = c
                raise
            w, h = self.size[c]
            line = [self.find(p) for p in (self.sides[c][1] if w == 0 else self.sides[c][0])]
            top = len(line) - 1
            cyc, _ = self.cycle(mine)
            n = len(cyc)
            low = [i for i, (p, _) in enumerate(cyc) if self.lat.get(p) == line[0]]
            high = [i for i, (p, _) in enumerate(cyc) if self.lat.get(p) == line[top]]
            reads = []
            for lo in low:
                for hi in high:
                    if lo == hi:
                        continue
                    up = [cyc[k % n] for k in range(lo, hi + (n if hi < lo else 0))]
                    down = [cyc[k % n] for k in range(hi, lo + (n if lo < hi else 0))]
                    a = Z.Side([e[0] for e in up] + [up[-1][1]], down[0][1], True)
                    d = Z.Side(([e[0] for e in down] + [down[-1][1]])[::-1], up[-1][0], False)
                    try:
                        for side in (a, d):
                            if not self.touching and len(set(side.v)) != len(side.v) - (side.v[0] == side.v[-1]):
                                raise Z.Stuck("a strip side that touches itself")
                            self.read_heights(side, line, top)
                        reads.append((a, d, line))
                    except Z.Stuck:
                        pass
            self.pairs = (len(low), len(high), len(reads))
            if len(reads) != 1:
                self.stuck_reading = c
                raise
            self.used += 1
            return reads[0]


class Touching(ByDistance):
    touching = True


class First(orders.Plain):
    """Third arm, order only: the strips that one fibre crosses twice are handled before all others."""
    first = frozenset()

    def strip_order(self):
        strips = orders.Plain.strip_order(self)
        strips = [c for c in strips if c in self.first] + [c for c in strips if c not in self.first]
        self.order_used = list(strips)
        return strips


def crossed_twice(dump):
    m = rev.Model(dump)
    m.classes(); m.fibres()
    return frozenset(z[1] for u, q, p, e in m.fib for z in q if sum(zz[1] == z[1] for zz in q) > 1)


def run(cls, g, dump, seed, whole, first=frozenset()):
    zero = cls(g, *Z.embeddings(g, "split"), dump)
    zero.first = first
    zero.seed, zero.orders = seed, 1
    zero.current = zero.stuck_reading = None
    zero.order_used, zero.finished = [], []
    reason = zero.run()
    if reason:
        return reason, zero
    reading, bad1 = zero.read()
    bad2 = Z.z2(zero, dump, reading) if whole else collections.Counter()
    z4 = zero.count["walls of length zero left that are not held (Z4)"]
    verdict = "ends, Z1 Z2 Z4 hold" if not bad1 and not bad2 and not z4 else "ends, a line fails: " + str(sorted(set(bad1) | set(bad2)) + (["Z4"] if z4 else []))
    return verdict, zero


def main(argv):
    mode, run_dir, set_name = argv[1], argv[2], argv[3]
    tally = collections.Counter()
    if mode == "solve":
        only, n = argv[4], int(argv[5])
        jobs = [(name, E.parse(rec["tgeom"]), json.loads(rec["tq_dump"])) for name, index, rec in E.records(run_dir, set_name)
                if rec.get("tq_dump") and only in name]
        seeds = range(n)
    else:
        rows = [json.loads(line) for line in open(argv[4])]
        rows = [r for r in rows if "x" in r]
        recs = {(name, index): rec for name, index, rec in E.records(run_dir, set_name)}
        jobs = []
        for r in rows:
            rec = recs[(r["name"], r["index"])]
            dump = json.loads(rec["tq_dump"])
            dump["edges"] = [e[:6] + [r["x"][i]] for i, e in enumerate(dump["edges"])]
            jobs.append((r["name"] + " draw %d" % r["draw"], E.parse(rec["tgeom"]), dump))
        seeds = range(int(argv[5]))
    for name, g, dump in jobs:
        whole = True
        first = crossed_twice(dump)
        tally[("", "strips crossed twice by one fibre: %d" % len(first))] += 1
        for seed in seeds:
            for label, cls in (("plain", orders.Plain), ("by distance", ByDistance), ("and touching", Touching), ("twice first", First)):
                verdict, zero = run(cls, g, dump, seed, whole, first)
                tally[(label, verdict[:70])] += 1
                if label in ("by distance", "and touching"):
                    tally[(label, "runs in which the new reading was used")] += bool(zero.used)
                    if getattr(zero, "pairs", None) and "not two points" in verdict:
                        tally[(label, "still stuck there: passages low, high, pairs that read: " + str(zero.pairs))] += 1
    print(len(jobs), "solve(s) or draw(s),", len(seeds), "orders each")
    for k, v in sorted(tally.items()):
        print(f"  {v:5d}  {k[0]:12s} {k[1]}")


if __name__ == "__main__":
    main(sys.argv)
