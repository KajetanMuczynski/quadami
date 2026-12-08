#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Quadami contributors
"""The claim of track lines-followed (f2a51df8) on the whole sets, from `lines_followed.py run` output, unchanged.

    lines_claim.py SET OUT.jsonl [OUT.jsonl ...]

Claim (coordinator, 12-08): every grid unit along a held line yields one quad edge; the only shortfalls are stubs
at reduced (non-critical) line ends or pieces step Z dropped. Per solve it breaks when any of these holds:
  missing >= 1 or gap >= 1 (a unit with no quad edge);
  a share of held length in class N, S, X or gap above 0 (lost other than in Z);
  a line end not whole at a critical node;
  a line end not whole at no node, on a solve where step Z lost or removed no held length.
"""
import collections
import json
import sys


def main(argv):
    rows = [json.loads(line) for f in argv[2:] for line in open(f)]
    assert len({r["solve"] for r in rows}) == len(rows), "a solve twice"
    done = [r for r in rows if "quads" in r]
    total, broken = collections.Counter(), []
    for r in done:
        ends = r.get("ends not whole, by T-mesh vertex", {})
        z_lost = r.get("z_lost_length", 0) > 0 or r.get("z_removed", 0) > 0
        why = []
        if r.get("missing", 0) or r.get("gap", 0):
            why.append(f"missing {r.get('missing', 0)} gap {r.get('gap', 0)}")
        lost = {k: r["classes"][k] for k in ("N", "S", "X", "gap") if r["classes"].get(k)}
        if lost:
            why.append(f"held length lost in {lost}")
        if ends.get("critical node"):
            why.append(f"{ends['critical node']} ends not whole at a critical node")
        if ends.get("no node") and not z_lost:
            why.append(f"{ends['no node']} ends not whole at no node, no Z loss")
        for k in ("expected", "present", "missing", "gap", "cross edges", "stub ends"):
            total[k] += r.get(k, 0)
        for k, v in ends.items():
            total["ends not whole: " + k] += v
        total["solves with Z loss"] += z_lost
        if why:
            broken.append((r["solve"], why))
    print(f"{argv[1]}: {len(rows)} solves, route P on {len(done)}, skipped {len(rows) - len(done)}; {dict(total)}")
    print(f"  claim holds on {len(done) - len(broken)} of {len(done)}; breaks on {len(broken)}")
    for name, why in broken:
        print("   ", name, "; ".join(why))
    for r in rows:
        if "quads" not in r:
            print("    skipped:", r["solve"], str(r.get("skipped"))[:100])


if __name__ == "__main__":
    main(sys.argv)
