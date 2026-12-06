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
textures come out wrong. Also whether they carry a normal map, which was made
for the original's surface and does not fit the result's. No bpy here
(duck-typed node trees), so it is tested without Blender."""

# Node groups nested deeper than this are not searched (a cycle cannot
# occur in Blender, the bound only keeps a broken file from hanging draw).
MAX_DEPTH = 8

# Texture Coordinate outputs that do not read a UV map.
NON_UV_COORDINATES = frozenset(("Generated", "Normal", "Object", "Camera", "Window", "Reflection"))

WARNING = "Image textures need UV Maps: without them the result's textures look wrong"

NORMAL_MAP_NOTE = ("The original's normal map was made for its own surface and adds almost nothing on the "
                   "result: bake a new one (User Guide, Textures)")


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


def _image_feeds(socket, depth=0):
    """Whether an image texture reaches this input socket, through reroutes,
    colour nodes or node groups' insides alike: any linked image counts."""
    if not socket.is_linked or depth > MAX_DEPTH:
        return False
    source = socket.links[0].from_node
    if source.type == "TEX_IMAGE":
        return source.image is not None
    if source.type == "GROUP":
        return _tree_has_image(source.node_tree, depth + 1)
    return any(_image_feeds(upstream, depth + 1) for upstream in source.inputs)


def _tree_has_image(tree, depth):
    return tree is not None and depth <= MAX_DEPTH and any(
        node.type == "TEX_IMAGE" and node.image is not None or
        node.type == "GROUP" and _tree_has_image(node.node_tree, depth + 1) for node in tree.nodes)


def _tree_has_normal_map(tree, depth=0):
    if tree is None or depth > MAX_DEPTH:
        return False
    for node in tree.nodes:
        if node.type == "NORMAL_MAP":
            color = node.inputs.get("Color")
            if color is not None and _image_feeds(color):
                return True
        if node.type == "GROUP" and _tree_has_normal_map(node.node_tree, depth + 1):
            return True
    return False


def uses_normal_map(materials):
    """Whether any of the materials (None entries allowed) has a Normal Map
    node fed by an image texture."""
    return any(material is not None and getattr(material, "use_nodes", True)
               and _tree_has_normal_map(material.node_tree) for material in materials)


def needs_normal_map_note(source_mesh, shown_mesh, keep_attributes):
    """The panel notes that the original's normal map does not fit the
    result. On the source (or any object that is not a result), while Keep
    from Original copies its materials; on a result, while the result still
    uses one of the source's materials (the bake workflow gives it new ones,
    which ends the note), whatever the setting is now."""
    if shown_mesh is source_mesh:
        return keep_attributes and uses_normal_map(source_mesh.materials)
    shared = [material for material in shown_mesh.materials
              if material is not None and material in list(source_mesh.materials)]
    return uses_normal_map(shared)
