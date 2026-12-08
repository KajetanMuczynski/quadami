#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Quadami contributors
# Written by the fresh reviewer of docs/research/tracks/order-free-z.md (2026-12-08), copied unchanged but for
# this header and the import paths. Research probe, not part of the pipeline.
"""fuzz.py RUN_DIR SET N_SOLVES SEED N_DRAWS [--border-only]
New whole numbers on real T-meshes: integer points of A0 (opposite sides equal) drawn by a random linear cost and random
lower bounds (scipy milp). For each draw: my A1 (GF2 homology), A2, A4; classes.py's study(); is the layout a surface.
Looked for: numbers where A0, A1, A2, A4 hold and the layout is no surface, or the two codes disagree."""
import sys, json, collections, random
import numpy as np
from scipy.optimize import milp, LinearConstraint, Bounds
from scipy.sparse import lil_matrix
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[3]))
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[1]))
import tmesh_embed as E, rev, classes

def draw(dump, rng):
    edges, cells = dump["edges"], dump["cells"]
    n = len(edges)
    A = lil_matrix((2 * len(cells), n))
    for c, cell in enumerate(cells):
        for s, sign, row in ((0, 1, 2 * c), (2, -1, 2 * c), (1, 1, 2 * c + 1), (3, -1, 2 * c + 1)):
            for e in cell[s][0]:
                A[row, e] += sign
    p = rng.choice([0.05, 0.15, 0.3, 0.5])
    lb = np.array([1.0 if rng.random() < p else 0.0 for _ in range(n)])
    cost = np.array([rng.expovariate(1.0) + 0.01 for _ in range(n)])
    res = milp(cost, constraints=LinearConstraint(A.tocsr(), 0, 0), integrality=np.ones(n), bounds=Bounds(lb, np.full(n, 40.0)),
               options={"time_limit": 5.0})
    if res.x is None:
        return None
    return [int(round(v)) for v in res.x]

def main(argv):
    run_dir, set_name, n_solves, seed, n_draws = argv[1], argv[2], int(argv[3]), int(argv[4]), int(argv[5])
    recs = [(n, i, r) for n, i, r in E.records(run_dir, set_name) if r.get("tq_dump")]
    rng = random.Random(seed)
    if "--border-only" in argv:
        keep = []
        for n, i, r in recs:
            d = json.loads(r["tq_dump"])
            occ = collections.Counter(e for cell in d["cells"] for s in cell for e in s[0])
            if any(v == 1 for v in occ.values()):
                keep.append((n, i, r))
        recs = keep
    recs = rng.sample(recs, min(n_solves, len(recs)))
    tot = collections.Counter()
    examples = []
    for name, index, rec in recs:
        dump = json.loads(rec["tq_dump"])
        if len(dump["edges"]) > 700:
            tot["solves skipped (more than 700 edges)"] += 1
            continue
        for k in range(n_draws):
            x = draw(dump, rng)
            if x is None:
                tot["draws with no integer point found"] += 1
                continue
            d2 = dict(dump)
            d2["edges"] = [e[:6] + [x[i]] for i, e in enumerate(dump["edges"])]
            m = rev.Model(d2)
            out = collections.Counter()
            out.update(m.classes()); out.update(m.fibres()); out.update(m.layout()); out.update(m.bad)
            th = classes.study(d2)
            mine_ok = not (out["A0: cells whose opposite sides differ"] or out["A1: classes with first homology (GF2)"]
                           or out["A2: closed chains of zero unit quads"] or out["A4: fibres with no end on a cell of non-zero size"])
            probe_ok = not any(v for kk, v in th.items() if ("(A1" in kk or "(A2" in kk or "(A4" in kk) and v) and not th["cells whose opposite sides differ"]
            surface = (out["layout: points where the cells form more than one fan (not a surface)"] == 0 and out["layout chi"] == out["T-mesh chi"]
                       and out["layout: classes on no cell of non-zero size"] == 0 and not any(kk.startswith("layout: unit edges with") and "one side" not in kk and v for kk, v in out.items())
                       and out["layout: paired sides that do not run opposite"] == 0)
            if not m.solid_border:
                tot["draws with NO cell of non-zero size"] += 1
                tot["  of these: assumptions hold by my code (A1 as worded: every closed path is filled)"] += mine_ok
                tot["  of these: assumptions hold by classes.py"] += probe_ok
                continue
            tot["draws"] += 1
            if mine_ok and not surface:
                for kk, v in out.items():
                    if kk.startswith("layout") and v and kk not in ("layout chi", "layout: unit edges with one side (border)"):
                        tot["  no-surface kind: " + kk] += 1
                tot["  no-surface kind: chi differs"] += out["layout chi"] != out["T-mesh chi"]
            tot["draws where A0, A1, A2, A4 hold (mine)"] += mine_ok
            tot["draws where A0, A1, A2, A4 hold (classes.py)"] += probe_ok
            tot["draws where the two codes disagree on 'the assumptions hold'"] += mine_ok != probe_ok
            for a, b in (("A1: classes with first homology (GF2)", "classes that are not trees (A1)"), ("A2: closed chains of zero unit quads", "closed chains of zero unit quads (A2)"),
                         ("A4: fibres with no end on a cell of non-zero size", "fibres with no end on a cell of non-zero size (A4)"),
                         ("folds: fibres that cross one strip twice", "fibres that cross one strip twice (a fold)")):
                tot[f"draws where the counts differ: {a}"] += out[a] != th[b]
                if out[a] != th[b] and len(examples) < 6:
                    examples.append((name, index, k, a, out[a], th[b]))
            tot["draws where A1 fails only in a class of ONE lattice point"] += out["A1 failures in classes of ONE lattice point"] > 0 and out["A1 failures in classes of ONE lattice point"] == out["A1: classes with first homology (GF2)"]
            tot["draws where the assumptions hold (mine) and the layout is NO surface"] += mine_ok and not surface
            tot["draws where the assumptions hold (probe) and the layout is NO surface"] += probe_ok and not surface
            tot["draws where the assumptions fail (mine) and the layout is a surface of the same Euler number"] += (not mine_ok) and surface
            if mine_ok:
                tot["  with assumptions holding: draws with a fold"] += out["folds: fibres that cross one strip twice"] > 0
                tot["  with assumptions holding: draws with cells of size zero both ways"] += out["cells of size zero both ways"] > 0
                tot["  with assumptions holding: deepest fibre >= 3"] += out["deepest fibre"] >= 3
                tot["  with assumptions holding: zero unit quads"] += out["zero unit quads"]
                if not surface and len(examples) < 12:
                    examples.append((name, index, k, "ASSUMPTIONS HOLD, NO SURFACE", {kk: v for kk, v in out.items() if kk.startswith("layout") and v}, x))
    print(set_name, "seed", seed)
    for k in sorted(tot): print("  ", k, tot[k])
    for ex in examples: print("  example:", str(ex)[:600])

if __name__ == "__main__":
    main(sys.argv)
