#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Quadami contributors
# Written by the fresh reviewer of docs/research/tracks/order-free-z.md (2026-12-08), copied unchanged but for
# this header and the import paths. Research probe, not part of the pipeline.
"""fuzz_compare.py RUN_DIR SET N_SOLVES SEED N_DRAWS : every draw (also those with no cell of non-zero size, where closed chains
and failing fibres are common): my A1/A2/A4/fold counts against classes.py's, count by count."""
import sys, json, collections, random
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[3])); sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[1]))
import tmesh_embed as E, rev, classes, fuzz
run_dir, set_name, n_solves, seed, n_draws = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4]), int(sys.argv[5])
recs = [(n, i, r) for n, i, r in E.records(run_dir, set_name) if r.get("tq_dump")]
rng = random.Random(seed); recs = rng.sample(recs, min(n_solves, len(recs)))
tot = collections.Counter()
PAIRS = (("A1: classes with first homology (GF2)", "classes that are not trees (A1)"), ("A2: closed chains of zero unit quads", "closed chains of zero unit quads (A2)"),
         ("A4: fibres with no end on a cell of non-zero size", "fibres with no end on a cell of non-zero size (A4)"), ("folds: fibres that cross one strip twice", "fibres that cross one strip twice (a fold)"),
         ("fibres", "fibres"))
for name, index, rec in recs:
    dump = json.loads(rec["tq_dump"])
    if len(dump["edges"]) > 700: continue
    for k in range(n_draws):
        x = fuzz.draw(dump, rng)
        if x is None: continue
        d2 = dict(dump); d2["edges"] = [e[:6] + [x[i]] for i, e in enumerate(dump["edges"])]
        m = rev.Model(d2); out = collections.Counter(); out.update(m.classes()); out.update(m.fibres())
        th = classes.study(d2)
        tot["draws"] += 1
        for a, b in PAIRS:
            tot[f"draws with {a} > 0 (mine)"] += out[a] > 0
            tot[f"draws where counts differ: {a}"] += out[a] != th[b]
            tot[f"draws where 'is it zero' differs: {a}"] += (out[a] > 0) != (th[b] > 0)
        tot["draws: A1 fails by GF2 homology but the count E-V+1-F is 0 in every class"] += out["A1: classes with first homology (GF2)"] > 0 and th["classes that are not trees (A1)"] == 0
        tot["draws: count nonzero in some class but GF2 homology zero everywhere"] += out["A1: classes with first homology (GF2)"] == 0 and th["classes that are not trees (A1)"] > 0
print(set_name, "seed", seed)
for k in sorted(tot): print("  ", k, tot[k])
