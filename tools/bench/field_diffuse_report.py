#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Quadami contributors
"""Lines of track field-curvature-diffuse (docs/research/tracks/field-curvature-diffuse.md), research, TODO 5.7.

    field_diffuse_report.py --arm A=RUN_DIR --arm B=RUN_DIR [--arm C=RUN_DIR] \
        [--tmesh A=runs.jsonl ...] [--slice A=slice.jsonl ...] [--sets primitives,closed]

RUN_DIR is an ab.py run folder. Sums go over every run of the sets found in arm A's folder; a run missing in an
arm counts as a run that did not exit 0. --tmesh and --slice take the files of tmesh_runs.py and tmesh_slice.py.
Prints a table per arm and the verdict of lines 1 to 4 (B against A, and B against C for line 1's second route).
"""
import argparse
import collections
import glob
import json
import os


def runs(root, sets):
    out = {}
    for s in sets:
        for rec in glob.glob(os.path.join(root, s, "*", "*", "u*", "record.json")):
            key = os.path.relpath(os.path.dirname(rec), root)
            r = json.load(open(rec))
            row = {"rc": r.get("rc")}
            m = r.get("metrics") or {}
            v, f, val = m.get("validity") or {}, m.get("faces") or {}, m.get("valence") or {}
            row["folded"] = v.get("folded_or_twisted_faces")
            row["folded_only"] = v.get("folded_faces")
            row["non_quads"] = (r.get("output") or {}).get("non_quads")
            row["irregular"] = None if not val else val.get("irregular_interior", 0) + val.get("irregular_boundary", 0)
            st = os.path.join(os.path.dirname(rec), "stages.jsonl")
            ff, simp = [], []
            if os.path.exists(st):
                for line in open(st):
                    if not line.strip():
                        continue
                    x = json.loads(line)
                    if x.get("stage") == "frame_field":
                        ff.append(x)
                    elif x.get("stage") == "singularity_simplifier":
                        simp.append(x)
            row["cones"] = sum(x.get("singularities_before", 0) for x in simp)
            row["cones_after"] = sum(x.get("singularities_after", 0) for x in simp)
            fa = sum(x.get("faces", 0) for x in ff if x.get("ok"))
            row["align"] = sum(x.get("align_deg", 0) * x.get("faces", 0) for x in ff if x.get("ok")) / fa if fa else None
            row["dirichlet"] = sum(x.get("dirichlet", 0) * x.get("faces", 0) for x in ff if x.get("ok")) / fa if fa else None
            # the last field solve only (the diffusion solve is not in the record)
            row["field_ms"] = sum(x.get("solve_total_ms", 0) or 0 for x in ff)
            row["field_ok"] = all(x.get("ok") for x in ff) and bool(ff)
            out[key] = row
    return out


def matched(rows):
    """Solve ids are 'run#record number'; the record number moves when the field changes the number of stage
    records, so solves are matched by run and their order within the run (fix round 1, a script defect)."""
    seen, out = collections.Counter(), []
    for r in sorted(rows, key=lambda r: (r["solve"].split("#")[0], int(r["solve"].split("#")[1]))):
        run = r["solve"].split("#")[0]
        out.append((f"{run}#{seen[run]}", r))
        seen[run] += 1
    return out


def tmesh_fail(path):
    out = {}
    for key, r in matched([json.loads(line) for line in open(path)]):
        bad = set()
        if r["stuck"]:
            bad.add("stuck")
        else:
            if r.get("z1"):
                bad.add("Z1")
            if r.get("z4"):
                bad.add("Z4")
            if not r.get("t1"):
                bad.add("T1")
            if "floor" not in r or r["floor"].get("T1s fails"):
                bad.add("T1s")
            if r.get("t2"):
                bad.add("T2")
        out[key] = bad
    return out


def slice_good(path):
    out = {}
    for key, r in matched([json.loads(line) for line in open(path)]):
        # line 4 asks for the quad count only; X1 as a whole is reported apart (fix round 1, a script defect)
        out[key] = (r.get("quads") is not None and r.get("quads") == r.get("wanted"), r.get("folded", 0) or 0,
                    "x1" in r and not any(r["x1"].values()))
    return out


