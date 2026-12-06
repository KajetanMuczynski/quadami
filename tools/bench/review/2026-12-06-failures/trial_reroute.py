#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Quadami contributors
"""Trial, not a rule: the floor (T1f) when every wall chain is re-embedded as a shortest path (research, TODO 5.7).

    trial_reroute.py RUN_DIR SET NAMES [--only-trial] [--zero-only]

Lyon 2019, section 6.1, "Operator Implementation": the arcs that a collapse pulls along are embedded again as
shortest edge paths (Dijkstra) that neither cross nor touch other arcs. Our step Z does not do that for the wall
that takes over a contracted stretch, nor for a cut or switch: their paths stay, joined end to end, so a cell's
side can run out and back. The trial, in memory, after step Z as coded: every chain of walls between two nodes
that separates two cells and has no held wall is replaced by the shortest path between its two nodes through
those two cells (over their inner edges and the chain's own walls, touching no other wall, and leaving and
reaching its nodes next to the chain's own wall), and the triangles between the old and the new path change cell. A wall with the same cell on
both sides that ends freely inside it (a slit to a critical node) is re-embedded the same way. Passes are repeated until nothing changes (at most 5).

With --zero-only only the chains that hold a wall of layout length zero (a cut, a switch, a contracted
stretch) are re-embedded, which is nearer to the paper: it re-embeds the arcs its operators touch, not all.

Each solve named in NAMES (comma separated; "" for all) is judged as coded and under the trial by the author's
Z1, Z2, T1 and T1f and by the reviewer's own reader.
"""
import collections
import heapq
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", ".."))
sys.path.insert(0, os.path.join(HERE, "..", "2026-12-03-step-z-review"))
import tmesh_embed as E   # noqa: E402
import tmesh_floor as F   # noqa: E402
import tmesh_zero as Z    # noqa: E402
import a_check            # noqa: E402


def chains(zero):
    nodes = zero.nodes()
    at = collections.defaultdict(list)
    for e in zero.wall:
        p, q = tuple(e)
        at[p].append(q)
        at[q].append(p)
    seen, out = set(), []
    for a in sorted(nodes):
        for v in sorted(at[a]):
            if frozenset((a, v)) in seen:
                continue
            path = [a, v]
            while path[-1] not in nodes:
                path.append(next(x for x in at[path[-1]] if x != path[-2]))
            seen.update(frozenset(e) for e in zip(path[:-1], path[1:]))
            out.append(path)
    return out


def shortest(zero, region, chain):
    own = {frozenset(e) for e in zip(chain[:-1], chain[1:])}
    inside = set(chain[1:-1])
    graph = collections.defaultdict(set)
    for i in region:
        t = zero.tris[i]
        for k in range(3):
            a, b = t[k], t[(k + 1) % 3]
            e = frozenset((a, b))
            if e not in zero.wall or e in own:
                graph[a].add(b)
                graph[b].add(a)
    start, goal = chain[0], chain[-1]
    # At its two nodes the path stays in the two sectors next to the chain's own wall, so that it cannot come
    # round another wall that ends there (a slit inside one of the two cells).
    first = {chain[1], *zero.sector(start, chain[1], True), *zero.sector(start, chain[1], False)}
    last = {chain[-2], *zero.sector(goal, chain[-2], True), *zero.sector(goal, chain[-2], False)}
    best, back, heap = {start: 0.0}, {}, [(0.0, start)]
    while heap:
        d, v = heapq.heappop(heap)
        if d > best[v]:
            continue
        if v == goal:
            out = [v]
            while out[-1] != start:
                out.append(back[out[-1]])
            return out[::-1], d
        for z in sorted(graph[v]):
            if z != goal and zero.wdeg[z] != 0 and z not in inside:
                continue
            if (v == start and z not in first) or (z == goal and v not in last) or z == start:
                continue
            nd = d + zero.length(v, z)
            if nd < best.get(z, float("inf")):
                best[z], back[z] = nd, v
                heapq.heappush(heap, (nd, z))
    return None, 0.0


