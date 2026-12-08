#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Quadami contributors
"""What blocks the folds that the guarded quad relaxation leaves (track step-o; read-only; research, TODO 5.7).

    tmesh_foldblock.py RUN_DIR SET --qex PATH_TO_qex_map --relax-dir CHECKOUT/tools/bench [--only NAME]

Rule (written before this ran): `docs/research/tracks/step-o.md`, "What blocks the 4 folds the guarded relaxation
leaves". The relaxation (`tmesh_relax.py`, branch exp/quad-relax-guard) is imported from another checkout, not
copied. Probes P1 (1000 sweeps), P2 (held corners of the folded quads set free; breaks marked lines, an upper
bound), P3 (cone at a corner), P4 (the quad split 2 x 2 on the surface). Nothing is changed.
"""
import collections
import importlib.util
import json
import sys

import numpy as np

import metrics
import tmesh_embed as E
import tmesh_foldcause as C
import tmesh_slice as S
import tmesh_zero as Z


def load_relax(folder):
    spec = importlib.util.spec_from_file_location("tmesh_relax", f"{folder}/tmesh_relax.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def split_folds(V, q, surface_points, surface_faces):
    """P4: the quad split 2 x 2, new points at their nearest place on the surface. True if a part folds."""
    import igl
    p = V[list(q)]
    new = np.array([(p[k] + p[(k + 1) % 4]) / 2 for k in range(4)] + [p.mean(axis=0)])
    _, _, on = igl.point_mesh_squared_distance(new, surface_points, surface_faces)
    m01, m12, m23, m30, c = on
    W = np.array([p[0], p[1], p[2], p[3], m01, m12, m23, m30, c])
    parts = [(0, 4, 8, 7), (4, 1, 5, 8), (8, 5, 2, 6), (7, 8, 6, 3)]
    return bool(C.own_folded(W, parts).any())


def main(argv):
    run_dir, set_name = argv[1], argv[2]
    qex = argv[argv.index("--qex") + 1]
    R = load_relax(argv[argv.index("--relax-dir") + 1])
    only = [argv[i + 1] for i, a in enumerate(argv) if a == "--only"]
    table = collections.Counter()
    for name, index_, record in E.records(run_dir, set_name):
        if not record.get("tq_dump") or (only and not any(o in name for o in only)):
            continue
        g, dump = E.parse(record["tgeom"]), json.loads(record["tq_dump"])
        zero = Z.Zero(g, *Z.embeddings(g, "split"), dump)
        if zero.run():
            continue
        reading, _ = zero.read()
        maps = Z.ZeroMaps(zero, g["unit"])
        maps.run(reading)
        points, tris = S.assemble(maps)
        faces = [t[0] for t in tris]
        index = R.named_points(maps)
        V, Q = S.extract(qex, points, tris)
        if V is None or any(len(q) != 4 for q in Q):
            continue
        H, _ = R.held_segments(zero, index, faces)
        surface = R.Surface(points, faces, H)
        diag = float(np.linalg.norm(surface.P.max(axis=0) - surface.P.min(axis=0)))
        A, B = surface.P[[a for a, _ in H]], surface.P[[b for _, b in H]]
        V0 = np.array(V, float)
        held = R.segment_distance(V0, A, B) <= R.HELD_DISTANCE * diag if H else np.zeros(len(V0), bool)

        def folded(W):
            return metrics.folded_mask(W, [list(q) for q in Q])[0]

        base, _, _ = R.relax(V0, Q, surface, held, True)
        left = np.nonzero(folded(base))[0]
        if not len(left):
            continue
        sweeps = R.SWEEPS
        R.SWEEPS = 1000
        p1, n1, _ = R.relax(V0, Q, surface, held, True)
        R.SWEEPS = sweeps
        freed = held.copy()
        for n in left:
            freed[list(Q[n])] = False
        p2, _, _ = R.relax(V0, Q, surface, freed, True)
        f1, f2 = folded(p1), folded(p2)
        held_at = collections.Counter(v for e, (_, h) in zero.wall.items() if h for v in e)
        node_of = {}
        for n, v in zero.node_vertex.items():
            critical = bool(dump["nodes"][str(n)][0]) if str(n) in dump["nodes"] else False
            node_of[tuple(zero.pos[v])] = ("line corner" if held_at[v] else "cone") if critical else ("line node" if held_at[v] else "T-junction")
        size = float(np.ptp(surface.P, axis=0).max())
        for n in left:
            kinds = set()
            for v in Q[n]:
                for place, kind in node_of.items():
                    if np.linalg.norm(V0[v] - np.array(place)) <= 1e-7 * size:
                        kinds.add(kind)
            heldc = int(held[list(Q[n])].sum())
            blockers = []
            if not f1[n]:
                blockers.append("P1 sweep cap")
            if not f2[n]:
                blockers.append("P2 held vertex")
            if "cone" in kinds:
                blockers.append("P3 cone at a corner")
            if not split_folds(p1, Q[n], surface.P, surface.F):
                blockers.append("P4 smaller size")
            label = ", ".join(blockers) or "unexplained"
            table[label] += 1
            print(f"{name}#{index_} quad {n}: held corners {heldc}; nodes {sorted(kinds)}; P1 ({n1} sweeps) "
                  f"{'unfolded' if not f1[n] else 'folded'}; P2 {'unfolded' if not f2[n] else 'folded'}; -> {label}",
                  flush=True)
        table["P2: quads newly folded when the held corners are freed"] += int((f2 & ~folded(base)).sum())
    print(f"\n{run_dir}/{set_name}")
    for k in sorted(table):
        print(f"  {k}: {table[k]}")


if __name__ == "__main__":
    main(sys.argv)
