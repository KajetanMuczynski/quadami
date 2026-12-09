#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Quadami contributors
"""Step Z of part D, as a reference in Python (research, TODO 5.7).

    tmesh_zero.py RUN_DIR SET [--arm split|snap|mix10] [--map] [--runs] [--limit N] [--only NAME] [--reembed all]
                  [--floor X] [--no-repair]

The quantizer's final numbers give some cells a size of zero and some edges a length of zero. Step Z
hands every triangle of the embedded mesh (tmesh_embed.py) to a cell of positive size, so that the
cells' borders on the mesh are the layout the numbers define. Rules Q1-Q7 and lines Z1, Z2 are in
docs/sessions/2026-12-02-plan-part-d-realization.md (addenda 7 to 12); nothing here is repaired, a
solve that cannot be done is counted as stuck with its reason.

Order (addendum 12, after Lyon 2019, section 6.1): cells of size zero both ways; then every stretch of
length zero between two nodes is contracted, so that a zero strip's ends are points; then the strips,
each followed by the contraction of its cuts. A wall of length zero that is not held never stays (N2),
and every chain of walls an operator touched is laid again as a shortest path (N3).

State (addendum 9): the walls (mesh edges that are cell borders; each with the T-mesh edge it came
from, or -1 for a cut, and whether it is held), the cell of every triangle, and pins (vertex ->
point of the layout). Sides, nodes and heights are read from the mesh when needed.
"""
import random
import collections
import heapq
import json
import math
import os
import sys

import tmesh_cellmap as C
import tmesh_embed as E


ORDERS = 8      # addendum 14, V2


class Stuck(Exception):
    pass


class Union:
    def __init__(self):
        self.up = {}

    def find(self, a):
        up = self.up
        if a not in up:
            up[a] = a
            return a
        root = a
        while up[root] != root:
            root = up[root]
        while up[a] != root:
            up[a], a = root, up[a]
        return root

    def join(self, a, b):
        a, b = self.find(a), self.find(b)
        if a != b:
            self.up[a] = b


class Side:
    """One long side of a strip, from its end at height 0 to its end at the top."""

    def __init__(self, vertices, above, up):
        self.v = vertices          # bottom to top
        self.above = above         # the border vertex after the top one, in the same direction
        self.up = up               # True: the border runs upwards along it (the cell is on its left)
        self.pin = []              # by position: the whole height the vertex there is pinned at, or None (R2-2)
        self.ht = {}               # pinned vertex -> whole height; kept for the gate's control scripts, step Z reads pin
        self.run = {}              # wall of the side -> (T-mesh edge, place at the run's start, height there, +1 or -1)
        self.h = []                # by position along the side: the height (whole or not), None if not known
        self.edges = {frozenset(e) for e in zip(vertices[:-1], vertices[1:])}

    def over_at(self, i):
        return self.v[i + 1] if i + 1 < len(self.v) else self.above

    def key(self, i):
        """R2-2: a vertex of the side by (vertex, how often the side passed it before); splitting a wall of
        the side does not change it."""
        return (self.v[i], self.v[:i].count(self.v[i]))

    def find(self, key):
        return [i for i, x in enumerate(self.v) if x == key[0]][key[1]]


