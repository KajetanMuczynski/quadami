#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Quadami contributors
"""Step T's repair of one cell's map, after Shen 2019, Progressive Embedding (research, TODO 5.7).

Rules W1 to W3 of addendum 13 in docs/sessions/2026-12-02-plan-part-d-realization.md. Tutte's map of a cell is
one-to-one in exact arithmetic, but its triangles can be exponentially thin. A triangle fails line T1s if its
area, taken exactly from the stored doubles, is zero or less, or if its symmetric Dirichlet energy against an
equilateral triangle of the cell's average triangle area is above the limit (1e20).

  W2  The failing triangles are tagged. An edge of a tagged triangle is collapsed if both its ends are inner
      vertices and the link condition holds, as in the paper, with no test of the triangles this makes. While
      failing triangles remain and nothing can be collapsed, the triangles next to tagged ones are tagged too.
      When the whole cell is tagged and nothing can be collapsed, the inner vertices of the failing triangles
      are smoothed (W3's smoothing, 50 rounds), and if that does not do, put at the mean of their rings and
      smoothed again (the paper has one inner vertex left then and puts it at the mean of the border; a cell
      here can have chords, so several inner vertices can be left, each with its own ring).
  W3  The collapses are undone in reverse order. A vertex put back starts at the vertex it was collapsed onto.
      Of the two, the one whose triangles span the smaller angle there (the paper's figure 5: the fan under
      a half turn) is moved toward each vertex of its ring and each midpoint of its ring's edges by a backtracking line
      search (factor 0.8, at most 75 steps) until the triangles round both vertices pass; the position with
      the lowest highest energy is taken, then 10 rounds of smoothing over the two vertices and their rings.
      If no position is found: 50 rounds of smoothing over the whole cell and another try, at most 4 times
      (the paper: until a place is found). Smoothing: one Newton step per vertex on the symmetric Dirichlet
      energy of its triangles against the equilateral reference, with the same line search; a step is kept
      only if that energy falls and the triangles pass (or, where they failed before, none fails worse). (The paper uses that energy for failing triangles
      only and the triangle itself as reference for the others; here every triangle has the one reference.)

The border never moves and the triangles at the end are the triangles at the start; only the places of inner
vertices change. W4 (addendum 14): `repair_down` lets the repair choose its own limit, as low as it ends
above the cell's own floor. `repair` returns the new places, or says why the repair did not end; the caller keeps
Tutte's map then. A triangle with two or three border vertices has a lowest possible energy that the border
alone decides; where that is above the limit no place of the inner vertices helps, and the cell is reported so. This module imports nothing of the other step scripts, so that they can all use its energy.
"""
import collections
import math
from fractions import Fraction

LIMIT = 1e20        # Shen 2019's threshold
SMALL = 1e-9        # below this area (in cells) the sign is taken exactly from the stored doubles
FACTOR, STEPS = 0.8, 75
LADDER = 100.0      # ours (addendum 14, W4): the step by which the repair's own limit goes down
BATCHES = 4         # ours: the paper smooths in batches of 50 rounds until a place is found


def energy(p1, p2, q1, q2):
    """Symmetric Dirichlet energy |J|^2 + |J^-1|^2 of the linear map taking edges p1, p2 to q1, q2."""
    dp = p1[0] * p2[1] - p1[1] * p2[0]
    dq = q1[0] * q2[1] - q1[1] * q2[0]
    if dp <= 0.0 or dq <= 0.0:
        return math.inf
    # J = Q P^-1, J^-1 = P Q^-1; Frobenius norms through the entries
    j = [(q1[0] * p2[1] - q2[0] * p1[1]) / dp, (q2[0] * p1[0] - q1[0] * p2[0]) / dp,
         (q1[1] * p2[1] - q2[1] * p1[1]) / dp, (q2[1] * p1[0] - q1[1] * p2[0]) / dp]
    k = [(p1[0] * q2[1] - p2[0] * q1[1]) / dq, (p2[0] * q1[0] - p1[0] * q2[0]) / dq,
         (p1[1] * q2[1] - p2[1] * q1[1]) / dq, (p2[1] * q1[0] - p1[1] * q2[0]) / dq]
    return sum(x * x for x in j) + sum(x * x for x in k)


def angle(at, a, b):
    """The angle at `at` between the directions to a and b."""
    ax, ay, bx, by = a[0] - at[0], a[1] - at[1], b[0] - at[0], b[1] - at[1]
    return abs(math.atan2(ax * by - ay * bx, ax * bx + ay * by))


