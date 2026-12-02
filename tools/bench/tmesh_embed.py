#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Quadami contributors
"""Step E of part D, as a reference in Python (research, TODO 5.7).

    tmesh_embed.py RUN_DIR SET [--runs] [--limit N]

Reads the tracer's partition (`tgeom` in stages.jsonl, written with --experiment=tmesh_geometry=1) and
puts every T-mesh arc onto mesh edges, two ways:

  split  every triangle is cut where the paths cross it; the pieces of a triangle (convex, flat) are
         triangulated and improved by flips towards the Delaunay rule. The arcs lie where traced.
  snap   the split mesh, with inserted vertices taken away again by collapsing each along the mesh edge
         (or into a corner of the face) it was inserted on, while that is legal: link condition, no
         triangle turned over or flat, no two arcs or nodes brought together. Smallest move first.

Line E1 of docs/sessions/2026-12-02-plan-part-d-realization.md is checked for both: every arc a path of
mesh edges between its nodes, arcs meeting only at nodes, every face in exactly one cell, the cells
being the tracer's (same border arcs) and discs, areas adding up. Combinatorial steps use exact
fractions; positions, angles and areas on the surface are floating point.
"""
import collections
import functools
import glob
import json
import math
import sys
from fractions import Fraction as Fr


def parse(text):
    tok = text.split()
    at = [0]

    def word():
        at[0] += 1
        return tok[at[0] - 1]

    def ints(n):
        at[0] += n
        return [int(t) for t in tok[at[0] - n:at[0]]]

    g = {}
    assert word() == "unit"
    g["unit"] = float(word())
    assert word() == "V"
    n = int(word())
    g["pos"] = [tuple(float(word()) for _ in range(3)) for _ in range(n)]
    assert word() == "F"
    n = int(word())
    g["faces"], g["uv"] = [], []
    for _ in range(n):
        row = ints(9)
        g["faces"].append(tuple(row[:3]))
        g["uv"].append(((row[3], row[4]), (row[5], row[6]), (row[7], row[8])))
    assert word() == "N"
    g["nodes"] = [tuple(ints(5)) for _ in range(int(word()))]
    assert word() == "A"
    g["arcs"] = [tuple(ints(4)) for _ in range(int(word()))]
    assert word() == "T"
    g["traces"] = []
    for _ in range(int(word())):
        vertex, count = ints(2)
        g["traces"].append((vertex, [tuple(ints(3)) for _ in range(count)]))
    assert word() == "S"
    g["segments"] = [tuple(ints(6)) for _ in range(int(word()))]
    assert word() == "G"
    g["flagged"] = [tuple(ints(3)) for _ in range(int(word()))]
    assert word() == "C"
    g["cells"] = []
    for _ in range(int(word())):
        count = int(word())
        g["cells"].append([tuple(ints(3)) for _ in range(count)])
    assert word() == "end"
    return g


def cross(a, b):
    return a[0] * b[1] - a[1] * b[0]


def sub(a, b):
    return (a[0] - b[0], a[1] - b[1])


def angle_key(d):
    """Sorts directions counter-clockwise from the positive x axis, exactly."""
    x, y = d
    return 0 if (y > 0 or (y == 0 and x > 0)) else 1


def ccw_compare(a, b):
    ka, kb = angle_key(a), angle_key(b)
    if ka != kb:
        return -1 if ka < kb else 1
    c = cross(a, b)
    return -1 if c > 0 else (1 if c < 0 else 0)


def v3(a, b):
    return (b[0] - a[0], b[1] - a[1], b[2] - a[2])


def norm(a):
    return math.sqrt(a[0] * a[0] + a[1] * a[1] + a[2] * a[2])


def area3(p, q, r):
    a, b = v3(p, q), v3(p, r)
    return 0.5 * norm((a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]))


