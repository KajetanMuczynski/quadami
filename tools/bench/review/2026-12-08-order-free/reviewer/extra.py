#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Quadami contributors
# Written by the fresh reviewer of docs/research/tracks/order-free-z.md (2026-12-08), copied unchanged but for
# this header and the import paths. Research probe, not part of the pipeline.
"""extra.py RUN_DIR SET : per set, with my model,
 - unit edges whose two ends are one class (a loop in the layout; L5 says each unit edge at a point is crossed once)
 - after Z'3 (kept wall by rule): classes whose walls fall into two or more pieces that only an UNCUT rung joins
   (Z'2 cuts a rung only where targets differ; L4 takes the class with all its rungs as one connected piece of the mesh)
 - cells of non-zero size with one node at two corners / whose border meets one class at two places (the wrap-round case)
"""
import sys, json, collections
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[3]))
import tmesh_embed as E, rev
run_dir, set_name = sys.argv[1], sys.argv[2]
tot = collections.Counter()
for name, index, rec in E.records(run_dir, set_name):
    if not rec.get("tq_dump"): continue
    dump = json.loads(rec["tq_dump"]); m = rev.Model(dump); m.classes(); m.fibres(); m.layout()
    tot["solves"] += 1
    loops = sum(1 for k, (a, b) in m.ends_of.items() if k[0] == "u" and m.cls[a] == m.cls[b])
    tot["unit edges whose two ends are one class"] += loops
    tot["solves with such a unit edge"] += loops > 0
    wrap = 0
    for c, border in m.solid_border.items():
        ks = [m.cls[a] for k, a, b in border if k[0] == "u"]
        wrap += len(set(ks)) < len(ks)
    tot["cells of non-zero size whose border passes one layout point twice or more"] += wrap
    tot["solves with such a cell"] += wrap > 0
    for rule in ("C", "low"):
        bad, target, kept = m.regions(rule)
        onf = {u for units, _, _, _ in m.fib for u in units}
        def tg(f): return f if f[0] == "P" else target.get(f)
        def is_open(key):
            fs = m.sides_of[key]
            if len(fs) != 2: return False
            a, b = tg(fs[0]), tg(fs[1])
            if a is None or a != b: return False
            return not (key[0] == "u" and (key in kept or key not in onf))
        # pieces of each class in the mesh after Z'2: lattice points joined by zero edges (always paths of the mesh) and CUT rungs
        g = rev.UF()
        for p in m.points: g.find(p)
        for key, (a, b) in m.ends_of.items():
            if key[0] == "z" or (key[0] == "r" and not is_open(key)):
                g.join(a, b)
        walled = collections.defaultdict(set)      # class -> pieces that a wall touches
        for key, (a, b) in m.ends_of.items():
            if not is_open(key):
                for p in (a, b):
                    walled[m.cls[p]].add(g.find(p))
        n = sum(len(v) > 1 for v in walled.values())
        tot[f"rule {rule}: classes whose walls after Z'3 are in 2+ pieces joined only by uncut rungs"] += n
        tot[f"rule {rule}: solves with such a class"] += n > 0
print(set_name)
for k in sorted(tot): print("  ", k, tot[k])
