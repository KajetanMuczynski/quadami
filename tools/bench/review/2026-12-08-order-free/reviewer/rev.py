#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Quadami contributors
# Written by the fresh reviewer of docs/research/tracks/order-free-z.md (2026-12-08), copied unchanged but for
# this header and the import paths. Research probe, not part of the pipeline.
"""Reviewer's own model of the quantizer dump (does not import classes.py).

A cell complex is built from the dump: vertices = lattice points, edges = units of T-mesh edges, T-mesh
edges of length zero, and the inner rungs of zero strips; faces = cells of non-zero size, unit quads of
zero strips, cells of size zero both ways.  From it: classes, A1 (first homology over GF(2), not a count),
fibres by walking (A2, A4, folds), the layout as a dart complex (is it a surface?), and, for a given choice
of kept walls, the open region D_P after Z'3 (is it a disc?).
"""
import collections
import random


class UF:
    def __init__(self):
        self.up = {}

    def find(self, a):
        up = self.up
        if a not in up:
            up[a] = a
            return a
        r = a
        while up[r] != r:
            r = up[r]
        while up[a] != r:
            up[a], a = r, up[a]
        return r

    def join(self, a, b):
        a, b = self.find(a), self.find(b)
        if a != b:
            self.up[a] = b


def gf2_rank(vectors):
    """vectors: iterable of python ints (bit sets)."""
    basis = {}
    rank = 0
    for v in vectors:
        while v:
            top = v.bit_length() - 1
            if top in basis:
                v ^= basis[top]
            else:
                basis[top] = v
                rank += 1
                break
    return rank


