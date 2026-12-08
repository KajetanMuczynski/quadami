#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Quadami contributors
"""numbers_mesh.py's separation count S3 against step Z's line Z1, solve by solve.

    s3_vs_z1.py NUMBERS_MESH_PY RUN_DIR SET RUNS.jsonl

NUMBERS_MESH_PY: path to numbers_mesh.py (exp/numbers-are-a-mesh at c92d1e78, imported unchanged). RUNS.jsonl:
`tmesh_runs.py run RUN_DIR SET` (the gate's Z1: a solve fails Z1 when it is not stuck and its `z1` is not empty).
Claim tested (coordinator, 12-08): the solves with S3 > 0 are exactly the solves that fail Z1. S1 and S2 are
counted alongside.
"""
import collections
import importlib.util
import json
import os
import sys


def main(argv):
    sys.path.insert(0, os.path.dirname(os.path.abspath(argv[1])))
    spec = importlib.util.spec_from_file_location("numbers_mesh_under_test", argv[1])
    nm = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(nm)
    run_dir, set_name = argv[2], argv[3]
    runs = {}
    for line in open(argv[4]):
        r = json.loads(line)
        runs[r["solve"]] = r
    table, broken, sums = collections.Counter(), [], collections.Counter()
    for name, index, record in nm.E.records(run_dir, set_name):
        if not record.get("tq_dump"):
            continue
        key = f"{name}#{index}"
        out, _, _ = nm.build(json.loads(record["tq_dump"]))
        s = {k: out.get(k, 0) for k in nm.SEPARATION}
        sums.update(s)
        s3 = s["S3 vertices where two lines touch away from a shared node"] > 0
        r = runs.get(key)
        if r is None or r["stuck"]:
            z1 = "stuck" if r else "no runs record"
        else:
            z1 = "fails" if r["z1"] else "holds"
        table[(s3, z1)] += 1
        if z1 in ("holds", "fails") and s3 != (z1 == "fails") or any(s.values()) or z1 not in ("holds",):
            if s3 != (z1 == "fails"):
                broken.append(key)
            print("   ", key, {k: v for k, v in s.items() if v}, "Z1", z1, r and r.get("z1"))
    print(f"{sum(table.values())} solves in {set_name}; S1-S3 vertex sums {dict(sums)}")
    print("  S3 > 0 | Z1 | solves")
    for (s3, z1), n in sorted(table.items(), key=str):
        print(f"  {s3} | {z1} | {n}")
    print(f"  solves where S3 and Z1 disagree: {len(broken)} {broken}")


if __name__ == "__main__":
    main(sys.argv)
