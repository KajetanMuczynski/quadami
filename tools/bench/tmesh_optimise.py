#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Quadami contributors
"""Step O, version 1: an optimisation of each cell's map that keeps every triangle the right way round.

Rule and lines: `docs/research/tracks/step-o.md` (track step-o; research, TODO 5.7). In short:
  - per cell of `maps.out`, the classes not in `fixed` move; every class in `fixed` keeps its stored doubles;
  - energy of a cell: sum over its triangles of A_t * D_t, D_t the symmetric Dirichlet energy of the map from the
    triangle's surface triangle laid flat (`tmesh_floor.flat`), scaled by one factor per cell, sqrt(the cell's map
    area / its surface area), A_t the area of that scaled reference;
  - a triangle whose surface area is under 1e-12 of the solve's mean (or that `flat` cannot lay out) is out of the
    energy (plan rule P6) and only checked for orientation;
  - one projected Newton step per round (each triangle's 4 x 4 Hessian in J clamped to positive semi-definite),
    step bounded by the largest that flips no triangle (start at min(1, 0.9 of it)), halved up to 20 times, kept
    only if every triangle has positive area (exactly where under 1e-9 cells) and the cell's energy falls;
  - a cell stops after 300 rounds, when no step is kept, or after two rounds in a row that lower its energy by
    less than 1e-6 of it.
`check` recomputes lines O1 and O2 by another route (scalar `tmesh_repair.energy`, per triangle) after the fact.

Ideas taken, no code copied: metriko's `tutte_slim.h` (MPL-2.0, read at 7932da98): the area-weighted energy, a
step bounded before any triangle flips, stop after two short steps. Garanzha et al. 2021: a positive definite
stand-in for the Hessian.

    tmesh_optimise.py RUN_DIR SET [--limit N]     # runs O on every solve's maps and prints O1, O2 and the energy
"""
import collections
import json
import math
import sys
import time

import numpy as np
import scipy.sparse
import scipy.sparse.linalg

from tmesh_floor import flat
from tmesh_repair import SMALL, energy, exactly_positive

OUT_OF_ENERGY = 1e-12   # P6: surface area under this times the solve's mean surface triangle area
ROUNDS = 300            # P6
HALVINGS = 20           # P6
FALL = 1e-6             # relative fall under which a round counts as short; two in a row stop the cell
BOUND = 0.9             # the first step is this part of the largest step that flips no triangle
REGULAR = 1e-8          # times the largest diagonal entry, added to the diagonal

# Hessian of det J in vec(J) = (J00, J01, J10, J11)
DET2 = np.array([[0, 0, 0, 1], [0, 0, -1, 0], [0, -1, 0, 0], [1, 0, 0, 0]], dtype=float)


def surface_areas(maps):
    """Per cell, per triangle: the flat surface triangle (or None) and its area; and the solve's mean area."""
    out, total, n = [], 0.0, 0
    for cell, uv, local, _, _, place3, _, _ in maps.out:
        rows = []
        for t in local:
            f = flat(*(place3[x] for x in t))
            a = 0.5 * f[0][0] * f[1][1] if f is not None else 0.0
            rows.append((f, a))
            total += a
            n += 1
        out.append(rows)
    return out, (total / n if n else 0.0)