def min_angle(p, q, r):
    """Smallest angle of the triangle in degrees (0 for a flat one)."""
    best = 180.0
    for a, b, c in ((p, q, r), (q, r, p), (r, p, q)):
        u, w = v3(a, b), v3(a, c)
        nu, nw = norm(u), norm(w)
        if nu == 0.0 or nw == 0.0:
            return 0.0
        cosine = max(-1.0, min(1.0, (u[0] * w[0] + u[1] * w[1] + u[2] * w[2]) / (nu * nw)))
        best = min(best, math.degrees(math.acos(cosine)))
    return best


class Split:
    """The split arm. After build(): pos, tris [(a, b, c)], parent, tuv [3 exact uv], arc_of {edge: arc},
    inserted {vertex: host}, node_vertex."""

    def __init__(self, g):
        self.g = g
        self.pos = list(g["pos"])
        self.original = len(self.pos)
        self.inserted = {}
        self.key_vertex = {}
        self.arc_of = {}
        self.problems = collections.Counter()
        faces = g["faces"]
        self.half = {}
        for f, (a, b, c) in enumerate(faces):
            for l, (u, w) in enumerate(((a, b), (b, c), (c, a))):
                self.half[(u, w)] = 3 * f + l
        self.edge_points = collections.defaultdict(dict)  # canonical half-edge -> {fraction: vertex}

    def canonical(self, c):
        f, l = divmod(c, 3)
        face = self.g["faces"][f]
        u, w = face[l], face[(l + 1) % 3]
        oc = self.half.get((w, u))
        if oc is None or c < oc:
            return c, False
        return oc, True

    def locate(self, f, p):
        """Vertex for the exact point p of face f's chart: a corner, a point of an edge, or inside."""
        face, uv = self.g["faces"][f], self.g["uv"][f]
        for l in range(3):
            if p[0] == uv[l][0] and p[1] == uv[l][1]:
                return face[l]
        for l in range(3):
            a, b = uv[l], uv[(l + 1) % 3]
            e = sub(b, a)
            if cross(e, sub(p, a)) == 0:
                s = Fr((p[0] - a[0]) * e[0] + (p[1] - a[1]) * e[1], e[0] * e[0] + e[1] * e[1])
                c, flipped = self.canonical(3 * f + l)
                if flipped:
                    s = 1 - s
                return self.edge_vertex(c, s)
        key = ("f", f, p[0], p[1])
        if key not in self.key_vertex:
            a, b, c = uv
            whole = cross(sub(b, a), sub(c, a))
            wb = float(Fr(cross(sub(p, a), sub(c, a)), whole))
            wc = float(Fr(cross(sub(b, a), sub(p, a)), whole))
            pa, pb, pc = (self.pos[v] for v in face)
            self.pos.append(tuple(pa[i] * (1 - wb - wc) + pb[i] * wb + pc[i] * wc for i in range(3)))
            self.key_vertex[key] = len(self.pos) - 1
            self.inserted[len(self.pos) - 1] = ("f", f)
        return self.key_vertex[key]

    def edge_vertex(self, c, s):
        points = self.edge_points[c]
        if s not in points:
            f, l = divmod(c, 3)
            face = self.g["faces"][f]
            u, w = face[l], face[(l + 1) % 3]
            t = float(s)
            self.pos.append(tuple(self.pos[u][i] * (1 - t) + self.pos[w][i] * t for i in range(3)))
            points[s] = len(self.pos) - 1
            self.inserted[len(self.pos) - 1] = ("e", u, w)
        return points[s]

    def build(self):
        g = self.g
        faces, uvs = g["faces"], g["uv"]
        # Where the nodes are.
        self.node_vertex = {}
        for n, (kind, critical, a, b, c) in enumerate(g["nodes"]):
            if a < 0:
                continue
            if kind == 0:
                self.node_vertex[n] = a
            elif kind == 1:
                self.node_vertex[n] = self.locate(a, (Fr(b), Fr(c)))
            else:
                self.node_vertex[n] = self.edge_vertex(a, Fr(b, c))
        # The paths, face by face.
        constraints = collections.defaultdict(list)  # face -> [(vertex, vertex, arc)]
        point_uv = collections.defaultdict(dict)  # face -> {vertex: exact uv}
        for trace, f, sx, sy, dx, dy in g["segments"]:
            arcs = g["traces"][trace][1]
            if not arcs:
                continue
            end = Fr(arcs[-1][1], arcs[-1][2])
            lo, hi = Fr(0), end
            a, b, c = uvs[f]
            for p, q in ((a, b), (b, c), (c, a)):
                e = sub(q, p)
                alpha, beta = cross(e, (sx - p[0], sy - p[1])), cross(e, (dx, dy))
                if beta == 0:
                    if alpha < 0:
                        lo, hi = Fr(1), Fr(0)
                elif beta > 0:
                    lo = max(lo, Fr(-alpha, beta))
                else:
                    hi = min(hi, Fr(-alpha, beta))
            if hi <= lo:
                continue
            stops = [lo] + [Fr(n, d) for _, n, d in arcs if lo < Fr(n, d) < hi] + [hi]
            previous = None
            for i, t in enumerate(stops):
                p = (sx + t * dx, sy + t * dy)
                vertex = self.locate(f, p)
                point_uv[f][vertex] = p
                if previous is not None and previous != vertex:
                    middle = (stops[i - 1] + t) / 2
                    arc = next(a for a, n, d in arcs if middle < Fr(n, d))
                    constraints[f].append((previous, vertex, arc))
                    self.arc_of[frozenset((previous, vertex))] = arc
                previous = vertex
        # Flagged mesh edges are arcs themselves, cut where paths ran into them.
        flagged = {}
        for c, first, count in g["flagged"]:
            flagged[c] = (first, count)
        # The pieces.
        self.tris, self.parent, self.tuv = [], [], []
        for f, face in enumerate(faces):
            uv = uvs[f]
            chain = []
            for l in range(3):
                c, flipped = self.canonical(3 * f + l)
                points = sorted(self.edge_points.get(c, {}).items())
                if flipped:
                    points = [(1 - s, v) for s, v in reversed(points)]
                a, b = uv[l], uv[(l + 1) % 3]
                chain.append((face[l], (Fr(a[0]), Fr(a[1]))))
                for s, v in points:
                    chain.append((v, (a[0] + s * (b[0] - a[0]), a[1] + s * (b[1] - a[1]))))
                if c in flagged:
                    first, count = flagged[c]
                    ordered = [face[l]] + [v for _, v in points] + [face[(l + 1) % 3]]
                    if len(ordered) - 1 != count:
                        self.problems["flagged edge with other points than its nodes"] += 1
                    for i in range(len(ordered) - 1):
                        index = (count - 1 - i) if flipped else i
                        self.arc_of[frozenset((ordered[i], ordered[i + 1]))] = first + max(0, min(count - 1, index))
            if len(chain) == 3 and f not in constraints:
                self.tris.append(face)
                self.parent.append(f)
                self.tuv.append(tuple((Fr(p[0]), Fr(p[1])) for p in uv))
                continue
            where = dict(chain)
            where.update(point_uv.get(f, {}))
            edges = set()
            for i in range(len(chain)):
                edges.add(frozenset((chain[i][0], chain[(i + 1) % len(chain)][0])))
            for a, b, _ in constraints.get(f, ()):
                edges.add(frozenset((a, b)))
            for loop in self.loops(where, edges):
                for tri in self.triangulate(loop, where):
                    self.tris.append(tri)
                    self.parent.append(f)
                    self.tuv.append(tuple(where[v] for v in tri))
        return self

    def loops(self, where, edges):
        """The bounded faces of the planar graph, each as a list of vertices counter-clockwise."""
        around = collections.defaultdict(list)
        for e in edges:
            a, b = tuple(e)
            around[a].append(b)
            around[b].append(a)
        for v, others in around.items():
            others.sort(key=functools.cmp_to_key(lambda p, q: ccw_compare(sub(where[p], where[v]), sub(where[q], where[v]))))
        seen, out = set(), []
        for a in around:
            for b in around[a]:
                if (a, b) in seen:
                    continue
                loop, u, w = [], a, b
                while (u, w) not in seen:
                    seen.add((u, w))
                    loop.append(u)
                    others = around[w]
                    u, w = w, others[(others.index(u) - 1) % len(others)]
                area = sum(cross(where[loop[i]], where[loop[(i + 1) % len(loop)]]) for i in range(len(loop)))
                if area > 0:
                    if len(set(loop)) != len(loop):
                        self.problems["piece with a vertex twice"] += 1
                    out.append(loop)
        return out

    def triangulate(self, loop, where):
        """A convex polygon, possibly with vertices in line on its sides: ears with the best smallest
        angle that leave a polygon of positive area, then flips towards the Delaunay rule."""
        loop = list(loop)
        tris = []

        def area2(a, b, c):
            return cross(sub(where[b], where[a]), sub(where[c], where[a]))

        def polygon_area(vertices):
            return sum(cross(where[vertices[i]], where[vertices[(i + 1) % len(vertices)]]) for i in range(len(vertices)))

        while len(loop) > 3:
            best, choice = -1.0, None
            for i in range(len(loop)):
                a, b, c = loop[i - 1], loop[i], loop[(i + 1) % len(loop)]
                if area2(a, b, c) <= 0:
                    continue
                rest = loop[:i] + loop[i + 1:]
                if polygon_area(rest) <= 0:
                    continue
                quality = min_angle(self.pos[a], self.pos[b], self.pos[c])
                if quality > best:
                    best, choice = quality, i
            if choice is None:
                self.problems["piece that could not be triangulated"] += 1
                return tris
            tris.append((loop[choice - 1], loop[choice], loop[(choice + 1) % len(loop)]))
            del loop[choice]
        if area2(*loop) > 0:
            tris.append(tuple(loop))
        else:
            self.problems["piece that could not be triangulated"] += 1
        # Flips inside the piece.
        for _ in range(4 * len(tris) + 4):
            owner = collections.defaultdict(list)
            for i, (a, b, c) in enumerate(tris):
                for e in ((a, b), (b, c), (c, a)):
                    owner[frozenset(e)].append(i)
            flipped = False
            for e, pair in owner.items():
                if len(pair) != 2:
                    continue
                i, j = pair
                a, b = tuple(e)
                c = next(v for v in tris[i] if v not in e)
                d = next(v for v in tris[j] if v not in e)
                ti = tris[i]
                k = ti.index(c)
                if ti[(k + 1) % 3] != a:
                    a, b = b, a
                # tris[i] = (c, a, b), tris[j] = (d, b, a); the flip gives (c, a, d) and (c, d, b).
                if area2(c, a, d) <= 0 or area2(c, d, b) <= 0:
                    continue
                now = min(min_angle(self.pos[c], self.pos[a], self.pos[b]), min_angle(self.pos[d], self.pos[b], self.pos[a]))
                then = min(min_angle(self.pos[c], self.pos[a], self.pos[d]), min_angle(self.pos[c], self.pos[d], self.pos[b]))
                if then > now + 1e-9:
                    tris[i], tris[j] = (c, a, d), (c, d, b)
                    flipped = True
                    break
            if not flipped:
                break
        return tris