class Zero:
    def __init__(self, g, pos, tris, tuv, arc_of, node_vertex, dump, which=6):
        self.given = (g, pos, tris, tuv, arc_of, node_vertex, dump, which)
        self.reembed_all = False   # the comparison arm of addendum 12: N3 for every chain at the end
        self.orders = ORDERS       # addendum 14, V2: how many orders of the strips are tried
        self.first_order = 0       # its stress arm: the order tried first (0: by index)
        self.hairpin_first = True  # rule H1 (docs/research/tracks/order-free-z.md, 0c); off for controls only
        self.pair_ends = True      # rule R2-1 (same file, 0e); off for controls only
        self.side_touch = True     # rule R2-2 (same file, 0e); off for controls only
        self.hair = frozenset()
        self.attempt, self.stuck_in = 0, []
        self.start()

    def start(self):
        """The state before step Z, built from what the constructor was given."""
        g, pos, tris, tuv, arc_of, node_vertex, dump, which = self.given
        self.pos = [tuple(p) for p in pos]
        self.tris = [tuple(t) for t in tris]
        self.tuv = [tuple(t) for t in tuv]
        self.edges, self.cells = dump["edges"], dump["cells"]
        self.x = [e[which] for e in self.edges]
        self.count = collections.Counter()
        self.directed = {}
        for i, t in enumerate(self.tris):
            for k in range(3):
                self.directed[(t[k], t[(k + 1) % 3])] = i
        self.wall, self.wdeg = {}, collections.Counter()
        self.touched = set()       # walls an operator made, moved, relabelled or left beside handed-over triangles (N3)
        self.halved = {}           # a mesh edge that was split -> its midpoint (for line Z3's paths)
        for e, arc in arc_of.items():
            self.add_wall(tuple(e), dump["arcs"][arc], bool(g["arcs"][arc][2]))
        for (a, b) in self.directed:
            if (b, a) not in self.directed and frozenset((a, b)) not in self.wall:
                self.count["mesh border edges that are no arc"] += 1
        self.area_before = self.area()
        self.held_before = self.held_length()
        self.layout()
        self.lat, self.critical = {}, {}
        for n, node in dump["nodes"].items():
            v = node_vertex[int(n)]
            self.lat[v] = self.find(("n", int(n)))
            if node[0]:
                self.critical[v] = int(n)
        self.node_vertex = {int(n): node_vertex[int(n)] for n in dump["nodes"]}
        # Addendum 10, R1: (vertex, T-mesh edge) -> place on that edge (whole, or a half for a switch's end)
        self.off = {}
        for k, edge in enumerate(self.edges):
            if edge[0] != edge[1]:
                self.off[(self.node_vertex[edge[0]], k)] = 0
                self.off[(self.node_vertex[edge[1]], k)] = self.x[k]
        paths = C.arc_paths(g, arc_of, node_vertex)
        self.label = [None] * len(self.tris)
        for c, steps in enumerate(g["cells"]):
            for n, (arc, direction, _) in enumerate(steps):
                p = paths[arc] if direction == 0 else paths[arc][::-1]
                i = self.directed.get((p[0], p[1]))
                if i is None:
                    self.count["cells whose border is not in the mesh"] += 1
                    break
                if n == 0:
                    if self.label[i] is not None:
                        self.count["cells that share triangles"] += 1
                    for j in self.component(i):
                        self.label[j] = c
                elif self.label[i] != c:
                    self.count["cells whose arcs are on several regions"] += 1
        self.count["triangles in no cell"] += sum(x is None for x in self.label)

    # ---- small things

    def area(self):
        return sum(E.area3(self.pos[a], self.pos[b], self.pos[c]) for a, b, c in self.tris)

    def held_length(self):
        return sum(self.length(*e) for e, w in self.wall.items() if w[1])

    def length(self, a, b):
        return E.norm(E.v3(self.pos[a], self.pos[b]))

    def give_place(self, v, k, place):
        """Vertex v stands at `place` on T-mesh edge k. If it already has another place there, both ends of
        the edge are at this vertex (an edge that closes on itself) and it keeps the two."""
        have = self.off.get((v, k))
        if have is None:
            self.off[(v, k)] = place
        elif not isinstance(have, tuple) and not isinstance(place, tuple) and have != place:
            self.off[(v, k)] = (min(have, place), max(have, place))

    def place_class(self, k, place):
        """The layout point of a place on T-mesh edge k."""
        edge = self.edges[k]
        return self.find(("n", edge[0]) if place == 0 else ("n", edge[1]) if place == self.x[k] else ("e", k, place))

    def add_wall(self, e, kind, held):
        self.wall[frozenset(e)] = [kind, held]
        for v in e:
            self.wdeg[v] += 1

    def remove_wall(self, e):
        if self.wall[e][1]:
            self.count["held walls removed"] += 1
        del self.wall[e]
        self.touched.discard(e)
        for v in e:
            self.wdeg[v] -= 1

    def is_zero(self, e):
        kind = self.wall[e][0]
        return kind < 0 or self.x[kind] == 0

    def members(self, c):
        return [i for i, x in enumerate(self.label) if x == c]

    def component(self, seed):
        """The triangles reached from one triangle without crossing a wall."""
        seen, stack = {seed}, [seed]
        while stack:
            t = self.tris[stack.pop()]
            for k in range(3):
                a, b = t[k], t[(k + 1) % 3]
                if frozenset((a, b)) not in self.wall:
                    j = self.directed.get((b, a))
                    if j is not None and j not in seen:
                        seen.add(j)
                        stack.append(j)
        return seen

    def cycle(self, region):
        """The border of a region as directed mesh edges, region on the left, and the number of
        wall sides the region has (equal to the cycle's length for a disc)."""
        halves = [(i, k) for i in region for k in range(3)
                  if frozenset((self.tris[i][k], self.tris[i][(k + 1) % 3])) in self.wall]
        if not halves:
            raise Stuck("a region without a border")
        start = min(halves)
        out, (i, k) = [], start
        for _ in range(len(halves) + 1):
            t = self.tris[i]
            b = t[(k + 1) % 3]
            out.append((t[k], b))
            k = (k + 1) % 3
            turns = 0
            while frozenset((t[k], t[(k + 1) % 3])) not in self.wall:
                i = self.directed[(t[(k + 1) % 3], b)]
                t = self.tris[i]
                k = t.index(b)
                turns += 1
                if turns > 100000:
                    raise Stuck("a border that does not close")
            if (i, k) == start:
                return out, len(halves)
        raise Stuck("a border that does not close")

    def sector(self, v, toward, ccw):
        """The vertices joined to v by inner edges, met turning from the wall (v, toward) to the
        next wall, counter-clockwise or clockwise."""
        out, x = [], toward
        for _ in range(100000):
            if ccw:
                i = self.directed.get((v, x))
                if i is None:
                    break
                t = self.tris[i]
                x = t[(t.index(v) + 2) % 3]
            else:
                i = self.directed.get((x, v))
                if i is None:
                    break
                t = self.tris[i]
                x = t[(t.index(v) + 1) % 3]
            if frozenset((v, x)) in self.wall:
                break
            out.append(x)
        return out

    def fan(self, a, first, ccw):
        """The walls at a after the wall (a, first), in turning order; and whether the turn came
        back to it (False: the mesh's border was met)."""
        out, x = [], first
        for _ in range(100000):
            if ccw:
                i = self.directed.get((a, x))
                if i is None:
                    return out, False
                t = self.tris[i]
                x = t[(t.index(a) + 2) % 3]
            else:
                i = self.directed.get((x, a))
                if i is None:
                    return out, False
                t = self.tris[i]
                x = t[(t.index(a) + 1) % 3]
            if x == first:
                return out, True
            if frozenset((a, x)) in self.wall:
                out.append(x)
        raise Stuck("a fan that does not close")

    # ---- the layout's points, for step Z's own use

    def layout(self):
        union, x, edges = Union(), self.x, self.edges

        def point(e, t):
            if t == 0:
                return ("n", edges[e][0])
            if t == x[e]:
                return ("n", edges[e][1])
            return ("e", e, t)

        for e, edge in enumerate(edges):
            if x[e] == 0:
                union.join(("n", edge[0]), ("n", edge[1]))
        self.sides, self.size = [], []
        for cell in self.cells:
            sides = []
            for side in range(4):
                points = []
                for e, j in zip(*cell[side]):
                    forward = edges[e][0] == j
                    row = [point(e, k if forward else x[e] - k) for k in range(x[e] + 1)]
                    if points:
                        union.join(points[-1], row[0])
                        points += row[1:]
                    else:
                        points = row
                sides.append(points)
            w, h = len(sides[0]) - 1, len(sides[1]) - 1
            if len(sides[2]) - 1 != w or len(sides[3]) - 1 != h:
                self.count["cells whose opposite sides differ"] += 1
            elif w == 0 and h > 0:
                for q in range(h + 1):
                    union.join(sides[1][q], sides[3][h - q])
            elif h == 0 and w > 0:
                for q in range(w + 1):
                    union.join(sides[0][q], sides[2][w - q])
            self.sides.append(sides)
            self.size.append((w, h))
        self.find = union.find

    # ---- changing the mesh

    def replace(self, i, parts):
        old = self.tris[i]
        for k in range(3):
            del self.directed[(old[k], old[(k + 1) % 3])]
        for n, (t, uv) in enumerate(parts):
            if n == 0:
                j = i
                self.tris[i], self.tuv[i] = t, uv
            else:
                j = len(self.tris)
                self.tris.append(t)
                self.tuv.append(uv)
                self.label.append(self.label[i])
            for k in range(3):
                self.directed[(t[k], t[(k + 1) % 3])] = j

    def middle(self, a, b):
        self.pos.append(tuple((self.pos[a][n] + self.pos[b][n]) / 2 for n in range(3)))
        self.halved[(a, b)] = self.halved[(b, a)] = len(self.pos) - 1
        return len(self.pos) - 1

    @staticmethod
    def mid(p, q):
        return ((p[0] + q[0]) / 2, (p[1] + q[1]) / 2)

    def split_wall(self, a, b):
        """A wall edge split at its midpoint; both halves are walls of the same kind."""
        m = self.middle(a, b)
        for p, q in ((a, b), (b, a)):
            i = self.directed.get((p, q))
            if i is None:
                continue
            t, uv = self.tris[i], self.tuv[i]
            k = t.index(p)
            o, up, uq, uo = t[(k + 2) % 3], uv[k], uv[(k + 1) % 3], uv[(k + 2) % 3]
            um = self.mid(up, uq)
            self.replace(i, [((p, m, o), (up, um, uo)), ((m, q, o), (um, uq, uo))])
        kind, held = self.wall.pop(frozenset((a, b)))
        self.wall[frozenset((a, m))] = [kind, held]
        self.wall[frozenset((m, b))] = [kind, held]
        if frozenset((a, b)) in self.touched:
            self.touched.discard(frozenset((a, b)))
            self.touched.update((frozenset((a, m)), frozenset((m, b))))
        self.wdeg[m] = 2
        self.count["wall edges split to make a vertex"] += 1
        return m

    def refine(self, region):
        """Q6 (addendum 9): every inner edge of the region split at its midpoint."""
        mids = {}
        for i in sorted(region):
            t = self.tris[i]
            for k in range(3):
                e = frozenset((t[k], t[(k + 1) % 3]))
                if e not in self.wall and e not in mids:
                    mids[e] = self.middle(t[k], t[(k + 1) % 3])
        for i in sorted(region):
            t, uv = self.tris[i], self.tuv[i]
            m = [mids.get(frozenset((t[k], t[(k + 1) % 3]))) for k in range(3)]
            um = [self.mid(uv[k], uv[(k + 1) % 3]) for k in range(3)]
            n = sum(v is not None for v in m)
            if n == 0:
                self.pos.append(tuple(sum(self.pos[v][d] for v in t) / 3 for d in range(3)))
                c = len(self.pos) - 1
                uc = (sum(p[0] for p in uv) / 3, sum(p[1] for p in uv) / 3)
                parts = [((t[k], t[(k + 1) % 3], c), (uv[k], uv[(k + 1) % 3], uc)) for k in range(3)]
            elif n == 3:
                parts = [((t[0], m[0], m[2]), (uv[0], um[0], um[2])), ((m[0], t[1], m[1]), (um[0], uv[1], um[1])),
                         ((m[2], m[1], t[2]), (um[2], um[1], uv[2])), ((m[0], m[1], m[2]), (um[0], um[1], um[2]))]
            elif n == 1:
                k = [v is not None for v in m].index(True)
                p, q, o = t[k], t[(k + 1) % 3], t[(k + 2) % 3]
                parts = [((p, m[k], o), (uv[k], um[k], uv[(k + 2) % 3])), ((m[k], q, o), (um[k], uv[(k + 1) % 3], uv[(k + 2) % 3]))]
            else:
                k = [v is None for v in m].index(True)   # the edge p-q is not split; q-o and o-p are
                k1, k2 = (k + 1) % 3, (k + 2) % 3
                p, q, o = t[k], t[k1], t[k2]
                parts = [((m[k1], o, m[k2]), (um[k1], uv[k2], um[k2])), ((p, q, m[k1]), (uv[k], uv[k1], um[k1])),
                         ((p, m[k1], m[k2]), (uv[k], um[k1], um[k2]))]
            self.replace(i, parts)
        self.count["regions refined (Q6)"] += 1
        self.count["inner edges split by Q6"] += len(mids)

    def path(self, region, starts, ends):
        """The shortest path over inner edges of the region from a start to an end that touches
        walls only at its two ends. starts and ends: vertex -> the neighbours it may use."""
        inner = collections.defaultdict(set)
        for i in region:
            t = self.tris[i]
            for k in range(3):
                a, b = t[k], t[(k + 1) % 3]
                if frozenset((a, b)) not in self.wall:
                    inner[a].add(b)
                    inner[b].add(a)
        best, back, heap = {}, {}, []

        def reach(d, v, source):
            if d < best.get(v, math.inf):
                best[v], back[v] = d, source
                heapq.heappush(heap, (d, v))

        for s in sorted(starts):
            for y in starts[s]:
                if y in ends:
                    if s in ends[y]:
                        reach(self.length(s, y), y, s)
                elif self.wdeg[y] == 0:
                    reach(self.length(s, y), y, s)
        while heap:
            d, v = heapq.heappop(heap)
            if d > best[v]:
                continue
            if v in ends:
                out = [v]
                while out[-1] not in starts:
                    out.append(back[out[-1]])
                return out[::-1]
            for z in inner[v]:
                if z in ends:
                    if v in ends[z]:
                        reach(d + self.length(v, z), z, v)
                elif self.wdeg[z] == 0:
                    reach(d + self.length(v, z), z, v)
        return None

    def search(self, seed_edge, starts, ends):
        """A path, after one refinement of the region if there is none (Q6). starts and ends are
        functions, because a refinement changes the neighbours."""
        for attempt in range(2):
            region = self.component(self.directed[seed_edge])
            p = self.path(region, starts(), ends())
            if p:
                return p
            if attempt == 0:
                self.refine(region)
        raise Stuck("no path after refinement")

    # ---- zero cells (Q1-Q4)

    def point_cell(self, c, mine):
        """Q4 with addendum 10, R4: the cell's triangles go to a cell behind its border, and the walls
        between the two go. No wall is taken from a critical node if another cell can be chosen."""
        cyc, _ = self.cycle(mine)
        behind = collections.OrderedDict()      # cell behind -> the walls that would go
        for a, b in cyc:
            j, e = self.directed.get((b, a)), frozenset((a, b))
            if j is not None and self.label[j] != c and e in self.wall and not self.wall[e][1]:
                behind.setdefault(self.label[j], []).append(e)
        if not behind:
            raise Stuck("a cell of size zero both ways with no free side")

        def at_critical(walls):
            return collections.Counter(v for e in set(walls) for v in e if v in self.critical)

        target = next((t for t, walls in behind.items() if not at_critical(walls)), None)
        if target is None:
            target = next((t for t, walls in behind.items()
                           if all(self.wdeg[v] - n >= 1 for v, n in at_critical(walls).items())), None)
            if target is None:
                raise Stuck("a point cell with walls at critical nodes only")
            self.count["point cells that took a wall at a critical node, the node kept another (R4)"] += 1
        elif target != next(iter(behind)):
            self.count["point cells sent to another cell than the first, for a critical node (R4)"] += 1
        for e in set(behind[target]):
            self.remove_wall(e)
        for i in mine:
            self.label[i] = target
        self.count["cells of size zero both ways handed over (Q4)"] += 1

    def read_strip(self, c, mine):
        """Addendum 12, N4: a strip whose two ends are points. Its lower end is the one vertex of its border
        pinned at the layout point of height 0, its upper end the one pinned at the top height; side a is
        the border from the lower to the upper end, side d the rest."""
        w, h = self.size[c]
        line = [self.find(p) for p in (self.sides[c][1] if w == 0 else self.sides[c][0])]
        top = len(line) - 1
        cyc, halves = self.cycle(mine)
        if len(cyc) != halves or len(self.component(mine[0])) != len(mine):
            raise Stuck("a zero cell that is no disc")
        if any(self.is_zero(frozenset(e)) and not self.wall[frozenset(e)][1] for e in cyc):
            raise Stuck("a strip with a wall of length zero on its border that is not held")
        n = len(cyc)
        nodes = self.nodes()

        def ends(point, wanted):
            """The border's passages through vertices pinned at one layout point. Where a held wall of
            length zero leaves a second pinned vertex beside the end, the end is the node."""
            found = [i for i, (p, _) in enumerate(cyc) if self.lat.get(p) == point]
            at_nodes = [i for i in found if cyc[i][0] in nodes]
            return at_nodes if len(found) > wanted and len(at_nodes) == wanted else found

        low = ends(line[0], 2 if line[0] == line[top] else 1)
        high = ends(line[top], 2 if line[0] == line[top] else 1)
        every = False
        if line[0] == line[top]:
            # The two ends are one layout point (a strip that closes on itself, such as a ring one unit
            # long): the border passes that vertex twice, and the two passages are the two ends.
            if len(low) == 2:
                choices = [(low[0], low[1]), (low[1], low[0])]
            else:
                every = True
        elif len(low) != 1 or len(high) != 1:
            every = True
        else:
            choices = [(low[0], high[0])]
        if every:
            # Rule R2-1: where N4 finds no two points by layout point alone, every pair of passages through
            # the two end layout points is tried, and the ends are the one pair whose sides read (heights
            # are distances along the sides, R1; Lyon 2019 section 6.1 places things on a zero patch so).
            if not self.pair_ends:
                raise Stuck("a strip whose ends are not two points")
            low = [i for i, (p, _) in enumerate(cyc) if self.lat.get(p) == line[0]]
            high = [i for i, (p, _) in enumerate(cyc) if self.lat.get(p) == line[top]]
            choices = [(i, j) for i in low for j in high if i != j]
        reads, reason = [], Stuck("a strip whose ends are not two points")
        for low, high in choices:
            up = [cyc[k % n] for k in range(low, high + (n if high < low else 0))]
            down = [cyc[k % n] for k in range(high, low + (n if low < high else 0))]
            a = Side([e[0] for e in up] + [up[-1][1]], down[0][1], True)
            d = Side(([e[0] for e in down] + [down[-1][1]])[::-1], up[-1][0], False)
            try:
                touching = False
                for side in (a, d):
                    if len(set(side.v)) != len(side.v) - (side.v[0] == side.v[-1]):
                        # Rule R2-2: a side may pass one vertex twice, not one wall twice.
                        if not self.side_touch or len(side.edges) != len(side.v) - 1:
                            raise Stuck("a strip side that touches itself")
                        touching = True
                    self.read_heights(side, line, top)
                if not every:
                    if touching:
                        self.count["strips with a side that passes a vertex twice (R2-2)"] += 1
                    return a, d, line
                reads.append((a, d, line, touching))
            except Stuck as why:
                if not every:
                    reason = why
        if len(reads) == 1:
            self.count["strips whose ends were found by distance along the sides (R2-1)"] += 1
            if reads[0][3]:
                self.count["strips with a side that passes a vertex twice (R2-2)"] += 1
            return reads[0][:3]
        if len(reads) > 1:
            raise Stuck("a strip whose ends can be read in more than one way")
        raise reason

    def read_heights(self, side, line, top):
        """Addendum 10, R1: heights are distances along the side, counted in the places of the T-mesh
        edges its walls belong to. Layout points are only checked against the result. Heights are kept
        by position along the side, because a strip that closes on itself has one vertex at both ends."""
        v, n = side.v, len(side.v)
        at = [None] * n
        at[0], i = 0, 0
        while i < n - 1:
            k = self.wall[frozenset((v[i], v[i + 1]))][0]
            if k < 0 or self.x[k] == 0:
                at[i + 1] = at[i]
                i += 1
                continue
            # A run of one T-mesh edge. Fix round 1 of addendum 12 (F2): a vertex that holds both ends of the
            # edge (an edge that closes on itself) ends the run, and such a run is read in the one way that
            # keeps the places in order; if two ways do, in the way whose ends are layout points of the strip.
            j = i
            while j < n - 1 and self.wall[frozenset((v[j], v[j + 1]))][0] == k:
                j += 1
                if isinstance(self.off.get((v[j], k)), tuple):
                    break
            first, final = self.off.get((v[i], k)), self.off.get((v[j], k))
            if first is None:
                raise Stuck("a strip whose heights cannot be read (a run that starts at a vertex with no place on its edge)")
            if final is None:
                raise Stuck("a strip whose heights cannot be read (a run that ends at a vertex with no place on its edge)")
            inner = [(m, self.off[(v[m], k)]) for m in range(i + 1, j) if (v[m], k) in self.off]
            options = []
            for s in (first if isinstance(first, tuple) else (first,)):
                for e in (final if isinstance(final, tuple) else (final,)):
                    if v[i] == v[j] and s == e:
                        continue        # from a vertex back to itself along an edge: the whole edge
                    steps = [o - s for _, o in inner] + [e - s]
                    sign = next((1 if x > 0 else -1 for x in steps if x != 0), 0)
                    if all(x * sign >= 0 for x in steps) and all(abs(y) >= abs(x) for x, y in zip(steps[:-1], steps[1:])):
                        options.append((s, e, sign))
            if not options:
                raise Stuck("a strip whose heights cannot be read (places not in order along a run)")
            if len(options) > 1:
                def fits(s, e):
                    q = at[i] + abs(e - s)
                    return (q == int(q) and 0 <= q <= top and self.place_class(k, e) == line[int(q)]
                            and (at[i] != int(at[i]) or self.place_class(k, s) == line[int(at[i])]))
                options = [o for o in options if fits(o[0], o[1])]
                if len({abs(e - s) for s, e, _ in options}) != 1:
                    raise Stuck("a strip whose heights cannot be read (an edge with both ends at one vertex, read two ways)")
            base, final, sign = options[0]
            for m, o in inner:
                at[m] = at[i] + abs(o - base)
            at[j] = at[i] + abs(final - base)
            for m in range(i, j):
                side.run[frozenset((v[m], v[m + 1]))] = (k, base, at[i], sign or 1)
            i = j
        if at[-1] != top:
            raise Stuck("a side whose length is not the strip's")
        ht = {}
        for x, q in zip(v, at):
            if q is None or q != int(q) or x not in self.lat:
                continue
            if self.lat[x] != line[int(q)]:
                raise Stuck("a strip whose heights cannot be read (a pin whose layout point is not its height's)")
            ht[x] = int(q)
        side.h = at
        # Pins by position. A vertex the side passes once has the pin it always had; so have the two ends of
        # a strip that closes on itself (one vertex: the height read last, the top, as before R2-2).
        side.pin = [ht.get(x) for x in v]
        side.ht = ht
        seen = collections.Counter(v)
        if v[0] == v[-1]:
            seen[v[0]] -= 1
        for x in [x for x, k in seen.items() if k > 1]:
            # Rule R2-2: every passage of a vertex the side passes twice is at a whole height, pinned there.
            where = [m for m in range(n) if v[m] == x and not (v[0] == v[-1] and m == n - 1 and x == v[0])]
            heights = [at[m] for m in where]
            if x not in self.lat or any(q is None or q != int(q) for q in heights) or len(set(heights)) != len(heights):
                raise Stuck("a strip side that touches itself")
            for m in where:
                side.pin[m] = int(at[m])

    def place_on_run(self, side, vertex, height):
        """Gives a vertex of a side its place on the T-mesh edge of the run it lies in (R1)."""
        i = side.v.index(vertex)
        for e in (frozenset((side.v[i - 1], vertex)) if i > 0 else None,
                  frozenset((vertex, side.v[i + 1])) if i + 1 < len(side.v) else None):
            if e in side.run:
                k, base, at, sign = side.run[e]
                self.off[(vertex, k)] = base + sign * (height - at)
                return

    def held_units(self, side, top):
        """The units (q, q+1) in which the side has a held wall, the whole heights inside the side where it
        has a critical node or a held wall of length zero, and the half units at the two ends that a held
        wall of length zero claims (addendum 12, N5)."""
        units, nodes, ends = set(), set(), set()
        pins = [(i, int(side.h[i])) for i in range(len(side.v)) if side.pin[i] is not None and side.h[i] == int(side.h[i])]
        for i in range(len(side.v) - 1):
            e = frozenset((side.v[i], side.v[i + 1]))
            if not self.wall[e][1]:
                continue
            if self.is_zero(e):
                q = side.h[i]
                if q == 0:
                    ends.add(0)
                elif q == top:
                    ends.add(2 * top - 1)
                elif q == int(q):
                    nodes.add(int(q))      # critical at its whole height
                else:
                    units.add(int(q))
                continue
            lo = max(q for j, q in pins if j <= i)
            hi = min(q for j, q in pins if j >= i + 1)
            units.update(range(lo, hi))
        for i in range(1, len(side.v) - 1):
            if side.v[i] in self.critical:
                if side.pin[i] is None:
                    raise Stuck("a strip whose heights cannot be read (a critical node without a pin)")
                nodes.add(side.pin[i])
        return units, nodes, ends

    def spots(self, side, h, floor, whole):
        """The vertices of a side that a cut at whole height h (or inside the unit above h) may
        use, above the last cut; an edge is split if there is none. Returns them and whether they
        are pinned already."""
        v, pin = side.v, side.pin
        f = side.find(floor) if floor is not None else 0
        side.last = {}             # R2-2: where on the side the vertices given back are
        if whole:
            at = [i for i in range(len(v)) if pin[i] == h and i >= f]
            if at:
                side.last = {v[i]: i for i in at}
                return [v[i] for i in at], True
        lo = max([i for i in range(len(v)) if pin[i] is not None and (pin[i] < h if whole else pin[i] <= h)] + [f])
        hi = min(i for i in range(len(v)) if pin[i] is not None and pin[i] > h and i > lo)
        # Fix round 1 of addendum 12 (F1): a vertex whose height is known (the end of a wall of length zero,
        # a vertex with a place on its edge) is not free, pinned or not.
        free = [v[i] for i in range(lo + 1, hi) if pin[i] is None and side.h[i] is None]
        side.last = {v[i]: i for i in range(lo + 1, hi) if pin[i] is None and side.h[i] is None}
        if not free:
            m = self.split_wall(v[lo], v[lo + 1])
            side.edges.discard(frozenset((v[lo], v[lo + 1])))
            side.edges.update((frozenset((v[lo], m)), frozenset((m, v[lo + 1]))))
            info = side.run.pop(frozenset((v[lo], v[lo + 1])), None)
            if info is not None:
                side.run[frozenset((v[lo], m))] = side.run[frozenset((m, v[lo + 1]))] = info
            v.insert(lo + 1, m)
            side.h.insert(lo + 1, None)
            side.pin.insert(lo + 1, None)
            free = [m]
            side.last = {m: lo + 1}
        return free, False

    def hand_over(self, c, piece, side):
        """A piece of a strip goes to the cell behind the side that is not kept there."""
        behind, gone = set(), []
        for i in piece:
            t = self.tris[i]
            for k in range(3):
                a, b = t[k], t[(k + 1) % 3]
                e = frozenset((a, b))
                if e in side.edges and e in self.wall:
                    j = self.directed.get((b, a))
                    behind.add(None if j is None else self.label[j])
                    gone.append(e)
        if len(behind) != 1:
            raise Stuck("a piece of a strip with %d cells behind its side" % len(behind))
        target = behind.pop()
        if target is None or target == c:
            raise Stuck("a strip with itself, or nothing, across its long side")
        for e in gone:
            if self.wall[e][1]:     # addendum 10, R5: counted, the solve goes on
                self.count["held walls removed on the side that is not kept (R5)"] += 1
                self.count["length of held walls removed on the side that is not kept (R5)"] += self.length(*tuple(e))
            self.remove_wall(e)
        for i in piece:
            self.label[i] = target
            t = self.tris[i]
            for k in range(3):      # N3: the walls left beside the handed-over triangles
                e = frozenset((t[k], t[(k + 1) % 3]))
                if e in self.wall:
                    self.touched.add(e)
        self.count["triangles handed over from zero cells"] += len(piece)
        self.count["pieces of strips handed over"] += 1

    def free_side(self, c, h, nearest, a, d):
        """The side kept in half unit h of strip c when no held wall claims it: the side of the nearest claim or
        critical node (R2). A method of its own so that a trial can try another choice."""
        return nearest

    def strip(self, c):
        mine = self.members(c)
        if not mine:
            self.count["zero cells without a triangle"] += 1
            return
        if self.size[c] == (0, 0):
            return self.point_cell(c, mine)
        a, d, line = self.read_strip(c, mine)
        top = len(line) - 1
        other = {id(a): d, id(d): a}
        held_a, nodes_a, ends_a = self.held_units(a, top)
        held_d, nodes_d, ends_d = self.held_units(d, top)
        if nodes_a & nodes_d:
            raise Stuck("critical on both sides (two critical nodes at one height)")
        # Q1 as addendum 10, R2: the side kept in every half unit. Half units 2u and 2u+1 are unit u.
        claim = {}
        for u in sorted(held_a | held_d):
            if u in held_a and u in held_d:
                self.count["units held on both sides, the first side kept (R2)"] += 1
            claim[2 * u] = claim[2 * u + 1] = a if u in held_a else d
        for side, ends in ((a, ends_a), (d, ends_d)):      # addendum 12, N5
            for half_unit in sorted(ends):
                if half_unit in claim:
                    self.count["held walls of length zero at an end not claimed, the half unit was taken (N5)"] += claim[half_unit] is not side
                else:
                    claim[half_unit] = side
                    self.count["half units claimed for a held wall of length zero at an end (N5)"] += 1
        # (place in half units, side): a claim sits at its half unit's middle, a wish at its whole height
        things = [(h + 0.5, s) for h, s in claim.items()] + [(2.0 * q, a) for q in nodes_a] + [(2.0 * q, d) for q in nodes_d]
        half = []
        for h in range(2 * top):
            if h in claim:
                half.append(claim[h])
                continue
            near = min(things, key=lambda th: (abs(th[0] - h - 0.5), th[0]), default=None)
            half.append(self.free_side(c, h, near[1] if near else a, a, d))
        held_units = held_a | held_d
        # Q2: the cuts, from the bottom up. (place on the grid, order, kind, ...)
        events, zone = [], {}
        for u in range(top):
            if half[2 * u] is not half[2 * u + 1]:
                events.append((2 * u + 1, 0.2, "switch", u, half[2 * u]))
                self.count["switches of the kept side"] += 1
                self.count["switches inside one unit (R2)"] += 1
        for q in range(1, top):
            below, above = half[2 * q - 1], half[2 * q]
            if below is above:
                zone[q] = below
            elif (q - 1) not in held_units:
                events.append((2 * q - 1, 0.3, "switch", q - 1, below))
                zone[q] = above
            elif q not in held_units:
                events.append((2 * q + 1, 0.1, "switch", q, below))
                zone[q] = below
            else:
                events.append((2 * q, 0, "whole switch", q, below))
                zone[q] = None
            self.count["switches of the kept side"] += below is not above
        for side in (a, d):
            for i, v in enumerate(side.v[1:-1]):
                if self.wdeg[v] < 3 and v not in self.critical:
                    continue
                if side.pin[1 + i] is None:
                    raise Stuck("a strip whose heights cannot be read (a node without a pin)")
                q = side.pin[1 + i]
                if q == top:
                    raise Stuck("a node at the top height inside a strip's side")
                kept = half[0] if q == 0 else zone[q]
                if kept is not None and kept is not side:
                    events.append((2 * q, 1 + i, "cut", side.key(1 + i), kept))
        events.sort(key=lambda e: e[:2])
        floor = {id(a): None, id(d): None}
        seed = lambda: (a.v[-2], a.v[-1])

        def neighbours(side, vertices):
            return {v: self.sector(v, side.over_at(side.last[v]), side.up) for v in vertices}

        for place, _, kind, what, below in events:
            high = other[id(below)]      # the side kept above a switch; for a cut, the side of its node
            if kind == "cut":
                at_node = high.find(what)
                q, what = high.pin[at_node], what[0]
                to, pinned = self.spots(below, q, floor[id(below)], True)
                high.last = {what: high.find((what, high.v[:at_node].count(what)))}
                p = self.search(seed(), lambda: neighbours(high, [what]),
                                lambda: {v: set(x) for v, x in neighbours(below, to).items()})
                end_low, end_high = p[-1], what
                if not pinned:
                    self.lat[end_low] = line[q]
                    below.pin[below.last[end_low]] = q
                    below.ht[end_low] = q
                    self.place_on_run(below, end_low, q)
                self.count["cuts from a node to the kept side"] += 1
            else:
                whole = kind == "whole switch"
                from_, pinned_low = self.spots(below, what, floor[id(below)], whole)
                to, pinned_high = self.spots(high, what, floor[id(high)], whole)
                if whole:
                    # Addendum 11, S1: a side with no pin at this height gets one, as a cut's end does.
                    for side, found, pinned in ((below, from_, pinned_low), (high, to, pinned_high)):
                        if not pinned:
                            v = found[0]
                            self.lat[v] = line[what]
                            side.pin[side.last[v]] = what
                            side.ht[v] = what
                            self.place_on_run(side, v, what)
                            del found[1:]
                            self.count["pins made for a switch at a whole height (S1)"] += 1
                    from_, to = from_[-1:], to[:1]
                p = self.search(seed(), lambda: neighbours(below, from_),
                                lambda: {v: set(x) for v, x in neighbours(high, to).items()})
                end_low, end_high = p[0], p[-1]
                if not whole:           # R1: the ends of a switch get the half place of its unit
                    self.place_on_run(below, end_low, what + 0.5)
                    self.place_on_run(high, end_high, what + 0.5)
                self.count["cuts where the kept side changes" + (" at a whole height" if whole else "")] += 1
            for x, y in zip(p[:-1], p[1:]):
                self.add_wall((x, y), -1, False)
                self.touched.add(frozenset((x, y)))
            floor[id(below)], floor[id(high)] = below.key(below.last[end_low]), high.key(high.last[end_high])
            upper = self.component(self.directed[seed()])
            piece = [i for i in self.members(c) if i not in upper]
            if not piece:
                raise Stuck("a cut with nothing below it")
            self.hand_over(c, piece, high)
        rest = self.members(c)
        if len(self.component(rest[0])) != len(rest):
            raise Stuck("a strip left in several parts")
        self.hand_over(c, rest, other[id(half[-1])])
        self.count["zero strips removed"] += 1

    # ---- stretches of length zero between nodes (Q5)

    def nodes(self):
        return {v for v, n in self.wdeg.items() if n > 0 and (n != 2 or v in self.critical)}

    def zero_stretch(self):
        nodes = self.nodes()
        at = collections.defaultdict(list)
        for e in self.wall:
            p, q = tuple(e)
            at[p].append(q)
            at[q].append(p)
        for a in sorted(nodes):
            for v in sorted(at[a]):
                if not self.is_zero(frozenset((a, v))):
                    continue
                stretch = [a, v]
                while stretch[-1] not in nodes:
                    onward = [x for x in at[stretch[-1]] if x != stretch[-2]]
                    if len(onward) != 1 or not self.is_zero(frozenset((stretch[-1], onward[0]))):
                        stretch = None
                        break
                    stretch.append(onward[0])
                if stretch:
                    return stretch
        return None

    def movable(self, a, first):
        """How node a can move along its stretch: the walls to carry on the left of the stretch
        (seen from a) and on the right, each list in the order they are carried; None if it cannot."""
        if a in self.critical:
            return None
        held = lambda u: self.wall[frozenset((a, u))][1]
        order, closed = self.fan(a, first, True)
        if closed:
            fixed = [i for i, u in enumerate(order) if held(u)]
            if len(fixed) > 1:
                return None
            if not order:
                return [], []       # nothing to carry and nothing to take over the stretch: it goes
            j = fixed[0] if fixed else (len(order) - 1) // 2
            return order[:j], order[j + 1:][::-1]
        back, _ = self.fan(a, first, False)
        if (order and back) or not (order or back):
            return None
        rest = (order or back)[:-1]
        if any(held(u) for u in rest):
            return None
        return (rest, []) if order else ([], rest)

    def carry(self, a, first, b, last, walls, left):
        for u in walls:
            if u == b:
                raise Stuck("a wall beside a zero stretch")
            seed = (a, first) if left else (first, a)
            p = self.search(seed, lambda: {u: self.sector(u, a, left)}, lambda: {b: set(self.sector(b, last, not left))})
            kind = self.wall[frozenset((a, u))][0]
            for x, y in zip(p[:-1], p[1:]):
                self.add_wall((x, y), kind, False)
                self.touched.add(frozenset((x, y)))
            sliver = self.component(self.directed[seed])
            behind = self.directed[(a, u) if left else (u, a)]
            if behind in sliver:
                raise Stuck("a moved wall that encloses nothing")
            for i in sliver:
                self.label[i] = self.label[behind]
            self.remove_wall(frozenset((a, u)))
            self.count["walls carried to another node (Q5)"] += 1
            self.count["triangles that changed cell with them"] += len(sliver)

    def contract(self, stretch):
        a, b = stretch[0], stretch[-1]
        if a == b:
            raise Stuck("a zero stretch from a node to itself")
        plan_a, plan_b = self.movable(a, stretch[1]), self.movable(b, stretch[-2])
        if plan_a is None and plan_b is None:
            raise Stuck("a zero stretch between two nodes that cannot move")
        if plan_a is None or (plan_b is not None and (self.wdeg[b], b) < (self.wdeg[a], a)):
            stretch, a, b, plan_a = stretch[::-1], b, a, plan_b
        self.carry(a, stretch[1], b, stretch[-2], plan_a[0], True)
        self.carry(a, stretch[1], b, stretch[-2], plan_a[1], False)
        # Addendum 12, N2: the moved node's places go to the node it was moved onto, and its pin is dropped.
        walls = [frozenset(e) for e in zip(stretch[:-1], stretch[1:])]
        self.touched.update(walls)
        keep = None
        if self.wdeg[a] == 2:
            # A stretch with no held wall takes the T-mesh edge of the wall that took it over. With a held
            # wall it stays as it is, and a is where that edge now ends, so a keeps its place on it.
            order, closed = self.fan(a, stretch[1], True)
            if not closed:
                order = order + self.fan(a, stretch[1], False)[0]
            kind = self.wall[frozenset((a, order[0]))][0] if len(order) == 1 else -1
            if kind >= 0 and self.x[kind] != 0:
                if any(self.wall[e][1] for e in walls):
                    keep = kind
                else:
                    for e in walls:
                        self.wall[e][0] = kind
                    self.count["zero stretches whose walls took the edge of the wall that took them over (N2)"] += 1
        for (v, k), place in list(self.off.items()):
            if v == a:
                self.give_place(b, k, place)
                if k != keep:
                    del self.off[(v, k)]
        self.lat.pop(a, None)
        if self.wdeg[a] == 1:
            # No wall at a is left to take over the stretch's path (the node had no other wall): the
            # stretch is a slit inside one cell and its walls go. If they are held, a held piece of
            # length zero is lost here; remove_wall counts it and line Z1 fails on it.
            for e in zip(stretch[:-1], stretch[1:]):
                self.count["length of held walls lost with zero stretches"] += self.length(*e) if self.wall[frozenset(e)][1] else 0.0
                self.remove_wall(frozenset(e))
            self.count["zero stretches that end in nothing, removed"] += 1
        self.count["zero stretches contracted"] += 1

    # ---- addendum 12: no zero wall stays (N2), touched chains are shortest paths (N3)

    def wall_ends(self):
        at = collections.defaultdict(list)
        for e in self.wall:
            p, q = tuple(e)
            at[p].append(q)
            at[q].append(p)
        return at

    def absorb(self):
        """N2: a run of zero walls that are not held and that meets a positive wall at a vertex that is no
        node (a cut or switch after its pieces are handed over) takes that wall's T-mesh edge; the run's
        far end gets the near end's place on it. Returns the number of runs."""
        nodes, at, runs = self.nodes(), self.wall_ends(), 0
        free = lambda e: self.is_zero(e) and not self.wall[e][1]
        for p in sorted(at):
            if p in nodes or len(at[p]) != 2:
                continue
            two = [frozenset((p, u)) for u in at[p]]
            loose, solid = [e for e in two if free(e)], [e for e in two if not self.is_zero(e)]
            if len(loose) != 1 or len(solid) != 1:
                continue
            kind = self.wall[solid[0]][0]
            run, prev, v = [loose[0]], p, next(iter(loose[0] - {p}))
            while v not in nodes:
                onward = [u for u in at[v] if u != prev]
                if len(onward) != 1 or not free(frozenset((v, onward[0]))):
                    break
                run.append(frozenset((v, onward[0])))
                prev, v = v, onward[0]
            for e in run:
                self.wall[e][0] = kind
            self.touched.update(run)
            if (p, kind) in self.off:
                self.give_place(v, kind, self.off[(p, kind)])
            else:
                self.count["zero runs that took an edge on which their near end has no place (N2)"] += 1
            if p in self.lat:       # the run is a point now: its far end stands for the layout point
                self.lat.setdefault(v, self.lat[p])
                del self.lat[p]
            self.count["zero runs that took the edge of the wall they continue (N2)"] += 1
            runs += 1
        return runs

    def chains(self):
        """The walls as chains of one T-mesh edge between two anchors: a node, or a vertex where walls of
        two T-mesh edges meet (N3)."""
        nodes, at = self.nodes(), self.wall_ends()
        kind = lambda p, q: self.wall[frozenset((p, q))][0]
        anchors = set(nodes) | {v for v, u in at.items() if len(u) == 2 and kind(v, u[0]) != kind(v, u[1])}
        seen, out = set(), []
        for a in sorted(anchors):
            for v in sorted(at[a]):
                if frozenset((a, v)) in seen:
                    continue
                chain = [a, v]
                while chain[-1] not in anchors:
                    chain.append(next(x for x in at[chain[-1]] if x != chain[-2]))
                seen.update(frozenset(e) for e in zip(chain[:-1], chain[1:]))
                out.append(chain)
        return out

    def shortest(self, region, chain):
        """The shortest path between a chain's two anchors over the inner edges of its two cells and its own
        walls, touching no other wall, and leaving and reaching the anchors next to the chain's own wall (so
        that it cannot come round another wall that ends there)."""
        own = {frozenset(e) for e in zip(chain[:-1], chain[1:])}
        inside = set(chain[1:-1])
        graph = collections.defaultdict(set)
        for i in region:
            t = self.tris[i]
            for k in range(3):
                a, b = t[k], t[(k + 1) % 3]
                e = frozenset((a, b))
                if e not in self.wall or e in own:
                    graph[a].add(b)
                    graph[b].add(a)
        start, goal = chain[0], chain[-1]
        first = {chain[1], *self.sector(start, chain[1], True), *self.sector(start, chain[1], False)}
        last = {chain[-2], *self.sector(goal, chain[-2], True), *self.sector(goal, chain[-2], False)}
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
                if z == start or (z != goal and self.wdeg[z] != 0 and z not in inside):
                    continue
                if (v == start and z not in first) or (z == goal and v not in last):
                    continue
                nd = d + self.length(v, z)
                if nd < best.get(z, math.inf):
                    best[z], back[z] = nd, v
                    heapq.heappush(heap, (nd, z))
        return None, 0.0

    def reembed(self):
        """N3: every chain that holds a touched wall, has no held wall and is not on the mesh's border is
        replaced by the shortest path between its two anchors through its two cells; the triangles between
        the old and the new path change cell. Passes are repeated until nothing changes."""
        by = collections.defaultdict(set)
        for i, c in enumerate(self.label):
            by[c].add(i)
        for _ in range(5):
            changed = 0
            for chain in self.chains():
                walls = [frozenset(e) for e in zip(chain[:-1], chain[1:])]
                if not any(e in self.touched for e in walls):
                    continue
                self.touched.difference_update(walls)
                if len(chain) < 3 or chain[0] == chain[-1] or any(self.wall[e][1] for e in walls):
                    continue
                i, j = self.directed.get((chain[0], chain[1])), self.directed.get((chain[1], chain[0]))
                if i is None or j is None:
                    continue
                left, right = self.label[i], self.label[j]
                if left is None or right is None:
                    continue
                slit = left == right
                if slit and self.wdeg[chain[0]] != 1 and self.wdeg[chain[-1]] != 1:
                    self.count["chains with one cell on both sides and no free end, left alone (N3)"] += 1
                    continue
                region = by[left] | by[right]
                path, length = self.shortest(region, chain)
                old = sum(self.length(*tuple(e)) for e in walls)
                if path is None or path == chain or length >= old * (1 - 1e-9):
                    continue
                new = [frozenset(e) for e in zip(path[:-1], path[1:])]
                kind = self.wall[walls[0]][0]
                seeds = {}
                for cell in (left, right):
                    for t in sorted(by[cell]):
                        tri = self.tris[t]
                        if any(e in self.wall and e not in walls
                               for e in (frozenset((tri[k], tri[(k + 1) % 3])) for k in range(3))):
                            seeds[cell] = t
                            break
                for e in walls:
                    if e not in new:
                        self.remove_wall(e)
                for e in new:
                    if e not in self.wall:
                        self.add_wall(tuple(e), kind, False)
                if slit:
                    part = other = self.component(next(iter(region)))
                    fine = part == region
                else:
                    fine = len(seeds) == 2
                    if fine:
                        part, other = self.component(seeds[left]), self.component(seeds[right])
                        fine = not (part & other) and part | other == region
                if not fine:
                    for e in new:
                        if e not in walls:
                            self.remove_wall(e)
                    for e in walls:
                        if e not in self.wall:
                            self.add_wall(tuple(e), kind, False)
                    self.count["chains that could not be laid as a shortest path (N3)"] += 1
                    continue
                moved = 0
                for cell, group in ((left, part), (right, other)):
                    for t in group:
                        if self.label[t] != cell:
                            by[self.label[t]].discard(t)
                            by[cell].add(t)
                            self.label[t] = cell
                            moved += 1
                for v in set(chain[1:-1]) - set(path):      # places and pins of vertices that left the chain
                    self.off.pop((v, kind), None)
                    if v not in self.critical:
                        self.lat.pop(v, None)
                self.count["chains laid again as a shortest path (N3)"] += 1
                self.count["  of them with one cell on both sides and a free end"] += slit
                self.count["triangles that changed cell with a chain (N3)"] += moved
                changed += 1
            if not changed:
                break

    def settle(self):
        """Operator 1 until no stretch of length zero is left between two nodes, the runs N2 absorbs, then N3."""
        for _ in range(len(self.wall) + 1):
            stretch = self.zero_stretch()
            if stretch is not None:
                self.contract(stretch)
            elif not self.absorb():
                break
        else:
            raise Stuck("zero stretches that do not end")
        self.reembed()

    # ---- the whole step

    def across(self, c, side):
        """The cells behind the walls of a strip's side."""
        out = set()
        for p, q in zip(side.v[:-1], side.v[1:]):
            for i in (self.directed.get((p, q)), self.directed.get((q, p))):
                if i is not None and self.label[i] != c:
                    out.add(self.label[i])
        return out

    def handle(self, c, waiting=()):
        """One zero strip and the contraction of its cuts. Addendum 13, V1 (receiver first): every zero strip
        not yet handled that lies across both of its sides is handled before it, because a strip handed into
        a strip that surrounds it leaves that strip with a wall that has it on both sides. Rule H1b: not for
        a hairpin strip, which must be read before the strips inside its bend are handed to it."""
        if c in self.handled:
            return
        mine = self.members(c)
        if mine and c not in self.hair:
            a, d, _ = self.read_strip(c, mine)
            for r in sorted(self.across(c, a) & self.across(c, d)):
                if r in self.handled or 0 not in self.size[r] or self.size[r] == (0, 0):
                    continue
                if r in waiting:
                    self.count["zero strips across both sides that were already waited for (V1)"] += 1
                    continue
                self.count["zero strips handled before a strip they lie across both sides of (V1)"] += 1
                self.handle(r, waiting + (c,))
        self.handled.add(c)
        self.strip(c)
        self.settle()

    def hairpins(self, strips):
        """Rule H1: the zero strips two of whose units lie on the same two layout points. Read from the
        layout alone (the strip's line as N4 takes it), so it does not depend on what was handled."""
        out = set()
        for c in strips:
            w, h = self.size[c]
            line = [self.find(p) for p in (self.sides[c][1] if w == 0 else self.sides[c][0])]
            units = [frozenset(u) for u in zip(line[:-1], line[1:])]
            if len(set(units)) < len(units):
                out.add(c)
        return frozenset(out)

    def strip_order(self):
        """Addendum 14, V2: the strips by index, reversed, or shuffled with the attempt's number as seed."""
        strips = [c for c in range(len(self.cells)) if 0 in self.size[c] and self.size[c] != (0, 0)]
        if self.attempt == 1:
            strips.reverse()
        elif self.attempt > 1:
            random.Random(self.attempt).shuffle(strips)
        return strips

    def hairpins_first(self, strips):
        """Rule H1a: the hairpin strips first; they keep their order among themselves, and so do the others.
        Applied to whatever order is given (fix round 1 of H1: it was inside strip_order, which the restart
        control replaces). The counter is written only where there is a hairpin strip."""
        self.hair = self.hairpins(strips) if self.hairpin_first else frozenset()
        if self.hair:
            self.count["hairpin strips (H1)"] = len(self.hair)
        return [c for c in strips if c in self.hair] + [c for c in strips if c not in self.hair]

    def run(self):
        """Returns None, or the reason the solve is stuck. Addendum 14, V2: when an order of the strips is
        stuck, step Z starts again from the state the constructor built, with the next order."""
        self.stuck_in = []
        for attempt in range(self.first_order, self.first_order + self.orders):
            if self.stuck_in:
                self.start()
            self.attempt = attempt
            reason = self.run_once()
            if reason is None:
                break
            self.stuck_in.append(reason)
        if self.stuck_in:
            self.count["orders of the strips that were stuck before the result (V2)"] = len(self.stuck_in)
        return reason

    def run_once(self):
        """Returns None, or the reason this order is stuck. Addendum 12, N1: cells of size zero both ways,
        then the zero stretches, then the strips (receivers first: addendum 13, V1), each followed by the
        contraction of its cuts."""
        try:
            for c in range(len(self.cells)):
                if self.size[c] == (0, 0):
                    self.strip(c)
            self.settle()
            self.handled = set()
            for c in self.hairpins_first(self.strip_order()):
                self.handle(c)
            if self.reembed_all:
                self.touched = set(self.wall)
                self.reembed()
            self.count["walls of length zero left that are not held (Z4)"] += sum(
                1 for e, w in self.wall.items() if self.is_zero(e) and not w[1])
            return None
        except Stuck as reason:
            return str(reason)

    # ---- Q7 and line Z1

    def fit(self, perimeter, classes, corners):
        """Whole-number places on the rectangle's border for a cell's nodes, in their order."""
        n = len(perimeter)
        for first in range(n):
            if perimeter[first] != classes[0]:
                continue
            places, at, good = [first], first, True
            for k in classes[1:]:
                at = next((q for q in range(at + 1, first + n) if perimeter[q % n] == k), None)
                if at is None:
                    good = False
                    break
                places.append(at)
            if good and corners <= {q % n for q in places}:
                return [q % n for q in places]
        return None

    def read(self):
        """Q7: every positive cell's border with its nodes at whole-number places. Returns the
        reading (cell -> border edges, positions of its nodes in it, their places, W, H) and the
        failures of line Z1."""
        bad, out, nodes = collections.Counter(), {}, self.nodes()
        by = collections.defaultdict(list)
        for i, c in enumerate(self.label):
            by[c].append(i)
        for c, (w, h) in enumerate(self.size):
            mine = by.get(c, [])
            if w == 0 or h == 0:
                bad["zero cells that still have triangles"] += bool(mine)
                continue
            if not mine:
                bad["positive cells without a triangle"] += 1
                continue
            region = self.component(mine[0])
            if len(region) != len(mine):
                bad["cells in several parts"] += 1
                continue
            cyc, halves = self.cycle(mine)
            corner = Union()
            inner = 0
            for i in mine:
                t = self.tris[i]
                for k in range(3):
                    p, q = t[k], t[(k + 1) % 3]
                    if frozenset((p, q)) not in self.wall:
                        j = self.directed[(q, p)]
                        inner += 1
                        corner.join((i, p), (j, p))
                        corner.join((i, q), (j, q))
            vertices = len({corner.find((i, v)) for i in mine for v in self.tris[i]})
            if len(cyc) != halves or vertices - (inner // 2 + halves) + len(mine) != 1:
                bad["cells that are no disc"] += 1
                continue
            at = [n for n, (p, _) in enumerate(cyc) if p in nodes]
            if not at or any(cyc[n][0] not in self.lat for n in at):
                bad["cells with a node that has no pin"] += 1
                continue
            sides = self.sides[c]
            perimeter = [self.find(p) for s in sides for p in s[:-1]]
            places = self.fit(perimeter, [self.lat[cyc[n][0]] for n in at], {0, w, w + h, 2 * w + h})
            if places is None:
                bad["cells whose nodes do not fit their rectangle"] += 1
                continue
            out[c] = (cyc, at, places, w, h)
        bad["triangles in no cell"] += len(by.get(None, []))
        area = self.area()
        bad["area changed"] += abs(area - self.area_before) > 1e-9 * self.area_before
        bad["held walls removed"] += self.count["held walls removed"]
        bad["held walls' length changed"] += abs(self.held_length() - self.held_before) > 1e-9 * max(self.held_before, 1e-300)
        bad["critical nodes that are no node now"] += sum(v not in nodes for v in self.critical)
        return out, +bad


# ---- line Z2 (strict form, addendum 8): the reading against the layout of the certificate

def certificate_gluing(dump, x):
    """The gluing of the first reviewer's certificate, tools/bench/review/2026-12-02-part-c/quadcert.py
    (its lines 20 to 57, copied without change of meaning so that its union-find can be asked): every
    cell W x H unit squares, lattice points and unit segments on cell sides glued through the T-mesh
    edges they lie on. Returns find, point(cell, place), segment(cell, place), the border segments."""
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "review", "2026-12-02-part-c"))
    import mycheck
    edges, cells = dump["edges"], dump["cells"]
    uf = mycheck.UF()

    def ev(e, t):
        if t == 0:
            return ("n", edges[e][0])
        if t == x[e]:
            return ("n", edges[e][1])
        return ("e", e, t)

    for e, edge in enumerate(edges):
        if x[e] == 0:
            uf.union(("n", edge[0]), ("n", edge[1]))
    occ_count = collections.Counter()
    size = []
    for c, cell in enumerate(cells):
        W = sum(x[e] for e in cell[0][0])
        H = sum(x[e] for e in cell[1][0])
        size.append((W, H))

        def pt(side, q):
            return [("c", c, q, 0), ("c", c, W, q), ("c", c, W - q, H), ("c", c, 0, H - q)][side]

        def seg(side, q):
            return [("h", c, q, 0), ("v", c, W, q), ("h", c, W - q - 1, H), ("v", c, 0, H - q - 1)][side]

        for side in range(4):
            at = 0
            for e, j in zip(*cell[side]):
                occ_count[e] += 1
                forward = edges[e][0] == j
                for k in range(x[e] + 1):
                    uf.union(pt(side, at + k), ev(e, k if forward else x[e] - k))
                for k in range(x[e]):
                    uf.union(seg(side, at + k), ("s", e, k if forward else x[e] - k - 1))
                at += x[e]
    border = {uf.find(("s", e, t)) for e in range(len(edges)) if occ_count[e] == 1 for t in range(x[e])}

    def where(c, place):
        W, H = size[c]
        place %= 2 * (W + H)
        for side, length in enumerate((W, H, W, H)):
            if place < length:
                return side, place
            place -= length

    def point(c, place):
        W, H = size[c]
        side, q = where(c, place)
        return uf.find([("c", c, q, 0), ("c", c, W, q), ("c", c, W - q, H), ("c", c, 0, H - q)][side])

    def segment(c, place):
        W, H = size[c]
        side, q = where(c, place)
        return uf.find([("h", c, q, 0), ("v", c, W, q), ("h", c, W - q - 1, H), ("v", c, 0, H - q - 1)][side])

    return uf.find, point, segment, border


