#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Quadami contributors
"""Track critical-ends (research, TODO 5.7): make the six `closed` fixtures again with the CLI, in arm A (no
switch) or arm B (--experiment critical_ends=1), and compare runs. Plan: docs/research/tracks/critical-ends.md.

    critical_ends.py make CLI WORK ARM OUT_RUN_DIR      # ARM: A or B; WORK: scratch folder for meshes and inputs
    critical_ends.py same FIXTURES RUN_DIR              # line 0: traced records equal but input and *_seconds
    critical_ends.py table A_RUN_DIR B_RUN_DIR          # line 5 and the record part of line 6, per solve

The inputs are those of the run folders the fixtures come from: make_synthetic.py's closed meshes and ab.py's
replicate k of them (`ab.perturbed`), with the flags of README "Re-making the whole sets".
"""
import json
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

FLAGS = ["--experiment=continuous_retarget=1", "--experiment=tmesh=1", "--experiment=tmesh_quantize=1",
         "--experiment=tmesh_geometry=1"]
SWITCH = "--experiment=critical_ends=1"
# (mesh, resolution, target, replicate): the six closed fixtures in tools/bench/gate/fixtures/closed
CLOSED = [("torus_0.03", "fast", 150, 0), ("torus_0.03", "quality", 150, 5),
          ("ellipsoid_0.15_0.003", "quality", 500, 2), ("ellipsoid_0.15_0.003", "quality", 150, 2),
          ("ellipsoid_0.15_0.003", "quality", 150, 1), ("ellipsoid_0.15_0.03", "quality", 150, 0)]


def make(argv):
    cli, work, arm, out = argv[1], argv[2], argv[3], argv[4]
    import ab
    import make_synthetic as M
    jobs = M.closed_set()
    os.makedirs(os.path.join(work, "meshes"), exist_ok=True)
    for mesh, res, target, k in CLOSED:
        src = os.path.join(work, "meshes", mesh + ".obj")
        if not os.path.exists(src):
            M.write_obj(src, *jobs[mesh]())
        inp = ab.perturbed(src, k, work)
        d = os.path.join(out, "closed", mesh, f"{res}-t{target}", f"u{k}")
        os.makedirs(d, exist_ok=True)
        cmd = [cli, "--input", inp, "--output", os.path.join(d, "out.obj"), "--target-quads", str(target),
               "--resolution", res, "--report-json", os.path.join(d, "report.json"),
               "--stage-diagnostics", os.path.join(d, "stages.jsonl")] + FLAGS + ([SWITCH] if arm == "B" else [])
        with open(os.path.join(d, "log.txt"), "wb") as log:
            rc = subprocess.call(cmd, stdout=log, stderr=subprocess.STDOUT)
        print(mesh, res, target, f"u{k}", os.path.basename(inp), "rc", rc)


def traced(path):
    """(line number, record) of the traced record (the one with a quantizer dump) of a stages.jsonl."""
    with open(path) as f:
        for i, line in enumerate(f):
            if line.strip():
                r = json.loads(line)
                if "tq_dump" in r:
                    return i, r
    return None, None


def solves(run_dir):
    for root, _, files in sorted(os.walk(run_dir)):
        if "stages.jsonl" in files:
            yield os.path.relpath(root, run_dir), os.path.join(root, "stages.jsonl")


def same(argv):
    fixtures, run = argv[1], argv[2]
    bad = 0
    for rel, path in solves(fixtures):
        i, a = traced(path)
        j, b = traced(os.path.join(run, rel, "stages.jsonl"))
        if b is None:
            print(rel, "NO TRACED RECORD IN RUN")
            bad += 1
            continue
        keys = sorted(k for k in set(a) | set(b) if k != "input" and not k.endswith("_seconds"))
        diff = [k for k in keys if a.get(k) != b.get(k)]
        print(rel, "record", i, j, "SAME" if not diff and i == j else "DIFFERS " + ",".join(diff))
        bad += bool(diff) or i != j
    print("line critical-ends-0:", "holds" if bad == 0 else f"FAILS on {bad}")


TABLE = ["tmesh_coned_line_ends", "tmesh_traces", "tmesh_arcs", "tmesh_cells", "tq_critical_nodes", "tq_failure",
         "tq_energy_two", "tq_largest_ratio", "tq_refused_invalid", "tq_zero_edges", "tq_implied_quads"]


def table(argv):
    a_dir, b_dir = argv[1], argv[2]
    print("| solve | arm | " + " | ".join(TABLE) + " |")
    print("|---|---|" + "---:|" * len(TABLE))
    new_failures = 0
    for rel, path in solves(a_dir):
        _, a = traced(path)
        _, b = traced(os.path.join(b_dir, rel, "stages.jsonl"))
        for arm, r in (("A", a), ("B", b)):
            cells = ["-" if r is None else (f"{r.get(k):.6g}" if isinstance(r.get(k), float) else str(r.get(k)))
                     for k in TABLE]
            print(f"| {rel} | {arm} | " + " | ".join(cells) + " |")
        new_failures += a is not None and a.get("tq_failure") == 0 and (b is None or b.get("tq_failure") != 0)
    print("line critical-ends-5:", "holds" if new_failures == 0 else f"FAILS on {new_failures}")


if __name__ == "__main__":
    {"make": make, "same": same, "table": table}[sys.argv[1]](sys.argv[1:])
