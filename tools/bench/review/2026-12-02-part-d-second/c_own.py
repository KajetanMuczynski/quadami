# SPDX-License-Identifier: GPL-3.0-or-later
"""Second reviewer, part C: one blade problem (t1385/u0, both arms). Start energy written again from untangler.cpp's
triangleEnergy (plain Python floats, straight from the cells' maps, not from the problem file and not from the first
reviewer's numpy code); end coordinates from (a) the first reviewer's driver binary (the code as it was when the author ran)
and (b) my own driver built on today's untangler.cpp; every triangle's sign at the end by exact rational arithmetic."""
import sys
sys.dont_write_bytecode = True
import json, math, os, subprocess
from fractions import Fraction as Fr
sys.path.insert(0, '/home/claude/quadami/tools/bench')
import tmesh_embed as E, tmesh_cellmap as C
run = '/home/claude/ar-work/runs/7d1b6062a7c5+e9f4d5ca'
name = sys.argv[1] if len(sys.argv) > 1 else 'axe_blade/quality-t1385/u0'
for index, line in enumerate(open(f"{run}/axe/{name}/stages.jsonl")):
    if '"tgeom"' in line:
        record = json.loads(line); break
author = {(r['solve'], r['arm'], r['rule']): r for r in map(json.loads, open('/home/claude/ar-work/p6_axe.jsonl'))}
first = {(r['solve'], r['arm'], r['rule']): r for r in map(json.loads, open('/tmp/disprove_d/c_verify.jsonl'))}
g = E.parse(record['tgeom']); dump = json.loads(record['tq_dump'])
mesh = E.Split(g).build(); s = E.snap(mesh)
EPS = 1e-10
def tri_energy(ref, cur):
    # J = [c1 c2] [e1 e2]^-1, by solving, entry by entry
    e1 = (ref[1][0]-ref[0][0], ref[1][1]-ref[0][1]); e2 = (ref[2][0]-ref[0][0], ref[2][1]-ref[0][1])
    c1 = (cur[1][0]-cur[0][0], cur[1][1]-cur[0][1]); c2 = (cur[2][0]-cur[0][0], cur[2][1]-cur[0][1])
    area2 = e1[0]*e2[1]-e1[1]*e2[0]
    if not area2 > 0: return None
    inv = ((e2[1]/area2, -e2[0]/area2), (-e1[1]/area2, e1[0]/area2))   # rows of S^-1
    J = [[c1[r]*inv[0][c]+c2[r]*inv[1][c] for c in range(2)] for r in range(2)]
    d = J[0][0]*J[1][1]-J[0][1]*J[1][0]
    frob = sum(x*x for row in J for x in row)
    root = math.sqrt(EPS*EPS+d*d)
    chi = .5*(d+root) if d >= 0 else .5*EPS*EPS/(root-d)
    return 0.5*area2*(frob+1.0*(d*d+1.0))/chi, d      # weight = the target's area, lambda = 1, alignment = 0
def exact_nonpositive(tris):
    n = 0; smallest = None
    for a, b, c in tris:
        fa, fb, fc = [(Fr(p[0]), Fr(p[1])) for p in (a, b, c)]
        s2 = (fb[0]-fa[0])*(fc[1]-fa[1])-(fb[1]-fa[1])*(fc[0]-fa[0])
        n += s2 <= 0
        smallest = s2 if smallest is None or s2 < smallest else smallest
    return n, float(smallest)/2
for arm, maps in (('split', C.CellMaps(g, mesh.pos, mesh.tris, mesh.tuv, mesh.arc_of, mesh.node_vertex, dump, 5).run()),
                  ('snap', C.CellMaps(g, mesh.pos, s[0], E.snap.tuv, s[2], s[3], dump, 5).run())):
    terms = []; dets = []; start_tris = []
    for cell, uv, local, reference, vertex_of, place3, fixed, on_side in maps.out:
        for t, r in zip(local, reference):
            e = tri_energy(r, [uv[c] for c in t]); start_tris.append([uv[c] for c in t])
            if e is not None: terms.append(e[0]); dets.append(e[1])
    E0 = math.fsum(terms)
    key = (f"{name}#{index}", arm)
    print(f"{name} {arm}: triangles {len(terms)}; my start energy {E0:.9g}; author {author[key+(1,)]['energy_start']:.9g}; first reviewer {first[key+(1,)]['E_start_mine_file']:.9g};"
          f" my min det {min(dets):.6g} author {author[key+(1,)]['min_det_before']:.6g}; flipped at the start (exact, all {len(start_tris)}): {exact_nonpositive(start_tris)}")
    prob = '/tmp/disprove_d2/prob.txt'; xout = '/tmp/disprove_d2/xout.txt'
    C.write_problem(maps, prob)
    # my own reading of the file: variables in the order write_problem makes them
    with open(prob) as f:
        nvar = int(f.readline()); x0 = [float(w) for w in f.readline().split()]; ntri = int(f.readline())
        rows = [[float(w) for w in f.readline().split()] for _ in range(ntri)]
    assert len(x0) == nvar and all(len(r) == 19 for r in rows)
    def coords(x):
        out = []
        for r in rows:
            c = []
            for k in range(6):
                const, idx = r[7+2*k], int(r[8+2*k])
                c.append(const + (x[idx] if idx >= 0 else 0.0))
            out.append(((c[0], c[1]), (c[2], c[3]), (c[4], c[5])))
        return out
    def energy_of(x):
        tot = []
        for r, cur in zip(rows, coords(x)):
            e = tri_energy(((r[0], r[1]), (r[2], r[3]), (r[4], r[5])), cur)
            # the file's own weight column instead of the target's area
            tot.append(e[0] / (0.5*((r[2]-r[0])*(r[5]-r[1])-(r[3]-r[1])*(r[4]-r[0]))) * r[6])
        return math.fsum(tot)
    for rule in (1, 2, 3):
        for label, binary in (('old code (first reviewer\'s binary)', '/tmp/disprove_d/driver_inst'), ('today\'s code (my driver)', '/tmp/disprove_d2/my_driver')):
            done = subprocess.run(['nice', '-n', '10', binary, prob, str(rule), '1e-3', xout], capture_output=True, text=True)
            st = json.loads(done.stdout.strip().split('\n')[0])
            x1 = [float(l) for l in open(xout)]
            end = coords(x1)
            bad, smallest = exact_nonpositive(end)
            a = author[key+(rule,)]
            print(f"   rule {rule} {label}: driver end {st['energy_end']:.9g} rounds {st['rounds']} flipped(driver) {st['inverted_after']} | my end energy {energy_of(x1):.9g} | "
                  f"author end {a['energy_end']:.9g} rounds {a['rounds']} | flipped at the end, exact sign of all {len(end)} triangles: {bad}; smallest area {smallest:.3g}; moved {max(abs(p-q) for p,q in zip(x0,x1)):.3g}")
    os.remove(prob); os.remove(xout)
