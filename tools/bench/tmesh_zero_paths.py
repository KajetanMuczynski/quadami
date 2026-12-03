#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Quadami contributors
"""Line Z3 of part D (research, TODO 5.7): does the final map lie on the surface the right way round?

    tmesh_zero_paths.py RUN_DIR SET [--arm split|snap|mix10] [--runs] [--limit N] [--stage1]

Addendum 8 of docs/sessions/2026-12-02-plan-part-d-realization.md: lines Z1 and Z2 cannot see a
result that is wound once more around a handle or a ring of cells. Z3 carries the final map along
paths of the T-mesh as it was traced (before step Z) and compares the offset with the offset the
numbers give along the same path. The paths: from one critical node along a spanning tree of the
T-mesh to every other critical node, and one loop for every edge not in the tree.

Both offsets are developed along the left side of the same path of mesh edges:
  numbers: on the mesh before step Z, every traced edge is x_e units along the side of the traced
           cell on its left, and crossing a traced edge turns by the difference of the two sides;
  map:     on the mesh after steps Z and T, every mesh edge is the difference of its ends in the
           map of the triangle on its left, and crossing a wall turns by the angle between the
           wall's two images.
The two start frames differ by an unknown number of quarter turns, so paths are compared in
groups that start with the same mesh edge: one number of quarter turns must fit the whole group.
--stage1 gives the numbers' side the numbers of stage I instead (a damage: it must fail).
Evidence against a wrongly wound result, not proof (addendum 8).
"""
import collections
import json
import math
import sys

import tmesh_cellmap as C
import tmesh_embed as E
import tmesh_zero as Z

DIRS = [(1, 0), (0, 1), (-1, 0), (0, -1)]


def turned(v, quarters):
    for _ in range(quarters % 4):
        v = (-v[1], v[0])
    return v


def traced_edges(g, dump, arc_of, node_vertex):
    """Every quantizer edge as its path of mesh vertices before step Z, from its first node to its second."""
    paths = C.arc_paths(g, arc_of, node_vertex)
    by = collections.defaultdict(list)
    for arc, e in enumerate(dump["arcs"]):
        if e >= 0:
            by[e].append(arc)
    out = {}
    for e, arcs in by.items():
        n0, n1 = dump["edges"][e][0], dump["edges"][e][1]
        if n0 == n1:
            continue
        ends = collections.defaultdict(list)
        for a in arcs:
            ends[paths[a][0]].append((a, paths[a]))
            ends[paths[a][-1]].append((a, paths[a][::-1]))
        v, used, chain = node_vertex[n0], set(), [node_vertex[n0]]
        while len(used) < len(arcs):
            onward = [(a, p) for a, p in ends[v] if a not in used]
            if len(onward) != 1:
                chain = None
                break
            used.add(onward[0][0])
            chain += onward[0][1][1:]
            v = chain[-1]
        if chain and v == node_vertex[n1]:
            out[e] = chain
    return out, paths


def develop(path, directed, tris, vec, turn):
    """The offset of a path of mesh edges in the frame of the triangle left of its first edge."""
    offset, frame, last = [0.0, 0.0], 0, None
    for a, b in zip(path[:-1], path[1:]):
        t = directed.get((a, b))
        if t is None:
            return None
        if last is not None:
            crossed, s = [], t
            while s != last:
                tri = tris[s]
                y = tri[(tri.index(a) + 2) % 3]
                onward = directed.get((a, y))
                if onward is None or len(crossed) > 10000:
                    return None
                crossed.append((onward, s, y))
                s = onward
            for ti, tj, y in reversed(crossed):
                frame = (frame - turn(ti, tj, a, y)) % 4
        d = turned(vec(t, a, b), frame)
        offset[0] += d[0]
        offset[1] += d[1]
        last = t
    return offset


