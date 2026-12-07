# SPDX-License-Identifier: GPL-3.0-or-later
"""Claim A: do the two checks notice a wrong final state? The reviewer's own damages of the state
after step Z, judged by the author's Z1 + Z2 (Zero.read, z2; held clauses left out) and by the
reviewer's reading (own_reader.py). "valid" damages change the mesh but not the layout: both must pass.

    a_mutate.py [--arm split|snap] [--limit N]
"""
import collections
import copy
import sys

import common
from common import E, Z
import own_layout
import own_reader
import a_check

HELD = ("held walls removed", "held walls' length changed")


def author(zero, dump):
    try:
        reading, bad1 = zero.read()
    except Exception as error:                      # a damaged state may break the reader itself
        return "caught (reader raised %s)" % type(error).__name__
    bad1 = {k: v for k, v in bad1.items() if k not in HELD}
    if bad1:
        return "caught (Z1)"
    if len(reading) != sum(0 not in s for s in zero.size):
        return "caught (not every cell read)"
    try:
        bad2 = Z.z2(zero, dump, reading)
    except Exception as error:
        return "caught (z2 raised %s)" % type(error).__name__
    return "caught (Z2)" if bad2 else "passes"


def reviewer(zero, dump, layout):
    try:
        mesh = own_reader.Mesh(zero.tris, zero.label, set(zero.wall), {zero.node_vertex[n] for n in layout.critical})
    except Exception as error:
        return "caught (reader raised %s)" % type(error).__name__
    if +mesh.bad:
        return "caught (reading)"
    bad, turns, ways = own_reader.match(mesh, layout)
    if bad or turns is None:
        return "caught (no match)"
    if all(a_check.after_match(zero, dump, mesh, layout, t) for t in own_reader.all_turns()):     # every fitting turn, as a_check
        return "caught (critical nodes)"
    return "passes"


def clone(zero):
    z = copy.copy(zero)
    z.tris, z.label, z.pos = list(zero.tris), list(zero.label), list(zero.pos)
    z.wall = {e: list(w) for e, w in zero.wall.items()}
    z.wdeg = collections.Counter(zero.wdeg)
    z.directed = dict(zero.directed)
    z.count = collections.Counter(zero.count)
    z.lat = dict(zero.lat)
    return z


def wall_triangles(zero):
    """(triangle, k) with the edge k a wall between two different cells, not held, the other two edges inner."""
    for i, t in enumerate(zero.tris):
        for k in range(3):
            a, b, o = t[k], t[(k + 1) % 3], t[(k + 2) % 3]
            e = frozenset((a, b))
            if e not in zero.wall or zero.wall[e][1]:
                continue
            j = zero.directed.get((b, a))
            if j is None or zero.label[j] == zero.label[i]:
                continue
            if frozenset((b, o)) in zero.wall or frozenset((o, a)) in zero.wall:
                continue
            yield i, k, a, b, o, j


def bulge(z, i, a, b, o, j):
    """Triangle i goes to the cell behind its wall (a, b); the wall goes round it."""
    kind = z.wall[frozenset((a, b))][0]
    z.remove_wall(frozenset((a, b)))
    z.add_wall((a, o), kind, False)
    z.add_wall((o, b), kind, False)
    z.label[i] = z.label[j]


