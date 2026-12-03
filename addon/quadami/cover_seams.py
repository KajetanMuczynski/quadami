# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Quadami contributors
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program.  If not, see <https://www.gnu.org/licenses/>.

"""Seam snapping for the density preview's lines (docs/PREVIEW.md §4.9).

The plan's cover is the map before the rounding: across a seam its two
charts differ by a quarter turn and a translation t that is not a whole
number of quads, so the integer lines drawn on it jump there.  For the
lines only (the run is not touched), each seam's translation at the shown
scale k is moved to the nearest whole number, round(k t) / k, and the
change is spread over the charts as a smooth offset of the map: the offset
d per uv vertex minimises

    sum over chart edges |d_i - d_j|^2  +  W sum over seam corners |d_b - R d_a - (round(k t) / k - t)|^2

(plus a tiny |d|^2 so the solution is unique), solved by conjugate
gradients on the normal equations in numpy.  Where rounded translations do
not add up (around a few branch points of the seams, and at the poles
themselves) the least squares leaves a small residual there instead of a
jump along the whole seam.  The offset is linear in the seams' targets,
so the drawn map splits into k * (uv - G(t)) + G(round(k t)) (snap()): the
first part is solved once, the second only when a seam's rounding changes,
and in between the shader scales the map as before.
"""

import numpy as np

# The four quarter turns, R^r for r = 0..3.
ROTATIONS = np.array([[[1, 0], [0, 1]], [[0, -1], [1, 0]], [[-1, 0], [0, -1]], [[0, 1], [-1, 0]]], np.float64)

# Weight of a seam corner's condition against one chart edge's smoothness.
SEAM_WEIGHT = 10.0
# Keeps the system definite (a constant offset changes no seam).
REGULARIZER = 1e-6
# Relative residual and the iteration cap of the conjugate gradients.
TOLERANCE = 1e-4
MAX_ITERATIONS = 2000
# Corners whose two charts differ by less than this (in quads) share a uv vertex.
SAME_TOLERANCE = 1e-4


