# SPDX-License-Identifier: GPL-3.0-or-later
"""Second reviewer: deliberate damage against the first reviewer's gridcheck.py (the copy that was run, /tmp/disprove_d).
Each damage is applied to the objects gridcheck checks, one at a time; "caught" = its failure Counter differs from the
clean one. Nothing is written outside /tmp/disprove_d2.

    damage.py RUN SET NAME OUT.jsonl [N]
"""
import sys
sys.dont_write_bytecode = True
import collections, copy, json, math, random, time, types, traceback
sys.path.insert(0, '/tmp/disprove_d')
import gridcheck as G
E, C = G.E, G.C

run, set_name, name, out_path = sys.argv[1:5]
N = int(sys.argv[5]) if len(sys.argv) > 5 else 4
rng = random.Random(20261202)
path = f"{run}/{set_name}/{name}/stages.jsonl"
record = None
for index, line in enumerate(open(path)):
    if '"tgeom"' in line:
        record = json.loads(line)
        break
g = E.parse(record['tgeom'])
dump = json.loads(record['tq_dump'])
mesh = E.Split(g).build()
s = E.snap(mesh)
stuv = E.snap.tuv
arms = {'split': (mesh.tris, mesh.parent, mesh.tuv, mesh.arc_of, mesh.node_vertex), 'snap': (s[0], s[1], stuv, s[2], s[3])}
log = open(out_path, 'a')


def diff(bad, base):
    return {k: bad.get(k, 0) - base.get(k, 0) for k in set(bad) | set(base) if bad.get(k, 0) != base.get(k, 0)}


def emit(arm, damage, what, d, extra=None):
    row = {'solve': name, 'arm': arm, 'damage': damage, 'what': what, 'caught': bool(d), 'by': d}
    if extra:
        row.update(extra)
    log.write(json.dumps(row) + '\n')
    log.flush()


