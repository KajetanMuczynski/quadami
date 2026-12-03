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

"""Whether a mesh's materials read image textures through its UV map: the
result copies the materials (Keep from Original), and without UV Maps those
textures come out wrong. No bpy here (duck-typed node trees), so it is
tested without Blender."""

# Node groups nested deeper than this are not searched (a cycle cannot
# occur in Blender, the bound only keeps a broken file from hanging draw).
MAX_DEPTH = 8

# Texture Coordinate outputs that do not read a UV map.
NON_UV_COORDINATES = frozenset(("Generated", "Normal", "Object", "Camera", "Window", "Reflection"))

WARNING = "Image textures need UV Maps: without them the result's textures look wrong"


def _uses_uv(node, depth=0):
    """Whether the vector reaching an image texture node comes from a UV
    map: unlinked (the active UV map), or through Mapping and similar nodes
    from anything but a non-UV Texture Coordinate output. Box and sphere
    projections still read coordinates, so only an explicit non-UV source
    counts as not needing UVs."""
    vector = node.inputs.get("Vector")
    if vector is None or not vector.is_linked or depth > MAX_DEPTH:
        return True
    link = vector.links[0]
    source = link.from_node
    if source.type == "TEX_COORD":
        return link.from_socket.name not in NON_UV_COORDINATES
    if source.type in ("MAPPING", "VECT_TRANSFORM", "REROUTE"):
        return _uses_uv(source, depth + 1)
    return True


def _tree_uses_uv_images(tree, depth=0):
    if tree is None or depth > MAX_DEPTH:
        return False
    for node in tree.nodes:
        if node.type == "TEX_IMAGE" and node.image is not None and _uses_uv(node):
            return True
        if node.type == "GROUP" and _tree_uses_uv_images(node.node_tree, depth + 1):
            return True
    return False


def uses_uv_images(materials):
    """Whether any of the materials (None entries allowed, as empty slots)
    reads an image texture through UV coordinates."""
    return any(material is not None and getattr(material, "use_nodes", True)
               and _tree_uses_uv_images(material.node_tree) for material in materials)


def needs_uv_warning(source_mesh, shown_mesh, keep_attributes, keep_uvs):
    """The panel warns when the result copies the source's materials but
    not its UV maps, the materials read image textures through UVs and the
    source has a UV map to copy. shown_mesh is the mesh of the active object
    (the source itself, or a result): a result that already has a UV map
    (kept, or unwrapped by hand) needs no warning."""
    if not keep_attributes or keep_uvs or not len(source_mesh.uv_layers):
        return False
    if shown_mesh is not source_mesh and len(shown_mesh.uv_layers):
        return False
    return uses_uv_images(source_mesh.materials)