class SeamSnap:
    """The seams of one plan cover, and the snapped map at given scales.

    triangles: (F, 3) vertex indices; uvs: (F, 3, 2) map per corner, one
    unit one quad at the plan's count; island: (F,) island per triangle.
    """

    def __init__(self, triangles, uvs, island):
        triangles = np.asarray(triangles, np.int64).reshape(-1, 3)
        self.uvs = np.asarray(uvs, np.float64).reshape(-1, 3, 2)
        corner_uv = self.uvs.reshape(-1, 2)
        faces = len(triangles)
        corners = 3 * faces
        nxt = (np.arange(corners) // 3) * 3 + (np.arange(corners) % 3 + 1) % 3
        a = triangles.reshape(-1)
        b = a[nxt]
        # Half edge h runs a[h] -> b[h]; its twin runs b[h] -> a[h].
        vertices = int(triangles.max()) + 1 if faces else 0
        key = a * vertices + b
        order = np.argsort(key, kind="stable")
        sorted_key = key[order]
        twin_key = b * vertices + a
        at = np.searchsorted(sorted_key, twin_key)
        at = np.minimum(at, max(corners - 1, 0))
        found = (corners > 0) & (sorted_key[at] == twin_key) if corners else np.zeros(0, bool)
        twin = np.where(found, order[at], -1)
        h = np.nonzero((twin > np.arange(corners)))[0]
        o = twin[h]
        # In face A, h goes p -> q; in face B, o goes q -> p.
        a_p, a_q, b_q, b_p = h, nxt[h], o, nxt[o]
        d_a = corner_uv[a_q] - corner_uv[a_p]
        d_b = corner_uv[b_q] - corner_uv[b_p]
        errors = np.stack([np.linalg.norm(d_b - d_a @ ROTATIONS[r].T, axis=1) for r in range(4)], axis=1)
        r = np.argmin(errors, axis=1) if len(h) else np.zeros(0, np.int64)
        rot = ROTATIONS[r]
        t_p = corner_uv[b_p] - np.einsum("sij,sj->si", rot, corner_uv[a_p])
        t_q = corner_uv[b_q] - np.einsum("sij,sj->si", rot, corner_uv[a_q])
        same = (r == 0) & (np.abs(t_p).max(axis=1) < SAME_TOLERANCE) & (np.abs(t_q).max(axis=1) < SAME_TOLERANCE)
        # uv vertices: corners joined across edges where the charts agree.
        label = np.arange(corners)
        pairs = np.concatenate([np.stack([a_p[same], b_p[same]], 1), np.stack([a_q[same], b_q[same]], 1)])
        while len(pairs):
            low = np.minimum(label[pairs[:, 0]], label[pairs[:, 1]])
            changed = (label[pairs[:, 0]] != low) | (label[pairs[:, 1]] != low)
            if not changed.any():
                break
            np.minimum.at(label, pairs[:, 0], low)
            np.minimum.at(label, pairs[:, 1], low)
            label = label[label]
        _, self.uv_vertex = np.unique(label, return_inverse=True)
        self.uv_vertex = self.uv_vertex.reshape(-1)
        self.uv_vertex_count = int(self.uv_vertex.max()) + 1 if corners else 0
        seam = ~same
        self.seam_a = self.uv_vertex[np.concatenate([a_p[seam], a_q[seam]])]
        self.seam_b = self.uv_vertex[np.concatenate([b_p[seam], b_q[seam]])]
        self.seam_rotation = np.concatenate([rot[seam], rot[seam]])
        self.seam_translation = np.concatenate([t_p[seam], t_q[seam]])
        self.seam_island = np.asarray(island, np.int64)[np.concatenate([a_p[seam], a_q[seam]]) // 3]
        self._build_system()
        self.triangle_island = np.asarray(island, np.int64)
        self._key = None
        self._base = None
        self._rounded = None

    @property
    def seam_count(self):
        """Seam corner conditions (two per seam edge)."""
        return len(self.seam_a)

    def _build_system(self):
        n = self.uv_vertex_count
        c = self.uv_vertex.reshape(-1, 3)
        i = np.concatenate([c[:, 0], c[:, 1], c[:, 2]])
        j = np.concatenate([c[:, 1], c[:, 2], c[:, 0]])
        rows, cols, vals = [], [], []

        def block(p, q, m):
            # m: (k, 2, 2) added to the 2x2 block (p, q).
            for x in range(2):
                for y in range(2):
                    rows.append(2 * p + x)
                    cols.append(2 * q + y)
                    vals.append(m[:, x, y])

        eye = np.broadcast_to(np.eye(2), (len(i), 2, 2))
        block(i, i, eye)
        block(j, j, eye)
        block(i, j, -eye)
        block(j, i, -eye)
        w = SEAM_WEIGHT
        sa, sb, rot = self.seam_a, self.seam_b, self.seam_rotation
        seye = np.broadcast_to(np.eye(2), (len(sa), 2, 2))
        block(sb, sb, w * seye)
        block(sa, sa, w * np.einsum("sji,sjk->sik", rot, rot))
        block(sb, sa, -w * rot)
        block(sa, sb, -w * np.transpose(rot, (0, 2, 1)))
        diag = np.arange(2 * n)
        rows.append(diag)
        cols.append(diag)
        vals.append(np.full(2 * n, REGULARIZER))
        rows = np.concatenate(rows)
        cols = np.concatenate(cols)
        vals = np.concatenate(vals)
        nz = vals != 0
        rows, cols, vals = rows[nz], cols[nz], vals[nz]
        key = rows * (2 * n) + cols
        unique, inverse = np.unique(key, return_inverse=True)
        self._rows = unique // (2 * n)
        self._cols = unique % (2 * n)
        self._vals = np.bincount(inverse, weights=vals)
        self._diag = np.bincount(self._rows[self._rows == self._cols], weights=self._vals[self._rows == self._cols],
                                 minlength=2 * n)

    def _apply(self, x):
        return np.bincount(self._rows, weights=self._vals * x[self._cols], minlength=len(x))

    def rounding(self, island_scale):
        """The rounded seam translations, round(k t), at the scale k of each island."""
        k = np.asarray(island_scale, np.float64)[self.seam_island][:, None]
        return np.round(k * self.seam_translation)

    def base_uvs(self):
        """(F, 3, 2): the cover's map minus G(t), the smooth offset that
        would take every seam's translation to zero (solved once)."""
        if self._base is None:
            self._base = self._solve_seams(self.seam_translation, np.zeros((self.uv_vertex_count, 2)))
        return self.uvs - self._base[self.uv_vertex].reshape(-1, 3, 2)

    def snap(self, island_scale):
        """(F, 3, 2): G(round(k t)) at the scale k of each island, so the
        map drawn at scale k is k * base_uvs() + snap(k), and every seam is
        a whole number of quads there.  The system is linear and each island
        is its own block, so this is k (uv + G(round(k t)) / k - G(t)), the
        uv moved by the smooth offset that snaps the seams.  Solved again
        only when a seam's rounding changes."""
        rounded = self.rounding(island_scale)
        key = rounded.astype(np.int64).tobytes()
        if key != self._key:
            start = self._rounded if self._rounded is not None else np.zeros((self.uv_vertex_count, 2))
            self._rounded = self._solve_seams(rounded, start)
            self._key = key
        return self._rounded[self.uv_vertex].reshape(-1, 3, 2)

    def key(self, island_scale):
        """Changes exactly when snap() does."""
        return self.rounding(island_scale).astype(np.int64).tobytes()

    def _solve_seams(self, values, start):
        """G(values): the smooth offset whose seam conditions ask for
        `values` (per seam corner) as d_b - R d_a."""
        n = self.uv_vertex_count
        rhs = np.zeros((n, 2))
        w = SEAM_WEIGHT
        np.add.at(rhs, self.seam_b, w * values)
        np.add.at(rhs, self.seam_a, -w * np.einsum("sji,sj->si", self.seam_rotation, values))
        return self._solve(rhs.reshape(-1), start.reshape(-1)).reshape(n, 2)

    def _solve(self, rhs, x):
        """Jacobi-preconditioned conjugate gradients, warm started at x."""
        x = x.copy()
        norm = float(rhs @ rhs)
        if norm == 0.0:
            return np.zeros_like(rhs)
        inverse_diag = 1.0 / self._diag
        r = rhs - self._apply(x)
        z = r * inverse_diag
        p = z.copy()
        rz = float(r @ z)
        for _ in range(MAX_ITERATIONS):
            if float(r @ r) <= TOLERANCE * TOLERANCE * norm:
                break
            ap = self._apply(p)
            alpha = rz / float(p @ ap)
            x += alpha * p
            r -= alpha * ap
            z = r * inverse_diag
            rz_next = float(r @ z)
            p = z + (rz_next / rz) * p
            rz = rz_next
        return x

    def snapped_uvs(self, island_scale):
        """(F, 3, 2) map per corner with the seams snapped at these scales,
        in plan units (what the shader draws, over k)."""
        k = np.asarray(island_scale, np.float64)[self.triangle_island][:, None, None]
        with np.errstate(divide="ignore", invalid="ignore"):
            return np.where(k > 0, self.base_uvs() + self.snap(island_scale) / k, self.uvs)

    def jumps(self, uvs, island_scale):
        """Per seam corner: how far k (u_b - R u_a) is from whole quads, in quads."""
        corner_uv = np.asarray(uvs, np.float64).reshape(-1, 2)
        first = np.zeros(self.uv_vertex_count, np.int64)
        first[self.uv_vertex[::-1]] = np.arange(len(self.uv_vertex))[::-1]
        ua = corner_uv[first[self.seam_a]]
        ub = corner_uv[first[self.seam_b]]
        t = ub - np.einsum("sij,sj->si", self.seam_rotation, ua)
        k = np.asarray(island_scale, np.float64)[self.seam_island][:, None]
        return np.abs(k * t - np.round(k * t)).max(axis=1)
