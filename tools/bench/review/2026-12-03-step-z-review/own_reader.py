# SPDX-License-Identifier: GPL-3.0-or-later
"""Reviewer's own reading of the mesh after step Z, and the test that its cells are the layout.

Reads only: tris, label, wall (the set of wall edges and their held flag), pos, and the vertices of
the critical nodes. Uses no pins (zero.lat), no Zero.read, no z2, none of step Z's layout tables.

The test is an isomorphism of two cell complexes, found without any places given: round every cell
the stretches of walls between nodes, each with the stretch on its other side; round every
rectangle of the layout the same. One turn per cell must make every stretch of the mesh fall on a
stretch of the layout whose other side is the other side's stretch. The turn of one cell fixes all
others through the gluing; every turn of the first cell is tried.
"""
import collections

from common import UF


class Mesh:
    def __init__(self, tris, label, walls, critical_vertices):
        self.bad = collections.Counter()
        self.tris, self.label, self.walls = tris, label, walls
        he = {}
        for i, t in enumerate(tris):
            if len(set(t)) != 3:
                self.bad["triangle with a vertex twice"] += 1
            for k in range(3):
                d = (t[k], t[(k + 1) % 3])
                if d in he:
                    self.bad["directed edge used twice (no manifold)"] += 1
                he[d] = i
        self.he = he
        for e in walls:
            a, b = tuple(e)
            if (a, b) not in he and (b, a) not in he:
                self.bad["wall that is no mesh edge"] += 1
        wdeg = collections.Counter()
        for e in walls:
            for v in e:
                wdeg[v] += 1
        self.wdeg = wdeg
        # vertex manifoldness: the triangles round every vertex are one fan
        star = collections.defaultdict(list)
        for i, t in enumerate(tris):
            for v in t:
                star[v].append(i)
        self.star = star
        # cells: triangles joined across edges that are no walls
        part = UF()
        for (a, b), i in he.items():
            j = he.get((b, a))
            if j is None:
                if frozenset((a, b)) not in walls:
                    self.bad["mesh border edge that is no wall"] += 1
            elif frozenset((a, b)) not in walls:
                part.join(i, j)
        comp = collections.defaultdict(list)
        for i in range(len(tris)):
            comp[part.find(i)].append(i)
        self.cells = {}
        names = collections.Counter()
        for members in comp.values():
            labels = {label[i] for i in members}
            if len(labels) != 1:
                self.bad["region with several cell names"] += 1
                continue
            name = labels.pop()
            names[name] += 1
            if name is None:
                self.bad["region with no cell name"] += 1
                continue
            self.cells[name] = members
        self.bad["cell name on several regions"] += sum(n > 1 for n in names.values())
        self.nodes = {v for v, n in wdeg.items() if n != 2} | {v for v in critical_vertices if wdeg[v] > 0}
        self.bad["critical vertex on no wall"] += sum(wdeg[v] == 0 for v in critical_vertices)
        # every cell: disc, border cycle, stretches
        self.cycle, self.stretches, self.where = {}, {}, {}
        for name, members in self.cells.items():
            self.read_cell(name, members)

    def read_cell(self, name, members):
        tris, he, walls = self.tris, self.he, self.walls
        inside = set(members)
        corner = UF()
        halves, inner = [], 0
        for i in members:
            t = tris[i]
            for k in range(3):
                a, b = t[k], t[(k + 1) % 3]
                if frozenset((a, b)) in walls:
                    halves.append((a, b))
                else:
                    j = he[(b, a)]
                    if j not in inside:
                        self.bad["inner edge leaving its region"] += 1
                    inner += 1
                    corner.join((i, a), (j, a))
                    corner.join((i, b), (j, b))
        v = len({corner.find((i, p)) for i in members for p in tris[i]})
        euler = v - (inner // 2 + len(halves)) + len(members)
        # next border half-edge: turn clockwise round b from (a, b) to the next wall
        nxt = {}
        for (a, b) in halves:
            i = he[(a, b)]
            for _ in range(len(members) + 2):
                t = tris[i]
                c = t[(t.index(b) + 1) % 3]
                if frozenset((b, c)) in walls:
                    nxt[(a, b)] = (b, c)
                    break
                i = he[(c, b)]
        start = min(halves)
        cyc, h = [], start
        for _ in range(len(halves)):
            cyc.append(h)
            h = nxt.get(h)
            if h is None or h == start:
                break
        if euler != 1 or len(cyc) != len(halves) or h != start:
            self.bad["cell that is no disc"] += 1
            return
        self.cycle[name] = cyc
        at = [n for n, (p, _) in enumerate(cyc) if p in self.nodes]
        if not at:
            self.bad["cell without a node"] += 1
            return
        rows = []
        for k, n in enumerate(at):
            m = (at[(k + 1) % len(at)] - n) % len(cyc) or len(cyc)
            row = [cyc[(n + u) % len(cyc)] for u in range(m)]
            rows.append(row)
            for u, d in enumerate(row):
                self.where[d] = (name, k, u, m)
        self.stretches[name] = rows

    def stretch_twin(self, c, i):
        row = self.stretches[c][i]
        m = len(row)
        back = [self.where.get((b, a)) for a, b in row]
        if all(w is None for w in back):
            if any((b, a) in self.he for a, b in row):
                return "broken"
            return None
        if any(w is None for w in back):
            return "broken"
        c2, j, _, m2 = back[0]
        if m2 != m or any(w != (c2, j, m - 1 - u, m) for u, w in enumerate(back)):
            return "broken"
        return (c2, j)


def match(mesh, layout):
    """Returns (failures, turns, ways): turns[c] = r so that stretch i of the mesh's cell c is
    stretch (i + r) of the layout's rectangle c; ways = how many first-cell turns work."""
    bad = collections.Counter()
    match.groups = []
    positive = set(layout.stretches)
    if set(mesh.stretches) != positive:
        bad["cells of the mesh that are not the positive cells of the numbers"] += len(set(mesh.stretches) ^ positive)
        return +bad, None, 0
    mt = {(c, i): mesh.stretch_twin(c, i) for c, rows in mesh.stretches.items() for i in range(len(rows))}
    lt = {(c, i): layout.stretch_twin(c, i) for c, rows in layout.stretches.items() for i in range(len(rows))}
    bad["mesh stretches whose other side is not one stretch"] += sum(v == "broken" for v in mt.values())
    bad["layout stretches whose other side is not one stretch"] += sum(v == "broken" for v in lt.values())
    for c in positive:
        if len(mesh.stretches[c]) != len(layout.stretches[c]):
            bad["cells with another number of stretches than their rectangle"] += 1
    if +bad:
        return +bad, None, 0
    todo, turns_all, ways = set(positive), {}, 1
    while todo:
        seed = min(todo)
        good = []
        for r in range(len(mesh.stretches[seed])):
            turns, queue, fine = {seed: r}, [seed], True
            while queue and fine:
                c = queue.pop()
                k = len(mesh.stretches[c])
                for i in range(k):
                    a, b = mt[(c, i)], lt[(c, (i + turns[c]) % k)]
                    if a is None or b is None:
                        if a is not b:
                            fine = False
                            break
                        continue
                    if a[0] != b[0]:
                        fine = False
                        break
                    r2 = (b[1] - a[1]) % len(mesh.stretches[a[0]])
                    if a[0] in turns:
                        if turns[a[0]] != r2:
                            fine = False
                            break
                    else:
                        turns[a[0]] = r2
                        queue.append(a[0])
            if fine:
                good.append(turns)
        if not good:
            bad["groups of cells with no turn that fits"] += 1
            return +bad, None, 0
        ways *= len(good)
        turns_all.update(good[0])
        todo -= set(good[0])
        match.groups.append(good)
    return +bad, turns_all, ways


def all_turns(limit=64):
    """Added with the research gate (2026-12-06). Every combination of the turns that fit, for the last `match`.
    A layout with a symmetry fits its own reading in several turns; the reading is the layout if one of them puts
    the critical nodes right, and the first that fits need not be that one."""
    import itertools
    for n, choice in enumerate(itertools.product(*match.groups)):
        if n >= limit:
            return
        turns = {}
        for part in choice:
            turns.update(part)
        yield turns
