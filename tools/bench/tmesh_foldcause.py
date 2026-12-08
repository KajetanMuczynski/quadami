#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Quadami contributors
"""Which step makes each folded quad of the slice (track step-o; read-only; research, TODO 5.7).

    tmesh_foldcause.py RUN_DIR SET --qex PATH_TO_qex_map [--only NAME]

The rule was written before this script ran: `docs/research/tracks/step-o.md`, "Attribution of the fixtures'
folded quads". Arms `none` and `newton` (step O version 1) from the same maps; a quad is known in both arms by its
cell and the whole-number points of its corners. Folded by two routes: `metrics.folded_mask` and `own_folded` below.
For each quad folded without O: map (a map triangle under it is not positive), surface (a surface triangle under it
faces more than 90 degrees away from the quad), or placement (neither). Nothing is changed.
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
from tmesh_foldplace import RANK, TOUCH, perimeter_point
from tmesh_repair import SMALL, exactly_positive


def own_folded(V, Q):
    """Our own fold test, apart from metrics.py: at some corner the cross product of its two edges points against
    the quad's area vector, or has length zero."""
    out = []
    for q in Q:
        P = V[list(q)]
        n = len(q)
        area = sum(np.cross(P[k], P[(k + 1) % n]) for k in range(n))
        bad = False
        for k in range(n):
            c = np.cross(P[(k + 1) % n] - P[k], P[k - 1] - P[k])
            if np.dot(c, c) == 0.0 or np.dot(c, area) <= 0.0:
                bad = True
        out.append(bad)
    return np.array(out)


def grid(maps, reading):
    """Whole-number points of every cell's map: 3D place, (cell, gx, gy), label."""
    where, key, label = [], [], []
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
                    kind = "node" if (gx, gy) in nodes else \
                        "wall" if gx <= TOUCH or gy <= TOUCH or gx >= w - TOUCH or gy >= h - TOUCH else "inside"
                    where.append((1 - b1 - b2) * p3[0] + b1 * p3[1] + b2 * p3[2])
                    key.append((cell, gx, gy))
                    label.append(kind)
    return np.array(where), key, label


def arm(record, optimise):
    g, dump = E.parse(record["tgeom"]), json.loads(record["tq_dump"])
    zero = Z.Zero(g, *Z.embeddings(g, "split"), dump)
    if zero.run():
        return None
    reading, _ = zero.read()
    maps = Z.ZeroMaps(zero, g["unit"])
    maps.run(reading)
    if optimise:
        import tmesh_optimise as O
        O.optimise(maps, collections.Counter())
    points, tris = S.assemble(maps)
    with tempfile.TemporaryDirectory() as folder:
        V, Q = S.extract(QEX, points, tris, os.path.join(folder, "out.obj"))
    if V is None or not Q:
        return None
    return maps, reading, np.array(V), Q, float(np.ptp(np.array(points), axis=0).max())


def quads(maps, reading, V, Q, size):
    """Per quad: (identity, cell, its corners' whole-number points in that cell, most fixed label)."""
    import metrics
    where, key, label = grid(maps, reading)
    tree = scipy.spatial.cKDTree(where)
    near = [tree.query_ball_point(V[v], 1e-7 * size) for v in range(len(V))]
    out = []
    for q in Q:
        cells = set.intersection(*({key[i][0] for i in near[v]} for v in q)) if all(near[v] for v in q) else set()
        kind = min((label[i] for v in q for i in near[v]), key=RANK.get, default="unmatched")
        if not cells:
            out.append((None, None, None, kind))
            continue
        cell = min(cells)
        corners = tuple(sorted(next((key[i][1], key[i][2]) for i in near[v] if key[i][0] == cell) for v in q))
        out.append(((cell, corners), cell, corners, kind))
    return out, metrics.folded_mask(V, [list(q) for q in Q])[0], own_folded(V, Q)


