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

"""The panel's warning that Target Quads is too low for a mesh's handles
(holes through it, as in a perforated plate or a boot's lace eyelets).
No bpy in here.

A closed quad mesh of Euler characteristic chi < 0 needs irregular vertices
summing to 4|chi| of valence excess, and they cannot sit closer than about a
quad apart, so an island with many handles needs many quads.  Below the
core's hard bound (3|chi|, autoremesher.cpp minimumQuadsPerNegativeEuler)
the island goes straight to its envelope, which closes the holes; somewhat
above it the run often closes some holes anyway.  The warning compares each
island's share of Target Quads (by area, as the core plans it) with
QUADS_PER_HANDLE_CHI x |chi| of the island with its open boundaries capped,
so the holes of an open sheet do not count, only the handles.
"""

import numpy as np

# Below this many quads per unit of |chi| each mesh of the `handles` bench
# set with |chi| >= 8 lost handles in at least 2 of 6 replicates
# (TODO 2.34).  It is a floor, not enough: small holes need far more (a
# boot's lace eyelets still lose some at 250 |chi|).
QUADS_PER_HANDLE_CHI = 10


def _components(count, edges):
    """Labels 0..k-1 of the connected components of `count` vertices joined
    by `edges` (E, 2), and k."""
    label = np.arange(count, dtype=np.int64)
    if len(edges):
        a, b = edges[:, 0].astype(np.int64), edges[:, 1].astype(np.int64)
        while True:
            la, lb = label[a], label[b]
            low = np.minimum(la, lb)
            changed = np.any(la != lb)
            np.minimum.at(label, la, low)
            np.minimum.at(label, lb, low)
            while True:
                jumped = label[label]
                if np.array_equal(jumped, label):
                    break
                label = jumped
            if not changed:
                break
    _roots, label = np.unique(label, return_inverse=True)
    return label.reshape(-1), len(_roots)


class Islands:
    """Per island of a mesh: |chi| with boundaries capped (0 for an island
    of genus 0 or 1, or one with non-manifold edges, whose chi says
    nothing), and its share of the mesh's area."""

    def __init__(self, vertex_count, edges, edge_faces, face_vertex, face_area):
        """edges (E, 2) vertex pairs; edge_faces (E,) faces on each edge;
        face_vertex (F,) one vertex of each face; face_area (F,)."""
        edges = np.asarray(edges, dtype=np.int64).reshape(-1, 2)
        edge_faces = np.asarray(edge_faces, dtype=np.int64)
        face_vertex = np.asarray(face_vertex, dtype=np.int64)
        face_area = np.asarray(face_area, dtype=np.float64)
        label, count = _components(vertex_count, edges)
        used = np.zeros(vertex_count, dtype=bool)
        used[edges.reshape(-1)] = True
        used[face_vertex] = True
        vertices = np.bincount(label[used], minlength=count)
        edge_island = label[edges[:, 0]] if len(edges) else np.zeros(0, dtype=np.int64)
        face_island = label[face_vertex]
        faces = np.bincount(face_island, minlength=count)
        chi = vertices - np.bincount(edge_island, minlength=count) + faces
        # Boundary loops: components of the boundary edges' own graph.
        boundary = edges[edge_faces == 1]
        loops = np.zeros(count, dtype=np.int64)
        if len(boundary):
            ends, inverse = np.unique(boundary.reshape(-1), return_inverse=True)
            loop_label, loop_count = _components(len(ends), inverse.reshape(-1, 2))
            loop_island = np.zeros(loop_count, dtype=np.int64)
            loop_island[loop_label] = label[ends]
            loops = np.bincount(loop_island, minlength=count)
        manifold = np.bincount(edge_island[edge_faces > 2], minlength=count) == 0
        capped = chi + loops
        self.chi = np.where(manifold & (faces > 0), np.maximum(-capped, 0), 0)
        area = np.bincount(face_island, weights=face_area, minlength=count)
        total = area.sum()
        self.share = area / total if total > 0 else np.zeros(count)


def needed_quads(islands, edge_scaling=1.0, per_chi=QUADS_PER_HANDLE_CHI):
    """The Target Quads at which every island gets per_chi x |chi| quads, and
    the |chi| of those islands summed; (0, 0) if no island has handles that
    need quads (genus 2 or more)."""
    warned = (islands.chi > 0) & (islands.share > 0)
    if not warned.any():
        return 0, 0
    scale = max(edge_scaling, 1e-6) ** 2
    need = per_chi * islands.chi[warned] * scale / islands.share[warned]
    return int(np.ceil(need.max())), int(islands.chi[warned].sum())


def warning_text(islands, target_quads, edge_scaling=1.0):
    """The panel line if Target Quads is too low for the mesh's handles,
    else None."""
    needed, chi = needed_quads(islands, edge_scaling)
    if not needed or target_quads >= needed:
        return None
    handles = chi // 2 + 1
    return ("About %s holes or handles go through the mesh: below %s quads some of them close over or "
            "tear, and small ones need several times more" % (format(handles, ","), format(needed, ",")))
