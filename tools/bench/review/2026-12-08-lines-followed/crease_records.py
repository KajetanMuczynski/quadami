#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Quadami contributors
"""Review of lines-followed: re-make the `closed` fixtures' inputs (make_synthetic.py + ab.perturbed), run the CLI
with the research flags, check the traced record is the fixture's (tgeom equal), and print the crease_constraints
record (hard edges, constrained, misaligned, re-rounded, acute), which the fixtures do not keep.

    crease_records.py FIXTURES CLI WORK
"""
import glob
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", ".."))
import ab  # noqa: E402
import make_synthetic as M  # noqa: E402

FLAGS = ["--experiment=continuous_retarget=1", "--experiment=tmesh=1", "--experiment=tmesh_quantize=1",
         "--experiment=tmesh_geometry=1"]
fixtures, cli, work = sys.argv[1:4]
jobs = M.closed_set()
for path in sorted(glob.glob(f"{fixtures}/closed/*/*/u*/stages.jsonl")):
    mesh, rt, u = path.split("/")[-4:-1]
    res, target = rt.split("-t")
    k = int(u[1:])
    src = os.path.join(work, mesh + ".obj")
    if not os.path.exists(src):
        M.write_obj(src, *jobs[mesh]())
    inp = ab.perturbed(src, k, work)
    out = os.path.join(work, f"{mesh}-{rt}-{u}")
    subprocess.run([cli, "--input", inp, "--output", out + ".obj", "--target-quads", target, "--resolution", res,
                    "--report-json", out + ".json", "--stage-diagnostics", out + ".stages.jsonl"] + FLAGS,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    recs = [json.loads(line) for line in open(out + ".stages.jsonl") if line.strip()]
    fx = [json.loads(line) for line in open(path) if '"tgeom"' in line]
    same = [r["tgeom"] for r in recs if "tgeom" in r] == [r["tgeom"] for r in fx]
    for r in recs:
        if r["stage"] == "crease_constraints":
            h = r["hard_rel_edge"]
            print(f"{mesh}/{rt}/{u}: tgeom same {same}; hard edges {r['hard_edges']}, of hard length: constrained "
                  f"{r['constrained_rel_edge'] / h:.1%}, misaligned {r['misaligned_rel_edge'] / h:.1%}, "
                  f"re-rounded {r['rerounded_rel_edge'] / h:.1%}, acute {r['acute_rel_edge'] / h:.1%}")