def snap(mesh, reach=None):
    """The snap arm, from a built Split: collapses inserted vertices back along their host edge or
    into a corner of their host face. Returns (tris, parent, arc_of, left, refusals, largest move)."""
    g = mesh.g
    pos = mesh.pos
    tris = {i: t for i, t in enumerate(mesh.tris)}
    parent = dict(enumerate(mesh.parent))
    tuv = {i: list(t) for i, t in enumerate(mesh.tuv)}
    arc_of = dict(mesh.arc_of)
    around = collections.defaultdict(set)
    for i, t in tris.items():
        for v in t:
            around[v].add(i)
    node_at = collections.defaultdict(list)
    for n, v in mesh.node_vertex.items():
        node_at[v].append(n)
    arc_edges = collections.defaultdict(set)
    for e in arc_of:
        for v in e:
            arc_edges[v].add(e)
    face_uv = [dict(zip(g["faces"][f], [(Fr(p[0]), Fr(p[1])) for p in g["uv"][f]])) for f in range(len(g["faces"]))]
    refusals = collections.Counter()
    largest = 0.0

    def neighbours(v):
        out = set()
        for i in around[v]:
            out.update(tris[i])
        out.discard(v)
        return out

    def legal(w, a):
        shared = around[w] & around[a]
        if not shared:
            return "not neighbours"
        opposite = set()
        for i in shared:
            opposite.update(v for v in tris[i] if v != w and v != a)
        if (neighbours(w) & neighbours(a)) != opposite:
            return "link condition"
        edge = frozenset((w, a))
        if node_at[w] and node_at[a]:
            return "two nodes"
        if arc_edges[a] and edge not in arc_of:
            return "target on another arc"
        if node_at[a] and edge not in arc_of:
            return "target is a node"
        for x in opposite:
            if frozenset((w, x)) in arc_of and frozenset((a, x)) in arc_of:
                return "two arc edges would merge"
        if edge in arc_of and len(arc_edges[w]) == 1:
            return "arc would end short"
        for i in around[w] - shared:
            f = parent[i]
            if a not in face_uv[f]:
                return "target not a corner of the face"
            corners = [face_uv[f][a] if v == w else tuv[i][k] for k, v in enumerate(tris[i])]
            if cross(sub(corners[1], corners[0]), sub(corners[2], corners[0])) <= 0:
                return "triangle turned over or flat"
        return None

    def collapse(w, a):
        shared = around[w] & around[a]
        for i in shared:
            for v in tris[i]:
                around[v].discard(i)
            del tris[i], parent[i], tuv[i]
        for i in list(around[w]):
            k = tris[i].index(w)
            t = list(tris[i])
            t[k] = a
            tris[i] = tuple(t)
            tuv[i][k] = face_uv[parent[i]][a]
            around[a].add(i)
        del around[w]
        for e in list(arc_edges[w]):
            arc = arc_of.pop(e)
            (x,) = e - {w}
            arc_edges[x].discard(e)
            if x != a:
                new = frozenset((a, x))
                arc_of[new] = arc
                arc_edges[a].add(new)
                arc_edges[x].add(new)
        del arc_edges[w]
        if node_at[w]:
            node_at[a].extend(node_at.pop(w))

    def targets(w):
        host = mesh.inserted[w]
        return host[1:] if host[0] == "e" else g["faces"][host[1]]

    def distance(w, a):
        return norm(v3(pos[w], pos[a]))

    def within(w, a):
        """The mixed arms: only targets within `reach` of the host edge's length (a face's mean edge)."""
        if reach is None:
            return True
        host = mesh.inserted[w]
        if host[0] == "e":
            scale = distance(host[1], host[2])
        else:
            f = g["faces"][host[1]]
            scale = (distance(f[0], f[1]) + distance(f[1], f[2]) + distance(f[2], f[0])) / 3
        return distance(w, a) <= reach * scale

    left = set(mesh.inserted)
    changed = True
    while changed:
        changed = False
        order = sorted(left, key=lambda w: min(distance(w, a) for a in targets(w)))
        for w in order:
            for a in sorted(targets(w), key=lambda a: distance(w, a)):
                if within(w, a) and legal(w, a) is None:
                    largest = max(largest, distance(w, a))
                    collapse(w, a)
                    left.discard(w)
                    changed = True
                    break
    for w in left:
        reasons = [legal(w, a) or "farther than the reach" for a in targets(w)]
        refusals[sorted(reasons)[0]] += 1
    node_vertex = {}
    for v, nodes in node_at.items():
        for n in nodes:
            node_vertex[n] = v
    ids = sorted(tris)
    snap.tuv = [tuple(tuv[i]) for i in ids]  # the triangles' corners in their parent face's chart, for tmesh_cellmap.py
    return [tris[i] for i in ids], [parent[i] for i in ids], arc_of, node_vertex, len(left), refusals, largest