def reroute(zero, check=None, zero_only=False):
    by = collections.defaultdict(set)
    for i, c in enumerate(zero.label):
        by[c].add(i)
    for _ in range(5):
        changed = 0
        for chain in chains(zero):
            if len(chain) < 3 or chain[0] == chain[-1]:
                continue
            walls = [frozenset(e) for e in zip(chain[:-1], chain[1:])]
            if any(e not in zero.wall for e in walls) or any(zero.wall[e][1] for e in walls):
                continue
            if zero_only and not any(zero.is_zero(e) for e in walls):
                continue
            i, j = zero.directed.get((chain[0], chain[1])), zero.directed.get((chain[1], chain[0]))
            if i is None or j is None:
                continue
            left, right = zero.label[i], zero.label[j]
            if left is None or right is None:
                continue
            slit = left == right
            if slit and zero.wdeg[chain[0]] != 1 and zero.wdeg[chain[-1]] != 1:
                zero.count["trial: chains with one cell on both sides and no free end, left alone"] += 1
                continue
            region = by[left] | by[right]
            path, length = shortest(zero, region, chain)
            old = sum(zero.length(*tuple(e)) for e in walls)
            if path is None or path == chain or length >= old * (1 - 1e-9):
                continue
            new = [frozenset(e) for e in zip(path[:-1], path[1:])]
            kinds = {e: list(zero.wall[e]) for e in walls}
            kind = next((k for k, _ in kinds.values() if k >= 0 and zero.x[k] != 0), next(iter(kinds.values()))[0])
            seeds = {}
            for cell in (left, right):
                for t in sorted(by[cell]):
                    tri = zero.tris[t]
                    edges = [frozenset((tri[k], tri[(k + 1) % 3])) for k in range(3)]
                    if any(e in zero.wall and e not in kinds for e in edges):
                        seeds[cell] = t
                        break
            for e in walls:
                if e not in new:
                    zero.remove_wall(e)
            for e in new:
                if e not in zero.wall:
                    zero.add_wall(tuple(e), kind, False)
            if slit:
                part = other = set(zero.component(next(iter(region))))
                fine = part == region
            else:
                fine = len(seeds) == 2
                if fine:
                    part = set(zero.component(seeds[left]))
                    other = set(zero.component(seeds[right]))
                    fine = not (part & other) and part | other == region
            if not fine:
                for e in new:
                    if e not in kinds:
                        zero.remove_wall(e)
                for e, (k, held) in kinds.items():
                    if e not in zero.wall:
                        zero.add_wall(tuple(e), k, held)
                zero.count["trial: chains that could not be re-embedded"] += 1
                continue
            moved = 0
            for cell, group in ((left, part), (right, other)):
                for t in group:
                    if zero.label[t] != cell:
                        by[zero.label[t]].discard(t)
                        by[cell].add(t)
                        zero.label[t] = cell
                        moved += 1
            zero.count["trial: chains re-embedded as a shortest path"] += 1
            zero.count["trial:   of them slits (one cell on both sides, a free end)"] += slit
            zero.count["trial: triangles that changed cell"] += moved
            changed += 1
            if check:
                check(chain, path, left, right, moved)
        if not changed:
            break


def with_reroute(zero, zero_only=False):
    plain = zero.run

    def run():
        reason = plain()
        if reason is None:
            reroute(zero, zero_only=zero_only)
        return reason
    zero.run = run


def with_reroute_zero(zero):
    with_reroute(zero, True)


def judge(name, index, g, dump, prepare):
    zero = Z.Zero(g, *Z.embeddings(g, "split"), dump)
    if prepare:
        prepare(zero)
    reason = zero.run()
    if reason:
        return "stuck: " + reason, zero
    reading, bad1 = zero.read()
    whole = len(reading) == sum(0 not in s for s in zero.size)
    bad2 = Z.z2(zero, dump, reading) if whole else {"not every cell read": 1}
    maps = Z.ZeroMaps(zero, g["unit"])
    floor, worst = None, 0.0
    if whole:
        maps.run(reading)
        floor, _, worst = F.measure(zero, reading, maps)
    out = a_check.check(f"{name}#{index}", g, dump, "split", False, prepare)
    out = out[0] if isinstance(out, tuple) else out
    reviewer = {k: v for k, v in out.items() if v and not k.startswith(("info", "heldinfo"))}
    verdict = (f"Z1 {'holds' if not bad1 else dict(bad1)}, Z2 {'holds' if not bad2 else dict(bad2)}, "
               f"T1 {'holds' if whole and maps.count['triangles not positive'] == 0 else 'FAILS'}, "
               f"T1f {'holds' if floor and not floor['T1f fails'] else 'FAILS'} "
               f"({floor['energy above 1e+20'] if floor else '-'} above 1e20, {floor['energy above 1e+15'] if floor else '-'} above 1e15, "
               f"highest {worst:.3g}), reviewer {'passes' if not reviewer else reviewer}")
    return verdict, zero


def main(argv):
    run_dir, set_name, wanted = argv[1], argv[2], argv[3].split(",")
    trial = ("trial reroute, chains with a zero wall", with_reroute_zero) if "--zero-only" in argv else ("trial reroute", with_reroute)
    arms = (trial,) if "--only-trial" in argv else (("as coded", None), trial)
    table = collections.Counter()
    for name, index, record in E.records(run_dir, set_name):
        if not any(x in name for x in wanted) or not record.get("tq_dump"):
            continue
        g, dump = E.parse(record["tgeom"]), json.loads(record["tq_dump"])
        print(f"{name}#{index}", flush=True)
        for label, prepare in arms:
            verdict, zero = judge(name, index, g, dump, prepare)
            extra = {k: v for k, v in zero.count.items() if k.startswith("trial")}
            print(f"  {label}: {verdict} {extra or ''}", flush=True)
            for line in ("Z1 holds", "Z2 holds", "T1 holds", "T1f holds", "reviewer passes", "stuck"):
                table[(label, line)] += line in verdict
            table[(label, "solves")] += 1
    for (label, line), n in sorted(table.items()):
        print(f"{label}: {line}: {n}")


if __name__ == "__main__":
    main(sys.argv)
