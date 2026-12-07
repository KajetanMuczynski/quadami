#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Quadami contributors
"""Wall-time check of a release candidate against the previous release.

    time_check.py run CANDIDATE BASELINE --set S [--only a,b] [--targets 2000] [--resolutions quality]
        [--repeats 3] [--json FILE] [--summary FILE] [thresholds]
    time_check.py decide FILE.json [--summary FILE] [thresholds]

`run` builds both refs the way `ab.py` does (same build cache in AR_WORK), then times them case by case
(mesh, resolution, target) with one process at a time, alternating the sides (B A A B ...), so drift of
the machine (heat, a neighbour on a CI runner) falls on both sides alike. Each case runs the plain
input `--repeats` times per side; a side's time is the median of the CLI's own total. With AR_CORPUS
it runs private meshes (Kajetan's sculpts, which never enter the repo or CI); `decide` re-reads the
JSON `run` wrote.

A case is **slower** when the median ratio candidate/baseline is at least --max-case, the candidate
is at least --min-delta seconds slower, and every candidate repeat is slower than every baseline repeat
(the repeats separate). A set is **slower** when the geometric mean ratio over its cases of at least
--min-seconds is at least --max-set. Either fails the check (exit 1); a failure is a finding, not a
veto: a slowdown that buys quality can ship when the release notes say so (docs/RELEASING.md).

Per case it also counts the core's extra island passes (stages.jsonl: retries, sharp-edge reruns,
keep-parts and island-raise retries), which do not depend on the machine: a slower case with more
passes names its cause, one without them points at a slower step.

What it cannot see: cases outside the meshes it runs; changes smaller than the thresholds (a 10 %
slowdown on one mesh); slowdowns that need replicates (1-ulp inputs) to show; memory; time inside
Blender (export, import, the add-on's own work).
"""
import argparse
import hashlib
import json
import math
import os
import statistics as st
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import ab  # noqa: E402

# Island-record fields that mean the core ran an island's pipeline again (0 = not run again).
EXTRA_PASS_FIELDS = ("sharp_edges_dropped", "keep_parts", "island_raise")


def extra_passes(stages_path):
    """Extra island passes of one run, from its stages.jsonl (None if it has none)."""
    try:
        with open(stages_path) as fp:
            stages = [json.loads(line) for line in fp if line.strip()]
    except (OSError, ValueError):
        return None
    n = 0
    for s in stages:
        if s.get("stage") != "island":
            continue
        n += int(s.get("retry_attempts") or 0)
        n += sum(1 for f in EXTRA_PASS_FIELDS if s.get(f))
    return n


def sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as fp:
        for block in iter(lambda: fp.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()[:16]


def time_one(cli, src, d, target, res, cli_args, timeout):
    """One CLI run into folder d: {"seconds", "wall", "rc", "passes", "out"}."""
    os.makedirs(d, exist_ok=True)
    out = os.path.join(d, "out.obj")
    report = os.path.join(d, "report.json")
    stages = os.path.join(d, "stages.jsonl")
    for p in (out, report, stages):
        if os.path.exists(p):
            os.remove(p)
    cmd = [cli, "--input", src, "--output", out, "--target-quads", str(target), "--resolution", res,
           "--report-json", report, "--stage-diagnostics", stages] + list(cli_args)
    t0 = time.perf_counter()
    with open(os.path.join(d, "log.txt"), "wb") as log:
        try:
            rc = subprocess.call(cmd, stdout=log, stderr=subprocess.STDOUT, timeout=timeout)
        except subprocess.TimeoutExpired:
            rc = "timeout"
    wall = time.perf_counter() - t0
    seconds = None
    try:
        with open(report) as fp:
            seconds = json.load(fp).get("time", {}).get("total_seconds")
    except (OSError, ValueError):
        pass
    return {"seconds": seconds if seconds is not None else wall, "wall": round(wall, 3), "rc": rc,
            "passes": extra_passes(stages), "out": sha(out) if rc == 0 and os.path.exists(out) else None}


def cmd_run(a):
    defaults, meshes = ab.load_set(a.set)
    if a.only:
        want = a.only.split(",")
        meshes = [m for m in meshes if m["id"] in want]
        missing = sorted(set(want) - {m["id"] for m in meshes})
        if missing:
            sys.exit(f"not in set {a.set}: {', '.join(missing)}")
    if not meshes:
        sys.exit("no meshes selected")
    targets = [int(t) for t in a.targets.split(",")] if a.targets else defaults["targets"]
    resolutions = a.resolutions.split(",") if a.resolutions else defaults["resolutions"]
    sides = {}
    for side, ref in (("candidate", a.candidate), ("baseline", a.baseline)):
        key, cli = ab.build(ref, a.work, a.build_jobs, a.cmake_arg)
        sides[side] = {"ref": ref, "commit": ab.git("rev-parse", ref), "key": key, "cli": cli}
    root = os.path.join(a.work, "timing", f"{sides['candidate']['key']}-vs-{sides['baseline']['key']}"
                        + ab.args_tag(a.cli_arg), a.set)
    missing = [m["file"] for m in meshes if not os.path.exists(os.path.join(a.work, "meshes", m["file"]))]
    if missing:
        sys.exit(f"missing in {a.work}/meshes: {', '.join(missing)}")
    path = a.json or os.path.join(root, "timing.json")
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    data = {"candidate": {k: v for k, v in sides["candidate"].items() if k != "cli"},
            "baseline": {k: v for k, v in sides["baseline"].items() if k != "cli"},
            "set": a.set, "repeats": a.repeats, "cli_args": a.cli_arg, "platform": sys.platform,
            "private": bool(os.environ.get("AR_CORPUS")), "cases": []}
    cases = data["cases"]
    for m in meshes:
        src = os.path.join(a.work, "meshes", m["file"])
        for t in targets:
            for res in resolutions:
                case = {"set": a.set, "mesh": m["id"], "res": res, "target": t, "candidate": [], "baseline": []}
                # B A A B, then again: each side goes first equally often.
                order = [("baseline", "candidate"), ("candidate", "baseline")]
                for i in range(a.repeats):
                    for side in order[i % 2]:
                        d = os.path.join(root, m["id"], f"{res}-t{t}", f"{side}-r{i}")
                        r = time_one(sides[side]["cli"], src, d, t, res, a.cli_arg, a.timeout)
                        case[side].append(r)
                print(f"{m['id']:20s} {res:7s} {t:6d} base {med(case['baseline']):8.2f} s "
                      f"cand {med(case['candidate']):8.2f} s", flush=True)
                cases.append(case)
                with open(path, "w") as fp:  # after every case, so a stopped run keeps what it timed
                    json.dump(data, fp, indent=1)
    print(path)
    return decide(data, a)


def med(runs):
    ok = [r["seconds"] for r in runs if r["rc"] == 0]
    return st.median(ok) if ok else float("nan")


def judge(case, a):
    """Per-case verdict: dict with ratio, delta, separated, slower, failed side, passes and output."""
    c, b = case["candidate"], case["baseline"]
    failed = [side for side, runs in (("candidate", c), ("baseline", b)) if any(r["rc"] != 0 for r in runs)]
    if failed:
        return {"failed": failed}
    tc, tb = med(c), med(b)
    ratio = tc / tb if tb > 0 else float("inf")
    separated = min(r["seconds"] for r in c) > max(r["seconds"] for r in b)
    slower = ratio >= a.max_case and tc - tb >= a.min_delta and separated
    passes = (c[0].get("passes"), b[0].get("passes"))
    same_out = c[0].get("out") is not None and c[0].get("out") == b[0].get("out")
    spread = max(max(r["seconds"] for r in runs) / max(min(r["seconds"] for r in runs), 1e-9)
                 for runs in (c, b))
    return {"failed": [], "cand": tc, "base": tb, "ratio": ratio, "delta": tc - tb, "separated": separated,
            "slower": slower, "passes": passes, "same_out": same_out, "spread": spread}


def decide(data, a):
    lines = [f"## Wall time, set {data['set']}: {data['candidate']['ref']} against {data['baseline']['ref']}", ""]
    lines.append(f"{len(data['cases'])} cases, {data['repeats']} repeats per side, one run at a time, "
                 f"platform {data.get('platform', '?')}{', private meshes' if data.get('private') else ''}. "
                 f"Slower case: ratio ≥ {a.max_case}, ≥ {a.min_delta} s slower, repeats separated. "
                 f"Slower set: geo-mean ≥ {a.max_set} over cases of ≥ {a.min_seconds} s.")
    lines.append("")
    lines.append("| mesh | res | target | baseline s | candidate s | ratio | extra passes base → cand | output | spread | verdict |")
    lines.append("|---|---|---|---|---|---|---|---|---|---|")
    fail = False
    ratios = []
    for case in data["cases"]:
        j = judge(case, a)
        head = f"| {case['mesh']} | {case['res']} | {case['target']} |"
        if j["failed"]:
            # A crash or timeout is the quality gate's business (H1); here it only means no time.
            lines.append(f"{head} | | | | | | | no time: {' and '.join(j['failed'])} failed |")
            continue
        if j["base"] >= a.min_seconds:
            ratios.append(j["ratio"])
        pb, pc = j["passes"][1], j["passes"][0]
        passes = f"{'?' if pb is None else pb} → {'?' if pc is None else pc}"
        verdict = "**slower**" if j["slower"] else ("faster" if j["ratio"] <= 1 / a.max_case and j["base"] - j["cand"]
                                                     >= a.min_delta else "")
        fail |= j["slower"]
        lines.append(f"{head} {j['base']:.2f} | {j['cand']:.2f} | ×{j['ratio']:.2f} | {passes} | "
                     f"{'same' if j['same_out'] else 'differs'} | ×{j['spread']:.2f} | {verdict} |")
    lines.append("")
    if ratios:
        g = math.exp(st.mean(math.log(r) for r in ratios))
        set_slow = g >= a.max_set
        fail |= set_slow
        lines.append(f"Geo-mean ratio over {len(ratios)} cases of ≥ {a.min_seconds} s: **×{g:.3f}**"
                     + (" (**slower set**)" if set_slow else "") + ".")
    else:
        lines.append(f"No case of ≥ {a.min_seconds} s: no set ratio.")
    lines.append("")
    lines.append("**Wall-time check fails**: see docs/RELEASING.md (a slowdown that buys quality ships only "
                 "when the release notes say so)." if fail else "Wall-time check passes.")
    lines.append("")
    text = "\n".join(lines)
    print(text)
    if a.summary:
        with open(a.summary, "a", encoding="utf-8") as fp:
            fp.write(text + "\n")
    return 1 if fail else 0


def cmd_decide(a):
    with open(a.file) as fp:
        return decide(json.load(fp), a)


def thresholds(p):
    p.add_argument("--max-case", type=float, default=1.3, help="case ratio that counts as slower (default 1.3)")
    p.add_argument("--min-delta", type=float, default=0.3,
                   help="and at least this many seconds slower (default 0.3)")
    p.add_argument("--max-set", type=float, default=1.15, help="set geo-mean ratio that fails (default 1.15)")
    p.add_argument("--min-seconds", type=float, default=1.0,
                   help="cases faster than this on the baseline stay out of the geo-mean (default 1.0)")
    p.add_argument("--summary", help="append the Markdown to this file (e.g. $GITHUB_STEP_SUMMARY)")


def parser():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="build and time CANDIDATE against BASELINE")
    r.add_argument("candidate")
    r.add_argument("baseline")
    r.add_argument("--set", required=True)
    r.add_argument("--only", help="comma-separated mesh ids of the set")
    r.add_argument("--targets", help="comma-separated (default: the set's)")
    r.add_argument("--resolutions", help="comma-separated (default: the set's)")
    r.add_argument("--repeats", type=int, default=3)
    r.add_argument("--timeout", type=float, default=1800)
    r.add_argument("--build-jobs", type=int, default=2, help="parallel compile jobs (default 2: cool laptop)")
    r.add_argument("--cmake-arg", action="append", default=[])
    r.add_argument("--cli-arg", action="append", default=[])
    r.add_argument("--work", default=os.environ.get("AR_WORK", os.path.expanduser("~/ar-work")))
    r.add_argument("--json", help="where to write the timings (default: in the work folder)")
    thresholds(r)
    d = sub.add_parser("decide", help="decide again from a JSON that `run` wrote")
    d.add_argument("file")
    thresholds(d)
    return ap


def main():
    a = parser().parse_args()
    sys.exit(cmd_run(a) if a.cmd == "run" else cmd_decide(a))


if __name__ == "__main__":
    main()