def check(g, pos, tris, arc_of, node_vertex, parent=None):
    """Line E1 on an embedding. Returns a Counter of failures by clause and a dict of numbers."""
    bad = collections.Counter()
    # Every triangle faces the way its original face does (a review found this missing).
    if parent is not None:
        def normal(p, q, r):
            a, b = v3(p, q), v3(p, r)
            return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])
        for t, f in zip(tris, parent):
            n = normal(*(pos[v] for v in t))
            m = normal(*(g["pos"][v] for v in g["faces"][f]))
            if not n[0] * m[0] + n[1] * m[1] + n[2] * m[2] > 0.0:
                bad["triangle turned over or flat on the surface"] += 1
    # Arcs as paths between their nodes; arcs meet only at nodes.
    by_arc = collections.defaultdict(list)
    for e, arc in arc_of.items():
        by_arc[arc].append(e)
    forward = set()
    at_vertex = collections.defaultdict(set)
    vertex_nodes = collections.defaultdict(set)
    for n, v in node_vertex.items():
        vertex_nodes[v].add(n)
    for v, nodes in vertex_nodes.items():
        if len(nodes) > 1:
            bad["two nodes on one vertex"] += 1
    for arc, (n0, n1, critical, one_sided) in enumerate(g["arcs"]):
        edges = by_arc.get(arc, [])
        if not edges or n0 not in node_vertex or n1 not in node_vertex:
            bad["arc on no mesh edge"] += 1
            continue
        link = collections.defaultdict(list)
        for e in edges:
            a, b = tuple(e)
            link[a].append(b)
            link[b].append(a)
        start, end = node_vertex[n0], node_vertex[n1]
        degrees_fit = all(len(link[v]) == (1 if v in (start, end) and start != end else 2) for v in link)
        path, previous, here = [start], None, start
        for _ in range(len(edges)):
            onward = [v for v in link[here] if v != previous] or [v for v in link[here]]
            if not onward:
                break
            previous, here = here, onward[0]
            path.append(here)
        if not degrees_fit or here != end or len(path) != len(edges) + 1 or len(set(path[:-1])) != len(edges):
            bad["arc not a path between its nodes"] += 1
            continue
        for i in range(len(path) - 1):
            forward.add((arc, path[i], path[i + 1]))
        for v in path:
            at_vertex[v].add(arc)
        for v in path[1:-1]:
            if v in vertex_nodes:
                bad["arc through a node that is not its end"] += 1
    for v, arcs in at_vertex.items():
        if len(arcs) > 1 and v not in vertex_nodes:
            bad["arcs meeting off a node"] += 1
    # Cells: components across edges that are not arcs.
    owner = collections.defaultdict(list)
    for i, (a, b, c) in enumerate(tris):
        for k, e in enumerate(((a, b), (b, c), (c, a))):
            owner[frozenset(e)].append((i, k))
    for e, sides in owner.items():
        if len(sides) > 2:
            bad["edge with more than two faces"] += 1
    root = list(range(len(tris)))

    def find(x):
        while root[x] != x:
            root[x] = root[root[x]]
            x = root[x]
        return x

    corner_root = list(range(3 * len(tris)))

    def cfind(x):
        while corner_root[x] != x:
            corner_root[x] = corner_root[corner_root[x]]
            x = corner_root[x]
        return x

    for e, sides in owner.items():
        if len(sides) == 2 and e not in arc_of:
            (i, ki), (j, kj) = sides
            root[find(i)] = find(j)
            for v in e:
                corner_root[cfind(3 * i + tris[i].index(v))] = cfind(3 * j + tris[j].index(v))
        if len(sides) == 1 and e not in arc_of:
            bad["border edge that is no arc"] += 1
    members = collections.defaultdict(list)
    for i in range(len(tris)):
        members[find(i)].append(i)
    wanted, wanted_order = {}, {}
    for c, steps in enumerate(g["cells"]):
        wanted[frozenset((arc, direction) for arc, direction, _ in steps)] = c
        wanted_order[c] = [(arc, direction) for arc, direction, _ in steps]
    found = set()
    for cell, faces_in in members.items():
        border, edges, corners = set(), set(), set()
        for i in faces_in:
            t = tris[i]
            for k in range(3):
                corners.add(cfind(3 * i + k))
                a, b = t[k], t[(k + 1) % 3]
                e = frozenset((a, b))
                if e in arc_of:
                    arc = arc_of[e]
                    edges.add((i, k))
                    if (arc, a, b) in forward:
                        border.add((arc, 0))
                    elif (arc, b, a) in forward:
                        border.add((arc, 1))
                else:
                    edges.add(e)
        if len(corners) - len(edges) + len(faces_in) != 1:
            bad["cell that is no disc"] += 1
        if frozenset(border) in wanted:
            found.add(wanted[frozenset(border)])
            # The same arcs in the same cyclic order (a review found only the set was compared): the
            # border is walked from side to side through the corner classes.
            starts = {}
            for i in faces_in:
                t = tris[i]
                for k in range(3):
                    if frozenset((t[k], t[(k + 1) % 3])) in arc_of:
                        starts.setdefault(cfind(3 * i + k), []).append((i, k))
            sides = sum(len(v) for v in starts.values())
            if any(len(v) != 1 for v in starts.values()):
                bad["cell whose border is not one loop"] += 1
            else:
                i, k = next(iter(starts.values()))[0]
                walk = []
                for _ in range(sides):
                    t = tris[i]
                    a, b = t[k], t[(k + 1) % 3]
                    arc = arc_of[frozenset((a, b))]
                    step = (arc, 0 if (arc, a, b) in forward else 1)
                    if not walk or walk[-1] != step:
                        walk.append(step)
                    onward = starts.get(cfind(3 * i + (k + 1) % 3))
                    if not onward:
                        break
                    i, k = onward[0]
                if len(walk) > 1 and walk[0] == walk[-1]:
                    walk.pop()
                order = wanted_order[wanted[frozenset(border)]]
                if not any(walk == order[r:] + order[:r] for r in range(len(order))):
                    bad["cell with its border arcs in another order"] += 1
        else:
            bad["cell with other border arcs than the tracer's"] += 1
    if len(found) != len(g["cells"]):
        bad["tracer's cells not all found"] += len(g["cells"]) - len(found)
    area = sum(area3(pos[a], pos[b], pos[c]) for a, b, c in tris)
    before = sum(area3(g["pos"][a], g["pos"][b], g["pos"][c]) for a, b, c in g["faces"])
    if abs(area - before) > 1e-9 * before:
        bad["area differs"] += 1
    angles = [min_angle(pos[a], pos[b], pos[c]) for a, b, c in tris]
    areas = [area3(pos[a], pos[b], pos[c]) for a, b, c in tris]
    numbers = {"triangles": len(tris), "under_1_degree": sum(x < 1.0 for x in angles), "under_0.1_degree": sum(x < 0.1 for x in angles),
               "smallest_area_over_mean": min(areas) / (sum(areas) / len(areas)), "cells": len(members), "area_shift": abs(area - before) / before}
    return bad, numbers