def step_of(maps, cell, corners, V, quad):
    """The rule's a, b, c for one quad folded without O."""
    entry = next(e for e in maps.out if e[0] == cell)
    _, uv, local, _, _, place3, _, _ = entry
    xs, ys = [c[0] for c in corners], [c[1] for c in corners]
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    P = V[list(quad)]
    area = sum(np.cross(P[k], P[(k + 1) % len(quad)]) for k in range(len(quad)))
    surface = False
    for t in local:
        q = [uv[x] for x in t]
        if max(p[0] for p in q) <= x0 or min(p[0] for p in q) >= x1 or max(p[1] for p in q) <= y0 or min(p[1] for p in q) >= y1:
            continue
        a, b, c = q
        if 0.5 * ((b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])) < SMALL and not exactly_positive(a, b, c):
            return "map (T)"
        p = [np.array(place3[x], dtype=float) for x in t]
        if np.dot(np.cross(p[1] - p[0], p[2] - p[0]), area) < 0.0:
            surface = True
    return "surface" if surface else "placement"


def main(argv):
    global QEX
    run_dir, set_name = argv[1], argv[2]
    QEX = argv[argv.index("--qex") + 1]
    only = [argv[i + 1] for i, a in enumerate(argv) if a == "--only"]
    table, disagree = collections.Counter(), []
    for name, index, record in E.records(run_dir, set_name):
        if not record.get("tq_dump") or (only and not any(o in name for o in only)):
            continue
        a, b = arm(record, False), arm(record, True)
        if a is None or b is None:
            print(f"{name}#{index}: no quad mesh in an arm", flush=True)
            continue
        qa, ma, oa = quads(*a)
        qb, mb, ob = quads(*b)
        for arm_name, m, o in (("none", ma, oa), ("newton", mb, ob)):
            if (m != o).any():
                disagree.append((f"{name}#{index}", arm_name, np.nonzero(m != o)[0].tolist()))
        fold_a = {qa[n][0]: n for n in np.nonzero(ma)[0]}
        fold_b = {qb[n][0]: n for n in np.nonzero(mb)[0]}
        ids_a, ids_b = {x[0] for x in qa}, {x[0] for x in qb}
        table["quads without a cell (identity unknown)"] += sum(1 for x in qa + qb if x[0] is None)
        table["quads in one arm only"] += len(ids_a ^ ids_b)
        lines = []
        for ident in sorted(set(fold_a) | set(fold_b), key=repr):
            where = qa[fold_a[ident]][3] if ident in fold_a else qb[fold_b[ident]][3]
            if ident in fold_a and ident in fold_b:
                o = "not O (folded in both)"
            elif ident in fold_b:
                o = "made by O"
            else:
                o = "removed by O"
            if ident in fold_a and ident is not None:
                n = fold_a[ident]
                step = step_of(a[0], qa[n][1], qa[n][2], a[2], a[3][n])
            elif ident in fold_b and ident is not None:
                n = fold_b[ident]
                step = "(with O) " + step_of(b[0], qb[n][1], qb[n][2], b[2], b[3][n])
            else:
                step = "identity unknown"
            table[(o, step, where)] += 1
            lines.append(f"{ident}: {o}; {step}; {where}")
        print(f"{name}#{index}: folded {int(ma.sum())} without O, {int(mb.sum())} with O", flush=True)
        for line in lines:
            print("   ", line, flush=True)
    print(f"\n{run_dir}/{set_name}")
    print("| O | step (without O; rule a, b, c) | most fixed corner | quads |")
    print("|---|---|---|---|")
    for k in sorted((k for k in table if isinstance(k, tuple)), key=repr):
        print(f"| {k[0]} | {k[1]} | {k[2]} | {table[k]} |")
    for k in sorted(k for k in table if isinstance(k, str)):
        print(f"{k}: {table[k]}")
    print(f"quads where the two fold tests disagree: {sum(len(d[2]) for d in disagree)} {disagree[:5]}")


if __name__ == "__main__":
    main(sys.argv)
