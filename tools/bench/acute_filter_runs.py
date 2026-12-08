#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Quadami contributors
"""Track acute-filter (research, TODO 5.7; plan docs/research/tracks/acute-filter.md): run the CLI on the
re-made inputs of the 12 gate fixtures, once per arm, into a run folder shaped like the fixtures
(ARM_DIR/<set>/<mesh>/<res>-t<target>/u<k>/stages.jsonl), so tmesh_runs.py, tmesh_slice.py, numbers_mesh.py
and lines_followed.py read it as they read the fixtures.

    acute_filter_runs.py make INPUTS                      # needs bpy (primitives), as README "Re-making"
    acute_filter_runs.py run INPUTS CLI ARM_DIR [--experiment NAME=VALUE ...]
    acute_filter_runs.py table A0_DIR ARM_DIR [ARM_DIR ...]    # crease_constraints, acute_sectors, cones

`run` prints, per solve, whether the traced `tgeom` equals the fixture's (the check that the inputs are the
fixtures' own; it is expected to hold for the arm with no switch only).
"""
import glob
import gzip
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import ab  # noqa: E402

FIXTURES = os.path.join(HERE, "gate", "fixtures")
FLAGS = ["--experiment=continuous_retarget=1", "--experiment=tmesh=1", "--experiment=tmesh_quantize=1",
         "--experiment=tmesh_geometry=1"]


def fixtures():
    for path in sorted(glob.glob(f"{FIXTURES}/*/*/*/u*/stages.jsonl.gz")):
        set_name, mesh, rt, u = path.split(os.sep)[-5:-1]
        yield path, set_name, mesh, rt, u


def make(inputs):
    import make_synthetic as M
    os.makedirs(inputs, exist_ok=True)
    jobs = M.closed_set()
    for _, set_name, mesh, _, _ in fixtures():
        if set_name == "closed" and not os.path.exists(os.path.join(inputs, mesh + ".obj")):
            M.write_obj(os.path.join(inputs, mesh + ".obj"), *jobs[mesh]())
    subprocess.run([sys.executable, os.path.join(HERE, "make_primitives.py"), "--out", inputs], check=True)


def run(inputs, cli, arm_dir, extra):
    for path, set_name, mesh, rt, u in fixtures():
        res, target = rt.split("-t")
        name = mesh[len("prim_"):] if set_name == "primitives" else mesh  # corpus.json ids vs make_primitives files
        inp = ab.perturbed(os.path.join(inputs, name + ".obj"), int(u[1:]), inputs)
        out = os.path.join(arm_dir, set_name, mesh, rt, u)
        os.makedirs(out, exist_ok=True)
        rc = subprocess.run([cli, "--input", inp, "--output", os.path.join(out, "out.obj"), "--target-quads", target,
                             "--resolution", res, "--report-json", os.path.join(out, "report.json"),
                             "--stage-diagnostics", os.path.join(out, "stages.jsonl")] + FLAGS + extra,
                            stdout=subprocess.DEVNULL, stderr=open(os.path.join(out, "stderr.txt"), "w")).returncode
        recs = [json.loads(line) for line in open(os.path.join(out, "stages.jsonl")) if line.strip()]
        fx = [json.loads(line) for line in gzip.open(path, "rt") if '"tgeom"' in line]
        same = [r["tgeom"] for r in recs if "tgeom" in r] == [r["tgeom"] for r in fx]
        print(f"{set_name}/{mesh}/{rt}/{u}: exit {rc}, tgeom same as fixture {same}", flush=True)


def records(arm_dir):
    rows = {}
    for path in sorted(glob.glob(f"{arm_dir}/*/*/*/u*/stages.jsonl")):
        key = "/".join(path.split(os.sep)[-5:-1])
        recs = [json.loads(line) for line in open(path) if line.strip()]
        row = {"exit": json.load(open(os.path.join(os.path.dirname(path), "report.json"))).get("ok", "?")
               if os.path.exists(os.path.join(os.path.dirname(path), "report.json")) else "none"}
        for r in recs:
            if r["stage"] == "crease_constraints":
                for k in ("hard_rel_edge", "constrained_rel_edge", "acute_rel_edge", "misaligned_rel_edge",
                          "rerounded_rel_edge"):
                    row[k] = row.get(k, 0.0) + r[k]
            if r["stage"] == "acute_sectors":
                for k in ("sectors", "turned", "already_quarter", "under_15_deg", "no_inner_edge", "no_allowed_edge"):
                    row[k] = row.get(k, 0) + int(r[k])
            if r["stage"] == "cover_result" and "cones" in r:
                row["cones"] = row.get("cones", 0) + int(r["cones"])
        rows[key] = row
    return rows


def table(dirs):
    arms = [records(d) for d in dirs]
    names = [os.path.basename(os.path.normpath(d)) for d in dirs]
    print("solve | " + " | ".join(f"{n} hard, constrained %, acute %, cones" for n in names))
    totals = [[0.0, 0.0, 0.0] for _ in arms]
    for key in sorted(arms[0]):
        cells = []
        for i, rows in enumerate(arms):
            r = rows.get(key, {})
            h = r.get("hard_rel_edge", 0.0)
            totals[i][0] += h
            totals[i][1] += r.get("constrained_rel_edge", 0.0)
            totals[i][2] += r.get("acute_rel_edge", 0.0)
            share = (lambda k: f"{100 * r.get(k, 0.0) / h:.1f}") if h else (lambda k: "-")
            sect = (f" sectors {r['sectors']} turned {r['turned']} already {r['already_quarter']} "
                    f"<15 {r['under_15_deg']} no-inner {r['no_inner_edge']} no-allowed {r['no_allowed_edge']}"
                    if "sectors" in r else "")
            cells.append(f"{h:.1f}, {share('constrained_rel_edge')}, {share('acute_rel_edge')}, {r.get('cones', '-')}{sect}")
        print(f"{key} | " + " | ".join(cells))
    for n, (h, c, a) in zip(names, totals):
        print(f"total {n}: hard {h:.2f}, constrained {c:.2f}, acute {a:.2f} (mean-edge units, summed over solves)")


if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "make":
        make(sys.argv[2])
    elif cmd == "run":
        rest = sys.argv[5:]
        run(sys.argv[2], sys.argv[3], sys.argv[4], rest)
    elif cmd == "table":
        table(sys.argv[2:])
