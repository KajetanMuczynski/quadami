#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Quadami contributors
# Written by the fresh reviewer of docs/research/tracks/order-free-z.md (2026-12-08), copied unchanged but for
# this header and the import paths. Research probe, not part of the pipeline.
"""orders.py RUN_DIR SET mode ...
   fold NAME N           : N shuffled orders (seeds 0..N-1, the same shuffles as fold_orders.py), V1 off, one order each;
                           my own attribution (the cell passed to read_strip when it raised); search for the exact rule
   others N SEED K OUT   : N solves of the set chosen by SEED among those with a fibre through 2+ strips and NO fold,
                           K shuffled orders each (seeds 1..K), V1 off; one json line per run appended to OUT (resumable)
"""
import sys, json, collections, random, itertools, time, os
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[3]))
import tmesh_embed as E
import tmesh_zero as Z
import rev


class Plain(Z.Zero):
    seed = 0

    def strip_order(self):
        strips = [c for c in range(len(self.cells)) if 0 in self.size[c] and self.size[c] != (0, 0)]
        random.Random(self.seed).shuffle(strips)
        self.order_used, self.finished, self.current, self.stuck_reading = list(strips), [], None, None
        return strips

    def handle(self, c, waiting=()):          # V1 off: no receiver first
        if c in self.handled:
            return
        self.handled.add(c)
        self.current = c
        self.strip(c)
        self.finished.append(c)
        self.settle()

    def read_strip(self, c, mine):
        try:
            return super().read_strip(c, mine)
        except Z.Stuck:
            self.stuck_reading = c
            raise


def one(g, dump, seed):
    zero = Plain(g, *Z.embeddings(g, "split"), dump)
    zero.seed, zero.orders = seed, 1
    zero.current = zero.stuck_reading = None
    zero.order_used, zero.finished = [], []
    reason = zero.run()
    return zero, reason


def main(argv):
    run_dir, set_name, mode = argv[1], argv[2], argv[3]
    if mode == "fold":
        only, n = argv[4], int(argv[5])
        for name, index, rec in E.records(run_dir, set_name):
            if not rec.get("tq_dump") or only not in name:
                continue
            g, dump = E.parse(rec["tgeom"]), json.loads(rec["tq_dump"])
            m = rev.Model(dump); m.classes(); m.fibres()
            for units, quads, p, q in m.fib:
                if len({z[1] for z in quads}) < len(quads):
                    print("the fold's fibre (my model):", units, quads, p, q)
            rows = []
            for seed in range(n):
                zero, reason = one(g, dump, seed)
                rows.append((zero.order_used, zero.finished, reason, zero.stuck_reading, zero.current))
            stuck = [r for r in rows if r[2]]
            print(f"{name}#{index}: {n} orders, V1 off: stuck {len(stuck)}")
            print("  stuck by (strip given to read_strip when it raised, strip being handled, reason):",
                  collections.Counter((r[3], r[4], r[2]) for r in stuck).most_common())
            strips = rows[0][0]
            pos = [{c: i for i, c in enumerate(r[0])} for r in rows]
            y = [bool(r[2]) for r in rows]
            exact = [(a, b) for a in strips for b in strips if a != b and all((p[a] < p[b]) == s for p, s in zip(pos, y))]
            print("  single rules 'stuck exactly when strip a comes before strip b':", exact)
            for a, b in ((33, 54), (34, 54), (54, 33), (54, 34)):
                t = collections.Counter(((p[a] < p[b]), s) for p, s in zip(pos, y))
                print(f"  {a} before {b}: stuck {t[True, True]} ends {t[True, False]};  {b} before {a}: stuck {t[False, True]} ends {t[False, False]}")
            t = collections.Counter(((p[33] < p[54]) and (p[34] < p[54]), s) for p, s in zip(pos, y))
            print("  33 AND 34 both before 54:", dict(t))
            # best two-pair conjunctions
            pairs = [(a, b) for a in strips for b in strips if a != b]
            good = [pp for pp in pairs if all((p[pp[0]] < p[pp[1]]) for p, s in zip(pos, y) if s)]   # necessary for stuck
            print("  pairs 'a before b' that hold in EVERY stuck order:", good)
            conj = [(p1, p2) for p1, p2 in itertools.combinations(good, 2)
                    if all(((p[p1[0]] < p[p1[1]]) and (p[p2[0]] < p[p2[1]])) == s for p, s in zip(pos, y))]
            print("  conjunctions of two such pairs that are exactly 'stuck':", conj)
    else:
        n, seed, k, out = int(argv[4]), int(argv[5]), int(argv[6]), argv[7]
        cands = []
        recs = {}
        for name, index, rec in E.records(run_dir, set_name):
            if not rec.get("tq_dump"):
                continue
            m = rev.Model(json.loads(rec["tq_dump"])); m.classes(); f = m.fibres()
            if f["deepest fibre"] >= 2 and f["folds: fibres that cross one strip twice"] == 0:
                cands.append((name, index))
        print(len(cands), "solves of", set_name, "with a fibre through 2+ strips and no fold")
        chosen = set(random.Random(seed).sample(cands, min(n, len(cands))))
        done = set()
        if os.path.exists(out):
            for line in open(out):
                r = json.loads(line); done.add((r["name"], r["index"], r["seed"]))
        for name, index, rec in E.records(run_dir, set_name):
            if (name, index) not in chosen:
                continue
            g, dump = E.parse(rec["tgeom"]), json.loads(rec["tq_dump"])
            for s in range(1, k + 1):
                if (name, index, s) in done:
                    continue
                t = time.time()
                zero, reason = one(g, dump, s)
                with open(out, "a") as f:
                    f.write(json.dumps({"name": name, "index": index, "seed": s, "reason": reason, "reading": zero.stuck_reading,
                                        "current": zero.current, "strips": len(zero.order_used), "s": round(time.time() - t, 1)}) + "\n")


if __name__ == "__main__":
    main(sys.argv)
