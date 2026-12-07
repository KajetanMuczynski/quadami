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

"""Prepare Bake (bake.py) in real Blender, without the remesher: a painted
UV sphere as the original, an ico sphere of the same shape standing in for
its result. After Prepare Bake, Blender's own Bake button (the operator
invoked with the scene's Bake Type, the rest from the scene) must give the painted
colours and a flat tangent normal map; then Bake from Original does it in one
go and puts the original back. blender_smoke.py calls check()."""

import bpy
import numpy as np

RED, BLUE = (0.8, 0.05, 0.05, 1.0), (0.05, 0.1, 0.8, 1.0)


def _pixel_at_faces(result, image, faces):
    """The image's colour at each face's UV centre (nearest pixel)."""
    mesh = result.data
    uv = np.empty(len(mesh.loops) * 2)
    mesh.uv_layers.active.data.foreach_get("uv", uv)
    uv = uv.reshape(-1, 2)
    width, height = image.size
    pixels = np.empty(width * height * 4, dtype=np.float32)
    image.pixels.foreach_get(pixels)
    pixels = pixels.reshape(height, width, 4)
    colours = []
    for face in faces:
        u, v = uv[face.loop_start:face.loop_start + face.loop_total].mean(axis=0)
        colours.append(pixels[min(int(v * height), height - 1), min(int(u * width), width - 1)])
    return np.array(colours)


def _check_colours(result, image):
    """Faces on top baked red, below blue: the paint reached the image."""
    top = [f for f in result.data.polygons if f.center.z > 0.3]
    bottom = [f for f in result.data.polygons if f.center.z < -0.3]
    for faces, (r, g, b, _a) in ((top, RED), (bottom, BLUE)):
        got = _pixel_at_faces(result, image, faces)[:, :3]
        # sRGB image, linear paint: compare after the same transfer.
        want = np.array([r, g, b]) ** (1 / 2.2)
        assert np.median(np.abs(got - want).max(axis=1)) < 0.1, (np.median(got, axis=0), want)


def _select_only(active):
    for obj in bpy.context.view_layer.objects:
        obj.select_set(obj == active)
    bpy.context.view_layer.objects.active = active


