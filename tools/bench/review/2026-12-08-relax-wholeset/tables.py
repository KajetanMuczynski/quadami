#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Quadami contributors
"""Per-set tables of the whole-set run of quad-relax-guard (session note 2026-12-08-relax-wholeset).

    tables.py SET RELAX.jsonl [RELAX.jsonl ...] --slice SLICE.jsonl

Reads `tmesh_relax.py run` and `tmesh_slice.py run` outputs of one set (several relax files: shards). Prints the
totals over all relaxed solves and over those whose slice passed X1, the solves that break line 1, and per line the
solves that break it. No number is changed: sums of the rows' own fields.
"""
import json
import sys


def main(argv):
    set_name = argv[1]
    slice_path = argv[argv.index("--slice") + 1]
    files = [a for a in argv[2:argv.index("--slice")]]
    rows = [json.loads(line) for f in files for line in open(f)]
    names = [r["solve"] for r in rows]
    assert len(names) == len(set(names)), "a solve twice"
    x1 = {}
    for line in open(slice_path):
        s = json.loads(line)
        x1[s["solve"]] = "s1t" in s and not any(s.get("x1", {"no X1": 1}).values())
    done = [r for r in rows if "quads" in r]
    print(f"{set_name}: {len(rows)} solves, relaxed {len(done)}, not relaxed {len(rows) - len(done)}; "
          f"relaxed although X1 fails: {sum(1 for r in done if not x1[r['solve']])}")
    for label, part in (("all relaxed", done), ("X1 holds", [r for r in done if x1[r["solve"]]])):
        line1 = [r for r in part if any(r["line1"].values())]
        print(f"  {label}: solves {len(part)}, quads {sum(r['quads'] for r in part)}, "
              f"folded {sum(r['folded'][0] for r in part)} -> {sum(r['folded'][1] for r in part)}, "
              f"facing {sum(r['facing'][0] for r in part)} -> {sum(r['facing'][1] for r in part)}, "
              f"new folded or degenerate (line 1) {sum(r['line1']['quads folded or degenerate after that were not folded before'] for r in part)} "
              f"on {len(line1)} solves, more folded after than before on {sum(r['line1']['more folded after than before'] for r in part)}, "
              f"held vertices moved {sum(r['line2']['held vertices moved'] for r in part)}, "
              f"off surface {sum(r['line3']['vertices off the surface'] for r in part)}, "
              f"line 2b fails before {sum(r['line2b']['cover along H before differs from H'] for r in part)} / after "
              f"{sum(r['line2b']['cover along H after differs from H'] for r in part)}, "
              f"2b changed by the step {sum(1 for r in part if r['cover_along'][0] != r['cover_along'][1])}, "
              f"solves at the sweep cap {sum(1 for r in part if r['sweeps'] == 50)}, relax seconds {sum(r['seconds'] for r in part):.0f}")
    for r in done:
        if any(r["line1"].values()):
            print(f"    line 1 broken: {r['solve']} X1 {'holds' if x1[r['solve']] else 'fails'} folded {r['folded']} "
                  f"facing {r['facing']} new {r['line1']['quads folded or degenerate after that were not folded before']}")
    for r in rows:
        if "quads" not in r:
            print(f"    not relaxed: {r['solve']}: {r.get('skipped', '')[:100]}")


if __name__ == "__main__":
    main(sys.argv)