def reference_edge(cell_area, triangles):
    """The edge of the equilateral triangle whose area is the cell's area over its number of triangles."""
    return math.sqrt(4.0 * (cell_area / triangles) / math.sqrt(3.0))


def exactly_positive(a, b, c):
    x = [(Fraction(p[0]), Fraction(p[1])) for p in (a, b, c)]
    return (x[1][0] - x[0][0]) * (x[2][1] - x[0][1]) - (x[1][1] - x[0][1]) * (x[2][0] - x[0][0]) > 0


def shen_energy(edge, a, b, c):
    """Line T1s for one triangle: inf if its area is zero or less (exactly, where it is small), else its energy."""
    q1, q2 = (b[0] - a[0], b[1] - a[1]), (c[0] - a[0], c[1] - a[1])
    if 0.5 * (q1[0] * q2[1] - q1[1] * q2[0]) < SMALL and not exactly_positive(a, b, c):
        return math.inf
    return energy((edge, 0.0), (edge / 2, edge * math.sqrt(3.0) / 2), q1, q2)


class Cell:
    def __init__(self, local, uv, fixed, edge, limit, count):
        self.uv, self.fixed, self.edge, self.limit, self.count = dict(uv), fixed, edge, limit, count
        self.star = collections.defaultdict(set)
        for t in local:
            self.add(tuple(t))
        self.record = []

    def add(self, t):
        for v in t:
            self.star[v].add(t)

    def remove(self, t):
        for v in t:
            self.star[v].discard(t)

    def triangles(self):
        return {t for group in self.star.values() for t in group}

    def cost(self, t):
        return shen_energy(self.edge, *(self.uv[x] for x in t))

    def worst(self, group):
        return max((self.cost(t) for t in group), default=0.0)

    def ring(self, v):
        return {x for t in self.star[v] for x in t} - {v}

    # ---- W2

    def collapsible(self, vm, v0):
        """An inner edge whose two ends are inner vertices and that satisfies the link condition."""
        if vm in self.fixed or v0 in self.fixed:
            return False
        on_edge = [t for t in self.star[vm] if v0 in t]
        opposite = {x for t in on_edge for x in t} - {vm, v0}
        return len(on_edge) == 2 and len(opposite) == 2 and self.ring(vm) & self.ring(v0) == opposite

    def changed(self, vm, v0):
        old = sorted(self.star[vm])
        return old, [tuple(v0 if x == vm else x for x in t) for t in old if v0 not in t]

    def collapse(self, a, b):
        """Collapses edge ab if it may be collapsed: the end whose removal leaves the lower highest energy
        goes onto the other (the paper does not say which end goes; this choice is ours). True if done."""
        if not self.collapsible(a, b):
            return False
        cost = {}
        for vm, v0 in ((a, b), (b, a)):
            cost[vm, v0] = max((shen_energy(self.edge, *(self.uv[x] for x in t)) for t in self.changed(vm, v0)[1]), default=0.0)
        vm, v0 = min(cost, key=lambda k: (cost[k], k))
        old, new = self.changed(vm, v0)
        for t in old:
            self.remove(t)
        for t in new:
            self.add(t)
        del self.star[vm]
        self.record.append((vm, v0, old, new))
        return True

    def simplify(self):
        """Algorithm 1. True if no triangle fails at the end."""
        reach = 0
        while True:
            everything = self.triangles()
            failing = {t for t in everything if self.cost(t) > self.limit}
            if not failing:
                return True
            tagged = set(failing)
            for _ in range(reach):
                tagged |= {t for done in list(tagged) for v in done for t in self.star[v]}
            done = 0
            for t in sorted(tagged):
                for k in range(3):
                    a, b = t[k], t[(k + 1) % 3]
                    if t not in self.star.get(a, ()) or t not in self.star.get(b, ()):
                        break       # this triangle went with an earlier collapse
                    if self.collapse(a, b):
                        done += 1
                        break
            if done:
                continue
            if len(tagged) < len(everything):
                reach += 1
                continue
            # Nothing more can be collapsed. Shen's mesh has one inner vertex left here, which goes to the
            # mean of the border; a cell here can have chords and so several inner vertices left, each with
            # a ring of its own: each one in a failing triangle goes to the mean of its ring.
            # They are smoothed first where they are; only if that does not do are they moved there.
            loose = sorted({x for t in failing for x in t if x not in self.fixed})
            self.smooth(loose, 50)
            if self.worst(self.triangles()) <= self.limit:
                return True
            for v in loose:
                ring = sorted(self.ring(v))
                self.uv[v] = (sum(self.uv[x][0] for x in ring) / len(ring), sum(self.uv[x][1] for x in ring) / len(ring))
            self.smooth(loose, 50)
            return self.worst(self.triangles()) <= self.limit

    # ---- W3

    def search(self, v, start, target, group, bound):
        """Backtracking from `target` toward `start`: the first place of v where the group passes and its
        highest energy is below `bound`. Returns (energy, place) or None."""
        step = 1.0
        for _ in range(STEPS):
            step *= FACTOR
            self.uv[v] = (start[0] + step * (target[0] - start[0]), start[1] + step * (target[1] - start[1]))
            worst = self.worst(group)
            if worst <= self.limit and worst < bound:
                return worst, self.uv[v]
        self.uv[v] = start
        return None

    def terms(self, v):
        """The other two corners of each triangle round v, in the triangle's own order after v."""
        out = []
        for t in self.star[v]:
            k = t.index(v)
            out.append((self.uv[t[(k + 1) % 3]], self.uv[t[(k + 2) % 3]]))
        return out

    def total(self, x, terms):
        """The symmetric Dirichlet energy, against the reference triangle, of the triangles round a vertex
        put at x; its gradient and its Hessian. For the equilateral reference of edge e and area r the energy
        of a triangle with squared edges summing to S and area A is (2 / 3e^2) S (1 + r^2 / A^2)."""
        c, r = 2.0 / (3.0 * self.edge * self.edge), math.sqrt(3.0) / 4 * self.edge * self.edge
        e, g0, g1, h00, h01, h11 = 0.0, 0.0, 0.0, 0.0, 0.0, 0.0
        for p, q in terms:
            area = 0.5 * ((p[0] - x[0]) * (q[1] - x[1]) - (p[1] - x[1]) * (q[0] - x[0]))
            if area <= 0.0:
                return math.inf, None, None
            s = (x[0] - p[0]) ** 2 + (x[1] - p[1]) ** 2 + (x[0] - q[0]) ** 2 + (x[1] - q[1]) ** 2 + (p[0] - q[0]) ** 2 + (p[1] - q[1]) ** 2
            s0, s1 = 2.0 * (2.0 * x[0] - p[0] - q[0]), 2.0 * (2.0 * x[1] - p[1] - q[1])
            a0, a1 = 0.5 * (p[1] - q[1]), 0.5 * (q[0] - p[0])
            k = r * r / (area * area)
            e += c * s * (1.0 + k)
            g0 += c * (s0 * (1.0 + k) - 2.0 * s * k / area * a0)
            g1 += c * (s1 * (1.0 + k) - 2.0 * s * k / area * a1)
            h00 += c * (4.0 * (1.0 + k) - 4.0 * k / area * s0 * a0 + 6.0 * s * k / (area * area) * a0 * a0)
            h11 += c * (4.0 * (1.0 + k) - 4.0 * k / area * s1 * a1 + 6.0 * s * k / (area * area) * a1 * a1)
            h01 += c * (-2.0 * k / area * (s0 * a1 + s1 * a0) + 6.0 * s * k / (area * area) * a0 * a1)
        return e, (g0, g1), (h00, h01, h11)

    def smooth(self, vertices, rounds):
        """One Newton step per vertex and round on the energy of its triangles, with a backtracking line
        search; a step is kept only if the triangles pass and their energy falls."""
        for _ in range(rounds):
            moved = False
            for v in vertices:
                if v in self.fixed or not self.star.get(v):
                    continue
                here, terms, group = self.uv[v], self.terms(v), list(self.star[v])
                before = max(self.limit, self.worst(group))     # triangles that fail may fail less
                now, g, h = self.total(here, terms)
                if g is None or not math.isfinite(now):
                    continue
                h00, h01, h11 = h
                half, root = 0.5 * (h00 + h11), math.sqrt(0.25 * (h00 - h11) ** 2 + h01 * h01)
                low, high = half - root, half + root
                if high <= 0.0 or not math.isfinite(high):
                    continue
                if low < 1e-8 * high:       # not convex here: shifted until it is
                    h00, h11 = h00 + 1e-8 * high - low, h11 + 1e-8 * high - low
                det = h00 * h11 - h01 * h01
                d = (-(h11 * g[0] - h01 * g[1]) / det, -(h00 * g[1] - h01 * g[0]) / det)
                step = 1.0
                for _ in range(STEPS):
                    there = (here[0] + step * d[0], here[1] + step * d[1])
                    if there == here:
                        break
                    if self.total(there, terms)[0] < now:
                        self.uv[v] = there
                        if self.worst(group) <= before:
                            moved = True
                            break
                        self.uv[v] = here
                    step *= FACTOR
            if not moved:
                return

    def insert(self):
        """Algorithm 2 for every recorded collapse, in reverse. True if every vertex found a place."""
        for vm, v0, old, new in reversed(self.record):
            for t in new:
                self.remove(t)
            for t in old:
                self.add(t)
            # The two fans the split divides v0's triangles into: vm's own triangles and those v0 keeps.
            fans = {vm: [tuple(sorted(set(t) - {vm})) for t in old if v0 not in t],
                    v0: [tuple(sorted(set(t) - {v0})) for t in self.star[v0] if vm not in t]}
            group = list(self.star[vm] | self.star[v0])
            for attempt in range(1 + BATCHES):
                start = self.uv[vm] = self.uv[v0]
                # The vertex that moves is the one whose fan spans the smaller angle at the common place
                # (under a half turn for one of the two); the other stays there (Shen 2019, figure 5).
                mover = min((vm, v0), key=lambda v: (sum(angle(start, self.uv[a], self.uv[b]) for a, b in fans[v]), v != vm))
                targets = [self.uv[x] for x in sorted({x for link in fans[mover] for x in link})] \
                    + [((self.uv[a][0] + self.uv[b][0]) / 2, (self.uv[a][1] + self.uv[b][1]) / 2) for a, b in sorted(fans[mover])]
                found = []
                for target in targets:
                    place = self.search(mover, start, target, group, math.inf)
                    self.uv[mover] = start
                    if place:
                        found.append(place)
                if found:
                    break
                # No place: vm is taken out again, the whole cell is smoothed, and the insertion is tried again.
                for t in old:
                    self.remove(t)
                for t in new:
                    self.add(t)
                if attempt < BATCHES:
                    self.smooth(sorted(v for v in self.star if v not in self.fixed and self.star[v]), 50)
                    self.count["batches of 50 smoothing rounds after a failed insertion (W3)"] += 1
                    for t in new:
                        self.remove(t)
                    for t in old:
                        self.add(t)
            if not found:
                return False
            self.uv[mover] = min(found)[1]
            self.smooth(sorted(({vm, v0} | self.ring(vm) | self.ring(v0)) - set(self.fixed)), 10)
            self.count["vertices collapsed and put back (W2, W3)"] += 1
        return True


