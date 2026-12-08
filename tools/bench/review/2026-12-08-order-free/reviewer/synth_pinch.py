#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Quadami contributors
# Written by the fresh reviewer of docs/research/tracks/order-free-z.md (2026-12-08), copied unchanged but for
# this header and the import paths. Research probe, not part of the pipeline.
"""Counterexample 1 (mesh with border): a Z-shaped sheet of three rectangles.
   P = [1,5]x[3,6], M = [5,6]x[0,6] (the neck), Q = [6,10]x[0,3]; M gets width 0.
   A0, A1, A2, A4 hold (by my code and by classes.py's study); the layout is pinched at the class {(5,3),(6,3)}."""
import sys, json
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[3]))
import rev

# nodes: 0 (1,3) 1 (5,3) 2 (5,6) 3 (1,6) 4 (5,0) 5 (6,0) 6 (6,6) 7 (6,3) 8 (10,0) 9 (10,3)
E = [(0, 1, 4), (1, 2, 3), (2, 3, 4), (3, 0, 3), (4, 5, 0), (5, 7, 3), (7, 6, 3), (6, 2, 0), (4, 1, 3), (5, 8, 4), (8, 9, 3), (9, 7, 4)]
edges = [[a, b, float(x), 0, i, x, x] for i, (a, b, x) in enumerate(E)]
cells = [
    [[[0], [0]], [[1], [1]], [[2], [2]], [[3], [3]]],                 # P, 4 by 3
    [[[4], [4]], [[5, 6], [5, 7]], [[7], [6]], [[1, 8], [2, 1]]],     # M, 0 by 6
    [[[9], [5]], [[10], [8]], [[11], [9]], [[5], [7]]],               # Q, 4 by 3
]
dump = {"nodes": {str(n): [0, 4, 0, []] for n in range(10)}, "edges": edges, "cells": cells, "arcs": []}
json.dump(dump, open("pinch_dump.json", "w"))
m = rev.Model(dump)
out = {}
out.update(m.classes()); out.update(m.fibres()); out.update(m.layout()); out.update(m.bad)
print("sizes", m.size, "kinds", m.kind)
for k in sorted(out):
    if out[k]: print("  mine:", k, out[k])
print("  pinched classes:", [sorted(p for p, kk in m.cls.items() if kk == k) for k in m.pinched])
print("  fibres:", [(q, p, e) for u, q, p, e in m.fib])
import classes
theirs = classes.study(dump)
print("  classes.py study():", {k: v for k, v in theirs.items() if "(A" in k or "differ" in k}, "-> A-keys that fail:", {k: v for k, v in theirs.items() if "(A" in k and v})