for arm in ('split', 'snap'):
    tris, parent, tuv, arc_of, nv = arms[arm]
    pos = mesh.pos
    t0 = time.time()
    badA0, numA0, emb = G.check_embedding(g, pos, tris, parent, arc_of, nv, [])
    maps = C.CellMaps(g, pos, tris, tuv, arc_of, nv, dump, 5).run()
    out0 = maps.out

    def B(out=out0, dmp=dump):
        notes = []
        bad, num = G.check_maps(g, dmp, record, pos, tris, arc_of, nv, types.SimpleNamespace(out=out), emb, notes)
        return bad, num, notes

    badB0, numB0, notes0 = B()
    # coverage numbers of the clean run
    dn = dump['nodes']
    placed = emb['placed']
    cone_checked = sum(numB0['node_kinds'].values())
    info = {'faces': len(g['faces']), 'tris': len(tris), 'cells': len(g['cells']), 'mapped': len(out0), 'dump_nodes': len(dn),
            'g_nodes': len(g['nodes']), 'node_vertex': len(nv), 'dump_nodes_with_vertex': sum(1 for n in nv if str(n) in dn),
            'node_kinds_checked': cone_checked, 'dump_q_hist': dict(collections.Counter(f"q{v[1]}c{v[2]}" for v in dn.values())),
            'cleanA': dict(badA0), 'cleanB': dict(badB0), 'secs_clean': time.time() - t0,
            'bbox': [max(p[i] for p in g['pos']) - min(p[i] for p in g['pos']) for i in range(3)]}
    emit(arm, 'clean', '', {}, info)

    def with_uv(k, new_uv, cell=None):
        o = list(out0)
        t = o[k]
        o[k] = (t[0] if cell is None else cell, new_uv) + t[2:]
        return o

    def WH(k):
        uv = out0[k][1]
        return (int(round(max(p[0] for p in uv.values()))), int(round(max(p[1] for p in uv.values()))))

    def area(uv, t):
        a, b, c = (uv[x] for x in t)
        return 0.5 * ((b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]))

    def flips(uv, local):
        return sum(1 for t in local if not area(uv, t) > 0)

    cells = list(range(len(out0)))
    # ---------- 1 a triangle flipped
    for i in range(N):
        k = rng.choice(cells)
        cell, uv, local, reference, vertex_of, place3, fixed, on_side = out0[k]
        cand = [t for t in local if sum(c not in fixed for c in t) >= 2]
        if cand:
            t = rng.choice(cand)
            a, b = [c for c in t if c not in fixed][:2]
            u2 = dict(uv)
            u2[a], u2[b] = uv[b], uv[a]
            emit(arm, '1a two inner classes of a triangle swapped', f'cell {cell}', diff(B(with_uv(k, u2))[0], badB0), {'flipped': flips(u2, local)})
        cand = [t for t in local if any(c not in fixed for c in t)]
        if cand:
            t = rng.choice(cand)
            n = next(n for n in range(3) if t[n] not in fixed)
            c, a, b = t[n], t[(n + 1) % 3], t[(n + 2) % 3]
            p, pa, pb = uv[c], uv[a], uv[b]
            ex, ey = pb[0] - pa[0], pb[1] - pa[1]
            L = math.hypot(ex, ey)
            s_ = ((p[0] - pa[0]) * ex + (p[1] - pa[1]) * ey) / (L * L)
            foot = (pa[0] + s_ * ex, pa[1] + s_ * ey)
            h = math.hypot(p[0] - foot[0], p[1] - foot[1])
            for beyond in (1e-3, 1e-9):
                q = (foot[0] - beyond * (p[0] - foot[0]) / h, foot[1] - beyond * (p[1] - foot[1]) / h)
                u2 = dict(uv)
                u2[c] = q
                emit(arm, f'1b inner class pushed {beyond:g} across the opposite edge', f'cell {cell}', diff(B(with_uv(k, u2))[0], badB0),
                     {'flipped': flips(u2, local), 'area_of_it': area(u2, t)})
    # ---------- 2, 3 shifts
    for i in range(N):
        k = rng.choice(cells)
        uv = out0[k][1]
        emit(arm, '2 cell shifted by 0.3', f'cell {out0[k][0]}', diff(B(with_uv(k, {c: (p[0] + 0.3, p[1]) for c, p in uv.items()}))[0], badB0))
        sh = rng.choice([(1, 0), (-1, 0), (0, 1), (0, -1), (2, -3)])
        emit(arm, '3 cell shifted by a whole number', f'cell {out0[k][0]} by {sh}',
             diff(B(with_uv(k, {c: (p[0] + sh[0], p[1] + sh[1]) for c, p in uv.items()}))[0], badB0))
    # ---------- 4 quarter turn, 5 mirror
    square = [k for k in cells if WH(k)[0] == WH(k)[1]]
    oblong_odd = [k for k in cells if (WH(k)[0] - WH(k)[1]) % 2 == 1]
    oblong_even = [k for k in cells if WH(k)[0] != WH(k)[1] and (WH(k)[0] - WH(k)[1]) % 2 == 0]
    for label, pool in (('square', square), ('W-H odd', oblong_odd), ('W-H even, not 0', oblong_even)):
        for k in rng.sample(pool, min(N, len(pool))):
            uv = out0[k][1]
            W, H = WH(k)
            cx, cy = W / 2, H / 2
            emit(arm, f'4a quarter turn about its centre ({label})', f'cell {out0[k][0]} {W}x{H}',
                 diff(B(with_uv(k, {c: (cx - (p[1] - cy), cy + (p[0] - cx)) for c, p in uv.items()}))[0], badB0))
            emit(arm, f'4b quarter turn, put back at the origin ({label})', f'cell {out0[k][0]} {W}x{H}',
                 diff(B(with_uv(k, {c: (H - p[1], p[0]) for c, p in uv.items()}))[0], badB0))
            emit(arm, f'4c half turn about its centre ({label})', f'cell {out0[k][0]} {W}x{H}',
                 diff(B(with_uv(k, {c: (W - p[0], H - p[1]) for c, p in uv.items()}))[0], badB0))
    for k in rng.sample(cells, min(N, len(cells))):
        uv = out0[k][1]
        W, H = WH(k)
        emit(arm, '5 cell mirrored', f'cell {out0[k][0]} {W}x{H}', diff(B(with_uv(k, {c: (W - p[0], p[1]) for c, p in uv.items()}))[0], badB0))
    # ---------- 6 a critical node moved
    crit = [(k, c) for k in cells for c, v in out0[k][4].items() if v is not None and v in placed and g['nodes'][placed[v]][1] and c in out0[k][1]]
    for k, c in rng.sample(crit, min(N, len(crit))):
        uv = out0[k][1]
        for amount in (1e-6, 1e-8, 1e-10):
            for label, dv in (('x', (amount, 0.0)), ('y', (0.0, amount))):
                u2 = dict(uv)
                u2[c] = (uv[c][0] + dv[0], uv[c][1] + dv[1])
                emit(arm, f'6 critical node moved by {amount:g}', f'cell {out0[k][0]} class {c} along {label}', diff(B(with_uv(k, u2))[0], badB0))
    # ---------- 7 a border vertex slid 0.2 along its side in one cell only
    directed = emb['directed']
    mesh_border = set()
    for (a, b) in directed:
        if (b, a) not in directed:
            mesh_border.update((a, b))
    for label, want_border in (('arc between two cells', False), ('arc on the mesh border', True)):
        pool = [(k, c) for k in cells for c in out0[k][6] if len(out0[k][7][c]) == 1 and out0[k][4][c] is not None
                and out0[k][4][c] not in placed and (out0[k][4][c] in mesh_border) == want_border]
        for k, c in rng.sample(pool, min(N, len(pool))):
            uv, local = out0[k][1], out0[k][2]
            W, H = WH(k)
            (side,) = out0[k][7][c]
            p = uv[c]
            for amount in (0.2, 0.02):
                if side in (0, 2):
                    q = (p[0] + amount if p[0] + amount < W else p[0] - amount, p[1])
                else:
                    q = (p[0], p[1] + amount if p[1] + amount < H else p[1] - amount)
                u2 = dict(uv)
                u2[c] = q
                emit(arm, f'7 border vertex slid {amount:g} along its side in one cell ({label})', f'cell {out0[k][0]} class {c} side {side}',
                     diff(B(with_uv(k, u2))[0], badB0), {'flipped': flips(u2, local)})
    # ---------- 8 two cells exchanged (their numbers)
    by_shape = collections.defaultdict(list)
    for k in cells:
        by_shape[WH(k)].append(k)
    for i in range(N):
        a, b = rng.sample(cells, 2)
        o = list(out0)
        o[a] = (out0[b][0],) + out0[a][1:]
        o[b] = (out0[a][0],) + out0[b][1:]
        emit(arm, '8a two cells numbered as each other (any two)', f'cells {out0[a][0]} {WH(a)} and {out0[b][0]} {WH(b)}', diff(B(o)[0], badB0))
    same = [v for v in by_shape.values() if len(v) >= 2]
    for i in range(min(N, len(same))):
        a, b = rng.sample(rng.choice(same), 2)
        o = list(out0)
        o[a] = (out0[b][0],) + out0[a][1:]
        o[b] = (out0[a][0],) + out0[b][1:]
        emit(arm, '8b two cells numbered as each other (same W x H)', f'cells {out0[a][0]} and {out0[b][0]} {WH(a)}', diff(B(o)[0], badB0))
    # ---------- 9 a cone's quarters changed in the dump
    for label, sel in (('closed fan, q != 4', lambda v: v[2] == 1 and v[1] != 4), ('closed fan, q == 4', lambda v: v[2] == 1 and v[1] == 4),
                       ('open fan (border node)', lambda v: v[2] == 0)):
        pool = [n for n, v in dn.items() if sel(v)]
        for n in rng.sample(pool, min(N, len(pool))):
            for step in (1, -1):
                d2 = dict(dump)
                d2['nodes'] = dict(dn)
                v = list(dn[n])
                v[1] += step
                d2['nodes'][n] = v
                emit(arm, f'9 quarters changed by {step:+d} in the dump ({label})', f'node {n} record {dn[n][:3]}', diff(B(out0, d2)[0], badB0),
                     {'node_has_vertex': int(n) in nv})
    # ---------- 10 an arc edge untagged
    es = list(arc_of)
    for e in rng.sample(es, min(N, len(es))):
        ao = dict(arc_of)
        del ao[e]
        emit(arm, '10 one arc edge untagged', f'edge {tuple(e)} of arc {arc_of[e]}', diff(G.check_embedding(g, pos, tris, parent, ao, nv, [])[0], badA0))
    # ---------- 11 a triangle turned over
    for i in rng.sample(range(len(tris)), min(N, len(tris))):
        t2 = list(tris)
        a, b, c = t2[i]
        t2[i] = (a, c, b)
        emit(arm, '11 one embedded triangle turned over', f'triangle {i}', diff(G.check_embedding(g, pos, t2, parent, arc_of, nv, [])[0], badA0))
    # ---------- 12 an inserted vertex moved off its face
    ins = sorted({v for t in tris for v in t if v >= len(g['pos'])})
    tri_of = collections.defaultdict(list)
    for i, t in enumerate(tris):
        for v in t:
            tri_of[v].append(i)
    for w in rng.sample(ins, min(N, len(ins))):
        f = parent[tri_of[w][0]]
        A_, B_, C_ = (g['pos'][v] for v in g['faces'][f])
        n = G.cross3(G.sub3(B_, A_), G.sub3(C_, A_))
        ln = G.len3(n)
        n = tuple(x / ln for x in n)
        host = mesh.inserted[w]
        if host[0] == 'e':
            ed = G.sub3(g['pos'][host[2]], g['pos'][host[1]])
        else:
            ed = G.sub3(B_, A_)
        le = G.len3(ed)
        ed = tuple(x / le for x in ed)
        inplane = G.cross3(n, ed)
        for amount in (1e-6, 1e-8, 1e-10):
            for label, d in (('along the face normal', n), ('in the plane, across its host edge', inplane), ('along its host edge', ed)):
                p2 = list(pos)
                p2[w] = tuple(pos[w][j] + amount * d[j] for j in range(3))
                emit(arm, f'12 inserted vertex moved {amount:g} {label}', f'vertex {w} host {host[0]} face size {math.sqrt(ln):.3g}',
                     diff(G.check_embedding(g, p2, tris, parent, arc_of, nv, [])[0], badA0))
    print(name, arm, 'done', f'{time.time() - t0:.0f}s', flush=True)