def z2(zero, dump, reading):
    """Line Z2 as addendum 8 defines it ("there must be one assignment"), addendum 11, S2. The
    reading's places are tested first. If they fail, cells whose places can be turned with their
    corners staying on nodes are turned one at a time, a turn being kept if fewer things fail. What
    passes satisfies Z2 in full; `reading` is changed in place to the places that were tested last."""
    bad = z2_places(zero, dump, reading)
    if not bad:
        return bad
    options = {}
    for c, (cyc, at, places, w, h) in reading.items():
        around = 2 * (w + h)
        turns = [w + h] + ([w, w + h + w] if w == h else [])
        options[c] = [s for s in turns if {(q + s) % around for q in (0, w, w + h, 2 * w + h)} <= {(p + s) % around for p in places}]
    improved = True
    while bad and improved:
        improved = False
        for c in sorted(options):
            for s in options[c]:
                cyc, at, places, w, h = reading[c]
                before = reading[c]
                reading[c] = (cyc, at, [(p + s) % (2 * (w + h)) for p in places], w, h)
                trial = z2_places(zero, dump, reading)
                if sum(trial.values()) < sum(bad.values()):
                    bad, improved = trial, True
                    zero.count["cells whose places were turned for Z2 (S2)"] += 1
                    break
                reading[c] = before
            if not bad:
                break
    return bad


