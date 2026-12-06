# SPDX-License-Identifier: GPL-3.0-or-later
"""Reviewer's shared helpers (step Z review, 2026-12-03). Nothing here writes model data."""
import json
import os
import sys

BENCH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
sys.path.insert(0, BENCH)
import tmesh_embed as E   # noqa: E402
import tmesh_zero as Z    # noqa: E402

# The research gate (tools/bench/research_gate.py) points these at its own run folder and set.
RUN = os.environ.get("GATE_RUN", "/home/claude/ar-work/runs/7d1b6062a7c5+e9f4d5ca")
SET = os.environ.get("GATE_SET", "axe")


def solves(limit=None, only=None):
    n = 0
    for name, index, record in E.records(RUN, SET):
        if not record.get("tq_dump"):
            continue
        tag = f"{name}#{index}"
        if only and only not in tag:
            continue
        if limit is not None and n >= limit:
            return
        n += 1
        yield tag, record, E.parse(record["tgeom"]), json.loads(record["tq_dump"])


def arg(argv, flag, default=None, cast=str):
    return cast(argv[argv.index(flag) + 1]) if flag in argv else default


class UF:
    def __init__(self):
        self.up = {}

    def find(self, a):
        up = self.up
        if a not in up:
            up[a] = a
            return a
        r = a
        while up[r] != r:
            r = up[r]
        while up[a] != r:
            up[a], a = r, up[a]
        return r

    def join(self, a, b):
        a, b = self.find(a), self.find(b)
        if a != b:
            self.up[a] = b
