#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Quadami contributors
"""The slice's folded quads without O: their kind of node, and whether the guarded quad relaxation removes them
(track step-o; read-only; research, TODO 5.7).

    tmesh_foldoptions.py RUN_DIR SET --qex PATH_TO_qex_map --relaxed DIR [--only NAME]

DIR holds the OBJs that `tmesh_relax.py run ... --keep DIR` (branch exp/quad-relax-guard, arm guarded) wrote for the
same solves; their faces must be the slice's faces, in the same order (checked). For each quad folded without O:
the cause by the attribution rule of `docs/research/tracks/step-o.md` (surface or placement), its most fixed corner
(node, wall, inside), and for a node the kind, from step Z's own records of the same solve:
  cone        a critical node (`dump["nodes"][n][0]`) with no held wall at its vertex
  line corner a critical node with a held wall (a marked line) at its vertex
  line node   a node that is not critical, with a held wall at its vertex
  T-junction  any other node (not critical, no marked line)
and whether it is still folded after the relaxation (`metrics.folded_mask`). Nothing is changed.
"""
import collections
import json
import os
import sys
import tempfile

import numpy as np
import scipy.spatial

import metrics
import tmesh_embed as E
import tmesh_foldcause as C
import tmesh_slice as S
import tmesh_zero as Z


def read_obj(path):
    V, Q = [], []
    for line in open(path):
        part = line.split()
        if part and part[0] == "v":
            V.append([float(x) for x in part[1:4]])
        elif part and part[0] == "f":
            Q.append(tuple(int(x.split("/")[0]) - 1 for x in part[1:]))
    return np.array(V), Q


def main(argv):
    run_dir, set_name = argv[1], argv[2]
    qex, relaxed = argv[argv.index("--qex") + 1], argv[argv.index("--relaxed") + 1]
    only = [argv[i + 1] for i, a in enumerate(argv) if a == "--only"]
    table = collections.Counter()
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
        points, tris = S.assemble(maps)
        with tempfile.TemporaryDirectory() as folder:
            V, Q = S.extract(qex, points, tris, os.path.join(folder, "out.obj"))
        path = os.path.join(relaxed, f"{name.replace('/', '_')}_{index}_guarded.obj")
        if V is None or not Q or not os.path.exists(path):
            print(f"{name}#{index}: no quad mesh or no relaxed OBJ", flush=True)
            continue
        V = np.array(V)
        size = float(np.ptp(np.array(points), axis=0).max())
        RV, RQ = read_obj(path)
        if [tuple(q) for q in RQ] != [tuple(q) for q in Q]:
            print(f"{name}#{index}: the relaxed OBJ has other faces; skipped", flush=True)
            table["solves skipped: relaxed faces differ"] += 1
            continue
        after = metrics.folded_mask(RV, [list(q) for q in RQ])[0]
        info, mask, _ = C.quads(maps, reading, V, Q, size)
        held_at = collections.Counter(v for e, (_, held) in zero.wall.items() if held for v in e)
        kind_of = {}
        for n, v in zero.node_vertex.items():
            critical = bool(dump["nodes"][str(n)][0]) if str(n) in dump["nodes"] else False
            kind_of[v] = ("line corner" if held_at[v] else "cone") if critical else ("line node" if held_at[v] else "T-junction")
        node_vs = sorted(kind_of)
        tree = scipy.spatial.cKDTree(np.array([zero.pos[v] for v in node_vs]))
        for n in np.nonzero(mask)[0]:
            ident, cell, corners, where = info[n]
            cause = C.step_of(maps, cell, corners, V, Q[n]) if ident is not None else "identity unknown"
            kinds = set()
            for v in Q[n]:
                d, k = tree.query(V[v])
                if d <= 1e-7 * size:
                    kinds.add(kind_of[node_vs[k]])
            node = "+".join(sorted(kinds)) if kinds else "-"
            fate = "still folded" if after[n] else "unfolded by relax"
            table[(cause, where, node, fate)] += 1
            print(f"{name}#{index} quad {n}: {cause}; {where}; node {node}; {fate}", flush=True)
        table["folded after relax that were not before"] += int((after & ~mask).sum())
    print(f"\n{run_dir}/{set_name}")
    print("| cause (rule a-c) | most fixed corner | node kind | after the guarded relaxation | quads |")
    print("|---|---|---|---|---|")
    for k in sorted((k for k in table if isinstance(k, tuple)), key=repr):
        print("| " + " | ".join(k) + f" | {table[k]} |")
    for k in sorted(k for k in table if isinstance(k, str)):
        print(f"{k}: {table[k]}")


if __name__ == "__main__":
    main(sys.argv)