class CellProblem:
    """One cell: the places, the triangles, the references of the triangles in the energy."""

    def __init__(self, uv, local, fixed, flats, mean):
        self.names = sorted(uv)
        at = {c: k for k, c in enumerate(self.names)}
        self.tri = np.array([[at[c] for c in t] for t in local], dtype=np.int64).reshape(-1, 3)
        self.x = np.array([uv[c] for c in self.names], dtype=float).reshape(-1, 2)
        self.free = np.array([c not in fixed for c in self.names])
        self.var = -np.ones(len(self.names), dtype=np.int64)
        self.var[self.free] = np.arange(int(self.free.sum()))
        live = np.array([f is not None and a >= OUT_OF_ENERGY * mean and a > 0.0 for f, a in flats], dtype=bool)
        self.live = live
        mapped = float(self.areas(self.x).sum())
        surface = sum(a for (f, a), keep in zip(flats, live) if keep)
        self.scale = math.sqrt(mapped / surface) if surface > 0.0 and mapped > 0.0 else 1.0
        P = np.zeros((len(local), 2, 2))
        for k, (f, _) in enumerate(flats):
            if live[k]:
                P[k] = [[f[0][0] * self.scale, f[1][0] * self.scale], [0.0, f[1][1] * self.scale]]
            else:
                P[k] = np.eye(2)
        self.P = P
        self.weight = np.where(live, 0.5 * (P[:, 0, 0] * P[:, 1, 1] - P[:, 0, 1] * P[:, 1, 0]), 0.0)
        self.Pinv = np.linalg.inv(P)
        # d vec(J) / d (x0, y0, x1, y1, x2, y2): J = Q Pinv, Q's columns x1 - x0 and x2 - x0
        B = np.zeros((len(local), 4, 6))
        for a in range(2):
            for b in range(2):
                B[:, 2 * a + b, 2 * 1 + a] = self.Pinv[:, 0, b]
                B[:, 2 * a + b, 2 * 2 + a] = self.Pinv[:, 1, b]
                B[:, 2 * a + b, 2 * 0 + a] = -(self.Pinv[:, 0, b] + self.Pinv[:, 1, b])
        self.B = B

    def areas(self, x):
        a, b, c = x[self.tri[:, 0]], x[self.tri[:, 1]], x[self.tri[:, 2]]
        return 0.5 * ((b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (b[:, 1] - a[:, 1]) * (c[:, 0] - a[:, 0]))

    def jacobians(self, x):
        a, b, c = x[self.tri[:, 0]], x[self.tri[:, 1]], x[self.tri[:, 2]]
        Q = np.stack([b - a, c - a], axis=2)           # columns q1, q2
        return Q @ self.Pinv

    def per_triangle(self, x):
        """D_t of every triangle in the energy (inf where its Jacobian's determinant is zero or less)."""
        J = self.jacobians(x)[self.live]
        d = J[:, 0, 0] * J[:, 1, 1] - J[:, 0, 1] * J[:, 1, 0]
        F = (J * J).sum(axis=(1, 2))
        with np.errstate(divide="ignore", invalid="ignore"):
            return np.where(d > 0.0, F * (1.0 + 1.0 / (d * d)), np.inf)

    def energy(self, x):
        D = self.per_triangle(x)
        if not np.all(np.isfinite(D)):
            return math.inf
        return float((self.weight[self.live] * D).sum())

    def positive(self, x):
        """Every triangle of positive area; exactly from the doubles where the float area is under SMALL."""
        area = self.areas(x)
        if np.any(np.isnan(area)):
            return False
        for k in np.nonzero(area < SMALL)[0]:
            if not exactly_positive(*(tuple(x[v]) for v in self.tri[k])):
                return False
        return True

    def direction(self, x):
        """The projected Newton direction over the free places, or None."""
        n = int(self.free.sum())
        live = np.nonzero(self.live)[0]
        J = self.jacobians(x)[live]
        j = J.reshape(-1, 4)
        d = j[:, 0] * j[:, 3] - j[:, 1] * j[:, 2]
        if np.any(d <= 0.0):
            return None
        F = (j * j).sum(axis=1)
        c = np.stack([j[:, 3], -j[:, 2], -j[:, 1], j[:, 0]], axis=1)    # d det / d vec(J)
        g0, g1, g2 = 1.0 / d ** 2, -2.0 / d ** 3, 6.0 / d ** 4
        grad = 2.0 * j * (1.0 + g0)[:, None] + (F * g1)[:, None] * c
        H = (2.0 * (1.0 + g0))[:, None, None] * np.eye(4) \
            + (2.0 * g1)[:, None, None] * (j[:, :, None] * c[:, None, :] + c[:, :, None] * j[:, None, :]) \
            + (F * g2)[:, None, None] * (c[:, :, None] * c[:, None, :]) + (F * g1)[:, None, None] * DET2
        w, V = np.linalg.eigh(H)
        H = (V * np.maximum(w, 0.0)[:, None, :]) @ V.transpose(0, 2, 1)
        B, wt = self.B[live], self.weight[live]
        gx = wt[:, None] * np.einsum("tij,ti->tj", B, grad)
        Hx = wt[:, None, None] * np.einsum("tki,tkl,tlj->tij", B, H, B)
        vt = self.var[self.tri[live]]
        dof = np.empty((len(live), 6), dtype=np.int64)
        dof[:, 0::2], dof[:, 1::2] = 2 * vt, 2 * vt + 1
        dof[np.repeat(vt < 0, 2, axis=1)] = -1
        rhs = np.zeros(2 * n)
        keep = dof >= 0
        np.add.at(rhs, dof[keep], -gx[keep])
        rows = np.broadcast_to(dof[:, :, None], Hx.shape)
        cols = np.broadcast_to(dof[:, None, :], Hx.shape)
        both = (rows >= 0) & (cols >= 0)
        K = scipy.sparse.coo_matrix((Hx[both], (rows[both], cols[both])), shape=(2 * n, 2 * n)).tocsc()
        diag = K.diagonal()
        top = float(diag.max()) if len(diag) else 0.0
        if not top > 0.0 or not math.isfinite(top):
            return None
        K = K + scipy.sparse.identity(2 * n, format="csc") * (REGULAR * top)
        step = scipy.sparse.linalg.splu(K).solve(rhs)
        if not np.all(np.isfinite(step)):
            return None
        out = np.zeros_like(x)
        out[self.free] = step.reshape(-1, 2)
        return out

    def largest_step(self, x, dx):
        """The smallest positive s at which a triangle's area along x + s dx reaches zero (inf if none)."""
        a, b, c = x[self.tri[:, 0]], x[self.tri[:, 1]], x[self.tri[:, 2]]
        da, db, dc = dx[self.tri[:, 0]], dx[self.tri[:, 1]], dx[self.tri[:, 2]]
        e1, e2, f1, f2 = b - a, c - a, db - da, dc - da

        def cross(u, v):
            return u[:, 0] * v[:, 1] - u[:, 1] * v[:, 0]
        k0, k1, k2 = cross(e1, e2), cross(e1, f2) + cross(f1, e2), cross(f1, f2)
        best = math.inf
        for s0, s1, s2 in zip(k0, k1, k2):
            if abs(s2) <= 1e-300:
                roots = [-s0 / s1] if s1 != 0.0 else []
            else:
                disc = s1 * s1 - 4.0 * s2 * s0
                if disc < 0.0:
                    continue
                r = math.sqrt(disc)
                q = -0.5 * (s1 + math.copysign(r, s1))
                roots = [q / s2] + ([s0 / q] if q != 0.0 else [])
            for root in roots:
                if 0.0 < root < best:
                    best = root
        return best

    def run(self, count):
        """Optimises in place. Returns (energy before, energy after, rounds, why it stopped)."""
        start = self.energy(self.x)
        if not math.isfinite(start):
            return start, start, 0, "energy at start not finite"
        if not self.free.any():
            return start, start, 0, "nothing to move"
        now, short = start, 0
        for done in range(ROUNDS):
            dx = self.direction(self.x)
            if dx is None:
                return start, now, done, "no step kept"
            s = min(1.0, BOUND * self.largest_step(self.x, dx))
            kept = False
            for _ in range(HALVINGS + 1):
                there = self.x.copy()
                there[self.free] = self.x[self.free] + s * dx[self.free]
                e = self.energy(there)
                if e < now and self.positive(there):
                    kept = True
                    break
                s *= 0.5
            if not kept:
                return start, now, done, "no step kept"
            fall = (now - e) / now
            self.x, now = there, e
            short = short + 1 if fall < FALL else 0
            if short == 2:
                return start, now, done + 1, "two short rounds"
        return start, now, ROUNDS, "300 rounds"

    def places(self):
        return {c: (float(self.x[k, 0]), float(self.x[k, 1])) for k, c in enumerate(self.names)}


def optimise(maps, count):
    """Step O on every cell of `maps.out`, in place. Returns the per-solve report (before and after)."""
    flats, mean = surface_areas(maps)
    report = {"before": [], "after": [], "cells": len(maps.out)}
    t0 = time.process_time()
    for n, (entry, rows) in enumerate(zip(maps.out, flats)):
        cell, uv, local, reference, vertex_of, place3, fixed, on_side = entry
        problem = CellProblem(uv, local, fixed, rows, mean)
        count["triangles out of the energy (P6)"] += int((~problem.live).sum())
        report["before"].extend(problem.per_triangle(problem.x).tolist())
        _, _, rounds, why = problem.run(count)
        count["cells stopped: " + why] += 1
        count["rounds"] += rounds
        report["after"].extend(problem.per_triangle(problem.x).tolist())
        uv.update({c: p for c, p in problem.places().items() if c not in fixed})
    report["seconds"] = time.process_time() - t0
    return report


def cell_energy(uv, local, rows, mean):
    """The cell's energy by another route: scalar, per triangle, with `tmesh_repair.energy`."""
    mapped = surface = 0.0
    for t, (f, a) in zip(local, rows):
        p, q, r = (uv[x] for x in t)
        mapped += 0.5 * ((q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0]))
        if f is not None and a >= OUT_OF_ENERGY * mean and a > 0.0:
            surface += a
    k = math.sqrt(mapped / surface) if surface > 0.0 and mapped > 0.0 else 1.0
    total = 0.0
    for t, (f, a) in zip(local, rows):
        if f is None or not (a >= OUT_OF_ENERGY * mean and a > 0.0):
            continue
        p, q, r = (uv[x] for x in t)
        total += a * k * k * energy((f[0][0] * k, 0.0), (f[1][0] * k, f[1][1] * k),
                                    (q[0] - p[0], q[1] - p[1]), (r[0] - p[0], r[1] - p[1]))
    return total