def z2_places(zero, dump, reading):
    """Z2 for one assignment of places: (a) every cell's border is its rectangle's, corner for corner; (b) every stretch
    between two nodes lies, on each of its sides, on the units the layout glues to the units on
    its other side, unit for unit and in the opposite direction; (c) every critical node is at its
    own vertex and place. The places tested are those of the reading (they are also the places
    step T uses); the layout is the certificate's."""
    find, point, segment, border = certificate_gluing(dump, zero.x)
    bad = collections.Counter()
    side_of, node_places = {}, collections.defaultdict(list)
    for c, (cyc, at, places, w, h) in reading.items():
        n, around = len(at), 2 * (w + h)
        steps = [(places[(k + 1) % n] - places[k]) % around or around for k in range(n)]
        if sum(steps) != around or not {0, w, w + h, 2 * w + h} <= set(places):
            bad["cells whose border is not their rectangle's"] += 1
        for k in range(n):
            node_places[cyc[at[k]][0]].append((c, places[k]))
            i = at[k]
            while True:
                side_of[cyc[i]] = (c, places[k], steps[k])
                i = (i + 1) % len(cyc)
                if i == at[(k + 1) % n]:
                    break
    seen = set()
    for e in zero.wall:
        p, q = tuple(e)
        one, two = side_of.get((p, q)), side_of.get((q, p))
        if one is None and two is None:
            bad["walls on no cell that was read"] += 1
            continue
        if (one, two) in seen or (two, one) in seen:
            continue
        seen.add((one, two))
        if one is None or two is None:
            c, i, n = one or two
            if (p, q) in zero.directed and (q, p) in zero.directed:
                bad["stretches with a cell that was not read on one side"] += 1
            elif any(segment(c, i + u) not in border for u in range(n)):
                bad["stretches on the mesh's border that are not on the layout's"] += 1
            continue
        (c1, i, n1), (c2, j, n2) = one, two
        if n1 != n2:
            bad["stretches of different length on their two sides"] += 1
        elif any(segment(c1, i + u) != segment(c2, j + n1 - 1 - u) for u in range(n1)) \
                or point(c1, i) != point(c2, j + n1) or point(c1, i + n1) != point(c2, j):
            bad["stretches not glued as the layout glues them"] += 1
    for v, n in zero.critical.items():
        if zero.node_vertex[n] != v or v not in node_places:
            bad["critical nodes not at their vertex"] += 1
        elif any(point(c, place) != find(("n", n)) for c, place in node_places[v]):
            bad["critical nodes not at their place"] += 1
    for v, where in node_places.items():
        if len({point(c, place) for c, place in where}) != 1:
            bad["nodes at different layout points in different cells"] += 1
    return +bad


