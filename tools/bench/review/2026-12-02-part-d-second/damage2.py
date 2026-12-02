# SPDX-License-Identifier: GPL-3.0-or-later
"""Supplement to damage.py: (7) on arcs that lie on the mesh border (the vertices there are tracer nodes that the quantizer does
not know, so damage.py's pool was empty), and a control: one border vertex slid the same way in BOTH cells (still a valid map)."""
import sys
sys.dont_write_bytecode = True
import collections, json, random, types
sys.path.insert(0, '/tmp/disprove_d')
import gridcheck as G
E, C = G.E, G.C
run, set_name, name = sys.argv[1:4]
rng = random.Random(7)
for index, line in enumerate(open(f"{run}/{set_name}/{name}/stages.jsonl")):
    if '"tgeom"' in line:
        record = json.loads(line); break
g = E.parse(record['tgeom']); dump = json.loads(record['tq_dump'])
mesh = E.Split(g).build(); s = E.snap(mesh)
for arm, tris, parent, tuv, arc_of, nv in (('split', mesh.tris, mesh.parent, mesh.tuv, mesh.arc_of, mesh.node_vertex), ('snap', s[0], s[1], E.snap.tuv, s[2], s[3])):
    pos = mesh.pos
    badA0, numA0, emb = G.check_embedding(g, pos, tris, parent, arc_of, nv, [])
    out0 = C.CellMaps(g, pos, tris, tuv, arc_of, nv, dump, 5).run().out
    def B(out):
        return G.check_maps(g, dump, record, pos, tris, arc_of, nv, types.SimpleNamespace(out=out), emb, [])[0]
    base = B(out0)
    diff = lambda bad: {k: bad.get(k, 0) - base.get(k, 0) for k in set(bad) | set(base) if bad.get(k, 0) != base.get(k, 0)}
    directed = emb['directed']
    border = set()
    for (a, b) in directed:
        if (b, a) not in directed: border.update((a, b))
    qnode = {v for n, v in nv.items() if str(n) in dump['nodes']}
    def flips(uv, local):
        return sum(1 for t in local if not ((uv[t[1]][0]-uv[t[0]][0])*(uv[t[2]][1]-uv[t[0]][1])-(uv[t[1]][1]-uv[t[0]][1])*(uv[t[2]][0]-uv[t[0]][0])) > 0)
    def slid(k, c, amount):
        uv = out0[k][1]; (side,) = out0[k][7][c]; p = uv[c]
        W = max(q[0] for q in uv.values()); H = max(q[1] for q in uv.values())
        # s runs counter-clockwise: u on side 0, v on side 1, W - u on side 2, H - v on side 3
        d = [(amount, 0), (0, amount), (-amount, 0), (0, -amount)][side]
        u2 = dict(uv); u2[c] = (p[0] + d[0], p[1] + d[1]); return u2
    pool = [(k, c) for k in range(len(out0)) for c in out0[k][6] if len(out0[k][7][c]) == 1 and out0[k][4][c] in border and out0[k][4][c] not in qnode]
    res = collections.Counter(); by = collections.Counter()
    for k, c in rng.sample(pool, min(12, len(pool))):
        for amount in (0.2, 0.02, 0.002):
            u2 = slid(k, c, amount); o = list(out0); o[k] = (out0[k][0], u2) + out0[k][2:]
            d = diff(B(o)); fl = flips(u2, out0[k][2])
            res[(amount, 'caught' if d else 'NOT caught', 'flip made' if fl else 'no flip')] += 1; by.update(d.keys())
    print(name, arm, 'border vertex on the MESH BORDER slid in its one cell; pool', len(pool), dict(res), dict(by), flush=True)
    # control: a vertex on a two-sided arc, not a node, slid the same way in both cells
    where = collections.defaultdict(list)
    for k in range(len(out0)):
        for c in out0[k][6]:
            v = out0[k][4][c]
            if v is not None and len(out0[k][7][c]) == 1 and v not in emb['placed'] and v not in border:
                where[v].append((k, c))
    res = collections.Counter(); by = collections.Counter()
    for v in rng.sample(sorted(where), min(12, len(where))):
        if len(where[v]) != 2 or where[v][0][0] == where[v][1][0]: res['skipped'] += 1; continue
        for amount in (0.02, 0.002):
            o = list(out0); fl = 0
            for n, (k, c) in enumerate(where[v]):
                u2 = slid(k, c, amount if n == 0 else -amount)  # counter-clockwise in one cell is clockwise in the other
                fl += flips(u2, out0[k][2]); o[k] = (out0[k][0], u2) + out0[k][2:]
            d = diff(B(o))
            res[(amount, 'reported' if d else 'not reported', 'flip made' if fl else 'no flip')] += 1; by.update(d.keys())
    print(name, arm, 'CONTROL: slid consistently in both cells', dict(res), dict(by), flush=True)
