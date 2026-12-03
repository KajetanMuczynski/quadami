# SPDX-License-Identifier: GPL-3.0-or-later
"""Claim C (line Z3), reviewer's tests.

    c_check.py [--arm split] [--limit N] [--only NAME] [--twists N]

parts() is a copy of the set-up inside tmesh_zero_paths.z3 (its lines 101-192: the embedding, the two
states, the maps, the numbers' side and share, the tree and the loops), changed only so that the
pieces can be used apart. With them:
  1 the author's Z3 is run again (author's develop) and the paths whose offset by the numbers is
    zero are counted, by kind;
  2 the map is developed by the reviewer's own developer (own turn at every crossed edge, wall or
    not, found from the edge's two images) on the left of every path: must be the author's offset;
    and on the RIGHT of every path that has no cone inside it: must be the same offset again, which
    it is only if a frame is really carried across walls;
  3 the frames at the end of every path (numbers against map) are compared, which Z3 does not do;
  4 a wrongly wound result is emulated without building it: the final map turned once round a closed
    curve c (a Dehn twist T) is f o T^-1, and its offset along a traced path P is f's offset along
    T^-1(P), which is P with c or its reverse spliced in wherever P crosses c. So the map side is
    developed along the spliced path and compared with the numbers along P, as Z3 would for the
    wound result. Curves: the border of a cell fattened by rings of triangles, taken only if it is
    a disc whose border holds no critical vertex. By what the disc holds: nothing or one critical
    node (the twist is no change: Z3 must hold), two or more with a cone among them (a real
    winding: Z3 should fail), two or more critical nodes none of them a cone (wound round marked
    points only; the map's turn round c is nothing, so Z3 cannot see it).
"""
import collections
import math
import sys

import common
from common import E, Z

sys.path.insert(0, common.BENCH)
import tmesh_cellmap as C          # noqa: E402
import tmesh_zero_paths as P       # noqa: E402

DIRS = P.DIRS
ROT = [lambda v: v, lambda v: (-v[1], v[0]), lambda v: (-v[0], -v[1]), lambda v: (v[1], -v[0])]


def parts(g, dump, arm, numbers=6):
    embedding = Z.embeddings(g, arm)
    before = Z.Zero(g, *embedding, dump)
    zero = Z.Zero(g, *embedding, dump)
    if zero.run():
        return None
    reading, bad = zero.read()
    maps = Z.ZeroMaps(zero, g["unit"]).run(reading)
    arc_of, node_vertex = embedding[3], embedding[4]
    edges, x = dump["edges"], [e[numbers] for e in dump["edges"]]
    chains, arc_paths = P.traced_edges(g, dump, arc_of, node_vertex)
    side = {}
    for steps in g["cells"]:
        at = 0
        for arc, direction, corner in steps:
            p = arc_paths[arc] if direction == 0 else arc_paths[arc][::-1]
            for a, b in zip(p[:-1], p[1:]):
                side[(a, b)] = at % 4
            at += bool(corner)
    share = {}
    for e, chain in chains.items():
        for a, b in zip(chain[:-1], chain[1:]):
            share[(a, b)] = share[(b, a)] = x[e] / (len(chain) - 1)

    def number_vec(t, a, b):
        d = DIRS[side[(a, b)]]
        return (d[0] * share[(a, b)], d[1] * share[(a, b)])

    def number_turn(ti, tj, a, y):
        if frozenset((a, y)) not in before.wall:
            return 0
        way = lambda t: side[(a, y)] if before.directed.get((a, y)) == t else (side[(y, a)] + 2) % 4
        return (way(tj) - way(ti)) % 4

    uv = {}
    for cell, cell_uv, local, reference, vertex_of, place3, fixed, on_side in maps.out:
        uv.update((k, p) for k, p in cell_uv.items() if k >= 0)
    place = lambda t, v: uv[maps.find(3 * t + zero.tris[t].index(v))]

    def map_vec(t, a, b):
        p, q = place(t, a), place(t, b)
        return (q[0] - p[0], q[1] - p[1])

    def map_turn(ti, tj, a, y):
        if frozenset((a, y)) not in zero.wall:
            return 0
        ei, ej = map_vec(ti, a, y), map_vec(tj, a, y)
        angle = math.atan2(ei[0] * ej[1] - ei[1] * ej[0], ei[0] * ej[0] + ei[1] * ej[1]) / (math.pi / 2)
        return round(angle) % 4

    def refined(path):
        out = [path[0]]
        todo = list(zip(path[:-1], path[1:]))[::-1]
        while todo:
            a, b = todo.pop()
            if (a, b) in zero.directed or (b, a) in zero.directed:
                out.append(b)
            else:
                m = zero.halved[(a, b)]
                todo += [(m, b), (a, m)]
        return out

    critical = sorted(int(n) for n, node in dump["nodes"].items() if node[0])
    at = collections.defaultdict(list)
    for e in sorted(chains):
        at[edges[e][0]].append((e, edges[e][1], chains[e]))
        at[edges[e][1]].append((e, edges[e][0], chains[e][::-1]))
    root = critical[0]
    way, tree, queue = {root: [node_vertex[root]]}, set(), collections.deque([root])
    while queue:
        n = queue.popleft()
        for e, m, chain in at[n]:
            if m not in way:
                way[m] = way[n] + chain[1:]
                tree.add(e)
                queue.append(m)
    paths = [("node", way[n]) for n in critical[1:] if n in way]
    for e in sorted(chains):
        n0, n1 = edges[e][0], edges[e][1]
        if e not in tree and n0 in way and n1 in way:
            paths.append(("loop", way[n0] + chains[e][1:] + way[n1][::-1][1:]))
    return dict(before=before, zero=zero, maps=maps, paths=[p for p in paths if len(p[1]) >= 2], refined=refined,
                number_vec=number_vec, number_turn=number_turn, map_vec=map_vec, map_turn=map_turn, place=place,
                node_vertex=node_vertex, edges_left_out=len(edges) - len(chains), chains=chains)


