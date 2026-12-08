#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Quadami contributors
"""Where the slice's folded quads sit: at a node, on a wall, or inside cells (track step-o; read-only count;
research, TODO 5.7).

    tmesh_foldplace.py RUN_DIR SET --qex PATH_TO_qex_map [--optimise newton] [--only NAME] [--runs]

Each quad corner of the slice's output is a whole-number point of some cell's map (the cell is w x h, its corners
at whole numbers). Every whole-number point inside a map triangle is laid onto the surface by the triangle's
barycentric coordinates and labelled in its cell: "node" if it is one of the cell's nodes (`reading` places), "wall"
if it is on the cell's border elsewhere, "inside" otherwise. Output corners are matched to these points by their 3D
place (nearest, within 1e-7 of the model's size). A quad is labelled by its most fixed corner: node, then wall,
then inside. In step O version 1 the places of nodes and wall vertices are fixed; a quad with every corner inside
is shaped by inner places only. Nothing is changed.
"""
import collections
import json
import os
import sys
import tempfile

import numpy as np
import scipy.spatial

import tmesh_embed as E
import tmesh_slice as S
import tmesh_zero as Z

TOUCH = 1e-9      # in cells: on the border, or inside a triangle
RANK = {"node": 0, "wall": 1, "inside": 2}


def perimeter_point(s, w, h):
    around = 2 * (w + h)
    s %= around
    if s <= w:
        return (s, 0.0)
    if s <= w + h:
        return (w, s - w)
    if s <= 2 * w + h:
        return (w - (s - w - h), h)
    return (0.0, h - (s - 2 * w - h))


def grid_points(maps, reading, points):
    """Whole-number points of every cell's map, with their 3D places and labels."""
    where, label = [], []
    for cell, uv, local, _, _, place3, _, _ in maps.out:
        cyc, at, places, w, h = reading[cell]
        nodes = {tuple(round(c) for c in perimeter_point(p, w, h)) for p in places}
        for t in local:
            q = np.array([uv[x] for x in t], dtype=float)
            p3 = np.array([place3[x] for x in t], dtype=float)
            lo, hi = np.floor(q.min(axis=0) - TOUCH), np.ceil(q.max(axis=0) + TOUCH)
            m = np.array([[q[1][0] - q[0][0], q[2][0] - q[0][0]], [q[1][1] - q[0][1], q[2][1] - q[0][1]]])
            det = m[0, 0] * m[1, 1] - m[0, 1] * m[1, 0]
            if det <= 0.0:
                continue
            inv = np.array([[m[1, 1], -m[0, 1]], [-m[1, 0], m[0, 0]]]) / det
            for gx in range(int(lo[0]), int(hi[0]) + 1):
                for gy in range(int(lo[1]), int(hi[1]) + 1):
                    b1, b2 = inv @ (np.array([gx, gy], dtype=float) - q[0])
                    if b1 < -TOUCH or b2 < -TOUCH or b1 + b2 > 1 + TOUCH:
                        continue
                    if (gx, gy) in nodes:
                        kind = "node"
                    elif gx <= TOUCH or gy <= TOUCH or gx >= w - TOUCH or gy >= h - TOUCH:
                        kind = "wall"
                    else:
                        kind = "inside"
                    where.append((1 - b1 - b2) * p3[0] + b1 * p3[1] + b2 * p3[2])
                    label.append(kind)
    return np.array(where), label


def run(argv):
    import metrics
    run_dir, set_name = argv[1], argv[2]
    qex = argv[argv.index("--qex") + 1]
    optimise = "--optimise" in argv
    only = [argv[i + 1] for i, a in enumerate(argv) if a == "--only"]
    if optimise:
        import tmesh_optimise as O
    folded, every, unmatched, solves = collections.Counter(), collections.Counter(), 0, 0
    for name, index, record in E.records(run_dir, set_name):
        if not record.get("tq_dump") or (only and not any(o in name for o in only)):
            continue
        g, dump = E.parse(record["tgeom"]), json.loads(record["tq_dump"])
        zero = Z.Zero(g, *Z.embeddings(g, "split"), dump)
        if zero.run():
            continue
        reading, _ = zero.read()
        maps = Z.ZeroMaps(zero, g["unit"])
        maps.run(reading)
        if optimise:
            O.optimise(maps, collections.Counter())
        points, tris = S.assemble(maps)
        with tempfile.TemporaryDirectory() as folder:
            V, Q = S.extract(qex, points, tris, os.path.join(folder, "out.obj"))
        if V is None or not Q:
            continue
        solves += 1
        V = np.array(V)
        where, label = grid_points(maps, reading, points)
        size = float(np.ptp(np.array(points), axis=0).max())
        d, k = scipy.spatial.cKDTree(where).query(V)
        far = d > 1e-7 * size
        unmatched += int(far.sum())
        # several grid points can share a 3D place (a point on a wall is in two cells): the most fixed label wins
        tree = scipy.spatial.cKDTree(where)
        kind = []
        for v in range(len(V)):
            near = tree.query_ball_point(V[v], 1e-7 * size)
            kind.append(min((label[i] for i in near), key=RANK.get) if near else "unmatched")
        mask = metrics.folded_mask(V, [list(q) for q in Q])[0]
        here = collections.Counter()
        for n, q in enumerate(Q):
            worst = min((kind[v] for v in q), key=lambda x: RANK.get(x, -1))
            every[worst] += 1
            if mask[n]:
                folded[worst] += 1
                here[worst] += 1
        if "--runs" in argv:
            print(f"{name}#{index}: {len(Q)} quads, folded {int(mask.sum())}: {dict(here)}; folded faces "
                  f"{[(int(n), min((kind[v] for v in Q[n]), key=lambda x: RANK.get(x, -1))) for n in np.nonzero(mask)[0]]}",
                  flush=True)
    arm = "with O (newton)" if optimise else "without O"
    print(f"\n{run_dir}/{set_name}, {arm}: {solves} solves with a quad mesh; output corners not matched: {unmatched}")
    print("| a quad's most fixed corner | folded quads | all quads |")
    print("|---|---|---|")
    for k in ("node", "wall", "inside", "unmatched"):
        if every[k] or folded[k]:
            print(f"| {k} | {folded[k]} | {every[k]} |")


if __name__ == "__main__":
    run(sys.argv)
