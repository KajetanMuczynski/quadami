#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Quadami contributors
"""Sums of acute_filter_runs.records (exp/acute-filter c72358c7, imported unchanged) over a run folder's solves:
hard, constrained and acute-dropped length, and the acute sectors by kind (arm Q's `acute_sectors` record).

    acute_kinds.py ACUTE_FILTER_RUNS_PY ARM_RUN_DIR [ARM_RUN_DIR ...]
"""
import collections
import importlib.util
import os
import sys


def main(argv):
    sys.path.insert(0, os.path.dirname(os.path.abspath(argv[1])))
    spec = importlib.util.spec_from_file_location("acute_filter_runs_under_test", argv[1])
    af = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(af)
    for d in argv[2:]:
        rows = af.records(d)
        t = collections.Counter()
        for r in rows.values():
            for k, v in r.items():
                if isinstance(v, (int, float)) and not isinstance(v, bool):
                    t[k] += v
            t["solves"] += 1
            t["solves with acute drop"] += r.get("acute_rel_edge", 0) > 0
        print(os.path.basename(os.path.normpath(d)), {k: (round(v, 2) if isinstance(v, float) else v) for k, v in sorted(t.items())})


if __name__ == "__main__":
    main(sys.argv)
