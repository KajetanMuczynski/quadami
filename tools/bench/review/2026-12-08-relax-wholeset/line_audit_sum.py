#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Quadami contributors
"""Per-set sums of `line_audit.py audit` rows (exp/line-audit eb8f8e92), the fields `line_audit.py table` prints.

    line_audit_sum.py SET OUT.jsonl [OUT.jsonl ...]

Shards may overlap; the first row of each solve counts.

Lengths in T mean-edge units, summed over runs. Traced runs: hard, held, misaligned, acute (bound / collateral
reach, single-face, apex degree 2 / junction), end stub and uncovered-inside as shares of H (also as length:
share x held), acute sectors (count, one face, origin input-acute or made), held quad edges and bad ones (line-audit-4), lines 1 to 4. Runs with no T-mesh: count by reason and
their hard and acute length from the first cover call. Marked input (blade): marked length and route 1's loss
before T with its distance split.
"""
import collections
import json
import sys


def main(argv):
    rows, seen = [], set()
    for f in argv[2:]:
        for l in open(f):
            if l.strip():
                r = json.loads(l)
                if r["solve"] not in seen:     # shards may overlap: first row of a solve counts
                    seen.add(r["solve"])
                    rows.append(r)
    t = collections.Counter()
    reasons = collections.Counter()
    lines = collections.Counter()
    stub_solves, inside_solves, b_bad_solves = [], [], []
    for r in rows:
        if not r.get("traced"):
            t["runs with no T-mesh"] += 1
            reasons[str(r.get("tmesh_reason"))] += 1
            h = r["calls"][0]["hard"]
            for k in ("hard", "held", "acute", "misaligned"):
                t[f"no T-mesh: {k}"] += h.get(k, 0)
            continue
        t["traced runs"] += 1
        h, m = r["hard"], r.get("mechanism", {})
        for k in ("hard", "held", "misaligned", "acute"):
            t[k] += h.get(k, 0)
        for k in ("acute bound", "acute reach", "acute single-face", "acute apex-deg2", "acute apex-junction"):
            t[k] += m.get(k, 0)
        t["runs with acute > 0"] += h.get("acute", 0) > 0
        for k, v in (r.get("sector_origin") or {}).items():
            t[f"acute sectors: {k}"] += v
        for x in r.get("sectors") or []:
            t["acute sectors"] += 1
            t["acute sectors of one face"] += x.get("faces") == 1
        sh = (r.get("route3d") or {}).get("shares") or {}
        if sh.get("end stub") is not None:
            t["end stub, share summed"] += sh["end stub"]
            t["end stub, length (share x held)"] += sh["end stub"] * h.get("held", 0)
            t["runs with an end stub"] += sh["end stub"] > 0
        else:
            t["runs with no end-stub share (no held line, or X fails)"] += 1
        if sh.get("uncovered inside"):
            inside_solves.append((r["solve"], sh["uncovered inside"]))
            t["uncovered inside, length (share x held)"] += sh["uncovered inside"] * h.get("held", 0)
        b = r.get("B")
        if b:
            t["held quad edges"] += b["edges"]
            bad = b["not_two_quads"] + b["not_opposite"] + b["cracks"]
            t["held quad edges bad"] += bad
            if bad:
                b_bad_solves.append((r["solve"], bad))
        for i in (1, 2, 3, 4):
            v = r.get(f"line{i}")
            lines[f"line {i} {v}"] += 1
        i = r.get("input") or {}
        if i.get("marked input"):
            t["marked input"] += i["marked input"]
            t["marked lost before T (route 1)"] += i.get("marked R lost", 0)
            for k, v in (r.get("R_lost_marked_by_distance") or {}).items():
                t[f"of it {k}"] += v
    print(f"{argv[1]}: {len(rows)} runs audited")
    for k in sorted(t):
        v = t[k]
        print(f"  {k}: {round(v, 2) if isinstance(v, float) else v}")
    print("  no T-mesh by reason:", dict(reasons))
    print("  lines:", dict(sorted(lines.items())))
    print("  runs with uncovered inside > 0:", inside_solves[:20])
    print("  runs with bad held quad edges:", b_bad_solves[:20])


if __name__ == "__main__":
    main(sys.argv)
