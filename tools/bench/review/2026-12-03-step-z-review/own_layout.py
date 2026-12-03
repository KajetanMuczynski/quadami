# SPDX-License-Identifier: GPL-3.0-or-later
"""Reviewer's own construction of the layout the numbers define (not quadcert's code, not step Z's).

Keys: a unit of a T-mesh edge is ("u", e, k), k = 0..x-1 from the edge's first node; a point of an
edge is ("p", e, t), t = 0..x. Points are glued only by walking round the cells (the end of one
edge of a cell's border is the start of the next) and across zero strips (the two long sides laid on
each other, opposite ways). Node names are never used for gluing: where a node lands is read
afterwards from the junction lists and tested for being one place. From the unit pairing alone a
second set of point classes is made (fans) and compared with the first.
"""
import collections

from common import UF


class Layout:
    def __init__(self, dump, which=6):
        self.bad = collections.Counter()
        edges, cells = dump["edges"], dump["cells"]
        self.x = x = [e[which] for e in edges]
        pts, units = UF(), UF()
        self.size, walk = [], []
        for c, cell in enumerate(cells):
            rounds, lens = [], []
            for s in range(4):
                es, js = cell[s]
                if len(es) != len(js):
                    self.bad["side with other junctions than edges"] += 1
                lens.append(sum(x[e] for e in es))
                for e, j in zip(es, js):
                    n0, n1 = edges[e][0], edges[e][1]
                    if j not in (n0, n1):
                        self.bad["junction that is no end of its edge"] += 1
                    if n0 == n1:
                        self.bad["edge from a node to itself on a side"] += 1
                    rounds.append((s, e, j == n0, j))
            if lens[0] != lens[2] or lens[1] != lens[3]:
                self.bad["cells whose opposite sides differ"] += 1
            self.size.append((lens[0], lens[1]))
            walk.append(rounds)
            n = len(rounds)
            for i in range(n):
                s, e, fwd, j = rounds[i]
                s2, e2, fwd2, j2 = rounds[(i + 1) % n]
                end = ("p", e, x[e] if fwd else 0)
                start = ("p", e2, 0 if fwd2 else x[e2])
                pts.join(end, start)
        # zero strips: the long sides on each other
        for c, cell in enumerate(cells):
            w, h = self.size[c]
            if (w == 0) == (h == 0):
                continue
            a, b = (1, 3) if w == 0 else (0, 2)
            pa, ua = self.side_points(walk[c], a)
            pb, ub = self.side_points(walk[c], b)
            n = len(ua)
            if len(ub) != n:
                continue
            for q in range(n + 1):
                pts.join(pa[q], pb[n - q])
            for q in range(n):
                units.join(ua[q], ub[n - 1 - q])
        self.pfind, self.ufind = pts.find, units.find
        # where the nodes land
        self.node_point = {}
        for c, rounds in enumerate(walk):
            for s, e, fwd, j in rounds:
                p = pts.find(("p", e, 0 if fwd else x[e]))
                if self.node_point.setdefault(j, p) != p:
                    self.bad["node at two layout points"] += 1
        self.critical = {int(n): node for n, node in dump["nodes"].items() if node[0]}
        self.quarters = {int(n): node[1] for n, node in dump["nodes"].items()}
        for n in dump["nodes"]:
            if int(n) not in self.node_point:
                self.bad["node on no cell side"] += 1
        # positive cells: places round the border, counter-clockwise as the sides are listed
        self.cell_units, self.cell_points = {}, {}
        use = collections.defaultdict(list)
        for c, rounds in enumerate(walk):
            w, h = self.size[c]
            if w == 0 or h == 0:
                continue
            us, ps = [], []
            for s in range(4):
                p, u = self.side_points(rounds, s)
                us += [units.find(k) for k in u]
                ps += [pts.find(k) for k in p[:-1]]
            self.cell_units[c], self.cell_points[c] = us, ps
            for place, u in enumerate(us):
                use[u].append((c, place))
        self.twin, self.border_units = {}, 0
        for u, where in use.items():
            if len(where) == 2:
                self.twin[where[0]], self.twin[where[1]] = where[1], where[0]
            elif len(where) == 1:
                self.twin[where[0]] = None
                self.border_units += 1
            else:
                self.bad["unit used %d times" % len(where)] += 1
        # opposed, and the points by fans
        fans = UF()
        for (c, p), other in self.twin.items():
            n = len(self.cell_units[c])
            if other is None:
                continue
            c2, p2 = other
            n2 = len(self.cell_units[c2])
            if self.cell_points[c][p] != self.cell_points[c2][(p2 + 1) % n2] or \
                    self.cell_points[c][(p + 1) % n] != self.cell_points[c2][p2]:
                self.bad["paired units not opposed"] += 1
            fans.join((c, p), (c2, (p2 + 1) % n2))
            fans.join((c, (p + 1) % n), (c2, p2))
        by_fan, by_pt = collections.defaultdict(set), collections.defaultdict(set)
        for c, ps in self.cell_points.items():
            for p, k in enumerate(ps):
                by_fan[fans.find((c, p))].add(k)
                by_pt[k].add(fans.find((c, p)))
        self.bad["fan with several points"] += sum(len(v) > 1 for v in by_fan.values())
        self.points_with_several_fans = sum(len(v) > 1 for v in by_pt.values())
        # degree of every point in the graph of walls, and the nodes
        degree = collections.Counter()
        seen = set()
        for c, us in self.cell_units.items():
            n = len(us)
            for p, u in enumerate(us):
                if u in seen:
                    continue
                seen.add(u)
                degree[self.cell_points[c][p]] += 1
                degree[self.cell_points[c][(p + 1) % n]] += 1
        self.degree = degree
        crit_points = {}
        for n in self.critical:
            if n in self.node_point:
                if self.node_point[n] in crit_points:
                    self.bad["two critical nodes at one layout point"] += 1
                crit_points[self.node_point[n]] = n
        self.crit_points = crit_points
        self.is_node = lambda k: degree[k] != 2 or k in crit_points
        # stretches of every positive cell: (first place, length), from a node to the next
        self.stretches, self.corners_not_nodes = {}, 0
        for c, ps in self.cell_points.items():
            w, h = self.size[c]
            starts = [p for p, k in enumerate(ps) if self.is_node(k)]
            self.corners_not_nodes += sum(q % len(ps) not in starts for q in (0, w, w + h, 2 * w + h))
            if not starts:
                self.bad["positive cell without a node"] += 1
                continue
            n = len(ps)
            self.stretches[c] = [(p, (starts[(i + 1) % len(starts)] - p) % n or n) for i, p in enumerate(starts)]
        self.stretch_at = {(c, p): i for c, row in self.stretches.items() for i, (p, _) in enumerate(row)}

    def side_points(self, rounds, side):
        x = self.x
        p, u = [], []
        for s, e, fwd, j in rounds:
            if s != side:
                continue
            row = [("p", e, t if fwd else x[e] - t) for t in range(x[e] + 1)]
            p += row if not p else row[1:]
            u += [("u", e, t if fwd else x[e] - 1 - t) for t in range(x[e])]
        return p, u

    def stretch_twin(self, c, i):
        """The stretch on the other side of stretch i of cell c: (cell, index), None at the border,
        or "broken" if its units do not lie on one whole stretch the other way round."""
        p, n = self.stretches[c][i]
        total = len(self.cell_units[c])
        twins = [self.twin.get((c, (p + u) % total), "none") for u in range(n)]
        if all(t is None for t in twins):
            return None
        if any(t is None or t == "none" for t in twins):
            return "broken"
        c2 = twins[0][0]
        total2 = len(self.cell_units[c2])
        last = twins[-1][1]
        if any(t[0] != c2 or t[1] != (last + (n - 1 - u)) % total2 for u, t in enumerate(twins)):
            return "broken"
        j = self.stretch_at.get((c2, last))
        if j is None or self.stretches[c2][j][1] != n:
            return "broken"
        return (c2, j)
