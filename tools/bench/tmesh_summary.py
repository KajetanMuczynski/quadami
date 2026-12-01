#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (c) 2026 Kajetan Muczynski and the Quadami contributors
"""What `--experiment tmesh=1` measured (TODO 5.7, research, part B).

    tmesh_summary.py RUN_DIR SET [--runs] [--identical OTHER_RUN_DIR]

Per cover solve the T-mesh of the map before rounding was traced and
checked against the lines of docs/sessions/2026-12-01-plan-part-b-tmesh.md:

  B1  every cell has four corners in the map
  B2  nodes - arcs + cells equals the Euler characteristic
  B3  opposite sides of every cell are equally long (1e-6 of the longest)
  B4  every held or border edge lies on a T-mesh arc
  B5  with --identical: every out.obj is byte-identical to OTHER_RUN_DIR's

A solve whose map does not meet the contract (a bad face, or a cone wound
differently from the field) is not traced and is counted. A solve that meets
the contract and still was not traced counts as a failure of the tracer.
"""
import argparse
import collections
import json
import pathlib

REASONS = {
    0: "traced",
    1: "exact copy not seamless",
    2: "bad face in the exact copy",
    3: "bad face after the one-unit move",
    4: "non-manifold vertex",
    5: "a path did not end",
    6: "anomaly",
    7: "winding contract not met",
    8: "no exact copy",
}


def solves(path):
    for line in path.read_text().splitlines():
        record = json.loads(line)
        if "tmesh_traced" in record:
            yield record


def classify(record):
    reason = int(record["tmesh_reason"])
    float_bad = int(record.get("continuous_flipped", 0)) + int(record.get("continuous_degenerate", 0))
    if reason == 0:
        return "traced"
    if reason == 7 or float_bad > 0:
        return "contract"
    return "tracer"


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("run_dir", type=pathlib.Path)
    parser.add_argument("set")
    parser.add_argument("--runs", action="store_true", help="one line per run")
    parser.add_argument("--identical", type=pathlib.Path, help="run folder of the same arm without the switch")
    args = parser.parse_args()
    root = args.run_dir / args.set
    total = collections.Counter()
    reasons = collections.Counter()
    worst = 0.0
    area_worst = 0.0
    runs = 0
    runs_without_contract = 0
    different = []
    for path in sorted(root.glob("*/*/u*/stages.jsonl")):
        runs += 1
        row = collections.Counter()
        for record in solves(path):
            kind = classify(record)
            row["solves"] += 1
            row[kind] += 1
            reasons[REASONS.get(int(record["tmesh_reason"]), "?") + ("" if kind != "tracer" else " (contract met)")] += 1
            if kind != "traced":
                continue
            row["cells"] += int(record["tmesh_cells"])
            row["b1"] += int(record["tmesh_b1_not_four_corners"]) + int(record["tmesh_b1_non_axis"])
            row["b1_non_axis"] += int(record["tmesh_b1_non_axis"])
            row["b2"] += int(record["tmesh_b2_euler_defect"] != 0)
            row["b3"] += int(record["tmesh_b3_unequal_sides"])
            row["b4"] += int(record["tmesh_b4_off_arcs"])
            row["paths"] += int(record["tmesh_traces"])
            row["start_points"] += int(record["tmesh_start_points"])
            row["arcs"] += int(record["tmesh_arcs"])
            row["ties"] += int(record["tmesh_ties"])
            row["border_unaligned"] += int(record["tmesh_border_unaligned"])
            row["held_unaligned"] += int(record["tmesh_held_unaligned"])
            row["seconds"] += record["tmesh_seconds"]
            row["solves_failing"] += int(
                record["tmesh_b1_not_four_corners"] + record["tmesh_b1_non_axis"] + record["tmesh_b3_unequal_sides"]
                + record["tmesh_b4_off_arcs"] > 0 or record["tmesh_b2_euler_defect"] != 0)
            worst = max(worst, record["tmesh_b3_worst"])
            if "tmesh_map_area" in record:
                row["area_checked"] += 1
                area_worst = max(area_worst, abs(record["tmesh_cell_area"] - record["tmesh_map_area"]) / record["tmesh_map_area"])
        runs_without_contract += row["contract"] > 0
        if args.identical:
            other = args.identical / path.relative_to(args.run_dir).parent / "out.obj"
            mine = path.parent / "out.obj"
            same = mine.exists() == other.exists() and (not mine.exists() or mine.read_bytes() == other.read_bytes())
            row["b5"] = 0 if same else 1
            if not same:
                different.append(str(path.parent.relative_to(root)))
        if args.runs:
            print(f"{str(path.parent.relative_to(root)):44s} solves {row['solves']:2d} traced {row['traced']:2d} "
                  f"contract {row['contract']:2d} tracer {row['tracer']:2d}  cells {row['cells']:5d}  "
                  f"B1 {row['b1']:4d} B2 {row['b2']} B3 {row['b3']} B4 {row['b4']}"
                  + (f" B5 {row['b5']}" if args.identical else ""))
        total.update(row)
    print(f"\n{root}: {runs} runs, {total['solves']} cover solves")
    print(f"  traced {total['traced']}, contract not met {total['contract']}, "
          f"contract met but not traced {total['tracer']}")
    for name, count in sorted(reasons.items(), key=lambda item: -item[1]):
        print(f"    {count:5d}  {name}")
    print(f"  runs with a solve that does not meet the contract: {runs_without_contract} of {runs}")
    if total["traced"]:
        print(f"  traced solves: {total['start_points']} start points, {total['paths']} paths, {total['arcs']} arcs, "
              f"{total['cells']} cells, {total['ties']} ties, {total['seconds']:.1f} s")
        print(f"  B1 cells not four-cornered: {total['b1']} (of them next to an edge off the map's lines: "
              f"{total['b1_non_axis']}; border edges off the lines {total['border_unaligned']}, "
              f"held edges off the lines {total['held_unaligned']})")
        print(f"  B2 solves with the wrong Euler characteristic: {total['b2']}")
        print(f"  B3 cells with unequal opposite sides: {total['b3']} (largest relative difference {worst:.3g})")
        print(f"  B4 held or border edges on no arc: {total['b4']}")
        if total["area_checked"]:
            print(f"  area check ({total['area_checked']} solves): the cells' width x height summed differs from the "
                  f"map's triangle area by at most {area_worst:.3g} (relative)")
        print(f"  traced solves failing any of B1-B4: {total['solves_failing']} of {total['traced']}")
    if args.identical:
        print(f"  B5 outputs that differ from {args.identical}: {total['b5']} {different[:8]}")
    failed = total["tracer"] + total["solves_failing"] + (total["b5"] if args.identical else 0)
    print("  VERDICT:", "FAIL" if failed else ("PASS" if total["traced"] else "nothing traced"),
          "" if args.identical else "(B5 not checked: pass --identical)")


if __name__ == "__main__":
    main()