class Model:
    def __init__(self, dump, which=6):
        self.edges, self.cells = dump["edges"], dump["cells"]
        self.x = x = [e[which] for e in self.edges]
        self.critical = {int(n) for n, node in dump["nodes"].items() if node[0]}
        edges = self.edges
        self.bad = collections.Counter()

        def pt(e, t):
            if t == 0:
                return ("n", edges[e][0])
            if t == x[e]:
                return ("n", edges[e][1])
            return ("e", e, t)

        # every lattice point
        self.points = set()
        for e, ed in enumerate(edges):
            for t in range(x[e] + 1):
                self.points.add(pt(e, t))
            self.points.add(("n", ed[0])), self.points.add(("n", ed[1]))
            if ed[0] == ed[1]:
                self.bad["loop T-mesh edges (direction unknown)"] += 1

        def items(side):
            """A side in traversal order: (key, start point, end point); key ('u', e, k) or ('z', e)."""
            out = []
            for e, j in zip(*side):
                fwd = edges[e][0] == j
                if x[e] == 0:
                    a, b = ("n", edges[e][0]), ("n", edges[e][1])
                    out.append((("z", e), a, b) if fwd else (("z", e), b, a))
                else:
                    ks = range(x[e]) if fwd else range(x[e] - 1, -1, -1)
                    for k in ks:
                        a, b = pt(e, k), pt(e, k + 1)
                        out.append((("u", e, k), a, b) if fwd else (("u", e, k), b, a))
            return out

        def flip(its):
            return [(k, b, a) for k, a, b in reversed(its)]

        self.kind, self.size, self.solid_border = [], [], {}
        self.sides_of = collections.defaultdict(list)      # edge key -> faces on it (1 or 2 occurrences)
        self.ends_of = {}                                  # edge key -> (point, point)
        self.quad = {}                                     # (c, u) -> (a unit key, d unit key)
        self.strips = {}                                   # c -> n
        self.rung_pts = {}                                 # (c, q), q = 0..n -> (point on a, point on d)
        self.point_cells = {}                              # c -> list of keys of its border
        self.strip_line = {}
        uf = UF()
        for p in self.points:
            uf.find(p)
        for c, cell in enumerate(self.cells):
            S = [items(s) for s in cell]
            L = [sum(1 for k, _, _ in s if k[0] == "u") for s in S]
            for s in S:
                for k, a, b in s:
                    self.ends_of[k] = (a, b) if k not in self.ends_of else self.ends_of[k]
            if L[0] != L[2] or L[1] != L[3]:
                self.bad["A0: cells whose opposite sides differ"] += 1
                self.kind.append("bad"), self.size.append((L[0], L[1]))
                for s in S:
                    for k, a, b in s:
                        self.sides_of[k].append(("B", c))
                continue
            w, h = L[0], L[1]
            self.size.append((w, h))
            if w and h:
                self.kind.append("solid")
                border = [it for s in S for it in s]
                self.solid_border[c] = border
                for k, a, b in border:
                    self.sides_of[k].append(("P", c))
            elif w == 0 and h == 0:
                self.kind.append("point")
                border = [it for s in S for it in s]
                self.point_cells[c] = border
                for k, a, b in border:
                    self.sides_of[k].append(("O", c))
                    uf.join(a, b)
                pts = [a for k, a, b in border]
                for p in pts[1:]:
                    uf.join(pts[0], p)
            else:
                self.kind.append("strip")
                ia, id_, ibot, itop = (1, 3, 0, 2) if w == 0 else (0, 2, 3, 1)
                n = max(w, h)
                self.strips[c] = n
                A, D = S[ia], flip(S[id_])
                for k, a, b in S[ibot]:
                    self.sides_of[k].append(("Q", c, 0))
                for k, a, b in S[itop]:
                    self.sides_of[k].append(("Q", c, n - 1))
                rows = []
                for seq in (A, D):
                    q, units, starts, endp = 0, [], [], []
                    for k, a, b in seq:
                        if k[0] == "u":
                            self.sides_of[k].append(("Q", c, q))
                            units.append(k), starts.append(a), endp.append(b)
                            q += 1
                        else:
                            self.sides_of[k].append(("Q", c, 0 if q == 0 else q - 1))
                    first = seq[0][1]
                    last = seq[-1][2]
                    rows.append((units, [first] + starts[1:] + [last]))
                (ua, pa), (ud, pd) = rows
                for u in range(n):
                    self.quad[(c, u)] = (ua[u], ud[u])
                for q in range(n + 1):
                    self.rung_pts[(c, q)] = (pa[q], pd[q])
                    uf.join(pa[q], pd[q])          # the document's words: at every whole height
                for q in range(1, n):
                    k = ("r", c, q)
                    self.ends_of[k] = (pa[q], pd[q])
                    self.sides_of[k] += [("Q", c, q - 1), ("Q", c, q)]
                self.strip_line[c] = pa
        for e in range(len(edges)):
            if x[e] == 0:
                uf.join(("n", edges[e][0]), ("n", edges[e][1]))
        self.uf = uf
        self.cls = {p: uf.find(p) for p in self.points}

    # ---- classes and A1
    def classes(self):
        out = collections.Counter()
        members = collections.defaultdict(list)
        for p, k in self.cls.items():
            members[k].append(p)
        zero_keys = [k for k in self.ends_of if k[0] in "zr"]
        by_class = collections.defaultdict(list)
        for k in zero_keys:
            a, b = self.ends_of[k]
            by_class[self.cls[a]].append(k)
        faces = collections.defaultdict(list)
        for c, border in self.point_cells.items():
            faces[self.cls[border[0][1]]].append(c)
        self.not_tree = []
        for k, pts in members.items():
            ek = by_class.get(k, [])
            if len(pts) > 1:
                out["classes of more than one lattice point"] += 1
                nodes = [p for p in pts if p[0] == "n"]
                out["classes with two or more nodes"] += len(nodes) > 1
                crit = sum(p[1] in self.critical for p in nodes)
                out["classes with two or more critical nodes (A3)"] += crit > 1
            if not ek and len(pts) == 1:
                continue
            # the class as a graph: connected through its zero edges and inner rungs alone?
            g = UF()
            for p in pts:
                g.find(p)
            for key in ek:
                g.join(*self.ends_of[key])
            comps = len({g.find(p) for p in pts})
            rank1 = len(ek) - len(pts) + comps
            index = {key: i for i, key in enumerate(ek)}
            vecs = []
            for c in faces.get(k, []):
                v = 0
                for key, a, b in self.point_cells[c]:
                    v ^= 1 << index[key]
                vecs.append(v)
            h1 = rank1 - gf2_rank(vecs)
            count = len(ek) - len(pts) + 1 - len(faces.get(k, []))      # the probe's formula, for comparison
            if comps > 1:
                out["classes not connected through zero edges and inner rungs"] += 1
            if h1 != 0:
                out["A1: classes with first homology (GF2)"] += 1
                self.not_tree.append(k)
                if len(pts) == 1:
                    out["A1 failures in classes of ONE lattice point"] += 1
            if (count != 0) != (h1 != 0):
                out["classes where the count E-V+1-F and the homology disagree"] += 1
            if faces.get(k) and rank1 != len(faces[k]):
                out["classes with cells of size zero both ways whose graph is no tree"] += 0
            if faces.get(k):
                out["classes that hold a cell of size zero both ways"] += 1
        # touching the mesh border
        border_pts = collections.defaultdict(set)
        for key, fs in self.sides_of.items():
            if key[0] in "uz" and len(fs) == 1:
                for p in self.ends_of[key]:
                    border_pts[self.cls[p]].add(p)
        self.border_classes = border_pts
        return out

    # ---- fibres by walking
    def fibres(self):
        out = collections.Counter()
        seen, fibres, closed = set(), [], []

        def other_face(key, face):
            fs = self.sides_of[key]
            if len(fs) == 1:
                return None
            if len(fs) != 2:
                self.bad["units with more than two sides"] += 1
                return None
            if fs[0] == face and fs[1] == face:
                return face
            return fs[1] if fs[0] == face else fs[0]

        def walk(start, key):
            """From quad `start` out through unit `key`: the units and quads met, and the face at the end."""
            units, quads, face = [key], [], start
            while True:
                nxt = other_face(key, face)
                if nxt is None or nxt[0] != "Q":
                    return units, quads, nxt, False
                if nxt == start:
                    return units, quads, nxt, True
                a, d = self.quad[nxt[1:]]
                quads.append(nxt)
                key = d if a == key else a
                units.append(key)
                face = nxt

        for cu in sorted(self.quad):
            f = ("Q",) + cu
            if f in seen:
                continue
            a, d = self.quad[cu]
            ua, qa, enda, loop = walk(f, a)
            if loop:
                chain = [f] + qa
                seen.update(chain)
                closed.append(chain)
                continue
            ud, qd, endd, _ = walk(f, d)
            quads = qd[::-1] + [f] + qa
            units = ud[::-1] + ua
            seen.update(quads)
            fibres.append((units, quads, endd, enda))
        self.fib, self.closed = fibres, closed
        out["zero strips"] = len(self.strips)
        out["zero unit quads"] = len(self.quad)
        out["cells of size zero both ways"] = len(self.point_cells)
        out["fibres"] = len(fibres) + len(closed)
        out["A2: closed chains of zero unit quads"] = len(closed)
        for units, quads, p, q in fibres:
            solid = [f for f in (p, q) if f is not None and f[0] == "P"]
            out["A4: fibres with no end on a cell of non-zero size"] += not solid
            out["fibres with one end on the mesh border"] += p is None or q is None
            out["fibres with an end on neither a cell nor the border"] += any(f is not None and f[0] != "P" for f in (p, q))
            n = len(quads)
            out[f"fibres that cross {min(n, 4)}{'+' if n >= 4 else ''} zero strips"] += 1
            out["folds: fibres that cross one strip twice"] += len({f[1] for f in quads}) < n
            out["deepest fibre"] = max(out["deepest fibre"], n)
        for chain in closed:
            n = len(chain)
            out[f"fibres that cross {min(n, 4)}{'+' if n >= 4 else ''} zero strips"] += 1
            out["folds: fibres that cross one strip twice"] += len({f[1] for f in chain}) < n
            out["deepest fibre"] = max(out["deepest fibre"], n)
        for c, line in self.strip_line.items():
            ks = [self.cls[p] for p in line]
            out["zero strips whose own line meets a class twice"] += len(set(ks)) < len(ks)
        return out

    # ---- the layout as a dart complex
    def layout(self):
        out = collections.Counter()
        eu = UF()
        for units, quads, p, q in self.fib:
            for u in units[1:]:
                eu.join(units[0], u)
        darts = []            # (cell, i): unit occurrence i of the border of a solid cell
        of_edge = collections.defaultdict(list)
        start, end, nxt = {}, {}, {}
        for c, border in self.solid_border.items():
            us = [(k, a, b) for k, a, b in border if k[0] == "u"]
            for i, (k, a, b) in enumerate(us):
                d = (c, i)
                darts.append(d)
                of_edge[eu.find(k)].append(d)
                start[d], end[d] = self.cls[a], self.cls[b]
                nxt[d] = (c, (i + 1) % len(us))
            for i in range(len(us)):
                if end[(c, i)] != start[(c, (i + 1) % len(us))]:
                    out["layout: consecutive units of a cell not at one class"] += 1
        alpha = {}
        E = 0
        for k, ds in of_edge.items():
            E += 1
            if len(ds) == 2:
                alpha[ds[0]], alpha[ds[1]] = ds[1], ds[0]
                if start[ds[0]] != end[ds[1]] or end[ds[0]] != start[ds[1]]:
                    out["layout: paired sides that do not run opposite"] += 1
            elif len(ds) == 1:
                out["layout: unit edges with one side (border)"] += 1
            else:
                out["layout: unit edges with %d sides" % len(ds)] += 1
        # vertex orbits: around the start point of a dart d: d -> alpha(prev(d))
        prev = {v: k for k, v in nxt.items()}
        seen, orbits = set(), collections.Counter()
        paths = collections.Counter()
        for d in darts:
            if d in seen:
                continue
            # go backwards to the beginning of an open fan, if any
            cur, opened = d, False
            while True:
                p = prev[cur]
                if p not in alpha:
                    opened = True
                    break
                cur = alpha[p]
                if cur == d:
                    break
            first = cur
            k = start[first]
            cur = first
            while True:
                seen.add(cur)
                if start[cur] != k:
                    out["layout: a fan whose darts start at different classes"] += 1
                if cur not in alpha:
                    break
                cur = nxt[alpha[cur]]
                if cur == first:
                    break
            orbits[k] += 1
            paths[k] += opened
        V = len(orbits)
        out["layout: classes on no cell of non-zero size"] = len(set(self.cls.values())) - V
        out["layout: points where the cells form more than one fan (not a surface)"] = sum(v > 1 for v in orbits.values())
        self.pinched = [k for k, v in orbits.items() if v > 1]
        F = len(self.solid_border)
        out["layout chi"] = V - E + F
        occ = collections.Counter()
        for c in self.cells:
            for s in c:
                for e in s[0]:
                    occ[e] += 1
        nodes = {n for e in self.edges for n in e[:2]}
        out["T-mesh chi"] = len(nodes) - len(self.edges) + len(self.cells)
        # sanity of my complex
        out["complex chi"] = len(self.points) - len(self.ends_of) + len(self.solid_border) + len(self.quad) + len(self.point_cells) \
            + sum(k == "bad" for k in self.kind)
        return out

    # ---- D_P after Z'3 for a choice of kept walls
    def regions(self, rule, seed=0):
        """rule: 'low' (rule C(4): the wall on the cell with the lower index), 'first', 'last', 'mid', 'random'.
        Returns the cells of non-zero size whose region D_P is no open disc, as {cell: chi}."""
        rng = random.Random(seed)
        target, kept = {}, set()
        fibre_of, chosen = {}, {}
        order = sorted(range(len(self.fib)), key=lambda i: min(self.fib[i][1]))
        for i in order:
            for z in self.fib[i][1]:
                fibre_of[z] = i
        for i in order:
            units, quads, p, q = self.fib[i]
            k = len(quads)
            ps = p is not None and p[0] == "P"
            qs = q is not None and q[0] == "P"
            if not ps and not qs:
                continue
            if not ps:
                j = 0
            elif not qs:
                j = k
            elif rule == "C":
                # my reading of rule C without (1) (held edges are not in the dump): (2) a unit edge with an end at a
                # critical node; (3) the position of the fibre of the unit below, if it has the same strips; (4) lower index
                j = next((n for n, u in enumerate(units) if any(pp[0] == "n" and pp[1] in self.critical for pp in self.ends_of[u])), None)
                if j is None:
                    z0 = min(quads)
                    below = fibre_of.get((z0[0], z0[1], z0[2] - 1))
                    if below in chosen:
                        bs = [zz[1] for zz in self.fib[below][1]]
                        ms = [zz[1] for zz in quads]
                        if bs == ms:
                            j = chosen[below]
                        elif bs == ms[::-1]:
                            j = k - chosen[below]
                if j is None:
                    j = k if p[1] > q[1] else 0
            elif rule == "low":
                j = k if p[1] > q[1] else 0      # kept wall on the cell with the lower index
                # e_0 is on p: kept wall e_0 means everything goes to q
            elif rule == "first":
                j = 0
            elif rule == "last":
                j = k
            elif rule == "mid":
                j = k // 2
            else:
                j = rng.randint(0, k)
            kept.add(units[j])
            chosen[i] = j
            for n, z in enumerate(quads):
                target[z] = p if n < j else q
        chi = collections.Counter()
        for c in self.solid_border:
            chi[("P", c)] += 1
        for z, t in target.items():
            chi[t] += 1
        on_fibre = {u for units, _, _, _ in self.fib for u in units}

        def tg(f):
            return f if f[0] == "P" else target.get(f)

        open_of = {}
        for key, fs in self.sides_of.items():
            if len(fs) != 2:
                continue
            a, b = tg(fs[0]), tg(fs[1])
            if a is None or a != b:
                continue
            if key[0] == "u" and (key in kept or key not in on_fibre):
                continue
            open_of[key] = a
            chi[a] -= 1
        at = collections.defaultdict(list)
        for key, (a, b) in self.ends_of.items():
            at[a].append(key), at[b].append(key)
        for p, keys in at.items():
            if all(k in open_of for k in keys):
                owners = {open_of[k] for k in keys}
                if len(owners) == 1:
                    chi[owners.pop()] += 1
        return {f[1]: v for f, v in chi.items() if v != 1}, target, kept


