#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Quadami contributors
"""Review of numbers-are-a-mesh: hand-made T-mesh dumps through numbers_mesh.build, and the fixtures'
complexes through an index-storage model written here (not numbers_mesh's counts).

    synthetic_tmesh.py [FIXTURE_RUN_DIR]

Dump format as numbers_mesh.py reads it: edges [n0, n1, length, _, _, _, x]; a cell is four sides, each
(edge list, start-node list) in the side's direction.
"""
import collections
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", ".."))
import numbers_mesh as N  # noqa: E402
import tmesh_embed as E  # noqa: E402


def storage(corners, E_map):
    """What a vertex-indexed reader gets back unchanged (same model as enumerate_maps.py)."""
    why = []
    if any(len(set(f)) < 4 for f in corners):
        why.append("corner twice")
    directed = collections.Counter((f[k], f[(k + 1) % 4]) for f in corners for k in range(4))
    if any(n > 1 for n in directed.values()):
        why.append("directed side twice")
    und = {frozenset(d) for d in directed}
    if len(und) != E_map:
        why.append(f"edges {len(und)} != {E_map}")
    if any(n > 1 for n in collections.Counter(frozenset(f) for f in corners).values()):
        why.append("two quads on one vertex set")
    return why or "held"


def one_quad_sphere():
    # quad (R, P, R, Q): sides R->P and P->R are one T-mesh edge, R->Q and Q->R the other
    R, P, Q = 0, 1, 2
    edges = [[R, P, 1.0, 0, 0, 0, 1], [R, Q, 1.0, 0, 0, 0, 1]]
    cells = [[[[0], [R]], [[0], [P]], [[1], [R]], [[1], [Q]]]]
    return {"edges": edges, "cells": cells}


def main(argv):
    out, corners, _ = N.build(one_quad_sphere())
    keep = {k: v for k, v in out.items() if k != "short cycles"}
    print("one-quad sphere (T-mesh: 1 cell 1x1, 2 edges, 3 nodes):", keep)
    print("   storage model:", storage(corners, out["E"]))
    print("   definition numbers-are-a-mesh-1: (a) holds" if not any(out.get(k) for k in (
        "units glued the same way round", "T-mesh nodes split over several vertices",
        "points made of several vertices (pinch)", "units not on one or two quad sides")) and out["euler"] == 2
        else "   (a) fails", "| (b) simple:", not out["edges from a point to itself"] and not out["pairs of points joined by more than one edge"],
        "| (c) not a pillow:", out["quads"] != 2)
    if len(argv) > 1:
        for name, index, record in E.records(argv[1], "closed"):
            o, c, _ = N.build(json.loads(record["tq_dump"]))
            print(f"{name}#{index}: quads {o['quads']} simple {not o['edges from a point to itself'] and not o['pairs of points joined by more than one edge']} storage {storage(c, o['E'])}")
        for name, index, record in E.records(argv[1], "primitives"):
            o, c, _ = N.build(json.loads(record["tq_dump"]))
            print(f"{name}#{index}: quads {o['quads']} simple {not o['edges from a point to itself'] and not o['pairs of points joined by more than one edge']} storage {storage(c, o['E'])}")


if __name__ == "__main__":
    main(sys.argv)
