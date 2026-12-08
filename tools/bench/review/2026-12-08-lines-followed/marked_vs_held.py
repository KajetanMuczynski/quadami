#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Quadami contributors
"""Review of lines-followed: the stage before held. On the traced record's triangle mesh, the edges the product's
sharp rule would mark (normal angle >= 89.9 deg, default 90) or borders, against the flagged edges (`G`).
Per solve: lengths of sharp, flagged, sharp-not-flagged; how many ends of flagged pieces (H-degree 1) continue
into a sharp-not-flagged edge (a marked line cut short before the T-mesh); sharp-not-flagged components.

    marked_vs_held.py RUN_DIR SET
"""
import collections
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", ".."))
import tmesh_embed as E  # noqa: E402
from route3d import flagged_edges, sharp_edges  # noqa: E402

for name, idx, record in E.records(sys.argv[1], sys.argv[2]):
    if not record.get("tq_dump"):
        continue
    g = E.parse(record["tgeom"])
    P = np.array(g["pos"], float)
    H = flagged_edges(g)
    border, sharp, angle = sharp_edges(g)
    M = sharp | border
    L = lambda es: sum(float(np.linalg.norm(P[a] - P[b])) for a, b in map(tuple, es))
    lost = M - H
    deg = collections.Counter(v for e in H for v in e)
    ends = [v for v, d in deg.items() if d == 1]
    lost_at = collections.Counter(v for e in lost for v in e)
    cont = sum(1 for v in ends if lost_at[v])
    # components of lost edges
    parent = {}
    def f(x):
        while parent.setdefault(x, x) != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x
    for a, b in map(tuple, lost):
        parent[f(a)] = f(b)
    comps = len({f(v) for e in lost for v in e})
    big = sorted((round(angle[e], 1) for e in lost), reverse=True)[:5]
    print(f"{name}#{idx}: marked {L(M):.4f}, held {L(H):.4f}, marked not held {L(lost):.4f} "
          f"({L(lost) / L(M):.1%} of marked) in {comps} stretches; held-piece ends {len(ends)}, "
          f"of which continue into marked-not-held {cont}; largest normal angles not held {big}")