def border_bound(edge, uv, fixed, t):
    """The lowest energy triangle t can have wherever the cell's inner vertices are put.

    Three border vertices: its energy. Two: the map takes a reference edge to the fixed edge, of length s
    reference edges, so one singular value is at most s and the other at least s; the sum x^2 + 1/x^2 over
    the two is lowest at (s, 1), which a triangle on that edge reaches. Fewer: 4, the equilateral triangle.
    """
    on = [x for x in t if x in fixed]
    if len(on) == 3:
        return shen_energy(edge, *(uv[x] for x in t))
    if len(on) == 2:
        s = math.dist(uv[on[0]], uv[on[1]]) / edge
        return s * s + 1.0 / (s * s) + 2.0 if s > 0.0 else math.inf
    return 4.0


def repair(local, uv, fixed, cell_area, limit, count):
    """(places, None) for a repaired cell, else (None, why the repair did not end) (addendum 13, W1)."""
    edge = reference_edge(cell_area, len(local))
    if any(border_bound(edge, uv, fixed, t) > limit for t in local):
        return None, "the border alone puts a triangle above the limit"
    cell = Cell(local, uv, fixed, edge, limit, count)
    if not cell.simplify():
        return None, "W2 did not end"
    if not cell.insert():
        return None, "W3 found no place for a vertex"
    if cell.triangles() != {tuple(t) for t in local} or cell.worst(cell.triangles()) > limit:
        return None, "the result fails"
    return cell.uv, None