def snapshot(maps):
    """What O1 and O2 compare: per cell, its places as they are."""
    return [dict(uv) for _, uv, *_ in maps.out]


def check(maps, before):
    """Lines O1 and O2, recomputed after O from `maps.out` and the snapshot taken before."""
    flats, mean = surface_areas(maps)
    out = collections.Counter({"O1: triangles of area zero or less": 0, "O1: cells whose energy rose": 0,
                               "O2: border places changed": 0})
    for (cell, uv, local, _, _, _, fixed, _), rows, old in zip(maps.out, flats, before):
        for t in local:
            a, b, c = (uv[x] for x in t)
            area = 0.5 * ((b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]))
            if area < SMALL and not exactly_positive(a, b, c):
                out["O1: triangles of area zero or less"] += 1
        e0, e1 = cell_energy(old, local, rows, mean), cell_energy(uv, local, rows, mean)
        out["O1: cells whose energy rose"] += int(e1 > e0)
        out["O2: border places changed"] += sum(1 for v in fixed
                                                 if (uv[v][0].hex(), uv[v][1].hex()) != (old[v][0].hex(), old[v][1].hex()))
    return out


def summary_of(values):
    finite = [v for v in values if math.isfinite(v)]
    return {"highest": max(values) if values else None, "median": float(np.median(finite)) if finite else None,
            "not finite": len(values) - len(finite)}