def own_develop(path, directed, tris, vec, turn, left=True):
    """Reviewer's developer. Offset of the path in the chart of the triangle beside its first edge
    (left or right of it), and the quarter turns from the last chart back to the first."""
    offset, frame, last = [0.0, 0.0], 0, None
    for a, b in zip(path[:-1], path[1:]):
        t = directed.get((a, b) if left else (b, a))
        if t is None:
            return None, None
        if last is not None and last != t:
            s, steps = last, 0
            while s != t:
                tri = tris[s]
                i = tri.index(a)
                if left:      # clockwise round a: across the edge a -> next vertex
                    y = tri[(i + 1) % 3]
                    onward = directed.get((y, a))
                else:         # counter-clockwise round a: across the edge previous vertex -> a
                    y = tri[(i + 2) % 3]
                    onward = directed.get((a, y))
                steps += 1
                if onward is None or steps > 100000:
                    return None, None
                frame = (frame - turn(s, onward, a, y)) % 4
                s = onward
        d = ROT[frame](vec(t, a, b))
        offset[0] += d[0]
        offset[1] += d[1]
        last = t
    return offset, frame


def fits(pairs, tol=1e-6):
    return [all(math.hypot(P.turned(f, k)[0] - w[0], P.turned(f, k)[1] - w[1]) <= tol * (1 + math.hypot(*w)) for w, f in pairs) for k in range(4)]


