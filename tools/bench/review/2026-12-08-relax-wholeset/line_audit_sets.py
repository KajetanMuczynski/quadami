#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Quadami contributors
"""Run every solve of an ab.py run folder again with exp/line-audit's crease dump, for `line_audit.py audit`.

    line_audit_sets.py SOURCE_RUN_DIR SET CLI OUT_RUN_DIR [--jobs N]

Per solve folder SOURCE_RUN_DIR/SET/<mesh>/<res>-t<target>/u<k>/: the same input file (first stage record's
`input`), target, resolution and CLI arguments (record.json `cli_args`) as ab.py used, with
AUTOREMESHER_CREASE_DUMP=<out>/crease, into OUT_RUN_DIR/SET/<mesh>/<res>-t<target>/u<k>/ (the layout
`line_audit.py audit` reads). Prints one line per solve with its exit status.
"""
import concurrent.futures
import glob
import json
import os
import subprocess
import sys


def one(cli, src, out):
    rec = json.load(open(os.path.join(src, "record.json")))
    first = json.loads(open(os.path.join(src, "stages.jsonl")).readline())
    os.makedirs(out, exist_ok=True)
    for f in glob.glob(os.path.join(out, "crease.*")):
        os.remove(f)
    env = dict(os.environ, AUTOREMESHER_CREASE_DUMP=os.path.join(out, "crease"))
    cmd = [cli, "--input", first["input"], "--output", os.path.join(out, "out.obj"), "--target-quads",
           str(rec["target"]), "--resolution", rec["res"], "--report-json", os.path.join(out, "report.json"),
           "--stage-diagnostics", os.path.join(out, "stages.jsonl")] + rec["cli_args"]
    rc = subprocess.run(cmd, env=env, stdout=subprocess.DEVNULL, stderr=open(os.path.join(out, "stderr.txt"), "w")).returncode
    with open(os.path.join(out, "input.txt"), "w") as f:
        f.write(first["input"] + "\n")
    return out, rc


def main(argv):
    src_dir, set_name, cli, out_dir = argv[1:5]
    jobs = int(argv[argv.index("--jobs") + 1]) if "--jobs" in argv else 1
    solves = sorted(glob.glob(os.path.join(src_dir, set_name, "*", "*", "u*")))
    with concurrent.futures.ThreadPoolExecutor(jobs) as pool:
        futures = [pool.submit(one, cli, s, os.path.join(out_dir, os.path.relpath(s, src_dir))) for s in solves]
        for f in futures:
            out, rc = f.result()
            print(os.path.relpath(out, out_dir), "exit", rc, flush=True)


if __name__ == "__main__":
    main(sys.argv)