def z3(g, dump, arm, numbers=6):
    """Returns counts for one solve, or None if step Z is stuck or a cell cannot be read."""
    embedding = Z.embeddings(g, arm)
    before = Z.Zero(g, *embedding, dump)                 # the mesh and the traced cells, untouched
    zero = Z.Zero(g, *embedding, dump)
    if zero.run():
        return None
    reading, bad = zero.read()
    if len(reading) != sum(0 not in s for s in zero.size):
        return None
    maps = Z.ZeroMaps(zero, g["unit"]).run(reading)
    count = collections.Counter()
    arc_of, node_vertex = embedding[3], embedding[4]
    edges, x = dump["edges"], [e[numbers] for e in dump["edges"]]
    chains, arc_paths = traced_edges(g, dump, arc_of, node_vertex)
    count["traced edges left out (from a node to itself, or not one path)"] = len(edges) - len(chains)
    # numbers: the side of the traced cell on the left of every directed mesh edge of an arc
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

    # map: every corner's place in its cell's map
    uv = {}
    for cell, cell_uv, local, reference, vertex_of, place3, fixed, on_side in maps.out:
        uv.update((k, p) for k, p in cell_uv.items() if k >= 0)
    place = lambda t, v: uv[maps.find(3 * t + zero.tris[t].index(v))]
    worst = [0.0]

    def map_vec(t, a, b):
        p, q = place(t, a), place(t, b)
        return (q[0] - p[0], q[1] - p[1])

    def map_turn(ti, tj, a, y):
        if frozenset((a, y)) not in zero.wall:
            return 0
        ei, ej = map_vec(ti, a, y), map_vec(tj, a, y)
        angle = math.atan2(ei[0] * ej[1] - ei[1] * ej[0], ei[0] * ej[0] + ei[1] * ej[1]) / (math.pi / 2)
        worst[0] = max(worst[0], abs(angle - round(angle)), abs(math.hypot(*ei) - math.hypot(*ej)))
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

    # the paths: a spanning tree of the T-mesh from a critical node, and a loop per other edge
    critical = sorted(int(n) for n, node in dump["nodes"].items() if node[0])
    if not critical:
        count["solves without a critical node"] += 1
        return count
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
    groups = collections.defaultdict(list)
    for kind, path in paths:
        if len(path) < 2:
            continue
        wanted = develop(path, before.directed, before.tris, number_vec, number_turn)
        found = develop(refined(path), zero.directed, zero.tris, map_vec, map_turn)
        if wanted is None or found is None:
            count["paths left out (the mesh's border on their left)"] += 1
            continue
        count["paths to a critical node" if kind == "node" else "loops"] += 1
        count["paths whose offset by the numbers is not zero"] += abs(wanted[0]) + abs(wanted[1]) > 0.5
        groups[(path[0], path[1])].append((wanted, found))
    for pairs in groups.values():
        fits = [all(math.hypot(turned(f, k)[0] - w[0], turned(f, k)[1] - w[1]) <= 1e-6 * (1 + math.hypot(*w)) for w, f in pairs)
                for k in range(4)]
        count["groups of paths"] += 1
        count["groups where no quarter turn fits every path"] += not any(fits)
        count["groups that fix the quarter turn (one fits)"] += sum(fits) == 1
        if not any(fits):
            best = max(range(4), key=lambda k: sum(math.hypot(turned(f, k)[0] - w[0], turned(f, k)[1] - w[1]) <= 1e-6 * (1 + math.hypot(*w)) for w, f in pairs))
            count["paths that do not fit (best quarter turn of their group)"] += sum(
                math.hypot(turned(f, best)[0] - w[0], turned(f, best)[1] - w[1]) > 1e-6 * (1 + math.hypot(*w)) for w, f in pairs)
    count["walls where the map's two sides differ by more than 1e-6 (turn or length)"] += worst[0] > 1e-6
    return count


def main(argv):
    run_dir, set_name = argv[1], argv[2]
    arm = argv[argv.index("--arm") + 1] if "--arm" in argv else "split"
    limit = int(argv[argv.index("--limit") + 1]) if "--limit" in argv else None
    total, solves, tested, good = collections.Counter(), 0, 0, 0
    for name, index, record in E.records(run_dir, set_name):
        if not record.get("tq_dump") or (limit is not None and solves >= limit):
            continue
        solves += 1
        g, dump = E.parse(record["tgeom"]), json.loads(record["tq_dump"])
        count = z3(g, dump, arm, 5 if "--stage1" in argv else 6)
        if count is None:
            continue
        tested += 1
        holds = not count["groups where no quarter turn fits every path"] and not count["walls where the map's two sides differ by more than 1e-6 (turn or length)"]
        good += holds
        total.update(count)
        if "--runs" in argv:
            print(f"{name}#{index} {arm}: Z3 {'holds' if holds else 'FAILS'} {dict(count)}", flush=True)
    print(f"\n{run_dir}/{set_name}, arm {arm}: {solves} quantized solves; Z3 holds on {good} of {tested} tested")
    print(f"  {dict(total)}")


if __name__ == "__main__":
    main(sys.argv)