class ZeroMaps(C.CellMaps):
    exact_nodes = True      # addendum 14, R7a; False only for the control of line T2

    """Step T after step Z: every positive cell, as step Z left it, mapped onto its rectangle. The border
    is placed from the reading (the nodes at their whole-number places, the vertices between two nodes in
    proportion to their distance along the stretch); the inside is tmesh_cellmap's (P4, Tutte)."""

    def __init__(self, zero, unit):
        self.g, self.pos, self.tris, self.tuv = {"unit": unit}, zero.pos, zero.tris, zero.tuv
        self.count, self.smallest, self.out, self.repaired = collections.Counter(), math.inf, [], []
        self.directed = {}
        corner, part = Union(), Union()
        for i, t in enumerate(self.tris):
            for k in range(3):
                self.directed[(t[k], t[(k + 1) % 3])] = (i, k)
        for (a, b), (i, k) in self.directed.items():
            if frozenset((a, b)) not in zero.wall:
                j, kj = self.directed[(b, a)]
                part.join(i, j)
                corner.join(3 * i + k, 3 * j + (kj + 1) % 3)
                corner.join(3 * i + (k + 1) % 3, 3 * j + kj)
        self.find, self.cfind = corner.find, part.find
        self.members = collections.defaultdict(list)
        for i in range(len(self.tris)):
            self.members[part.find(i)].append(i)

    def run(self, reading):
        for cell, (cyc, at, places, w, h) in sorted(reading.items()):
            n, around = len(at), 2 * (w + h)
            fixed, on_side, nodes = {}, collections.defaultdict(set), []
            for k in range(n):
                edges, i = [], at[k]
                while True:
                    edges.append(cyc[i])
                    i = (i + 1) % len(cyc)
                    if i == at[(k + 1) % n]:
                        break
                units = (places[(k + 1) % n] - places[k]) % around or around
                side, start = 0, places[k]
                for length in (w, h, w, h):
                    if start < length:
                        break
                    start -= length
                    side += 1
                steps3 = [E.norm(E.v3(self.pos[a], self.pos[b])) for a, b in edges]
                if min(steps3) <= 0.0:
                    self.count["border chains with a step of length 0 (spaced evenly)"] += 1
                    steps3 = [1.0] * len(edges)
                whole, done = sum(steps3), 0.0
                for at_edge, ((a, b), step) in enumerate(zip(edges, steps3)):
                    i, c = self.directed[(a, b)]
                    s0 = start + units * done / whole
                    done += step
                    s1 = start + units * done / whole
                    if self.exact_nodes and at_edge == len(edges) - 1:
                        s1 = float(start + units)       # addendum 14, R7a: the node, from its whole numbers
                    if not s1 > s0:
                        self.count["border steps that do not go forward (T2)"] += 1
                    if at_edge == 0:
                        nodes.append((self.find(3 * i + c), side, start))
                    if at_edge == len(edges) - 1:
                        nodes.append((self.find(3 * i + (c + 1) % 3), side, start + units))
                    for corner, s in ((3 * i + c, s0), (3 * i + (c + 1) % 3, s1)):
                        key = self.find(corner)
                        p = [(s, 0.0), (float(w), s), (w - s, float(h)), (0.0, h - s)][side]
                        if key in fixed and (abs(fixed[key][0] - p[0]) > 1e-9 or abs(fixed[key][1] - p[1]) > 1e-9):
                            self.count["border vertices placed twice differently"] += 1
                        fixed[key] = p
                        on_side[key].add(side)
            # Line T2: every node exactly at its whole-number place, from either stretch that ends at it.
            for key, side, s in nodes:
                if fixed[key] != [(float(s), 0.0), (float(w), float(s)), (float(w - s), float(h)), (0.0, float(h - s))][side]:
                    self.count["border nodes off their whole-number place (T2)"] += 1
            component = self.cfind(self.directed[cyc[0]][0])
            self.finish(cell, component, fixed, on_side, float(w), float(h))
        return self


