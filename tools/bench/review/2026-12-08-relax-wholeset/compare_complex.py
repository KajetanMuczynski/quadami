#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Quadami contributors
"""numbers_mesh.py (track numbers-are-a-mesh) against complex.py (slice probe) and the slice's extractor, per solve.

    compare_complex.py NUMBERS_MESH_PY COMPLEX_PY RUN_DIR SET SLICE.jsonl

NUMBERS_MESH_PY and COMPLEX_PY are paths to the two scripts (numbers_mesh.py lives on exp/numbers-are-a-mesh and is
imported from its path, unchanged). SLICE.jsonl is `tmesh_slice.py run` on the same RUN_DIR and SET.
Per solve: complex.py's verdict (any of its four counts), numbers_mesh.py's verdict (the same four counts on its own
map), numbers_mesh.py's short cycles (length 1 or 2), and the extractor's verdict (X1 fails or no X1: the slice did
not get a quad mesh with the quantizer's count). Falsifier tested (coordinator, 12-08): the two verdicts agree on
every solve, they agree with the extractor's failures, and every solve with a short cycle is an extractor failure.
"""
import collections
import importlib.util
import json
import os
import sys


def load(path, name):
    sys.path.insert(0, os.path.dirname(os.path.abspath(path)))
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def main(argv):
    nm = load(argv[1], "numbers_mesh_under_test")
    cx = load(argv[2], "complex_probe")
    run_dir, set_name, slice_path = argv[3], argv[4], argv[5]
    slices = {}
    for line in open(slice_path):
        r = json.loads(line)
        slices[r["solve"]] = r
    table = collections.Counter()
    broken = []
    for name, index, record in nm.E.records(run_dir, set_name):
        if not record.get("tq_dump"):
            continue
        key = f"{name}#{index}"
        dump = json.loads(record["tq_dump"])
        a = cx.degeneracies(dump)
        b, _, _ = nm.build(dump)
        complex_bad = any(a.get(k) for k in nm.FOUR)
        numbers_bad = any(b.get(k) for k in nm.FOUR)
        short = len(b["short cycles"])
        s = slices.get(key)
        if s is None:
            extractor = "no slice record"
        elif "s1t" not in s:
            extractor = "not mapped"
        else:
            extractor = "fails" if any(s.get("x1", {"no X1": 1}).values()) else "ok"
        table[(complex_bad, numbers_bad, short > 0, extractor)] += 1
        if complex_bad != numbers_bad or (extractor in ("ok", "fails") and (numbers_bad != (extractor == "fails")
                                                                          or (short > 0 and extractor != "fails"))):
            broken.append((key, {"complex": {k: a[k] for k in nm.FOUR if a.get(k)}, "numbers_mesh": {k: b[k] for k in nm.FOUR if b.get(k)},
                                 "short cycles": b["short cycles"], "extractor": extractor,
                                 "x1": s and {k: v for k, v in s.get("x1", {}).items() if v}}))
    print(f"{sum(table.values())} solves in {set_name}")
    print("  complex.py bad | numbers_mesh.py bad | short cycle | extractor | solves")
    for (c, n, sc, x), count in sorted(table.items(), key=str):
        print(f"  {c} | {n} | {sc} | {x} | {count}")
    print(f"  solves breaking the falsifier: {len(broken)}")
    for key, detail in broken:
        print("   ", key, json.dumps(detail))


if __name__ == "__main__":
    main(sys.argv)
