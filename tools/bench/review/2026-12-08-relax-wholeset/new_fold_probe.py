#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Quadami contributors
"""Probe (lane P): the quads that break quad-relax-guard-1 on the whole sets: what was the guard's view of them at
the start? Re-runs tmesh_relax.solve_one's steps unchanged up to relax(), then relax() itself, and for each quad that
metrics.folded_mask (or the degenerate test) counts after but not before, prints the guard's start state: bad or
not by tmesh_relax.quad_bad with the start hosts, and which part (degenerate, folded corner, facing) makes it bad.

    new_fold_probe.py RUN_DIR SET --qex PATH/qex_map --only NAME [--only NAME ...]
"""
import json
import math
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
import numpy as np  # noqa: E402
import tmesh_embed as E  # noqa: E402
import tmesh_relax as R  # noqa: E402
import tmesh_slice as S  # noqa: E402
import tmesh_zero as Z  # noqa: E402


def parts(p, ids, n):
    if len(set(ids)) != len(ids):
        return ["repeated vertex"]
    N = R.area_vector(p)
    longest = max(R.dot(R.sub(p[(k + 1) % 4], p[k]), R.sub(p[(k + 1) % 4], p[k])) for k in range(4))
    out = []
    if 0.5 * math.sqrt(R.dot(N, N)) <= R.DEGENERATE * longest:
        out.append("degenerate")
    if any(R.dot(R.cross(R.sub(p[(k + 1) % 4], p[k]), R.sub(p[(k + 3) % 4], p[k])), N) <= 0 for k in range(4)):
        out.append("folded corner")
    if R.dot(N, n) < 0:
        out.append("facing against host normals")
    return out


def main(argv):
    run_dir, set_name = argv[1], argv[2]
    qex = argv[argv.index("--qex") + 1]
    only = [argv[i + 1] for i, a in enumerate(argv) if a == "--only"]
    import igl
    for name, index_, record in E.records(run_dir, set_name):
        if not record.get("tq_dump") or not any(o == f"{name}#{index_}" for o in only):
            continue
        g, dump = E.parse(record["tgeom"]), json.loads(record["tq_dump"])
        zero = Z.options(Z.Zero(g, *Z.embeddings(g, "split"), dump), argv)
        zero.run()
        reading = zero.read()[0]
        maps = Z.options(Z.ZeroMaps(zero, g["unit"]), argv)
        maps.run(reading)
        points, tris = S.assemble(maps)
        faces = [t[0] for t in tris]
        index = R.named_points(maps)
        V, Q = S.extract(qex, points, tris)
        H, _ = R.held_segments(zero, index, faces)
        surface = R.Surface(points, faces, H)
        diag = float(np.linalg.norm(surface.P.max(axis=0) - surface.P.min(axis=0)))
        A, B = surface.P[[a for a, _ in H]], surface.P[[b for _, b in H]]
        V0 = np.array(V, float)
        held = R.segment_distance(V0, A, B) <= R.HELD_DISTANCE * diag if H else np.zeros(len(V0), bool)
        before = R.measures(V0, Q, surface)
        V1, _, _ = R.relax(V0, Q, surface, held, True)
        after = R.measures(V1, Q, surface)
        new = np.nonzero(~before["folded_mask"] & (after["folded_mask"] | R.degenerate(V1, Q)))[0]
        free = [v for v in range(len(V0)) if not held[v]]
        _, tri, _ = igl.point_mesh_squared_distance(V0[free], surface.P, surface.F)
        host = dict(zip(free, (int(t) for t in tri)))
        for i in new:
            q = list(Q[i])
            n = (0.0, 0.0, 0.0)
            for v in q:
                if v in host:
                    n = R.add(n, surface.unit[host[v]])
            p0 = [tuple(x) for x in V0[q].tolist()]
            p1 = [tuple(x) for x in V1[q].tolist()]
            print(f"{name}#{index_} quad {i}: held corners {int(sum(held[q]))}/4; at the start guard-bad parts "
                  f"{parts(p0, q, n) or 'none'}; after (start hosts' normal) {parts(p1, q, n) or 'none'}; "
                  f"metrics folded after {bool(after['folded_mask'][i])}, degenerate after {bool(R.degenerate(V1, [q])[0])}")


if __name__ == "__main__":
    main(sys.argv)