def main(argv):
    import tmesh_embed as E
    import tmesh_zero as Z
    run_dir, set_name = argv[1], argv[2]
    limit = int(argv[argv.index("--limit") + 1]) if "--limit" in argv else None
    total, solves = collections.Counter(), 0
    for name, index, record in E.records(run_dir, set_name):
        if not record.get("tq_dump") or (limit is not None and solves >= limit):
            continue
        g, dump = E.parse(record["tgeom"]), json.loads(record["tq_dump"])
        zero = Z.Zero(g, *Z.embeddings(g, "split"), dump)
        if zero.run():
            continue
        reading, _ = zero.read()
        maps = Z.ZeroMaps(zero, g["unit"])
        maps.run(reading)
        solves += 1
        before, count = snapshot(maps), collections.Counter()
        report = optimise(maps, count)
        lines = check(maps, before)
        total.update(count)
        total.update(lines)
        print(f"{name}#{index}: {report['cells']} cells, {report['seconds']:.1f} s; D before {summary_of(report['before'])}, "
              f"after {summary_of(report['after'])}; {dict(lines)}; {dict(count)}", flush=True)
    print(f"\n{run_dir}/{set_name}: {solves} solves")
    for k in sorted(total):
        print(f"  {k}: {total[k]}")


if __name__ == "__main__":
    main(sys.argv)
