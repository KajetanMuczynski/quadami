#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Quadami contributors
"""Per mesh and target, what the runs of one ab.py arm did (research, TODO 5.7).

    run_summary.py RUN_DIR SET [--by mesh|target|set]

RUN_DIR is `$AR_WORK/runs/<key>[+hash]`. Reads every run's report.json and stages.jsonl and prints:
runs; folded faces (sum) and runs with 5 or more; non-quads; runs where an island was extracted by
tracing (libQEx refused its map); the largest count of flipped triangles after rounding; runs whose
rounded energy is 2.5 times the continuous one or more (first cover solve of the run); marked lines
dropped by the fold fallback over marked lines, and runs that kept every line.
"""
import collections
import glob
import json
import sys


def summarise(run_dir, set_name, by):
    rows = collections.defaultdict(lambda: collections.Counter())
    for folder in sorted(glob.glob(f"{run_dir}/{set_name}/*/*/u*")):
        mesh, target = folder.split("/")[-3], folder.split("/")[-2]
        key = {"mesh": (mesh, target), "target": (target,), "set": ()}[by]
        row = rows[key]
        row["runs"] += 1
        try:
            output = json.load(open(folder + "/report.json"))["output"]
        except (OSError, ValueError, KeyError):
            row["failed"] += 1
            continue
        folded = output.get("folded_faces") or 0
        row["folded"] += folded
        row["runs_5_folded"] += folded >= 5
        row["non_quads"] += output.get("non_quads") or 0
        traced = False
        dropped = chains = 0
        ratio = None
        flips = 0
        for line in open(folder + "/stages.jsonl"):
            record = json.loads(line)
            stage = record.get("stage")
            if stage == "extractor" and record.get("used") == "trace":
                traced = True
            elif stage == "island" and record.get("marked_chains", 0) > 0:
                dropped += record.get("marked_chains_dropped", 0)
                chains += record["marked_chains"]
            elif stage == "cover_result":
                flips = max(flips, int(record.get("rounded_flipped", 0)))
                if ratio is None and record.get("continuous_energy", 0) > 0 and "rounded_energy" in record:
                    ratio = record["rounded_energy"] / record["continuous_energy"]
        row["runs_traced"] += traced
        row["max_rounded_flips"] = max(row["max_rounded_flips"], flips)
        row["runs_energy_2.5"] += ratio is not None and ratio >= 2.5
        row["lines_dropped"] += dropped
        row["lines"] += chains
        row["runs_all_lines_kept"] += chains > 0 and dropped == 0
        row["runs_marked"] += chains > 0
    return rows


def main():
    by = "mesh"
    args = sys.argv[1:]
    if "--by" in args:
        by = args[args.index("--by") + 1]
        del args[args.index("--by") : args.index("--by") + 2]
    run_dir, set_name = args
    for key, row in sorted(summarise(run_dir.rstrip("/"), set_name, by).items()):
        share = f"{100.0 * row['lines_dropped'] / row['lines']:.0f} %" if row["lines"] else "-"
        print(
            f"{' '.join(key) or set_name}: runs {row['runs']} failed {row['failed']} folded {row['folded']}"
            f" runs5+ {row['runs_5_folded']} non-quads {row['non_quads']} traced {row['runs_traced']}"
            f" max-rounded-flips {row['max_rounded_flips']} energy2.5+ {row['runs_energy_2.5']}"
            f" lines-dropped {row['lines_dropped']}/{row['lines']} ({share})"
            f" all-kept {row['runs_all_lines_kept']}/{row['runs_marked']}"
        )


if __name__ == "__main__":
    main()
