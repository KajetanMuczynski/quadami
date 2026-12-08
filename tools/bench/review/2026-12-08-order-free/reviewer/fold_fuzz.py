#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Quadami contributors
# Written by the fresh reviewer of docs/research/tracks/order-free-z.md (2026-12-08), copied unchanged but for
# this header and the import paths. Research probe, not part of the pipeline.
"""fold_fuzz.py RUN_DIR SET SEED N_EACH ORDERS OUT
A second, independent look at 'a fold is the cause': other whole numbers (random integer points of A0, as fuzz.py draws them)
on real T-meshes of small solves, kept only if A0, A1, A2, A3, A4 hold by my code. N_EACH draws WITH a fold and N_EACH draws
WITHOUT one (but with a fibre through 2+ strips) are run through today's step Z (tmesh_zero, unchanged) in index order and in
ORDERS shuffled orders, V1 off, one order each. The numbers are not the quantizer's: step Z may be stuck for other reasons."""
import sys, json, collections, random
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[3]))
import tmesh_embed as E
import tmesh_zero as Z
import rev, fuzz, orders

def main(argv):
    run_dir, set_name, seed, n_each, n_orders, out = argv[1], argv[2], int(argv[3]), int(argv[4]), int(argv[5]), argv[6]
    rng = random.Random(seed)
    recs = [(n, i, r) for n, i, r in E.records(run_dir, set_name) if r.get("tq_dump") and ("t150" in n or "--any" in argv) and len(json.loads(r["tq_dump"])["edges"]) <= 420]
    rng.shuffle(recs)
    want = {"fold": n_each, "no fold": 0 if "--folds-only" in argv else n_each}
    f = open(out, "a")
    for name, index, rec in recs:
        if not any(want.values()):
            break
        dump = json.loads(rec["tq_dump"])
        g = None
        taken = collections.Counter()
        for k in range(80):
            x = fuzz.draw(dump, rng)
            if x is None:
                continue
            d2 = dict(dump)
            d2["edges"] = [e[:6] + [x[i]] for i, e in enumerate(dump["edges"])]
            m = rev.Model(d2)
            o = collections.Counter()
            o.update(m.classes()); o.update(m.fibres()); o.update(m.bad)
            if not m.solid_border or o["A0: cells whose opposite sides differ"] or o["A1: classes with first homology (GF2)"] or o["A2: closed chains of zero unit quads"] \
                    or o["A4: fibres with no end on a cell of non-zero size"] or o["classes with two or more critical nodes (A3)"]:
                continue
            kind = "fold" if o["folds: fibres that cross one strip twice"] else "no fold" if o["deepest fibre"] >= 2 else None
            if kind is None or not want[kind] or taken[kind] >= 2:
                continue
            want[kind] -= 1
            taken[kind] += 1
            if g is None:
                g = E.parse(rec["tgeom"])
            folded = sorted({z[1] for u, q, p, e in m.fib for z in q if len({zz[1] for zz in q}) < len(q)})
            res = []
            for s in ["index"] + list(range(1, n_orders + 1)):
                if s == "index":
                    cls = type("NoV1", (orders.Plain,), {"strip_order": lambda self: (setattr(self, "order_used", [c for c in range(len(self.cells)) if 0 in self.size[c] and self.size[c] != (0, 0)]), setattr(self, "finished", []), self.order_used)[2]})
                    zero = cls(g, *Z.embeddings(g, "split"), d2)
                    zero.orders = 1; zero.current = zero.stuck_reading = None
                    reason = zero.run()
                else:
                    zero, reason = orders.one(g, d2, s)
                res.append((str(s), reason, zero.stuck_reading, zero.current))
            f.write(json.dumps({"name": name, "index": index, "draw": k, "kind": kind, "folded strips": folded, "strips": o["zero strips"],
                                "point cells": o["cells of size zero both ways"], "runs": res}) + "\n")
            f.flush()

if __name__ == "__main__":
    main(sys.argv)