def probe_style_partition(dump, which=6):
    """The partition as classes.py's words build it: zero edges and INNER rungs only (re-implemented, not imported)."""
    edges, cells = dump["edges"], dump["cells"]
    x = [e[which] for e in edges]

    def pt(e, t):
        return ("n", edges[e][0]) if t == 0 else ("n", edges[e][1]) if t == x[e] else ("e", e, t)

    def side_points(side):
        pts = []
        for e, j in zip(*side):
            fwd = edges[e][0] == j
            row = [pt(e, k if fwd else x[e] - k) for k in range(x[e] + 1)]
            pts = pts + row[1:] if pts else row
        return pts

    uf = UF()
    for e, ed in enumerate(edges):
        if x[e] == 0:
            uf.join(("n", ed[0]), ("n", ed[1]))
    for cell in cells:
        S = [side_points(s) for s in cell]
        w, h = len(S[0]) - 1, len(S[1]) - 1
        if len(S[2]) - 1 != w or len(S[3]) - 1 != h or (w and h) or (w == 0 and h == 0):
            continue
        a, d = (1, 3) if w == 0 else (0, 2)
        n = max(w, h)
        for q in range(1, n):
            uf.join(S[a][q], S[d][n - q])
    return uf


def same_partition(points, f, g):
    m1, m2 = {}, {}
    for p in points:
        a, b = f(p), g(p)
        if m1.setdefault(a, b) != b or m2.setdefault(b, a) != a:
            return False
    return True