def options(thing, argv):
    """The switches of the tools, set on a Zero or a ZeroMaps."""
    if isinstance(thing, Zero):
        thing.reembed_all = "--reembed" in argv                                  # comparison arm of addendum 12
        if "--first-order" in argv:                                              # stress arm of addendum 14 (V2)
            thing.first_order = int(argv[argv.index("--first-order") + 1])
        if "--orders" in argv:
            thing.orders = int(argv[argv.index("--orders") + 1])
        thing.hairpin_first = "--no-hairpin-first" not in argv                   # the control of rule H1
        thing.pair_ends = "--no-pair-ends" not in argv                           # the control of rule R2-1
        thing.side_touch = "--no-side-touch" not in argv                         # the control of rule R2-2
    else:
        if "--floor" in argv:                                                    # stress arm of addenda 13 and 14
            thing.floor = float(argv[argv.index("--floor") + 1])
        thing.repair = "--no-repair" not in argv
        thing.exact_nodes = "--inexact-nodes" not in argv                        # the control of line T2
    return thing


def t2(maps):
    """Line T2 of addendum 14: what a ZeroMaps counted against it."""
    return {k: v for k, v in maps.count.items() if "(T2)" in k and v}


def embeddings(g, arm):
    mesh = E.Split(g).build()
    if arm == "split":
        return mesh.pos, mesh.tris, mesh.tuv, mesh.arc_of, mesh.node_vertex
    tris, parent, arc_of, node_vertex, left, refusals, largest = E.snap(mesh, reach=0.10 if arm == "mix10" else None)
    return mesh.pos, tris, E.snap.tuv, arc_of, node_vertex