def total(rows, keys, field):
    vals = [rows[k][field] for k in keys if k in rows and rows[k][field] is not None]
    return sum(vals), len(vals)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--arm", action="append", required=True)
    ap.add_argument("--tmesh", action="append", default=[])
    ap.add_argument("--slice", action="append", default=[])
    ap.add_argument("--sets", default="primitives,closed")
    a = ap.parse_args()
    sets = a.sets.split(",")
    arms = dict(x.split("=", 1) for x in a.arm)
    data = {n: runs(p, sets) for n, p in arms.items()}
    keys = sorted(data["A"])
    print(f"{len(keys)} runs in arm A")
    fields = ["cones", "cones_after", "align", "dirichlet", "folded", "folded_only", "non_quads", "irregular", "field_ms"]
    print("| arm | runs rc 0 | " + " | ".join(fields) + " |")
    print("|---" * (len(fields) + 2) + "|")
    for n, rows in data.items():
        ok = sum(1 for k in keys if k in rows and rows[k]["rc"] == 0)
        cells = []
        for f in fields:
            s, c = total(rows, keys, f)
            cells.append(f"{s / c:.4g} (mean)" if f in ("align", "dirichlet") and c else (f"{s:.4g}" if isinstance(s, float) else str(s)))
        print(f"| {n} | {ok} of {len(keys)} | " + " | ".join(cells) + " |")
    print("cones by set and configuration (sum over replicates):")
    groups = sorted({k.rsplit("/", 1)[0] for k in keys})
    for g in groups:
        print("  " + g + ": " + ", ".join(f"{n} {sum(rows[k]['cones'] for k in keys if k.startswith(g + '/') and k in rows)}" for n, rows in data.items()))
    A, B = data["A"], data["B"]

    def mean(rows, f):
        s, c = total(rows, keys, f)
        return s / c if c else float("nan")
    verdict = {}
    ca, cb = total(A, keys, "cones")[0], total(B, keys, "cones")[0]
    verdict["1 cones B <= 0.9 A"] = (cb <= 0.9 * ca, f"{cb} vs {ca}")
    verdict["2 align B <= 1.10 A"] = (mean(B, "align") <= 1.10 * mean(A, "align"), f"{mean(B, 'align'):.4f} vs {mean(A, 'align'):.4f}")
    lost = [k for k in keys if A[k]["rc"] == 0 and (k not in B or B[k]["rc"] != 0)]
    fa, fb = total(A, keys, "folded")[0], total(B, keys, "folded")[0]
    na, nb = total(A, keys, "non_quads")[0], total(B, keys, "non_quads")[0]
    verdict["3 exits kept"] = (not lost, f"lost {lost}")
    verdict["3 folded B <= A"] = (fb <= fa, f"{fb} vs {fa}")
    verdict["3 non-quads B <= A"] = (nb <= na, f"{nb} vs {na}")
    tm = dict(x.split("=", 1) for x in a.tmesh)
    if "A" in tm and "B" in tm:
        ta, tb = tmesh_fail(tm["A"]), tmesh_fail(tm["B"])
        new = []
        for s, bad in tb.items():
            if s not in ta:
                new.append((s, "only in B"))
            else:
                for line in sorted(bad - ta[s]):
                    new.append((s, line))
        print(f"tmesh: solves A {len(ta)}, B {len(tb)}, only in A {len(set(ta) - set(tb))}, only in B {len(set(tb) - set(ta))}; "
              f"failing solves A {sum(1 for v in ta.values() if v)}, B {sum(1 for v in tb.values() if v)}")
        for n in tm:
            print(f"  {n}: failures by line", dict(collections.Counter(l for v in tmesh_fail(tm[n]).values() for l in v)))
        verdict["4 research lines"] = (not new, f"new failures {new[:12]}{' ...' if len(new) > 12 else ''} ({len(new)})")
    sl = dict(x.split("=", 1) for x in a.slice)
    if "A" in sl and "B" in sl:
        sa, sb = slice_good(sl["A"]), slice_good(sl["B"])
        lost_x = [s for s, (g, _, _) in sa.items() if g and not (s in sb and sb[s][0])]
        for n in sl:
            d = slice_good(sl[n])
            print(f"  slice {n}: {len(d)} solves, quads = quantizer's on {sum(1 for g, _, _ in d.values() if g)}, "
                  f"X1 holds on {sum(1 for _, _, x in d.values() if x)}, turned corners {sum(f for _, f, _ in d.values())}")
        verdict["4 slice kept"] = (not lost_x, f"lost {lost_x[:12]} ({len(lost_x)})")
    if "C" in data:
        cc = total(data["C"], keys, "cones")[0]
        verdict["1 second route: cones B <= 0.9 C"] = (cb <= 0.9 * cc, f"{cb} vs {cc}")
    for k, (ok, why) in verdict.items():
        print(f"line {k}: {'holds' if ok else 'FAILS'} ({why})")


if __name__ == "__main__":
    main()
