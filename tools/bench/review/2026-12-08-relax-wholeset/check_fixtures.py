#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Quadami contributors
"""Do the re-made run folders hold the twelve fixtures' records? (README "Re-making the whole sets")

    check_fixtures.py RUN_DIR [RUN_DIR ...]

For every fixture tools/bench/gate/fixtures/SET/MESH/TARGET/uN/stages.jsonl.gz whose SET folder is in one of the
RUN_DIRs: the same file in the run folder, the fixture's records (non-blank lines) against the same line numbers; only `input` and keys ending in
`_seconds` may differ. Prints one line per fixture and a total.
"""
import glob
import gzip
import json
import os
import sys

HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "gate", "fixtures")


def strip(record):
    return {k: v for k, v in record.items() if k != "input" and not k.endswith("_seconds")}


def main(argv):
    same = differ = 0
    for path in sorted(glob.glob(os.path.join(HERE, "*/*/*/*/stages.jsonl.gz"))):
        relative = os.path.dirname(os.path.relpath(path, HERE))
        for run in argv[1:]:
            other = os.path.join(run, relative, "stages.jsonl")
            if os.path.isdir(os.path.join(run, relative.split(os.sep)[0])):
                break
        else:
            continue
        a = {i: json.loads(line) for i, line in enumerate(gzip.open(path)) if line.strip()}   # blank lines keep numbers
        b = open(other).read().splitlines() if os.path.exists(other) else []
        bad = [i for i in sorted(a) if i >= len(b) or strip(a[i]) != strip(json.loads(b[i]))]
        print(f"{relative}: records {sorted(a)} of the fixture against {len(b)} lines in the run; "
              f"{'same' if not bad else f'differ at {bad}'}")
        same += not bad
        differ += bool(bad)
    print(f"fixtures same {same}, differ {differ}")
    return 1 if differ else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
