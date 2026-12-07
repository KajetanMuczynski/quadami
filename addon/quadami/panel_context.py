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

"""What the panel says about the object around it (TODO G16): why Remesh is
greyed, that only the active object is remeshed, and whether a result was
changed since its run. No bpy here, so it is tested without Blender; the
caller passes plain values."""

import hashlib

import numpy as np

# Object types Blender converts to a mesh with Object > Convert > Mesh.
CONVERTIBLE = {"CURVE": "curve", "FONT": "text", "SURFACE": "surface", "META": "metaball",
               "CURVES": "hair curves"}

MODE_NAMES = {"EDIT_MESH": "Edit Mode", "SCULPT": "Sculpt Mode", "PAINT_VERTEX": "Vertex Paint Mode",
              "PAINT_WEIGHT": "Weight Paint Mode", "PAINT_TEXTURE": "Texture Paint Mode",
              "SCULPT_CURVES": "Sculpt Mode", "EDIT_CURVE": "Edit Mode", "EDIT_TEXT": "Edit Mode",
              "EDIT_SURFACE": "Edit Mode", "EDIT_METABALL": "Edit Mode", "EDIT_CURVES": "Edit Mode",
              "POSE": "Pose Mode", "EDIT_ARMATURE": "Edit Mode", "EDIT_LATTICE": "Edit Mode",
              "PARTICLE": "Particle Edit Mode"}


def blocker(name, kind, mode):
    """Why Remesh (and Preview Density) cannot run on the active object, or
    None. name and kind: the active object's name and type (None if there is
    none); mode: context.mode."""
    if kind is None:
        return "Select a mesh object to remesh"
    if kind in CONVERTIBLE:
        return "\"%s\" is a %s: convert it first (Object > Convert > Mesh)" % (name, CONVERTIBLE[kind])
    if kind != "MESH":
        return "\"%s\" is not a mesh" % name
    if mode != "OBJECT":
        mode_name = MODE_NAMES.get(mode, mode.replace("_", " ").title())
        return ("Remesh works in Object Mode: switch from %s with the mode menu at the top left of "
                "the 3D Viewport (Tab leaves Edit Mode)" % mode_name)
    return None


def others_note(name, others):
    """Note when more objects are selected than the active one, else None."""
    if others <= 0:
        return None
    return ("Only the active object \"%s\" is remeshed, not the %d other selected object%s"
            % (name, others, "" if others == 1 else "s"))


def fingerprint(positions, face_sizes):
    """A short id of a mesh's vertex positions and face sizes (float32 and
    int32 arrays as Blender's foreach_get fills them). Any moved vertex,
    added or removed face changes it."""
    digest = hashlib.blake2b(digest_size=12)
    for array in (np.ascontiguousarray(positions, dtype=np.float32),
                  np.ascontiguousarray(face_sizes, dtype=np.int32)):
        digest.update(np.int64(array.size).tobytes())
        digest.update(array.tobytes())
    return digest.hexdigest()


def edited_note(source_name):
    """Note on a result whose mesh changed since its run."""
    return ("This result was changed since its remesh. Remesh runs on the original \"%s\" again and "
            "hides this result (your changes stay in it). Clear Source to remesh this result itself"
            % source_name)