def repair_down(local, uv, fixed, cell_area, limit, count):
    """Addendum 14, W4: the repair at the given limit, then again from Tutte's map at that limit over 100,
    and so on while the limit is above the cell's own floor (what the border alone forces); the lowest limit
    at which the repair ends is kept and the cell is smoothed there.

    Returns (places, None, (own floor, kept limit, highest energy after)), or (None, why, None).
    """
    places, why = repair(local, uv, fixed, cell_area, limit, count)
    if places is None:
        return None, why, None
    edge = reference_edge(cell_area, len(local))
    own = max(border_bound(edge, uv, fixed, t) for t in local)
    kept = limit
    while kept / LADDER > own:
        lower, _ = repair(local, uv, fixed, cell_area, kept / LADDER, collections.Counter())
        if lower is None:
            break
        places, kept = lower, kept / LADDER
        count["steps down of the repair's limit (W4)"] += 1
    cell = Cell(local, places, fixed, edge, kept, collections.Counter())
    cell.smooth(sorted(v for v in cell.star if v not in fixed), 200)
    if cell.worst(cell.triangles()) <= kept:
        places = cell.uv
    return places, None, (own, kept, max(shen_energy(edge, *(places[x] for x in t)) for t in local))


def nested(levels):
    """A cell on which Tutte's map is exponentially small: `levels` nested triangles inside a fixed one.

    Returns (triangles, places after Tutte's map with uniform weights, border places, area of the border).
    """
    import numpy as np
    import scipy.sparse
    import scipy.sparse.linalg
    fixed = {0: (0.0, 0.0), 1: (1.0, 0.0), 2: (0.5, math.sqrt(3.0) / 2)}
    local = []
    for k in range(1, levels + 1):
        a, b = 3 * (k - 1), 3 * k
        for i in range(3):
            j = (i + 1) % 3
            local += [(a + i, a + j, b + j), (a + i, b + j, b + i)]
    local.append((3 * levels, 3 * levels + 1, 3 * levels + 2))
    inner = list(range(3, 3 * levels + 3))
    at = {v: i for i, v in enumerate(inner)}
    ring = collections.defaultdict(set)
    for t in local:
        for x in t:
            ring[x] |= set(t) - {x}
    rows, cols, vals, rhs = [], [], [], np.zeros((len(inner), 2))
    for v in inner:
        rows.append(at[v]), cols.append(at[v]), vals.append(float(len(ring[v])))
        for x in ring[v]:
            if x in fixed:
                rhs[at[v]] += fixed[x]
            else:
                rows.append(at[v]), cols.append(at[x]), vals.append(-1.0)
    solved = scipy.sparse.linalg.splu(scipy.sparse.csc_matrix((vals, (rows, cols)), shape=(len(inner),) * 2)).solve(rhs)
    uv = dict(fixed)
    uv.update({v: (float(solved[at[v]][0]), float(solved[at[v]][1])) for v in inner})
    return local, uv, fixed, math.sqrt(3.0) / 4


