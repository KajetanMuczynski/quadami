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

"""Tests of the low Target Quads warning for handles (handles.py), without Blender."""

import os
import sys
import unittest

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "quadami"))
import handles  # noqa: E402


def grid_quads(nu, nv, wrap_u, wrap_v):
    """Quads of an nu x nv grid, wrapped in u and/or v."""
    def vid(i, j):
        return (i % nu) * nv + (j % nv)
    quads = []
    for i in range(nu if wrap_u else nu - 1):
        for j in range(nv if wrap_v else nv - 1):
            quads.append((vid(i, j), vid(i + 1, j), vid(i + 1, j + 1), vid(i, j + 1)))
    return nu * nv, quads


def stats(parts):
    """Islands of several (vertex count, faces) parts, as Blender gives them:
    edges, faces on each edge, one vertex per face, unit face areas."""
    edges, face_vertex, offset = {}, [], 0
    for count, faces in parts:
        for face in faces:
            face = [v + offset for v in face]
            face_vertex.append(face[0])
            for a, b in zip(face, face[1:] + face[:1]):
                key = (min(a, b), max(a, b))
                edges[key] = edges.get(key, 0) + 1
        offset += count
    keys = sorted(edges)
    return handles.Islands(offset, np.array(keys), np.array([edges[k] for k in keys]), np.array(face_vertex),
                           np.ones(len(face_vertex)))


def connected_sum(count, faces, other_count, other_faces):
    """Two closed quad meshes joined by a tube: remove a face of each and
    bridge the two square holes (adds one handle's worth: chi drops by 2)."""
    first, second = list(faces[:-1]), [tuple(v + count for v in f) for f in other_faces[:-1]]
    a, b = faces[-1], tuple(v + count for v in other_faces[-1])
    bridge = [(a[k], a[(k + 1) % 4], b[(3 - k - 1) % 4], b[(3 - k) % 4]) for k in range(4)]
    return count + other_count, first + second + bridge


class HandlesTest(unittest.TestCase):
    def test_torus_and_sphere_have_no_chi(self):
        islands = stats([grid_quads(8, 6, True, True)])
        self.assertEqual(list(islands.chi), [0])
        # A cube: chi 2, genus 0.
        cube = [(0, 1, 2, 3), (4, 7, 6, 5), (0, 4, 5, 1), (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0)]
        self.assertEqual(list(stats([(8, cube)]).chi), [0])

    def test_double_torus(self):
        n, f = grid_quads(8, 6, True, True)
        islands = stats([connected_sum(n, f, n, f)])
        self.assertEqual(list(islands.chi), [2])

    def test_open_sheet_holes_do_not_count(self):
        # A cylinder (open tube): chi 0 with two boundary loops; capped, a sphere.
        islands = stats([grid_quads(8, 5, True, False)])
        self.assertEqual(list(islands.chi), [0])

    def test_islands_separate(self):
        n, f = grid_quads(8, 6, True, True)
        genus3_n, genus3_f = connected_sum(*connected_sum(n, f, n, f), n, f)
        islands = stats([(genus3_n, genus3_f), grid_quads(8, 6, True, True)])
        self.assertEqual(sorted(islands.chi), [0, 4])
        self.assertAlmostEqual(islands.share.sum(), 1.0)

    def test_needed_quads_and_text(self):
        n, f = grid_quads(8, 6, True, True)
        mesh = (n, f)
        for _ in range(4):
            mesh = connected_sum(*mesh, n, f)
        islands = stats([mesh])
        self.assertEqual(list(islands.chi), [8])
        needed, chi = handles.needed_quads(islands)
        self.assertEqual((needed, chi), (handles.QUADS_PER_HANDLE_CHI * 8, 8))
        self.assertIsNotNone(handles.warning_text(islands, needed - 1))
        self.assertIsNone(handles.warning_text(islands, needed))
        # Edge Scaling 2 makes quads 4x larger: four times the target.
        self.assertEqual(handles.needed_quads(islands, edge_scaling=2.0)[0], 4 * needed)

    def test_genus_one_is_not_warned(self):
        islands = stats([grid_quads(8, 6, True, True)])
        self.assertEqual(handles.needed_quads(islands), (0, 0))
        self.assertIsNone(handles.warning_text(islands, 1))

    def test_share_scales_need(self):
        n, f = grid_quads(8, 6, True, True)
        mesh = (n, f)
        for _ in range(4):
            mesh = connected_sum(*mesh, n, f)
        big = grid_quads(40, 40, True, True)
        islands = stats([mesh, big])
        share = islands.share[np.argmax(islands.chi)]
        self.assertEqual(handles.needed_quads(islands)[0], int(np.ceil(handles.QUADS_PER_HANDLE_CHI * 8 / share)))

    def test_non_manifold_island_is_skipped(self):
        # Three quads on one edge.
        faces = [(0, 1, 2, 3), (0, 1, 4, 5), (0, 1, 6, 7)]
        self.assertEqual(list(stats([(8, faces)]).chi), [0])


if __name__ == "__main__":
    unittest.main()
