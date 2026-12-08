#!/usr/bin/env python3
# Copyright (C) 2026 Quadami contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Track injective-rounding (docs/research/tracks/injective-rounding.md): the lines of its arms.

    injective_rounding_report.py lines RUN_A RUN_B [RUN_C]    IR-1..IR-3, IR-5 and part of IR-4 over ab.py run folders (SJ <= 0 and genus: ab.py compare)
    injective_rounding_report.py ir6 CLI MESH TARGET RES [...]   IR-6: T-mesh fields equal with and without the switch

RUN_* are ab.py run folders (<work>/runs/<key>+<args>). Runs are paired by set/mesh/resolution-target/u.
"""
import gzip
import json
import math
import os
import subprocess
import sys
import tempfile


def cover_records(stages):
    out = []
    opener = gzip.open if stages.endswith(".gz") else open
    with opener(stages, "rt") as f:
        for line in f:
            if line.strip():
                r = json.loads(line)
                if r.get("stage") == "cover_result":
                    out.append(r)
    return out


def runs(root):
    found = {}
    for dirpath, _, files in os.walk(root):
        if "record.json" in files:
            found[os.path.relpath(dirpath, root)] = dirpath
    return found


def load(d):
    rec = json.load(open(os.path.join(d, "record.json")))
    met = {}
    if os.path.exists(os.path.join(d, "metrics.json")):
        met = json.load(open(os.path.join(d, "metrics.json"))) or {}
    covers = cover_records(os.path.join(d, "stages.jsonl")) if os.path.exists(os.path.join(d, "stages.jsonl")) else []
    return rec, met, covers


def num(x):
    return x if isinstance(x, (int, float)) and not isinstance(x, bool) and x is not None and math.isfinite(x) else 0


def summary(rec, met, covers):
    s = {
        "rc_ok": 1 if rec.get("rc") == 0 else 0,
        "rounded_flipped": sum(num(c.get("rounded_flipped")) for c in covers),
        "untangled_flipped": sum(num(c.get("untangled_flipped")) for c in covers),
        "non_quads": num((rec.get("output") or {}).get("non_quads")),
        "folded": num((met.get("validity") or {}).get("folded_faces")),
        "same_topology": 1 if (met.get("topology") or {}).get("same_as_input") else 0,
        "t": num(rec.get("wall")),
        "islands": len(covers),
        "ir_islands": sum(1 for c in covers if "ir_mode" in c),
        "ir_success": sum(1 for c in covers if c.get("ir_success") == 1),
        "ir_new_folds": sum(num(c.get("ir_new_folds")) for c in covers),
        "ir_failures": sum(num(c.get("ir_failures")) for c in covers),
        "ir_released": sum(num(c.get("ir_released")) for c in covers),
        "ir_unguarded": sum(num(c.get("ir_unguarded")) for c in covers),
        "ir_seconds": sum(num(c.get("ir_seconds")) for c in covers),
    }
    return s


def lines(roots):
    sides = [runs(r) for r in roots]
    keys = sorted(set(sides[0]).intersection(*sides[1:]))
    data = [[summary(*load(side[k])) for k in keys] for side in sides]
    names = ["A", "B", "C"][: len(roots)]
    # Only runs that ended on every side are compared; the others are listed.
    keep = [i for i in range(len(keys)) if all(side[i]["rc_ok"] for side in data)]
    for i in range(len(keys)):
        if i not in keep:
            print(f"left out (did not end on every side): {keys[i]}")
    keys = [keys[i] for i in keep]
    data = [[side[i] for i in keep] for side in data]
    print(f"paired runs: {len(keys)}")
    cols = ["rc_ok", "rounded_flipped", "untangled_flipped", "non_quads", "folded", "same_topology",
            "islands", "ir_islands", "ir_success", "ir_new_folds", "ir_failures", "ir_released", "ir_unguarded"]
    print("| line | " + " | ".join(names) + " |")
    print("|---|" + "---|" * len(names))
    for c in cols:
        print(f"| {c} | " + " | ".join(str(round(sum(r[c] for r in side), 3)) for side in data) + " |")
    for i, side in enumerate(data):
        if i == 0:
            continue
        logs = [math.log(b["t"] / a["t"]) for a, b in zip(data[0], side) if a["t"] > 0 and b["t"] > 0]
        print(f"time {names[i]}/A geometric mean: {math.exp(sum(logs) / len(logs)):.2f} over {len(logs)} runs")
        # IR-3 per-run: worse / better in all replicates, by final flips.
        groups = {}
        for k, a, b in zip(keys, data[0], side):
            g = os.path.dirname(k)
            groups.setdefault(g, []).append((a["untangled_flipped"], b["untangled_flipped"]))
        worse = sum(1 for v in groups.values() if all(b > a for a, b in v))
        better = sum(1 for v in groups.values() if all(b < a for a, b in v))
        print(f"{names[i]}: run groups worse than A in all replicates {worse}, better in all {better}, of {len(groups)}")
        ta = sum(r["untangled_flipped"] for r in data[0])
        tb = sum(r["untangled_flipped"] for r in side)
        print(f"{names[i]}: final flips {names[i]}/A = {tb}/{ta}" + (f" = {tb / ta:.3f}" if ta else ""))
        for c in ["non_quads", "folded"]:
            a_ = sum(r[c] for r in data[0]); b_ = sum(r[c] for r in side)
            print(f"{names[i]}: {c} {b_}/{a_}" + (f" = {b_ / a_:.3f}" if a_ else ""))
        isl = sum(r["ir_islands"] for r in side); ok = sum(r["ir_success"] for r in side)
        print(f"{names[i]}: IR-2 rounding success {ok}/{isl}" + (f" = {ok / isl:.1%}" if isl else ""))
        print(f"{names[i]}: IR-1 new folds {sum(r['ir_new_folds'] for r in side)}")


TMESH = ["--experiment", "tmesh=1", "--experiment", "tmesh_quantize=1"]


def ir6(cli, cases):
    bad = 0
    for mesh, target, res in cases:
        fields = []
        for arm in [[], ["--experiment", "injective_rounding=one"]]:
            with tempfile.TemporaryDirectory() as tmp:
                st = os.path.join(tmp, "s.jsonl")
                subprocess.run([cli, "-i", mesh, "-o", os.path.join(tmp, "o.obj"), "--target-quads", str(target),
                                "--resolution", res, "--stage-diagnostics", st] + TMESH + arm,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
                fields.append([{k: v for k, v in c.items() if (k.startswith("tmesh_") or k.startswith("tq_"))
                                and not k.endswith("_seconds")} for c in cover_records(st)])
        same = fields[0] == fields[1]
        bad += not same
        print(f"{os.path.basename(mesh)} {res} t{target}: islands {len(fields[0])}, "
              f"traced {sum(1 for c in fields[0] if c.get('tmesh_traced') == 1)}, tmesh/tq fields equal: {same}")
    print(f"IR-6: {len(cases) - bad} of {len(cases)} equal")


if __name__ == "__main__":
    if len(sys.argv) >= 4 and sys.argv[1] == "lines":
        lines(sys.argv[2:])
    elif len(sys.argv) >= 6 and sys.argv[1] == "ir6":
        rest = sys.argv[3:]
        ir6(sys.argv[2], [(rest[i], int(rest[i + 1]), rest[i + 2]) for i in range(0, len(rest), 3)])
    else:
        sys.exit(__doc__)
