#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Quadami contributors
# Written by the fresh reviewer of docs/research/tracks/order-free-z.md (2026-12-08), copied unchanged but for
# this header and the import paths. Research probe, not part of the pipeline.
"""check_regions.py RUN_DIR SET RULE : second route for 'D_P after Z'3 is no disc'.
On a sphere an open connected region is a disc exactly when its complement is connected. For every ellipsoid solve and
every cell of non-zero size: the number of pieces of the complement of D_P (other faces, walls, vertices not inside D_P,
joined where they touch), against the Euler number my model gives (expected: pieces = 2 - chi)."""
import sys, json, collections
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[3]))
import tmesh_embed as E, rev
run_dir, set_name, rule = sys.argv[1:4]
tot = collections.Counter()
for name, index, rec in E.records(run_dir, set_name):
    if not rec.get("tq_dump") or "torus" in name: continue
    dump = json.loads(rec["tq_dump"]); m = rev.Model(dump); m.classes(); m.fibres(); lay = m.layout()
    if lay["T-mesh chi"] != 2: tot["solves skipped (not a sphere)"] += 1; continue
    bad, target, kept = m.regions(rule)
    onf = {u for units, _, _, _ in m.fib for u in units}
    def tg(f): return f if f[0] == "P" else target.get(f, f)
    faces = set(f for fs in m.sides_of.values() for f in fs)
    tot["solves"] += 1
    face_keys = collections.defaultdict(list)
    for key, fs in m.sides_of.items():
        for f in fs: face_keys[f].append(key)
    for c in m.solid_border:
        P = ("P", c)
        def is_open(key):
            fs = m.sides_of[key]
            return len(fs) == 2 and tg(fs[0]) == P and tg(fs[1]) == P and not (key[0] == "u" and (key in kept or key not in onf))
        uf = rev.UF()
        opens = {k for k in m.sides_of if is_open(k)}
        at = collections.defaultdict(list)
        for key, (a, b) in m.ends_of.items():
            at[a].append(key); at[b].append(key)
        inner = {p for p, ks in at.items() if all(k in opens for k in ks)}
        items = set()
        for key, (a, b) in m.ends_of.items():
            if key in opens: continue
            items.add(("k", key))
            for p in (a, b):
                uf.join(("k", key), ("v", p)); items.add(("v", p))
        for f in faces:
            if tg(f) == P: continue
            items.add(("f", f))
            for key in face_keys[f]:
                uf.join(("f", f), ("k", key))      # a face of the complement touches all of its border (none of it is open in D_P)
        for p in m.points:
            if p not in inner: items.add(("v", p))
        pieces = len({uf.find(i) for i in items})
        chi = bad.get(c, 1)
        tot["cells checked"] += 1
        tot[f"chi {chi}, complement in {pieces} piece(s)"] += 1
        tot["cells where pieces != 2 - chi"] += pieces != 2 - chi
print(set_name, rule)
for k in sorted(tot): print("  ", k, tot[k])
