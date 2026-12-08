#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Quadami contributors
"""separation_check.py (exp/separation-checks b65a70d4, imported unchanged) crossed with step Z's Z1, the extractor
(X1) and the slice's folded quads (X2), solve by solve.

    separation_cross.py SEPARATION_CHECK_PY RUN_DIR SET RUNS.jsonl SLICE.jsonl

RUNS.jsonl: tmesh_runs.py run; SLICE.jsonl: tmesh_slice.py run, both on RUN_DIR SET. Per flag (each key of
separation_check.flags, and "any SEP", "any PINCH"): solves flagged; of them Z1 fails, X1 fails, solves with a
folded quad and folded quads summed; and the same for the solves not flagged.
"""
import collections
import importlib.util
import json
import os
import sys


def main(argv):
    sys.path.insert(0, os.path.dirname(os.path.abspath(argv[1])))
    spec = importlib.util.spec_from_file_location("separation_check_under_test", argv[1])
    sc = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(sc)
    import tmesh_embed as E
    run_dir, set_name = argv[2], argv[3]
    runs = {json.loads(l)["solve"]: json.loads(l) for l in open(argv[4])}
    sl = {json.loads(l)["solve"]: json.loads(l) for l in open(argv[5])}
    per = []
    for name, index, record in E.records(run_dir, set_name):
        if not record.get("tq_dump"):
            continue
        key = f"{name}#{index}"
        out, _ = sc.study(json.loads(record["tq_dump"]))
        f = set(sc.flags(out))
        if any(out[k] for k in sc.SEP_KEYS):
            f.add("any SEP")
        if any(out[k] for k in sc.PINCH_KEYS):
            f.add("any PINCH")
        r, s = runs[key], sl[key]
        z1 = bool(r["stuck"]) or bool(r["z1"])
        x1 = "s1t" not in s or any(s.get("x1", {"no X1": 1}).values())
        per.append((key, f, z1, x1, s.get("folded") or 0))
    keys = sorted({k for _, f, _, _, _ in per for k in f})
    print(f"{set_name}: {len(per)} solves; Z1 fails {sum(p[2] for p in per)}, X1 fails {sum(p[3] for p in per)}, "
          f"solves with a folded quad {sum(1 for p in per if p[4])}, folded {sum(p[4] for p in per)}")
    print("  flag | solves | Z1 fails | X1 fails | with folds | folded || not flagged: solves | Z1 fails | X1 fails | with folds | folded")
    for k in keys:
        a = [p for p in per if k in p[1]]
        b = [p for p in per if k not in p[1]]
        c = lambda g: f"{len(g)} | {sum(p[2] for p in g)} | {sum(p[3] for p in g)} | {sum(1 for p in g if p[4])} | {sum(p[4] for p in g)}"
        print(f"  {k} | {c(a)} || {c(b)}")
    for key, f, z1, x1, folded in per:
        if f or z1 or x1:
            print(f"    {key}: {sorted(f)} Z1 {'fails' if z1 else 'holds'} X1 {'fails' if x1 else 'holds'} folded {folded}")


if __name__ == "__main__":
    main(sys.argv)