def records(run_dir, set_name):
    for path in sorted(glob.glob(f"{run_dir}/{set_name}/*/*/u*/stages.jsonl")):
        name = "/".join(path.split("/")[-4:-1])
        for index, line in enumerate(open(path)):
            if '"tgeom"' not in line:
                continue
            yield name, index, json.loads(line)


def main(argv):
    run_dir, set_name = argv[1], argv[2]
    per_run = "--runs" in argv
    limit = int(argv[argv.index("--limit") + 1]) if "--limit" in argv else None
    total = {"split": collections.Counter(), "snap": collections.Counter()}
    failures = {"split": collections.Counter(), "snap": collections.Counter()}
    refused = collections.Counter()
    worst_move, worst_area = 0.0, {"split": 1.0, "snap": 1.0}
    solves = 0
    for name, index, record in records(run_dir, set_name):
        if limit is not None and solves >= limit:
            break
        g = parse(record["tgeom"])
        solves += 1
        mesh = Split(g).build()
        bad, numbers = check(g, mesh.pos, mesh.tris, mesh.arc_of, mesh.node_vertex, mesh.parent)
        bad.update(mesh.problems)
        mean_edge = sum(norm(v3(g["pos"][a], g["pos"][b])) for a, b, c in g["faces"]) / len(g["faces"])
        tris, parent, arc_of, node_vertex, left, refusals, largest = snap(mesh)
        bad2, numbers2 = check(g, mesh.pos, tris, arc_of, node_vertex, parent)
        for arm, b, nums, extra in (("split", bad, numbers, len(mesh.inserted)), ("snap", bad2, numbers2, left)):
            total[arm]["solves"] += 1
            total[arm]["solves_with_a_failure"] += bool(b)
            total[arm]["triangles_before"] += len(g["faces"])
            total[arm]["triangles"] += nums["triangles"]
            total[arm]["inserted_vertices"] += extra
            total[arm]["under_1_degree"] += nums["under_1_degree"]
            total[arm]["under_0.1_degree"] += nums["under_0.1_degree"]
            failures[arm].update(b)
            worst_area[arm] = min(worst_area[arm], nums["smallest_area_over_mean"])
        total["split"]["under_1_degree_before"] += sum(min_angle(g["pos"][a], g["pos"][b], g["pos"][c]) < 1.0 for a, b, c in g["faces"])
        refused.update(refusals)
        worst_move = max(worst_move, largest / mean_edge)
        if per_run:
            print(f"{name}#{index}: faces {len(g['faces'])} cells {len(g['cells'])} | split {numbers['triangles']} tris, "
                  f"{len(mesh.inserted)} inserted, {numbers['under_1_degree']} under 1 deg, failures {dict(bad)} | snap {numbers2['triangles']} tris, "
                  f"{left} left, {numbers2['under_1_degree']} under 1 deg, move {largest / mean_edge:.2f}, failures {dict(bad2)}", flush=True)
    print(f"\n{run_dir}/{set_name}: {solves} solves with a partition")
    for arm in ("split", "snap"):
        t = total[arm]
        print(f"  {arm}: E1 failed on {t['solves_with_a_failure']} of {t['solves']} solves {dict(failures[arm])}")
        print(f"    triangles {t['triangles_before']} -> {t['triangles']} ({t['triangles'] / max(1, t['triangles_before']):.2f}x); inserted vertices "
              f"{'left ' if arm == 'snap' else ''}{t['inserted_vertices']}; under 1 degree {t['under_1_degree']}, under 0.1 degree {t['under_0.1_degree']}; "
              f"smallest area / mean {worst_area[arm]:.3g}")
    print(f"  input meshes: triangles under 1 degree {total['split']['under_1_degree_before']}")
    print(f"  snap: largest move {worst_move:.3f} mean edge lengths; inserted vertices that stayed, by first reason: {dict(refused)}")


if __name__ == "__main__":
    main(sys.argv)
