# SPDX-License-Identifier: GPL-3.0-or-later
"""Second reviewer, part E: the first reviewer's sliding-border run on solves whose end state it did NOT test, among them the
one that carries the 35.2 % (t5541/u3, snap). Its write_slide() and driver binary are the objects under test; the checks are
mine: nodes held, every triangle's exact sign, the end state through gridcheck.check_maps, the Jensen floor recomputed."""
import sys
sys.dont_write_bytecode = True
import collections, json, math, os
from fractions import Fraction as Fr
import numpy as np
sys.path.insert(0, '/tmp/disprove_d')
import gridcheck as G
E, C = G.E, G.C
src = open('/tmp/disprove_d/d_floor.py').read()
head = src[:src.index("for name,index,record in E.records(run,'axe'):")]
head = head.replace("out=open('/tmp/disprove_d/d_floor.jsonl','a')", "").replace("only=sys.argv[1] if len(sys.argv)>1 else ''", "")
ns = {}
exec(compile(head, 'd_floor_head', 'exec'), ns)
ns['prob'] = '/tmp/disprove_d2/probe.txt'; ns['xout'] = '/tmp/disprove_d2/xoute.txt'
run = '/home/claude/ar-work/runs/7d1b6062a7c5+e9f4d5ca'
for name in sys.argv[1:]:
    for index, line in enumerate(open(f"{run}/axe/{name}/stages.jsonl")):
        if '"tgeom"' in line:
            record = json.loads(line); break
    g = E.parse(record['tgeom']); dump = json.loads(record['tq_dump'])
    mesh = E.Split(g).build(); s = E.snap(mesh)
    for arm, tris, parent, tuv, arc_of, nv in (('split', mesh.tris, mesh.parent, mesh.tuv, mesh.arc_of, mesh.node_vertex), ('snap', s[0], s[1], E.snap.tuv, s[2], s[3])):
        maps = C.CellMaps(g, mesh.pos, tris, tuv, arc_of, nv, dump, 5).run()
        badA, numA, emb = G.check_embedding(g, mesh.pos, tris, parent, arc_of, nv, [])
        # Jensen floor, my code: per cell, weight w = sum of target areas, D = W x H / w
        floor = 0.0; start_terms = []
        for cell, uv, local, reference, vertex_of, place3, fixed, on_side in maps.out:
            w = math.fsum(0.5*((r[1][0]-r[0][0])*(r[2][1]-r[0][1])-(r[1][1]-r[0][1])*(r[2][0]-r[0][0])) for r in reference)
            Wd = max(p[0] for p in uv.values()); Hd = max(p[1] for p in uv.values())
            D = Wd*Hd/w
            floor += w*(2.0 + D + 1.0/D)
        stats, nslide = ns['write_slide'](maps, arc_of, nv, dump, ns['prob'])
        st, rv, x1 = ns['drive'](3, "1e-3")
        with open(ns['prob']) as f:
            f.readline(); f.readline(); ntri = int(f.readline()); rows = np.array(f.read().split(), dtype=float).reshape(ntri, 19)
        # end coordinates, my own decoding of the file: index >= 0 adds x, index <= -2 subtracts x[-index-2]
        n = 0; old = {}; clash = 0.0
        qnode = {v for nd, v in nv.items() if str(nd) in dump['nodes']}
        crit = {v for nd, v in nv.items() if g['nodes'][nd][1]}
        moved = collections.Counter(); largest = collections.defaultdict(float); bad_sign = 0; smallest = None; off_side = 0.0
        for k, (cell, uv, local, reference, vertex_of, place3, fixed, on_side) in enumerate(maps.out):
            new = {}
            for t in local:
                pts = []
                for kk, c in enumerate(t):
                    p = []
                    for q in range(2):
                        const, idx = rows[n, 7+2*(2*kk+q)], int(rows[n, 8+2*(2*kk+q)])
                        p.append(const + (x1[idx] if idx >= 0 else (-x1[-idx-2] if idx <= -2 else 0.0)))
                    p = (float(p[0]), float(p[1])); pts.append(p)
                    if c in new: clash = max(clash, abs(new[c][0]-p[0]), abs(new[c][1]-p[1]))
                    new[c] = p
                fa, fb, fc = [(Fr(p[0]), Fr(p[1])) for p in pts]
                s2 = (fb[0]-fa[0])*(fc[1]-fa[1])-(fb[1]-fa[1])*(fc[0]-fa[0])
                bad_sign += s2 <= 0; smallest = s2 if smallest is None or s2 < smallest else smallest
                n += 1
            Wd = max(p[0] for p in uv.values()); Hd = max(p[1] for p in uv.values())
            for c in uv:
                dist = max(abs(new[c][0]-uv[c][0]), abs(new[c][1]-uv[c][1]))
                v = vertex_of[c]
                kind = 'inner' if c not in fixed else ('critical node' if v in crit else ('quantizer node' if v in qnode else ('corner class' if len(on_side[c]) == 2 else ('other tracer node' if v in emb['placed'] else 'plain border vertex'))))
                moved[(kind, 'moved' if dist > 0 else 'held')] += 1
                largest[kind] = max(largest[kind], dist)
                if c in fixed:  # still on the rectangle's border, on its own side
                    (u, w_) = new[c]
                    off_side = max(off_side, min(abs(u), abs(u-Wd), abs(w_), abs(w_-Hd)))
                    if not (-1e-12 <= u <= Wd+1e-12 and -1e-12 <= w_ <= Hd+1e-12): moved['border class outside its rectangle'] += 1
            uv.clear(); uv.update(new)
        notes = []
        bad, num = G.check_maps(g, dump, record, mesh.pos, tris, arc_of, nv, maps, emb, notes)
        print(f"{name} {arm}: slide {st['energy_start']:.2f} -> {st['energy_end']:.2f} (-{100*(1-st['energy_end']/st['energy_start']):.1f} %), unknowns {nslide}; my floor {floor:.2f} "
              f"(most it could fall {100*(1-floor/st['energy_start']):.1f} %), end/floor {st['energy_end']/floor:.4f}\n   class given two places {clash}; exact sign: {bad_sign} of {n} triangles not positive, smallest area {float(smallest)/2:.3g};"
              f" border classes off the rectangle's border by at most {off_side:.2g}\n   moved/held by kind: {dict(sorted(moved.items(), key=str))}\n   largest move: { {k: float('%.3g' % v) for k, v in largest.items()} }\n"
              f"   gridcheck on the end state: {dict(bad)} {notes[:2]}", flush=True)
for p in (ns['prob'], ns['xout']):
    if os.path.exists(p): os.remove(p)
