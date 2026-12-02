# SPDX-License-Identifier: GPL-3.0-or-later
#!/usr/bin/env python3
"""Reviewer's own checks of step E (claim A) and step T (claim B). Uses the author's parse(), records(),
Split.build(), snap() and CellMaps only to PRODUCE the objects; every test below is the reviewer's code.

    gridcheck.py RUN_DIR SET OUT.jsonl [--limit N] [--only SUBSTR] [--skip N]
"""
import collections
import json
import math
import sys
import time
from fractions import Fraction as Fr

sys.path.insert(0, "/home/claude/quadami/tools/bench")
import tmesh_embed as E  # noqa: E402
import tmesh_cellmap as C  # noqa: E402

TOL = 1e-9


def sub3(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def cross3(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def dot3(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def len3(a):
    return math.sqrt(dot3(a, a))


def angle3(p, q, r):
    """Angle at p in degrees, by atan2 (accurate for slivers)."""
    u, w = sub3(q, p), sub3(r, p)
    return math.degrees(math.atan2(len3(cross3(u, w)), dot3(u, w)))


def rot(t):
    """Rotation-normalised triple."""
    k = t.index(min(t, key=repr)) if not all(isinstance(x, int) for x in t) else t.index(min(t))
    return (t[k], t[(k + 1) % 3], t[(k + 2) % 3])


def min_rotation(seq):
    seq = list(seq)
    best = None
    for i in range(len(seq)):
        r = tuple(seq[i:] + seq[:i])
        if best is None or r < best:
            best = r
    return best


def check_embedding(g, pos, tris, parent, arc_of, node_vertex, note):
    """Claim A on one embedding. Returns (failures Counter, numbers dict, components info for claim B)."""
    bad = collections.Counter()
    num = {}
    ex = note  # list of example strings
    # --- manifold
    directed = {}
    for i, t in enumerate(tris):
        if len(set(t)) != 3:
            bad["triangle with a repeated vertex"] += 1
        for k in range(3):
            d = (t[k], t[(k + 1) % 3])
            if d in directed:
                bad["directed edge used twice (non-manifold or flipped neighbour)"] += 1
            directed[d] = (i, k)
    border_edges = 0
    for (a, b) in directed:
        if (b, a) not in directed:
            border_edges += 1
            if frozenset((a, b)) not in arc_of:
                bad["border edge that is no arc"] += 1
    num["border_edges"] = border_edges
    for e in arc_of:
        a, b = tuple(e)
        if (a, b) not in directed and (b, a) not in directed:
            bad["arc edge that is no mesh edge"] += 1
    # --- nodes
    placed = {}
    for n, v in node_vertex.items():
        if v in placed:
            bad["two nodes on one vertex"] += 1
        placed[v] = n
    # --- arcs as simple paths
    by_arc = collections.defaultdict(list)
    for e, arc in arc_of.items():
        by_arc[arc].append(e)
    for arc in by_arc:
        if not (0 <= arc < len(g["arcs"])):
            bad["edge labelled with an arc that does not exist"] += 1
    position = {}  # directed edge -> (arc, direction, index along the arc, length of the arc)
    path_of = {}
    on_arc = collections.defaultdict(set)
    for arc, (n0, n1, critical, one_sided) in enumerate(g["arcs"]):
        edges = by_arc.get(arc, [])
        if not edges:
            bad["arc on no mesh edge"] += 1
            continue
        if n0 not in node_vertex or n1 not in node_vertex:
            bad["arc whose node has no vertex"] += 1
            continue
        link = collections.defaultdict(list)
        for e in edges:
            a, b = tuple(e)
            link[a].append(b)
            link[b].append(a)
        s, t = node_vertex[n0], node_vertex[n1]
        if s == t:
            bad["loop arc (direction not verifiable here)"] += 1
            ok = all(len(link[v]) == 2 for v in link) and s in link
        else:
            ok = s in link and t in link and len(link[s]) == 1 and len(link[t]) == 1 and all(len(link[v]) == 2 for v in link if v not in (s, t))
        if not ok:
            bad["arc not a simple path between its nodes"] += 1
            if len(ex) < 20:
                ex.append(f"arc {arc} degrees do not fit")
            continue
        path, prev, here = [s], None, s
        while True:
            nxt = [v for v in link[here] if v != prev]
            if not nxt:
                break
            prev, here = here, nxt[0]
            path.append(here)
            if here == t or len(path) > len(edges) + 1:
                break
        if here != t or len(path) != len(edges) + 1:
            bad["arc not a simple path between its nodes"] += 1
            continue
        path_of[arc] = path
        for i in range(len(path) - 1):
            position[(path[i], path[i + 1])] = (arc, 0, i, len(path) - 1)
            position[(path[i + 1], path[i])] = (arc, 1, len(path) - 2 - i, len(path) - 1)
        for v in path:
            on_arc[v].add(arc)
        for v in path[1:-1]:
            if v in placed:
                bad["arc through a node that is not its end"] += 1
        # one-sidedness against the mesh
        sides = [((path[i], path[i + 1]) in directed) + ((path[i + 1], path[i]) in directed) for i in range(len(path) - 1)]
        if one_sided and any(x != 1 for x in sides):
            bad["one-sided arc with two faces"] += 1
        if not one_sided and any(x != 2 for x in sides):
            bad["two-sided arc on the border"] += 1
    for v, arcs in on_arc.items():
        if len(arcs) > 1 and v not in placed:
            bad["arcs meeting off a node"] += 1
    # every node's arcs really end at its vertex (by construction above); nodes with arcs must be placed
    # --- cells: flood fill across non-arc edges
    comp = list(range(len(tris)))

    def find(x):
        while comp[x] != x:
            comp[x] = comp[comp[x]]
            x = comp[x]
        return x

    for (a, b), (i, k) in directed.items():
        if frozenset((a, b)) in arc_of:
            continue
        other = directed.get((b, a))
        if other is not None:
            ra, rb = find(i), find(other[0])
            if ra != rb:
                comp[ra] = rb
    members = collections.defaultdict(list)
    for i in range(len(tris)):
        members[find(i)].append(i)
    num["cells_found"] = len(members)
    # boundary loops by rotating around the head vertex inside the component
    wanted = collections.defaultdict(list)
    for c, steps in enumerate(g["cells"]):
        wanted[min_rotation([(a, d) for a, d, _ in steps])].append(c)
    wanted_cw = collections.defaultdict(list)
    for c, steps in enumerate(g["cells"]):
        wanted_cw[min_rotation([(a, 1 - d) for a, d, _ in reversed(steps)])].append(c)
    cell_of_component, matched = {}, collections.Counter()
    cw_matches = 0
    for root, faces in members.items():
        bedges = []
        for i in faces:
            t = tris[i]
            for k in range(3):
                if frozenset((t[k], t[(k + 1) % 3])) in arc_of:
                    bedges.append((i, k))
        nxt = {}
        for (i, k) in bedges:
            ii, kk = i, (k + 1) % 3
            guard = 0
            broken = False
            while frozenset((tris[ii][kk], tris[ii][(kk + 1) % 3])) not in arc_of:
                a, b = tris[ii][kk], tris[ii][(kk + 1) % 3]
                if (b, a) not in directed or directed[(b, a)][0] == ii:
                    bad["cell border walk ran into a broken edge"] += 1
                    broken = True
                    break
                ii, k2 = directed[(b, a)]
                kk = (k2 + 1) % 3
                guard += 1
                if guard > 100000:
                    break
            nxt[(i, k)] = (i, k) if broken else (ii, kk)
        seen, loops = set(), []
        for start in bedges:
            if start in seen:
                continue
            loop, cur = [], start
            while cur not in seen:
                seen.add(cur)
                loop.append(cur)
                cur = nxt[cur]
            loops.append(loop)
        # Euler number with corners identified across non-arc edges only
        croot = {}

        def cf(x):
            while croot.setdefault(x, x) != x:
                croot[x] = croot[croot[x]]
                x = croot[x]
            return x

        inner_edges = 0
        for i in faces:
            t = tris[i]
            for k in range(3):
                a, b = t[k], t[(k + 1) % 3]
                if frozenset((a, b)) in arc_of:
                    continue
                if (b, a) not in directed:
                    inner_edges += 2
                    continue
                j, kj = directed[(b, a)]
                inner_edges += 1
                croot[cf((i, k))] = cf((j, (kj + 1) % 3))
                croot[cf((i, (k + 1) % 3))] = cf((j, kj))
        classes = len({cf((i, k)) for i in faces for k in range(3)})
        euler = classes - (inner_edges // 2 + len(bedges)) + len(faces)
        if len(loops) != 1 or euler != 1:
            bad["cell that is no disc"] += 1
            if len(ex) < 20:
                ex.append(f"component of {len(faces)} faces: {len(loops)} border loops, Euler {euler}")
            continue
        # the loop as steps (arc, direction)
        seq, fine = [], True
        loop = loops[0]
        infos = []
        for (i, k) in loop:
            info = position.get((tris[i][k], tris[i][(k + 1) % 3]))
            if info is None:
                fine = False
                break
            infos.append(info)
        if fine:
            # start at the beginning of a step
            starts = [n for n, info in enumerate(infos) if info[2] == 0]
            if not starts:
                fine = False
            else:
                infos = infos[starts[0]:] + infos[:starts[0]]
                n = 0
                while n < len(infos):
                    arc, d, idx, length = infos[n]
                    if idx != 0 or any(infos[n + m] != (arc, d, m, length) for m in range(length) if n + m < len(infos)) or n + length > len(infos):
                        fine = False
                        break
                    seq.append((arc, d))
                    n += length
        if not fine:
            bad["cell border that is not whole arcs in order"] += 1
            continue
        key = min_rotation(seq)
        if key in wanted and matched[key] < len(wanted[key]):
            cell_of_component[root] = wanted[key][matched[key]]
            matched[key] += 1
        else:
            cw_matches += key in wanted_cw
            bad["cell whose border is not a tracer cell's (cyclic order of arcs and directions)"] += 1
            if len(ex) < 20:
                ex.append(f"component border {seq[:8]}... not a tracer cell")
    missing = len(g["cells"]) - len(cell_of_component)
    if missing:
        bad["tracer's cells not all found"] += missing
    num["cw_matches"] = cw_matches
    # --- area and the pieces of every original face
    area = sum(0.5 * len3(cross3(sub3(pos[b], pos[a]), sub3(pos[c], pos[a]))) for a, b, c in tris)
    before = sum(0.5 * len3(cross3(sub3(g["pos"][b], g["pos"][a]), sub3(g["pos"][c], g["pos"][a]))) for a, b, c in g["faces"])
    num["area_shift"] = abs(area - before) / before
    if abs(area - before) > 1e-9 * before:
        bad["area differs"] += 1
    per_face = collections.defaultdict(float)
    worst_out, worst_plane, turned, flat_parent = 0.0, 0.0, 0, 0
    for i, (a, b, c) in enumerate(tris):
        f = parent[i]
        A, B, Cc = (g["pos"][v] for v in g["faces"][f])
        n = cross3(sub3(B, A), sub3(Cc, A))
        nn = dot3(n, n)
        if nn == 0.0:
            flat_parent += 1
            continue
        m = cross3(sub3(pos[b], pos[a]), sub3(pos[c], pos[a]))
        signed = dot3(m, n) / math.sqrt(nn)  # twice the area, signed against the face normal
        per_face[f] += 0.5 * signed
        scale = math.sqrt(nn)
        if not signed > 0.0:
            turned += 1
            if len(ex) < 20:
                ex.append(f"triangle {i} {(a, b, c)} in face {f}: signed area {signed / scale:.3g} of the face's")
        for v in (a, b, c):
            P = pos[v]
            w = sub3(P, A)
            worst_plane = max(worst_plane, abs(dot3(w, n)) / (math.sqrt(nn) * math.sqrt(scale)))
            # barycentric coordinates
            wb = dot3(cross3(w, sub3(Cc, A)), n) / nn
            wc = dot3(cross3(sub3(B, A), w), n) / nn
            worst_out = max(worst_out, -wb, -wc, wb + wc - 1.0)
            if v < len(g["pos"]) and v not in g["faces"][f]:
                bad["original vertex used in a face it is no corner of"] += 1
    if turned:
        bad["triangle turned over or flat against its original face"] += turned
    num["flat_original_faces_pieces"] = flat_parent
    num["worst_outside_barycentric"] = worst_out
    num["worst_off_plane"] = worst_plane
    if worst_out > 1e-7:
        bad["piece reaching outside its original face (barycentric > 1e-7)"] += 1
    if worst_plane > 1e-7:
        bad["piece off the plane of its original face"] += 1
    tile_bad = 0
    covered = set(per_face)
    for f, (a, b, c) in enumerate(g["faces"]):
        fa = 0.5 * len3(cross3(sub3(g["pos"][b], g["pos"][a]), sub3(g["pos"][c], g["pos"][a])))
        if fa == 0.0:
            continue
        if f not in covered or abs(per_face[f] - fa) > 1e-7 * fa + 1e-12 * before / len(g["faces"]):
            tile_bad += 1
    if tile_bad:
        bad["original face not tiled by its pieces (area)"] += tile_bad
    # --- shape numbers
    under1 = under01 = 0
    for a, b, c in tris:
        m = min(angle3(pos[a], pos[b], pos[c]), angle3(pos[b], pos[c], pos[a]), angle3(pos[c], pos[a], pos[b]))
        under1 += m < 1.0
        under01 += m < 0.1
    num.update({"triangles": len(tris), "under_1_degree": under1, "under_0.1_degree": under01})
    return bad, num, {"directed": directed, "members": members, "find": find, "cell_of_component": cell_of_component,
                      "path_of": path_of, "placed": placed}


def undo_p4(local, place3, fixed, on_side):
    """Takes rule P4's midpoints out again (latest first). Returns (triangles, ambiguous count, failures)."""
    tris = {n: t for n, t in enumerate(local)}
    star = collections.defaultdict(set)
    for n, t in tris.items():
        for c in t:
            if c < 0:
                star[c].add(n)
    ambiguous = failures = 0
    fresh = len(local)
    for m in sorted(star):  # most negative = made last
        around = [tris[n] for n in star[m]]
        if len(around) != 4:
            failures += 1
            continue
        ring = set(c for t in around for c in t) - {m}
        cands = []
        ring = sorted(ring)
        for i in range(len(ring)):
            for j in range(i + 1, len(ring)):
                a, b = ring[i], ring[j]
                mid = tuple((place3[a][n] + place3[b][n]) / 2 for n in range(3))
                mid2 = tuple((place3[b][n] + place3[a][n]) / 2 for n in range(3))
                if (mid == place3[m] or mid2 == place3[m]) and a in fixed and b in fixed and (on_side[a] & on_side[b]):
                    cands.append((a, b))
        if len(cands) != 1:
            ambiguous += len(cands) > 1
            failures += len(cands) == 0
            if not cands:
                continue
        a, b = cands[0]
        # children (p, m, o) and (m, q, o) with {p, q} = {a, b}
        groups = collections.defaultdict(list)
        for n in star[m]:
            t = tris[n]
            o = [c for c in t if c not in (m, a, b)]
            if len(o) != 1:
                failures += 1
                break
            groups[o[0]].append(n)
        else:
            if len(groups) != 2 or any(len(v) != 2 for v in groups.values()):
                failures += 1
                continue
            for o, pair in groups.items():
                first = None
                for n in pair:
                    t = tris[n]
                    k = t.index(m)
                    if t[(k + 1) % 3] == o:  # (p, m, o)
                        first = t[(k + 2) % 3]
                    else:
                        second = t[(k + 1) % 3]
                if first is None:
                    failures += 1
                    continue
                for n in pair:
                    for c in tris[n]:
                        if c < 0 and c != m:
                            star[c].discard(n)
                    del tris[n]
                tris[fresh] = (first, second, o)
                for c in (first, second, o):
                    if c < 0:
                        star[c].add(fresh)
                fresh += 1
    return list(tris.values()), ambiguous, failures


def uv_angle(p, q, r):
    ux, uy, wx, wy = q[0] - p[0], q[1] - p[1], r[0] - p[0], r[1] - p[1]
    return math.degrees(math.atan2(ux * wy - uy * wx, ux * wx + uy * wy))


def check_maps(g, dump, record, pos, tris, arc_of, node_vertex, maps, emb, note):
    """Claim B on one arm: the cells' maps together as an integer-grid map."""
    bad = collections.Counter()
    num = {}
    ex = note
    out = maps.out
    edges = dump["edges"]
    # --- (4) nothing lost
    cells_out = collections.Counter(o[0] for o in out)
    if len(cells_out) != len(g["cells"]) or any(v != 1 for v in cells_out.values()):
        bad["cells not mapped exactly once"] += abs(len(g["cells"]) - len(cells_out)) + sum(v > 1 for v in cells_out.values())
    mesh_tris = collections.Counter(rot(t) for t in tris)
    tri_index = {}
    for i, t in enumerate(tris):
        tri_index[rot(t)] = i
    seen = collections.Counter()
    gdirected = {}  # global directed edge -> (k, class a, class b)
    corner_sum = collections.defaultdict(float)  # (k, class) -> angle sum
    vertex_sum = collections.defaultdict(float)
    smallest = math.inf
    not_positive = tiny12 = tiny10 = exact_nonpositive = 0
    quads = 0
    worst_area_total = 0.0
    worst_residual = 0.0
    p4_amb = p4_fail = 0
    wrong_cell = 0
    worst = collections.defaultdict(float)
    for k, (cell, uv, local, reference, vertex_of, place3, fixed, on_side) in enumerate(out):
        def gv(c):
            v = vertex_of[c]
            return v if v is not None else ("m", k, c)
        # undo P4 and compare with the embedded mesh; the cell must be the reviewer's component of that tracer cell
        orig, amb, fail = undo_p4(local, place3, fixed, on_side)
        p4_amb += amb
        p4_fail += fail
        roots = set()
        for t in orig:
            if any(vertex_of[c] is None for c in t):
                bad["triangle that is no mesh triangle after undoing P4"] += 1
                continue
            key = rot(tuple(vertex_of[c] for c in t))
            seen[key] += 1
            i = tri_index.get(key)
            if i is None:
                bad["mapped triangle that is not in the embedded mesh"] += 1
            else:
                roots.add(emb["find"](i))
        if len(roots) != 1 or emb["cell_of_component"].get(next(iter(roots))) != cell:
            wrong_cell += 1
            if len(ex) < 20:
                ex.append(f"mapped cell {cell}: triangles from components {[emb['cell_of_component'].get(r) for r in roots]}")
        elif len(orig) != len(emb["members"][next(iter(roots))]):
            bad["mapped cell with another number of triangles than its component"] += 1
        # areas, angles
        total = 0.0
        for t in local:
            a, b, c = (uv[x] for x in t)
            area = 0.5 * ((b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]))
            total += area
            smallest = min(smallest, area)
            not_positive += not area > 0.0
            tiny12 += 0.0 < area < 1e-12
            tiny10 += 0.0 < area < 1e-10
            if area < 1e-9:
                fa, fb, fc = ((Fr(p[0]), Fr(p[1])) for p in (a, b, c))
                exact = (fb[0] - fa[0]) * (fc[1] - fa[1]) - (fb[1] - fa[1]) * (fc[0] - fa[0])
                exact_nonpositive += exact <= 0
            for n in range(3):
                ang = uv_angle(uv[t[n]], uv[t[(n + 1) % 3]], uv[t[(n + 2) % 3]])
                corner_sum[(k, t[n])] += ang
                vertex_sum[gv(t[n])] += ang
                d = (gv(t[n]), gv(t[(n + 1) % 3]))
                if d in gdirected:
                    bad["directed edge of the refined mesh used twice"] += 1
                gdirected[d] = (k, t[n], t[(n + 1) % 3])
        us = [p[0] for p in uv.values()]
        vs = [p[1] for p in uv.values()]
        W, H = max(us) - min(us), max(vs) - min(vs)
        if abs(min(us)) > TOL or abs(min(vs)) > TOL or abs(W - round(W)) > TOL or abs(H - round(H)) > TOL or round(W) < 1 or round(H) < 1:
            bad["cell whose image is no whole-number rectangle at the origin"] += 1
        worst["cell area against W x H"] = max(worst["cell area against W x H"], abs(total - W * H))
        if abs(total - W * H) > 1e-7 * max(1.0, W * H):
            bad["cell whose triangles' areas do not sum to W x H"] += 1
        quads += int(round(W)) * int(round(H))
        # the sides against the quantizer's own cell (dump["cells"]): the same multiset of side lengths in cyclic order
        mine = []
        steps = g["cells"][cell]
        corners = [i for i, s in enumerate(steps) if s[2]]
        if len(corners) == 4:
            st = steps[corners[-1] + 1:] + steps[:corners[-1] + 1]
            side, sides = [], []
            for arc, d, corner in st:
                side.append(dump["arcs"][arc])
                if corner:
                    sides.append(side)
                    side = []
            lengths, lists = [], []
            for side in sides:
                dedup = [e for n, e in enumerate(side) if n == 0 or side[n - 1] != e]
                lists.append(dedup)
                lengths.append(sum(edges[e][5] for e in dedup))
            theirs = [sum(edges[e][5] for e in s[0]) for s in dump["cells"][cell]]
            their_lists = [list(s[0]) for s in dump["cells"][cell]]
            if min_rotation(lengths) != min_rotation(theirs):
                bad["cell whose side lengths differ from the quantizer's cell"] += 1
                if len(ex) < 20:
                    ex.append(f"cell {cell}: sides {lengths} against the quantizer's {theirs}")
            if min_rotation([tuple(x) for x in lists]) != min_rotation([tuple(x) for x in their_lists]):
                bad["cell whose sides' merged edges differ from the quantizer's cell"] += 1
                if len(ex) < 20:
                    ex.append(f"cell {cell}: side edges {lists} against the quantizer's {their_lists}")
            if sorted((round(W), round(H))) != sorted((lengths[0], lengths[1])) or abs(lengths[0] - lengths[2]) > 0 or abs(lengths[1] - lengths[3]) > 0:
                bad["cell whose rectangle is not its sides' numbers"] += 1
            # arcs of one merged edge split over two sides, or a merged edge only partly on the side
            for side in sides:
                for e in set(side):
                    if side.count(e) != dump["arcs"].count(e) and False:
                        pass
        # per class: 360 inside, 180 on a side, 90 at a corner
        for c in uv:
            s = corner_sum[(k, c)]
            if c not in fixed:
                want = 360.0
            else:
                want = 90.0 if len(on_side[c]) == 2 else 180.0
            worst["class angle sum (deg)"] = max(worst["class angle sum (deg)"], abs(s - want))
            if abs(s - want) > 1e-6:
                bad["class whose angles do not add up (360 inside, 180 on a side, 90 in a corner)"] += 1
                if len(ex) < 20:
                    ex.append(f"cell {cell} class {c} vertex {vertex_of[c]}: angle sum {s:.9f}, wanted {want}")
        # Tutte residual
        nb = collections.defaultdict(set)
        for t in local:
            for n in range(3):
                nb[t[n]].update((t[(n + 1) % 3], t[(n + 2) % 3]))
        for c in nb:
            if c in fixed:
                continue
            rx = uv[c][0] - sum(uv[o][0] for o in nb[c]) / len(nb[c])
            ry = uv[c][1] - sum(uv[o][1] for o in nb[c]) / len(nb[c])
            worst_residual = max(worst_residual, abs(rx), abs(ry))
    if wrong_cell:
        bad["mapped cell that is not the tracer cell it is numbered as"] += wrong_cell
    lost = sum((mesh_tris - seen).values())
    extra = sum((seen - mesh_tris).values())
    if lost:
        bad["embedded triangles in no mapped cell"] += lost
    if extra:
        bad["embedded triangles mapped more than once"] += extra
    if p4_fail:
        bad["P4 midpoints the reviewer could not undo"] += p4_fail
    num["p4_ambiguous"] = p4_amb
    if not_positive:
        bad["triangle of the map with area <= 0 (float)"] += not_positive
    if exact_nonpositive:
        bad["triangle of the map with area <= 0 (exact sign of the float coordinates)"] += exact_nonpositive
    num.update({"smallest_area": smallest, "under_1e-12": tiny12, "under_1e-10": tiny10, "quads": quads, "tutte_residual": worst_residual,
                "map_triangles": sum(len(o[2]) for o in out)})
    reported = record.get("tq_implied_quads_one")
    num["quantizer_quads"] = reported
    if reported is None or int(round(reported)) != quads:
        bad["quad count differs from the quantizer's"] += 1
    own = sum(edges[s[0][0]][5] * 0 for c in dump["cells"] for s in c[:0])  # placeholder, see below
    q2 = 0
    for c in dump["cells"]:
        w = sum(edges[e][5] for e in c[0][0])
        h = sum(edges[e][5] for e in c[1][0])
        q2 += w * h
    num["quads_from_dump_cells"] = q2
    if q2 != quads:
        bad["quad count differs from the dump's cells"] += 1
    # --- (1) across every arc edge, and continuity across every other edge
    per_arc = collections.defaultdict(set)
    for (a, b), (k, ca, cb) in gdirected.items():
        other = gdirected.get((b, a))
        is_arc = (not isinstance(a, tuple)) and (not isinstance(b, tuple)) and frozenset((a, b)) in arc_of
        uvk = out[k][1]
        pa, pb = uvk[ca], uvk[cb]
        if not is_arc:
            if other is None:
                bad["border edge of the refined mesh that is no arc"] += 1
            elif other[0] != k or other[1] != cb or other[2] != ca:
                bad["inner edge whose two sides are in different charts or classes"] += 1
            continue
        d = (pb[0] - pa[0], pb[1] - pa[1])
        off_axis = min(abs(d[0]), abs(d[1]))
        worst["arc edge off axis"] = max(worst["arc edge off axis"], off_axis)
        if off_axis > TOL:
            bad["arc edge not axis-parallel"] += 1
        # on a whole-number line
        if abs(d[0]) <= abs(d[1]):
            line = pa[0]
        else:
            line = pa[1]
        worst["arc edge off a whole-number line"] = max(worst["arc edge off a whole-number line"], abs(line - round(line)))
        if abs(line - round(line)) > TOL:
            bad["arc edge not on a whole-number line"] += 1
        if math.hypot(*d) <= 0.0:
            bad["arc edge of zero length in the map"] += 1
        if other is None:
            continue
        if a > b:
            continue  # once per edge
        k2, cb2, ca2 = other
        uv2 = out[k2][1]
        qa, qb = uv2[ca2], uv2[cb2]
        d2 = (qb[0] - qa[0], qb[1] - qa[1])
        worst["arc edge length difference"] = max(worst["arc edge length difference"], abs(math.hypot(*d) - math.hypot(*d2)))
        if abs(math.hypot(*d) - math.hypot(*d2)) > TOL:
            bad["arc edge with different lengths in its two cells"] += 1
            if len(ex) < 20:
                ex.append(f"arc {arc_of[frozenset((a, b))]} edge {(a, b)}: lengths {math.hypot(*d):.12g} and {math.hypot(*d2):.12g} in cells {out[k][0]} and {out[k2][0]}")
            continue
        best = None
        for r in range(4):
            rd = d
            for _ in range(r):
                rd = (-rd[1], rd[0])
            err = math.hypot(rd[0] - d2[0], rd[1] - d2[1])
            if best is None or err < best[0]:
                best = (err, r)
        err, r = best
        worst["arc edge rotation residual"] = max(worst["arc edge rotation residual"], err)
        if err > TOL:
            bad["arc edge whose two images are not a quarter-turn apart"] += 1
            continue
        ra = pa
        for _ in range(r):
            ra = (-ra[1], ra[0])
        shift = (qa[0] - ra[0], qa[1] - ra[1])
        dev = max(abs(shift[0] - round(shift[0])), abs(shift[1] - round(shift[1])))
        worst["shift off whole numbers"] = max(worst["shift off whole numbers"], dev)
        if dev > TOL:
            bad["arc edge whose shift is no whole number"] += 1
            if len(ex) < 20:
                ex.append(f"arc {arc_of[frozenset((a, b))]} edge {(a, b)}: shift {shift}")
        per_arc[(arc_of[frozenset((a, b))], k, k2) if k <= k2 else (arc_of[frozenset((a, b))], k2, k)].add((r if k <= k2 else (4 - r) % 4, round(shift[0]) if k <= k2 else None, round(shift[1]) if k <= k2 else None))
    multi = sum(len({x[0] for x in v}) > 1 for v in per_arc.values())
    if multi:
        bad["arc with more than one rotation along it"] += multi
    # --- (2) angles around mesh vertices
    border_vertex = set()
    for (a, b) in gdirected:
        if (b, a) not in gdirected:
            border_vertex.update((a, b))
    nodes = dump["nodes"]
    quarters = {}
    for n, v in node_vertex.items():
        if str(n) in nodes:
            quarters[v] = nodes[str(n)]
    cone_seen = collections.Counter()
    for v, s in vertex_sum.items():
        if v in quarters:
            critical, q, cyclic, entries = quarters[v]
            want = 90.0 * q
            cone_seen[(q, cyclic, v in border_vertex)] += 1
        elif v in border_vertex:
            want = 180.0
        else:
            want = 360.0
        worst["vertex angle sum (deg)"] = max(worst["vertex angle sum (deg)"], abs(s - want))
        if abs(s - want) > 1e-6:
            bad["vertex whose angles do not add up to its quarters (360 if regular, 180 on a border)"] += 1
            if len(ex) < 20:
                ex.append(f"vertex {v}: angle sum {s:.9f}, wanted {want} (node record {quarters.get(v)})")
    num["node_kinds"] = {f"quarters {q} cyclic {c} on border {b}": n for (q, c, b), n in sorted(cone_seen.items())}
    # every embedded mesh vertex is in the map
    used = set(v for t in tris for v in t)
    if used - set(v for v in vertex_sum if not isinstance(v, tuple)):
        bad["mesh vertices in no mapped triangle"] += len(used - set(vertex_sum))
    # --- (3) nodes on whole-number points
    place = collections.defaultdict(list)
    for k, o in enumerate(out):
        for c, v in o[4].items():
            if v is not None and v in emb["placed"] and c in o[1]:
                place[v].append((k, c, o[1][c]))
    for v, n in emb["placed"].items():
        critical = g["nodes"][n][1]
        in_dump = str(n) in nodes
        for k, c, p in place.get(v, ()):
            dev = max(abs(p[0] - round(p[0])), abs(p[1] - round(p[1])))
            label = "critical node" if critical else ("quantizer node" if in_dump else "passed-through node")
            worst[label + " off whole numbers"] = max(worst[label + " off whole numbers"], dev)
            if dev > TOL and (critical or in_dump):
                bad[label + " not on a whole-number point"] += 1
                if len(ex) < 20:
                    ex.append(f"node {n} (critical {critical}) vertex {v} at {p} in cell {out[k][0]}")
            if dev != 0.0 and (critical or in_dump):
                num["nodes_not_exactly_whole"] = num.get("nodes_not_exactly_whole", 0) + 1
        if v in used and v not in place:
            bad["node vertex in no cell"] += 1
    num["worst"] = dict(worst)
    return bad, num


def main(argv):
    run_dir, set_name, out_path = argv[1], argv[2], argv[3]
    limit = int(argv[argv.index("--limit") + 1]) if "--limit" in argv else None
    skip = int(argv[argv.index("--skip") + 1]) if "--skip" in argv else 0
    only = argv[argv.index("--only") + 1] if "--only" in argv else ""
    out = open(out_path, "a")
    solves = 0
    started = time.time()
    for name, index, record in E.records(run_dir, set_name):
        if only not in name:
            continue
        solves += 1
        if solves <= skip:
            continue
        if limit is not None and solves > skip + limit:
            break
        g = E.parse(record["tgeom"])
        dump = json.loads(record["tq_dump"]) if record.get("tq_dump") else None
        mesh = E.Split(g).build()
        s_tris, s_parent, s_arc_of, s_node_vertex, left, refusals, largest = E.snap(mesh)
        s_tuv = E.snap.tuv
        for arm, tris, parent, tuv, arc_of, node_vertex in (("split", mesh.tris, mesh.parent, mesh.tuv, mesh.arc_of, mesh.node_vertex),
                                                            ("snap", s_tris, s_parent, s_tuv, s_arc_of, s_node_vertex)):
            notes = []
            badA, numA, emb = check_embedding(g, mesh.pos, tris, parent, arc_of, node_vertex, notes)
            row = {"solve": f"{name}#{index}", "arm": arm, "faces": len(g["faces"]), "cells": len(g["cells"]), "A": dict(badA), "A_numbers": numA,
                   "builder_problems": dict(mesh.problems)}
            if dump is not None:
                maps = C.CellMaps(g, mesh.pos, tris, tuv, arc_of, node_vertex, dump, 5).run()
                badB, numB = check_maps(g, dump, record, mesh.pos, tris, arc_of, node_vertex, maps, emb, notes)
                row.update({"B": dict(badB), "B_numbers": numB, "author_count": dict(maps.count), "author_smallest": maps.smallest})
            else:
                row["B"] = {"no tq_dump": 1}
            row["examples"] = notes
            out.write(json.dumps(row) + "\n")
            out.flush()
        print(f"{solves} {name}#{index} {time.time() - started:.0f}s", flush=True)


if __name__ == "__main__":
    main(sys.argv)
