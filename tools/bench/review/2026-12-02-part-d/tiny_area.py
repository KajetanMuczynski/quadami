# SPDX-License-Identifier: GPL-3.0-or-later
"""Claim B, trust in "area > 0": the cells that hold the smallest triangles are solved again to high precision
(the float solve corrected with residuals taken in exact fractions) and the triangles' areas taken exactly.

    tiny_area.py RUN_DIR SET SOLVE_SUBSTRING INDEX ARM [threshold]
"""
import sys, json, collections, math
from fractions import Fraction as Fr
import numpy as np, scipy.sparse, scipy.sparse.linalg
import gridcheck as G
E, C = G.E, G.C
run, setn, sub, idx, arm = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4]), sys.argv[5]
thr = float(sys.argv[6]) if len(sys.argv) > 6 else 1e-11
for name, index, record in E.records(run, setn):
    if sub not in name or index != idx:
        continue
    g = E.parse(record['tgeom']); dump = json.loads(record['tq_dump'])
    mesh = E.Split(g).build()
    if arm == 'split':
        tris, tuv, arc_of, nv = mesh.tris, mesh.tuv, mesh.arc_of, mesh.node_vertex
    else:
        s = E.snap(mesh); tris, tuv, arc_of, nv = s[0], E.snap.tuv, s[2], s[3]
    maps = C.CellMaps(g, mesh.pos, tris, tuv, arc_of, nv, dump, 5).run()
    for cell, uv, local, reference, vertex_of, place3, fixed, on_side in maps.out:
        def area(t, U):
            a, b, c = (U[x] for x in t)
            return ((b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])) / 2
        small = [t for t in local if area(t, uv) < thr]
        if not small:
            continue
        nb = collections.defaultdict(set)
        for t in local:
            for k in range(3):
                nb[t[k]].update((t[(k + 1) % 3], t[(k + 2) % 3]))
        inner = [c for c in nb if c not in fixed]
        ind = {c: n for n, c in enumerate(inner)}
        print(f"{name}#{index} {arm} cell {cell}: {len(local)} triangles, {len(inner)} inner classes, {len(small)} triangles under {thr:g}")
        exact = {c: (Fr(p[0]), Fr(p[1])) for c, p in uv.items()}
        if inner:
            rows, cols, vals = [], [], []
            for c in inner:
                rows.append(ind[c]); cols.append(ind[c]); vals.append(float(len(nb[c])))
                for o in nb[c]:
                    if o in ind:
                        rows.append(ind[c]); cols.append(ind[o]); vals.append(-1.0)
            lu = scipy.sparse.linalg.splu(scipy.sparse.csc_matrix((vals, (rows, cols)), shape=(len(inner), len(inner))))
            for it in range(6):
                res = np.zeros((len(inner), 2)); worst = Fr(0)
                for c in inner:
                    for d in range(2):
                        r = sum(exact[o][d] for o in nb[c]) - len(nb[c]) * exact[c][d]
                        worst = max(worst, abs(r)); res[ind[c], d] = float(r)
                corr = lu.solve(res)
                for c in inner:
                    exact[c] = (exact[c][0] + Fr(float(corr[ind[c], 0])), exact[c][1] + Fr(float(corr[ind[c], 1])))
                print(f"   refinement {it}: largest residual before {float(worst):.3g}, largest correction {np.abs(corr).max():.3g}")
            drift = max(max(abs(float(exact[c][0] - Fr(uv[c][0]))), abs(float(exact[c][1] - Fr(uv[c][1])))) for c in inner)
            print(f"   float solution against refined: largest difference {drift:.3g}")
        neg = sum(area(t, exact) <= 0 for t in local)
        print(f"   triangles with area <= 0 in the refined solution: {neg} of {len(local)}")
        for t in small:
            fl = area(t, uv); ex = area(t, exact)
            kinds = ['inner' if c not in fixed else 'border' + str(sorted(on_side[c])) for c in t]
            edges3 = [math.dist(place3[t[k]], place3[t[(k + 1) % 3]]) for k in range(3)]
            edgesuv = [math.dist(uv[t[k]], uv[t[(k + 1) % 3]]) for k in range(3)]
            print(f"   triangle {t}: float area {fl:.6g}, refined area {float(ex):.6g}, corners {kinds}, vertices {[vertex_of[c] for c in t]}, edge lengths in the map {['%.3g' % x for x in edgesuv]}, on the surface {['%.3g' % x for x in edges3]}")
