#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (c) 2026 Kajetan Muczynski and the Quadami contributors
"""What `--experiment continuous_repair=1` measured (TODO 5.7, research).

    repair_summary.py RUN_DIR SET [--runs]

Per run, summed over its cover solves: faces of the relaxed cover that are
flipped or degenerate, cones and regular vertices wound differently from
what the cross field asks, before the repair, after the untangler around the
bad faces (as it runs after rounding) and after the untangler over the whole
island. A run is clean when all three counts are zero.
"""
import argparse
import json
import pathlib

STAGES = ("continuous", "repaired_local", "repaired_whole")


def run_counts(path):
    counts = {stage: [0, 0, 0] for stage in STAGES}
    extra = {"solves": 0, "pinned": 0, "seconds": 0.0, "measured": 0}
    for line in path.read_text().splitlines():
        record = json.loads(line)
        if "continuous_flipped" not in record:
            continue
        extra["solves"] += 1
        extra["measured"] += "repaired_whole_flipped" in record
        extra["pinned"] += int(record.get("repaired_whole_untangle_pinned_faces", 0))
        extra["seconds"] += record.get("repaired_whole_seconds", 0.0) + record.get("repaired_local_seconds", 0.0)
        for stage in STAGES:
            counts[stage][0] += int(record.get(stage + "_flipped", 0)) + int(record.get(stage + "_degenerate", 0))
            counts[stage][1] += int(record.get(stage + "_miswound_cones", 0))
            counts[stage][2] += int(record.get(stage + "_miswound_regular", 0))
    return counts, extra


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("run_dir", type=pathlib.Path)
    parser.add_argument("set")
    parser.add_argument("--runs", action="store_true", help="one line per run")
    args = parser.parse_args()
    paths = sorted((args.run_dir / args.set).glob("*/*/*/stages.jsonl"))
    total = {stage: [0, 0, 0] for stage in STAGES}
    clean = {stage: 0 for stage in STAGES}
    unmeasured = pinned = 0
    seconds = 0.0
    for path in paths:
        counts, extra = run_counts(path)
        unmeasured += extra["measured"] < extra["solves"]
        pinned += extra["pinned"]
        seconds += extra["seconds"]
        for stage in STAGES:
            clean[stage] += not any(counts[stage])
            for i in range(3):
                total[stage][i] += counts[stage][i]
        if args.runs:
            name = "/".join(path.parts[-4:-1])
            print(name, " | ".join("%s %d/%d/%d" % (stage, *counts[stage]) for stage in STAGES), "pinned %d" % extra["pinned"])
    print("%s: %d runs, %d not measured, %.0f s in the repair, %d faces degenerate by the constraints" % (args.set, len(paths), unmeasured, seconds, pinned))
    print("stage            clean runs  bad faces  cones wound wrong  regular wound wrong")
    for stage in STAGES:
        print("%-16s %10d %10d %18d %20d" % (stage, clean[stage], *total[stage]))


if __name__ == "__main__":
    main()
