#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (c) 2026 Kajetan Muczynski and the Quadami contributors
"""Where the folded faces of the output appear (TODO 5.7, research).

    fold_ledger.py RUN_DIR SET [--only MESH] [--bad] [--islands N]

Reads runs made with `--experiment fold_ledger=1`. Per mesh, summed over its
runs and islands: the folded faces (with --bad: folded or twisted) after each
step from the raw extraction to the island's final mesh. Where an island was
finished both with and without crease slides, the steps of the finish that
was kept are taken. The last column is the report's own count for the whole
output. --islands N also lists the N islands with the most folded faces at
the end, with their chain.
"""
import argparse
import collections
import json
import pathlib

PASSES = ["smoothed", "split", "triangles", "merged", "switched", "fans", "diagonals", "doubles", "tris35", "corners",
          "highfans", "edgepairs", "cleaned"]
STEPS = ["raw", "holes_fixed", "repaired"] + PASSES + ["before_projection", "projected", "relaxed", "final"]


def island_chains(path, key):
    """{island: {step: count}} for one run, and the islands' final faces."""
    stages = collections.defaultdict(dict)
    for line in path.read_text().splitlines():
        record = json.loads(line)
        if "island" in record and record.get("stage") in ("fold_ledger", "extractor", "surface_projection",
                                                          "surface_relax", "fold_final"):
            # Only "extractor" can come twice for an island (a retry); its first record is the one of the
            # extraction the ledger belongs to: the chain it names agrees with `folded_before` of the
            # projection in every run checked, the last one's does not in a few.
            if "extractor" != record["stage"] or "extractor" not in stages[record["island"]]:
                stages[record["island"]][record["stage"]] = record
    chains = {}
    for island, found in stages.items():
        ledger = found.get("fold_ledger")
        final = found.get("fold_final")
        if ledger is None or final is None:
            continue
        slides = found.get("extractor", {}).get("crease_slides", -1)
        prefix = "plain_" if 0 == slides and "plain_cleaned_" + key in ledger else "slides_"
        chain = {step: ledger.get(step + "_" + key) for step in ("raw", "holes_fixed", "repaired")}
        for step in PASSES:
            chain[step] = ledger.get(prefix + step + "_" + key)
        projection = found.get("surface_projection", {})
        chain["before_projection"] = projection.get(key + "_before")
        chain["projected"] = projection.get(key + "_after")
        chain["relaxed"] = found.get("surface_relax", {}).get(key + "_after")
        chain["final"] = final.get(key)
        chain["faces"] = final.get("faces", 0)
        chain["raw_faces"] = ledger.get("raw_faces", 0)
        chains[island] = chain
    return chains


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("run_dir", type=pathlib.Path)
    parser.add_argument("set")
    parser.add_argument("--only")
    parser.add_argument("--bad", action="store_true", help="folded or twisted faces instead of folded ones")
    parser.add_argument("--islands", type=int, default=0)
    args = parser.parse_args()
    key = "bad" if args.bad else "folded"
    meshes = sorted(p.name for p in (args.run_dir / args.set).iterdir() if p.is_dir())
    print("mesh runs islands | " + " ".join(STEPS) + " | report")
    for mesh in meshes:
        if args.only and args.only != mesh:
            continue
        total = collections.Counter()
        runs = islands = reported = 0
        worst = []
        for path in sorted((args.run_dir / args.set / mesh).glob("*/*/stages.jsonl")):
            runs += 1
            output = json.loads((path.parent / "report.json").read_text())["output"]
            reported += (output.get("folded_or_twisted_faces") if args.bad else output.get("folded_faces")) or 0
            for island, chain in island_chains(path, key).items():
                islands += 1
                for step in STEPS:
                    total[step] += int(chain[step] or 0)
                worst.append((int(chain["final"] or 0), "/".join(path.parts[-3:-1]), island, chain))
        print(mesh, runs, islands, "|", " ".join(str(total[step]) for step in STEPS), "|", reported)
        for final, run, island, chain in sorted(worst, key=lambda row: -row[0])[: args.islands]:
            print("   %s island %s faces %d (raw %d): %s" % (run, island, chain["faces"], chain["raw_faces"],
                                                             " ".join(str(int(chain[step] or 0)) for step in STEPS)))


if __name__ == "__main__":
    main()