def regions(zero, special, limit, rings=(1, 2, 3)):
    """Discs of triangles round cells, whose border cycle holds no critical vertex. Yields
    (cycle of vertices with the disc on the left, set of triangles, critical inside, cones inside)."""
    by = collections.defaultdict(list)
    for i, c in enumerate(zero.label):
        by[c].append(i)
    star = collections.defaultdict(list)
    for i, t in enumerate(zero.tris):
        for v in t:
            star[v].append(i)
    cells = sorted(by)
    step = max(1, len(cells) // limit)
    seen, given = set(), 0
    for c in cells[::step]:
        for ring in rings:
            inside = set(by[c])
            for _ in range(ring):
                inside |= {j for i in list(inside) for v in zero.tris[i] for j in star[v]}
            border = [(a, b) for i in inside for a, b in ((zero.tris[i][k], zero.tris[i][(k + 1) % 3]) for k in range(3))
                      if zero.directed.get((b, a)) not in inside]
            nxt = {}
            simple = True
            for a, b in border:
                if a in nxt:
                    simple = False
                nxt[a] = b
            if not simple or not border:
                continue
            cycle, v = [border[0][0]], nxt[border[0][0]]
            while v != cycle[0] and len(cycle) <= len(border):
                cycle.append(v)
                v = nxt.get(v)
                if v is None:
                    break
            if v != cycle[0] or len(cycle) != len(border):
                continue
            vs = {v for i in inside for v in zero.tris[i]}
            es = {frozenset((zero.tris[i][k], zero.tris[i][(k + 1) % 3])) for i in inside for k in range(3)}
            if len(vs) - len(es) + len(inside) != 1:
                continue
            if any(v in zero.critical for v in cycle):
                continue
            inner = vs - set(cycle)
            crit = sorted(v for v in inner if v in zero.critical)
            cones = [v for v in crit if v in special]
            key = frozenset(crit)
            if key in seen and len(crit) > 1:
                continue
            seen.add(key)
            yield cycle, inside, crit, cones
            given += 1
            break


def spliced(path, cycle, inside, zero):
    """The path with the curve spliced in at every crossing (reverse of the curve when going in, the
    curve when going out), and the number of crossings."""
    where = {v: i for i, v in enumerate(cycle)}
    n = len(cycle)

    def state(a, b):
        l, r = zero.directed.get((a, b)) in inside, zero.directed.get((b, a)) in inside
        return "in" if l and r else "out" if not (l or r) else "on"

    def loop(v, forward):
        i = where[v]
        order = [cycle[(i + k) % n] for k in range(1, n + 1)] if forward else [cycle[(i - k) % n] for k in range(1, n + 1)]
        return order

    out, last, anchor, crossings = [path[0]], None, None, 0
    for a, b in zip(path[:-1], path[1:]):
        s = state(a, b)
        if s != "on":
            if last is not None and s != last:
                v = anchor if anchor is not None else a
                if v not in where:
                    return None, 0
                # splice at v: v is in out already (the last time it was appended)
                k = len(out) - 1 - out[::-1].index(v)
                out[k + 1:k + 1] = loop(v, forward=(s == "out"))
                crossings += 1
            last, anchor = s, None
        elif anchor is None and last is not None:
            anchor = a
        out.append(b)
    return out, crossings


def main(argv):
    arm = common.arg(argv, "--arm", "split")
    twists = common.arg(argv, "--twists", 0, int)
    total, worst = collections.Counter(), collections.defaultdict(float)
    twist = collections.defaultdict(collections.Counter)
    for tag, record, g, dump in common.solves(common.arg(argv, "--limit", None, int), common.arg(argv, "--only")):
        p = parts(g, dump, arm)
        total["solves"] += 1
        if p is None:
            total["stuck"] += 1
            continue
        before, zero = p["before"], p["zero"]
        nodes = {int(n): v for n, v in dump["nodes"].items()}
        special = {p["node_vertex"][n] for n, v in nodes.items() if v[1] != 4}

        def own_turn(s, onward, a, y):
            e1, e2 = p["map_vec"](s, a, y), p["map_vec"](onward, a, y)
            k = min(range(4), key=lambda k: math.hypot(ROT[k](e1)[0] - e2[0], ROT[k](e1)[1] - e2[1]))
            r = ROT[k](e1)
            worst["own turn: largest misfit of an edge's two images"] = max(worst["own turn: largest misfit of an edge's two images"], math.hypot(r[0] - e2[0], r[1] - e2[1]))
            return k

        groups = collections.defaultdict(list)
        rows = []
        for kind, path in p["paths"]:
            wanted = P.develop(path, before.directed, before.tris, p["number_vec"], p["number_turn"])
            fine = p["refined"](path)
            found = P.develop(fine, zero.directed, zero.tris, p["map_vec"], p["map_turn"])
            if wanted is None or found is None:
                total["paths left out (border)"] += 1
                continue
            total["paths: " + kind] += 1
            zero_offset = abs(wanted[0]) + abs(wanted[1]) <= 0.5
            total[f"paths whose offset by the numbers is zero: {kind}"] += zero_offset
            total["paths whose offset by the numbers is zero and the map's is not (above 1e-6)"] += zero_offset and math.hypot(*found) > 1e-6
            groups[(path[0], path[1])].append((wanted, found))
            rows.append((kind, path, fine, wanted, found))
            # 2 own developer, left and right
            mine, frame_map = own_develop(fine, zero.directed, zero.tris, p["map_vec"], own_turn, True)
            d = math.hypot(mine[0] - found[0], mine[1] - found[1])
            worst["own left developer against the author's: largest difference"] = max(worst["own left developer against the author's: largest difference"], d)
            total["own left developer differs from the author's by more than 1e-9"] += d > 1e-9
            cone_inside = any(v in special for v in fine[1:-1])
            right, _ = own_develop(fine, zero.directed, zero.tris, p["map_vec"], own_turn, False)
            if right is not None:
                # the right chart of the first edge against the left one: one turn, found from that edge
                k0 = own_turn(zero.directed[(fine[0], fine[1])], zero.directed[(fine[1], fine[0])], fine[0], fine[1])
                back = ROT[(-k0) % 4](right)
                d = math.hypot(back[0] - mine[0], back[1] - mine[1])
                if cone_inside:
                    total["paths with a cone inside them"] += 1
                    total["  of them: right and left developments differ (above 1e-6)"] += d > 1e-6
                else:
                    total["paths without a cone inside them"] += 1
                    total["  of them: right and left developments differ (above 1e-6)  [must be 0]"] += d > 1e-6
                    worst["right against left on paths without a cone inside: largest difference"] = max(worst["right against left on paths without a cone inside: largest difference"], d)
            # 3 frames at the end
            num, frame_num = own_develop(path, before.directed, before.tris, p["number_vec"], p["number_turn"], True)
            d = math.hypot(num[0] - wanted[0], num[1] - wanted[1])
            total["own loop with the numbers differs from the author's"] += d > 1e-9
            rows[-1] += (frame_num, frame_map)
        for key, pairs in groups.items():
            f = fits(pairs)
            total["groups"] += 1
            total["groups where no quarter turn fits (Z3 fails)"] += not any(f)
            total["groups that fix the quarter turn"] += sum(f) == 1
            total["paths in the smallest group"] = min(total["paths in the smallest group"] or 10 ** 9, len(pairs))
        # frames: within a group the end frames of numbers and map must differ by the group's turn
        # The charts at a path's end are comparable only if the same positive cell is left of the last
        # edge before and after step Z; then (map's frame - numbers' frame) depends only on the first
        # edge (the group) and on that cell. Paths of one group ending beside the same cell must agree.
        by = collections.defaultdict(set)
        for kind, path, fine, wanted, found, frame_num, frame_map in rows:
            c0 = before.label[before.directed[(path[-2], path[-1])]]
            c1 = zero.label[zero.directed[(fine[-2], fine[-1])]]
            if c0 == c1 and 0 not in zero.size[c0]:
                by[(path[0], path[1], c0)].add((frame_map - frame_num) % 4)
                total["paths whose end frames can be compared"] += 1
        total["end frames: classes (group, end cell)"] += len(by)
        total["end frames: classes where numbers and map disagree  [must be 0]"] += sum(len(v) != 1 for v in by.values())
        # every traced T-mesh edge by itself: the map developed on its left and on its right
        for e, chain in p["chains"].items():
            fine = p["refined"](chain)
            l, _ = own_develop(fine, zero.directed, zero.tris, p["map_vec"], own_turn, True)
            r, _ = own_develop(fine, zero.directed, zero.tris, p["map_vec"], own_turn, False)
            if l is None or r is None:
                continue
            k0 = own_turn(zero.directed[(fine[0], fine[1])], zero.directed[(fine[1], fine[0])], fine[0], fine[1])
            back = ROT[(-k0) % 4](r)
            d = math.hypot(back[0] - l[0], back[1] - l[1])
            cone = any(v in special for v in fine[1:-1])
            total["single traced edges" + (" with a cone inside" if cone else "")] += 1
            total["single traced edges: right and left differ (above 1e-6)" + (" with a cone inside" if cone else "  [must be 0]")] += d > 1e-6
            x = dump["edges"][e][6]
            total["single traced edges whose map length along them is not their x (above 1e-6)"] += abs(math.hypot(*l) - x) > 1e-6
        # 4 twists
        if twists:
            for cycle, inside, crit, cones in regions(zero, special, twists):
                kind = ("no critical node" if not crit else "one critical node" if len(crit) == 1 else
                        "two or more critical nodes, a cone among them" if cones else "two or more critical nodes, none a cone")
                new = collections.defaultdict(list)
                crossed = 0
                for (k, path, fine, wanted, found, _, _) in rows:
                    other, n = spliced(fine, cycle, inside, zero)
                    if other is None:
                        twist[kind]["paths that could not be spliced"] += 1
                        continue
                    if n:
                        crossed += 1
                        found2, _ = own_develop(other, zero.directed, zero.tris, p["map_vec"], own_turn, True)
                        if found2 is None:
                            continue
                        new[(path[0], path[1])].append((wanted, found2))
                    else:
                        new[(path[0], path[1])].append((wanted, found))
                noticed = any(not any(fits(pairs)) for pairs in new.values())
                # would the wound result have to move a held wall? (one crosses or runs along the curve)
                on_cycle = set(cycle)
                held_cross = False
                for e, w in zero.wall.items():
                    if not w[1]:
                        continue
                    a, b = tuple(e)
                    if (a in on_cycle) or (b in on_cycle):
                        held_cross = True
                        break
                twist[kind]["curves that touch no held wall"] += not held_cross
                twist[kind]["curves that touch no held wall and Z3 does not notice"] += (not held_cross) and (not noticed) and crossed > 0
                twist[kind]["curves"] += 1
                twist[kind]["curves no path crosses"] += crossed == 0
                twist[kind]["Z3 fails (notices)"] += noticed
                twist[kind]["Z3 holds (does not notice)"] += (not noticed) and crossed > 0
        vs = {v for t in zero.tris for v in t}
        es = {frozenset((t[k], t[(k + 1) % 3])) for t in zero.tris for k in range(3)}
        total[f"solves with Euler number {len(vs) - len(es) + len(zero.tris)}"] += 1
        print(f"{tag}: done", flush=True)
    print(f"\narm {arm}")
    for k in total:
        print(f"  {k}: {total[k]}")
    for k in worst:
        print(f"  {k}: {worst[k]:.3g}")
    for kind, row in twist.items():
        print(f"  twist round a disc holding {kind}: {dict(row)}")


if __name__ == "__main__":
    main(sys.argv)
