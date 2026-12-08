#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Quadami contributors
# Written by the fresh reviewer of docs/research/tracks/order-free-z.md (2026-12-08), copied unchanged but for
# this header and the import paths. Research probe, not part of the pipeline.
"""Probe code path only (not a whole surface): a zero strip 0 by 2 whose two long sides pass the SAME node at height 1.
Its rung at height 1 is a closed path from that node to itself. classes.py skips classes of one lattice point before it counts loops."""
import sys
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[1])); sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[3]))
import rev, classes
# nodes: 0 m1, 1 n1, 2 n2, 3 n3, 4 m3
E = [(0, 1, 0), (1, 2, 1), (2, 3, 1), (3, 4, 0), (4, 2, 1), (2, 0, 1)]
edges = [[a, b, float(x), 0, i, x, x] for i, (a, b, x) in enumerate(E)]
cells = [[[[0], [0]], [[1, 2], [1, 2]], [[3], [3]], [[4, 5], [4, 2]]]]
dump = {"nodes": {str(n): [0, 4, 0, []] for n in range(5)}, "edges": edges, "cells": cells, "arcs": []}
m = rev.Model(dump); c = m.classes()
print("mine: A1 failures", c["A1: classes with first homology (GF2)"], "of which in classes of one lattice point", c["A1 failures in classes of ONE lattice point"])
t = classes.study(dump)
print("classes.py: classes that are not trees (A1):", t["classes that are not trees (A1)"])