def damages(zero):
    nodes = zero.nodes()
    positive = [c for c, s in enumerate(zero.size) if 0 not in s]
    # 1 two cells' names exchanged
    # Changed with the research gate (2026-12-06): a layout with one cell, or with no wall that is not held, has
    # nothing for these mutations to act on (the blade always had); they are skipped there, not counted.
    z = clone(zero)
    c1, c2 = positive[len(positive) // 3], positive[2 * len(positive) // 3]
    if c1 != c2:
        z.label = [c2 if x == c1 else c1 if x == c2 else x for x in z.label]
        yield "wrong: two cells' names exchanged", z
    # 2 one wall edge between two cells forgotten
    z = clone(zero)
    found = next(wall_triangles(zero), None)
    if found is None:
        return
    i, k, a, b, o, j = found
    z.remove_wall(frozenset((a, b)))
    yield "wrong: one wall edge between two cells forgotten", z
    # 3 one triangle renamed, walls untouched
    z = clone(zero)
    z.label[i] = z.label[j]
    yield "wrong: one triangle renamed, its walls untouched", z
    # 4 a wall bulged over one triangle whose far vertex is inside the cell: the same layout
    for i, k, a, b, o, j in wall_triangles(zero):
        if zero.wdeg[o] == 0 and a not in nodes and b not in nodes:
            z = clone(zero)
            bulge(z, i, a, b, o, j)
            yield "valid: a wall bulged over one triangle, inside the cell", z
            break
    # 5 a wall bulged onto a node of another wall: the wall now touches that node
    for i, k, a, b, o, j in wall_triangles(zero):
        if o in nodes and a not in nodes and b not in nodes:
            z = clone(zero)
            bulge(z, i, a, b, o, j)
            yield "wrong: a wall bulged onto a node it does not belong to", z
            break
    # 6 a wall bulged onto a plain vertex of another wall (not a node): two walls touch at a point
    for i, k, a, b, o, j in wall_triangles(zero):
        if zero.wdeg[o] == 2 and o not in nodes and a not in nodes and b not in nodes:
            z = clone(zero)
            bulge(z, i, a, b, o, j)
            yield "wrong: a wall bulged onto a plain vertex of another wall", z
            break
    # 7 a T-joint slid along its bar over one mesh edge, not past any node: the same layout.
    #   The stem's first edge (v, s) is replaced by (u, s) where u is the next vertex of the bar and
    #   (v, u, s) is a triangle; that triangle changes to the cell on the other side of the stem.
    done = False
    for v in sorted(nodes):
        if done or zero.wdeg[v] != 3 or v in zero.critical:
            continue
        around = [u for e in zero.wall if v in e for u in e if u != v]
        for s in around:
            for u in around:
                if u == s or u in nodes or s in nodes or zero.wall[frozenset((v, s))][1]:
                    continue
                for tri in ((v, u, s), (v, s, u)):
                    i = zero.directed.get((tri[0], tri[1]))
                    if i is None or set(zero.tris[i]) != {v, u, s} or frozenset((u, s)) in zero.wall:
                        continue
                    # the cell on the other side of the stem
                    d = (s, v) if (v, s) in [(zero.tris[i][n], zero.tris[i][(n + 1) % 3]) for n in range(3)] else (v, s)
                    j = zero.directed.get(d)
                    if j is None or zero.label[j] == zero.label[i]:
                        continue
                    z = clone(zero)
                    kind = z.wall[frozenset((v, s))][0]
                    z.remove_wall(frozenset((v, s)))
                    z.add_wall((u, s), kind, False)
                    z.label[i] = z.label[j]
                    z.lat[u] = z.lat[v]          # the pin goes with the node (the author's reading needs it)
                    yield "valid: a T-joint slid one mesh edge along its bar", z
                    done = True
                    break
                if done:
                    break
            if done:
                break


def main(argv):
    arm = common.arg(argv, "--arm", "split")
    table = collections.defaultdict(collections.Counter)
    n = 0
    for tag, record, g, dump in common.solves(common.arg(argv, "--limit", 3, int)):
        n += 1
        zero = Z.Zero(g, *Z.embeddings(g, arm), dump)
        zero.orders = 1     # addendum 14, V2: a second order would start from a state without the damage
        if zero.run():
            continue
        layout = own_layout.Layout(dump)
        table["undamaged"][(author(zero, dump), reviewer(zero, dump, layout))] += 1
        for name, z in damages(zero):
            table[name][(author(z, dump), reviewer(z, dump, layout))] += 1
        # the reviewer's check against other numbers: stage I's layout must not match
        table["wrong: judged against the layout of stage I's numbers"][("-", reviewer(zero, dump, own_layout.Layout(dump, 5)))] += 1
    print(f"arm {arm}, {n} solves; (author's Z1+Z2, reviewer's reading)")
    for name, results in table.items():
        print(f"  {name}: {dict(results)}")


if __name__ == "__main__":
    main(sys.argv)