def check(addon):
    bake = addon.bake
    textures = addon.textures
    scene = bpy.context.scene
    engine = scene.render.engine
    if bpy.context.object is not None and bpy.context.object.mode != "OBJECT":
        bpy.ops.object.mode_set(mode="OBJECT")

    # The original: painted red on top, blue below, with Blender's plain
    # default material (which does not read the paint), hidden by Remesh.
    bpy.ops.mesh.primitive_uv_sphere_add(segments=64, ring_count=32, location=(3.0, 1.0, 0.5))
    source = bpy.context.active_object
    source.data.shade_smooth()
    plain = bpy.data.materials.new("Plain")
    plain.use_nodes = True
    source.data.materials.append(plain)
    paint = source.data.color_attributes.new("Paint", "FLOAT_COLOR", "POINT")
    paint.data.foreach_set("color", np.array([RED if v.co.z > 0 else BLUE for v in source.data.vertices]).ravel())
    source.data.color_attributes.active_color = paint
    # The stand-in result: same sphere, other faces, the copied material and
    # a kept UV map, its Source set as Remesh sets it.
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=4, location=(3.0, 1.0, 0.5))
    result = bpy.context.active_object
    result.data.shade_smooth()
    result.data.materials.append(plain)
    result.data.uv_layers.new(name="Kept")
    setattr(result, addon.SOURCE_PROPERTY, source)
    bpy.ops.mesh.primitive_cube_add(location=(-5.0, 0.0, 0.0))
    other = bpy.context.active_object
    other.select_set(True)
    source.hide_set(True)
    bpy.context.view_layer.objects.active = result
    result.select_set(True)

    assert bpy.ops.object.quadami_prepare_bake(size="1024") == {"FINISHED"}
    mesh = result.data
    assert mesh.uv_layers.active.name == bake.UV_NAME and mesh.uv_layers[bake.UV_NAME].active_render
    assert "Kept" in mesh.uv_layers, mesh.uv_layers.keys()
    assert len(mesh.materials) == 1 and mesh.materials[0].get(bake.MADE_PROPERTY), mesh.materials[:]
    material = mesh.materials[0]
    nodes = material.node_tree.nodes
    color_node, normal_node = nodes["Quadami Color"], nodes["Quadami Normal"]
    assert nodes.active == color_node and color_node.select and not normal_node.select
    assert color_node.image.size[:] == (1024, 1024)
    assert normal_node.image.colorspace_settings.name == "Non-Color" and normal_node.image.is_float
    assert not textures.unbakeable_materials(mesh.materials)
    # The original: shown, selected, its slot reads the paint; the cube is
    # no longer selected (it would be baked from too).
    assert source.visible_get() and source.select_get() and not other.select_get()
    assert bpy.context.view_layer.objects.active == result and result.select_get()
    assert source.material_slots[0].material.name == bake.PAINT_MATERIAL
    assert not textures.needs_paint_material([s.material for s in source.material_slots], True)
    assert scene.render.engine == "CYCLES" and scene.cycles.bake_type == "DIFFUSE"
    settings = scene.render.bake
    assert settings.use_selected_to_active and not settings.use_pass_direct and settings.use_pass_color
    edge = bake.mean_edge(result)
    assert 0.05 < edge < 0.2 and abs(settings.cage_extrusion - edge) < 1e-6, (edge, settings.cage_extrusion)
    # Every result face got its own UV area.
    uv = np.empty(len(mesh.loops) * 2)
    mesh.uv_layers.active.data.foreach_get("uv", uv)
    assert uv.min() >= 0.0 and uv.max() <= 1.0 and np.ptp(uv) > 0.5, (uv.min(), uv.max())

    # The user's part: press Bake, then the normal map. The button in Render
    # Properties > Bake invokes the operator with only the type set, so the
    # rest comes from the scene's settings (a plain call would not read
    # them); in the background the invoke bakes before it returns.
    scene.cycles.samples = 4
    assert bpy.ops.object.bake("INVOKE_DEFAULT", type=scene.cycles.bake_type) == {"FINISHED"}
    _check_colours(result, color_node.image)
    # As a click on the node does: Blender 5 wants it active and selected.
    for node in nodes:
        node.select = node == normal_node
    nodes.active = normal_node
    scene.cycles.bake_type = "NORMAL"
    assert bpy.ops.object.bake("INVOKE_DEFAULT", type=scene.cycles.bake_type) == {"FINISHED"}
    normals = _pixel_at_faces(result, normal_node.image, mesh.polygons)
    assert np.median(normals[:, 2]) > 0.95 and np.median(np.abs(normals[:, :2] - 0.5)) < 0.05, \
        np.median(normals, axis=0)

    # A second Prepare Bake reuses the material and images, at a new size.
    before = len(bpy.data.materials), len(bpy.data.images), result.data.uv_layers.keys()
    assert bpy.ops.object.quadami_prepare_bake(size="2048") == {"FINISHED"}
    assert (len(bpy.data.materials), len(bpy.data.images), result.data.uv_layers.keys()) == before
    assert result.data.materials[0] == material and color_node.image.size[:] == (2048, 2048), (result.data.materials[:], material, color_node.image.size[:])

    # One click: Prepare Bake, both bakes, images packed, and the original
    # back as it was (hidden, its own material), engine and samples too.
    source.hide_set(True)
    source.material_slots[0].material = plain
    scene.render.engine = "BLENDER_EEVEE_NEXT" if bpy.app.version < (5, 0, 0) else "BLENDER_EEVEE"
    scene.cycles.samples = 77
    _select_only(result)
    assert bpy.ops.object.quadami_bake("INVOKE_DEFAULT") == {"FINISHED"}
    assert result.data.materials[0] == material
    assert color_node.image.packed_file is not None and normal_node.image.packed_file is not None
    assert source.hide_get() and source.material_slots[0].material == plain
    assert scene.render.engine.startswith("BLENDER_EEVEE") and scene.cycles.samples == 77
    assert result.select_get() and not source.select_get() and bpy.context.view_layer.objects.active == result
    _check_colours(result, color_node.image)
    normals = _pixel_at_faces(result, normal_node.image, mesh.polygons)
    assert np.median(normals[:, 2]) > 0.95, np.median(normals, axis=0)

    # The warning's check on real node trees: Emission bakes black.
    glow = bpy.data.materials.new("Glow")
    glow.use_nodes = True
    tree = glow.node_tree
    for node in [n for n in tree.nodes if n.type == "BSDF_PRINCIPLED"]:
        tree.nodes.remove(node)
    emission = tree.nodes.new("ShaderNodeEmission")
    tree.links.new(emission.outputs["Emission"], tree.nodes["Material Output"].inputs["Surface"])
    assert textures.unbakeable_materials([glow, plain, None]) == ["Glow"]

    for obj in (source, result, other):
        data = obj.data
        bpy.data.objects.remove(obj)
        bpy.data.meshes.remove(data)
    for image in (color_node.image, normal_node.image):
        bpy.data.images.remove(image)
    for item in (material, plain, glow, bpy.data.materials[bake.PAINT_MATERIAL]):
        bpy.data.materials.remove(item)
    scene.render.engine = engine
    print("blender_bake: Prepare Bake, Bake button, Bake from Original OK")
