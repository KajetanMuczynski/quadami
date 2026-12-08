#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Quadami contributors
"""Review of lines-followed: synthetic damage to the extractor's quads that should (or, for the blind-spot
probes, might not) be caught. The extractor call is wrapped; lines_followed.solve_one (route P, the tool under
review) and route3d.solve (this review's 3D route) both read the damaged quads.

    mutate.py RUN_DIR SET --qex PATH/qex_map

Damages, each on the first expected quad edge along H that has two quads (picked in 3D: both ends on H):
  flip      the two quads on the edge become the other two quads of their hexagon: the H edge is gone,
            every vertex stays (must be caught: +1 missing / uncovered)
  off       the edge's first vertex moved 1e-5 x diag along the normal of H's plane (must be caught)
  slide     the same vertex moved 0.25 of the edge along the edge (still on H): route P is strict about whole
            points, the 3D route is not; reported, no verdict
  crack     every quad on one side of H gets its own copies of the vertices on H: the line becomes a border
            in the output, not an edge loop between two quads (blind-spot probe: neither route looks at it)
"""
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", ".."))
import lines_followed as LF  # noqa: E402
import route3d as R  # noqa: E402
import tmesh_embed as E  # noqa: E402
import tmesh_slice as S  # noqa: E402

real_extract = S.extract


def target_edge(g, V, Q):
    P = np.array(g["pos"], float)
    diag = float(np.linalg.norm(P.max(0) - P.min(0)))
    H = [tuple(e) for e in R.flagged_edges(g)]
    best = np.full(len(V), np.inf)
    for a, b in H:
        d, _ = R.seg_dist(V, P[a], P[b])
        best = np.minimum(best, d)
    on = set(np.where(best <= 1e-9 * diag)[0].tolist())
    count = {}
    for qi, q in enumerate(Q):
        for k in range(4):
            e = frozenset((q[k], q[(k + 1) % 4]))
            count.setdefault(e, []).append(qi)
    for e in sorted(count, key=sorted):
        if e <= on and len(count[e]) == 2:
            return e, count[e], on, diag
    return None, None, on, diag


def damage(kind, g, V, Q):
    V, Q = np.array(V, float), [list(q) for q in Q]
    e, quads, on, diag = target_edge(g, V, Q)
    if e is None:
        return None, None
    a, b = sorted(e)
    if kind == "flip":
        q1, q2 = Q[quads[0]], Q[quads[1]]
        k1 = next(k for k in range(4) if {q1[k], q1[(k + 1) % 4]} == {a, b})
        r1 = q1[k1:] + q1[:k1]                   # x, y, c, d with {x, y} = {a, b}
        x, y, c, d = r1
        k2 = next(k for k in range(4) if q2[k] == y and q2[(k + 1) % 4] == x)
        r2 = q2[k2:] + q2[:k2]                   # y, x, e, f
        _, _, e_, f = r2
        ring = [y, c, d, x, e_, f]               # hexagon, same orientation as q1
        Q[quads[0]] = [ring[1], ring[2], ring[3], ring[4]]
        Q[quads[1]] = [ring[4], ring[5], ring[0], ring[1]]
    elif kind in ("off", "slide"):
        if kind == "off":
            n = np.cross(V[b] - V[a], V[a] - V.mean(0))
            V[a] = V[a] + 1e-5 * diag * n / np.linalg.norm(n)
        else:
            V[a] = V[a] + 0.25 * (V[b] - V[a])
    elif kind == "crack":
        # one side: flood the quads from the first quad of the edge without crossing edges with both ends on H
        side, todo = {quads[0]}, [quads[0]]
        by_edge = {}
        for qi, q in enumerate(Q):
            for k in range(4):
                by_edge.setdefault(frozenset((q[k], q[(k + 1) % 4])), []).append(qi)
        while todo:
            qi = todo.pop()
            q = Q[qi]
            for k in range(4):
                ed = frozenset((q[k], q[(k + 1) % 4]))
                if ed <= on:
                    continue
                for qj in by_edge[ed]:
                    if qj not in side:
                        side.add(qj)
                        todo.append(qj)
        if len(side) == len(Q):
            return None, None
        copy = {}
        Vl = V.tolist()
        for qi in side:
            for k in range(4):
                v = Q[qi][k]
                if v in on:
                    if v not in copy:
                        copy[v] = len(Vl)
                        Vl.append(list(V[v]))
                    Q[qi][k] = copy[v]
        V = np.array(Vl)
    return V.tolist(), Q


def main(argv):
    run_dir, set_name = argv[1], argv[2]
    qex = argv[argv.index("--qex") + 1]
    for name, idx, record in E.records(run_dir, set_name):
        if not record.get("tq_dump"):
            continue
        g = E.parse(record["tgeom"])
        for kind in ("none", "flip", "off", "slide", "crack"):
            applied = [kind == "none"]

            def fake(qex_, points, tris, kind=kind, applied=applied):
                V, Q = real_extract(qex_, points, tris)
                if V is None or kind == "none":
                    return V, Q
                V2, Q2 = damage(kind, g, V, Q)
                applied[0] = V2 is not None
                return (V, Q) if V2 is None else (V2, Q2)
            S.extract = fake
            p = LF.solve_one(name, idx, record, qex, [])
            r = R.solve(name, idx, record, qex, [])
            S.extract = real_extract
            if "skipped" in p:
                print(f"{name}#{idx} {kind}: skipped ({p['skipped'][:30]})")
                break
            if not applied[0]:
                print(f"{name}#{idx} {kind:5s}: not applicable (no edge on H with two quads, or H does not split the quads)")
                continue
            cs = r["shares"]["covered"]
            print(f"{name}#{idx} {kind:5s}: route P missing {p.get('missing', 0)} (no vertex {p.get('unmatched ends', 0)}, "
                  f"no edge {p.get('vertices there, no edge', 0)}), gap {p.get('gap', 0)} | 3D uncovered inside pairs "
                  f"{r.get('uncovered_inside_pairs')}, covered share {'-' if cs is None else f'{cs:.4f}'}")


if __name__ == "__main__":
    main(sys.argv)