def main(argv):
    """Self-test on cells that Tutte's map cannot hold in doubles: tmesh_repair.py [LEVELS ...]"""
    for levels in [int(x) for x in argv[1:] if x != "--down"] or [10, 30, 60, 120]:
        local, uv, fixed, area = nested(levels)
        edge = reference_edge(area, len(local))
        before = [shen_energy(edge, *(uv[x] for x in t)) for t in local]
        count = collections.Counter()
        places, why = repair(local, uv, fixed, area, LIMIT, count)
        if "--down" in argv:
            places, why, report = repair_down(local, uv, fixed, area, LIMIT, count)
        line = f"{levels} nested triangles, {len(local)} triangles: Tutte's map has {sum(e > LIMIT for e in before)} above {LIMIT:g} (highest {max(before):.3g})"
        if places is None:
            print(line + f"; not repaired: {why}")
        else:
            after = [shen_energy(edge, *(places[x] for x in t)) for t in local]
            moved = all(places[b] == fixed[b] for b in fixed)
            print(line + f"; repaired: {sum(e > LIMIT for e in after)} above, highest {max(after):.3g}, "
                         f"{count['vertices collapsed and put back (W2, W3)']} vertices put back, border kept {moved}"
                  + (f"; own floor {report[0]:.3g}, limit kept {report[1]:g}" if "--down" in argv else ""))


if __name__ == "__main__":
    import sys
    main(sys.argv)