def main(argv):
    run_dir, set_name = argv[1], argv[2]
    arm = argv[argv.index("--arm") + 1] if "--arm" in argv else "split"
    limit = int(argv[argv.index("--limit") + 1]) if "--limit" in argv else None
    only = argv[argv.index("--only") + 1] if "--only" in argv else None
    total, stuck, z1_bad, z2_bad = collections.Counter(), collections.Counter(), collections.Counter(), collections.Counter()
    solves = with_zero = z1_good = z2_good = z2_tested = t1_good = t1_tested = z4_good = t2_good = t2_tested = 0
    mapped, smallest = collections.Counter(), math.inf
    for name, index, record in E.records(run_dir, set_name):
        if not record.get("tq_dump") or (limit is not None and solves >= limit) or (only and only not in f"{name}#{index}"):
            continue
        g, dump = E.parse(record["tgeom"]), json.loads(record["tq_dump"])
        solves += 1
        zero = Zero(g, *embeddings(g, arm), dump)
        options(zero, argv)
        before = len(zero.tris)
        with_zero += any(0 in s for s in zero.size)
        reason = zero.run()
        zero.count["triangles added"] += len(zero.tris) - before
        total.update(zero.count)
        line = f"{name}#{index} {arm}: "
        if reason:
            stuck[reason] += 1
            line += f"STUCK ({reason})"
        else:
            reading, bad1 = zero.read()
            whole = len(reading) == sum(0 not in s for s in zero.size)     # every positive cell was read
            bad2 = z2(zero, dump, reading) if whole else collections.Counter()
            z1_bad.update(bad1)
            z2_bad.update(bad2)
            z1_good += not bad1
            z2_tested += whole
            z2_good += whole and not bad2
            z4 = zero.count["walls of length zero left that are not held (Z4)"]
            z4_good += z4 == 0
            line += f"Z1 {'holds' if not bad1 else dict(bad1)}; Z2 {('holds' if not bad2 else dict(bad2)) if whole else 'not tested'}"
            line += f"; Z4 {'holds' if z4 == 0 else 'FAILS (%d)' % z4}"
            if "--map" in argv and whole:
                maps = options(ZeroMaps(zero, g["unit"]), argv)
                maps.run(reading)
                t2_tested += 1
                t2_good += not t2(maps)
                line += f"; T2 {'holds' if not t2(maps) else t2(maps)}"
                for cell, own, kept, after in maps.repaired:
                    line += f"; cell {cell} repaired: own floor {own:.3g}, limit kept {kept:g}, highest after {after:.3g}"
                mapped.update(maps.count)
                wanted = record.get("tq_implied_quads")
                same = wanted is None or int(round(wanted)) == maps.count["quads"]
                # addendum 10, R10: the three counters the review named are part of the verdict
                good = maps.count["triangles not positive"] == 0 and maps.count["cells mapped"] == len(reading) and same \
                    and not maps.count["cells where P4 did not end"] and not maps.count["border vertices placed twice differently"] \
                    and not maps.count["border chains with a step of length 0"]
                t1_good += good
                t1_tested += 1
                smallest = min(smallest, maps.smallest)
                mapped["solves whose quads differ from the quantizer's"] += not same
                line += f"; T1 {'holds' if good else 'FAILS'} {dict(maps.count)} smallest area {maps.smallest:.3g}"
        if "--runs" in argv:
            print(line + f" {dict(zero.count)}", flush=True)
    print(f"\n{run_dir}/{set_name}, arm {arm}: {solves} quantized solves, {with_zero} with a zero cell")
    print(f"  stuck: {sum(stuck.values())} {dict(stuck)}")
    print(f"  Z1 holds on {z1_good} of {solves}; failures by clause {dict(z1_bad)}")
    print(f"  Z2 holds on {z2_good} of {solves} (tested on {z2_tested}: those where every positive cell could be read); failures by clause {dict(z2_bad)}")
    print(f"  Z4 holds on {z4_good} of {solves} (no wall of length zero left that is not held)")
    print(f"  {dict(total)}")
    if "--map" in argv:
        print(f"  T1 (final numbers) holds on {t1_good} of {solves} (mapped: {t1_tested}); smallest area {smallest:.3g} cells")
        print(f"  T2 (nodes at their whole numbers, places go forward) holds on {t2_good} of {solves} (mapped: {t2_tested})")
        print(f"    {dict(mapped)}")


if __name__ == "__main__":
    main(sys.argv)
