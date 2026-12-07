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

"""Prepare Bake: sets a remesh result up so that Cycles bakes the original's
colour and normal map onto it (User Guide, Textures). It does the steps the
guide lists before the Bake button: a fresh UV map on the result, one new
material with an empty colour and normal image, the original shown and
selected with the result active, and the bake settings measured on
2026-11-27 (Selected to Active, extrusion one mean edge of the result,
margin 8 px, Extend). What it leaves to the user is pressing Bake.

Why each step (measured on 6 textured models and a painted sculpt):
- A fresh unwrap, never the kept UVs: kept UVs can lie outside the 0-1
  square (the bake writes black) or share one area between joined parts.
- The original shown: a hidden original fails with "No valid selected
  objects".
- A painted sculpt whose materials do not read its colour attribute gets a
  material that does, or the bake loses the paint."""

import bpy
import numpy as np
from bpy.props import EnumProperty

from . import textures
from .names import ID

UV_NAME = "Quadami Bake"
# Custom property on the materials and images this module makes: a second
# Prepare Bake reuses them instead of piling up copies.
MADE_PROPERTY = ID + "_bake"
PAINT_MATERIAL = "Quadami Paint"

SMART_UV_ANGLE = 1.1519173063162575  # 66 degrees, as measured
ISLAND_MARGIN = 0.005
BAKE_MARGIN = 8
SIZES = (("1024", "1024 px", "Quick, and enough below about 10,000 quads"),
         ("2048", "2048 px", "Sharper; about four times the bake time"),
         ("4096", "4096 px", "For close-ups; long bakes on a laptop"))
NEUTRAL_COLOR = (0.8, 0.8, 0.8, 1.0)
FLAT_NORMAL = (0.5, 0.5, 1.0, 1.0)

# The result's object, set by register(): the add-on keeps this in one place.
source_of = None


def mean_edge(obj):
    """Mean edge length of the object in world space: the bake's extrusion
    and ray lengths are world distances."""
    mesh = obj.data
    if not len(mesh.edges):
        return 0.0
    co = np.empty(len(mesh.vertices) * 3)
    mesh.vertices.foreach_get("co", co)
    co = co.reshape(-1, 3)
    matrix = np.array(obj.matrix_world)
    co = co @ matrix[:3, :3].T + matrix[:3, 3]
    edges = np.empty(len(mesh.edges) * 2, dtype=np.int64)
    mesh.edges.foreach_get("vertices", edges)
    edges = edges.reshape(-1, 2)
    return float(np.linalg.norm(co[edges[:, 0]] - co[edges[:, 1]], axis=1).mean())


def _select_only(context, objects, active):
    for obj in context.view_layer.objects:
        if obj.select_get() and obj not in objects:
            obj.select_set(False)
    for obj in objects:
        obj.select_set(True)
    context.view_layer.objects.active = active


def _unwrap(context, result):
    """A new UV map on the result, unwrapped with Smart UV Project, active
    for display and render. Kept UV maps stay (another material may read
    them); an earlier Prepare Bake's map is replaced."""
    layers = result.data.uv_layers
    old = layers.get(UV_NAME)
    if old is not None:
        layers.remove(old)
    layer = layers.new(name=UV_NAME)
    if layer is None:
        raise RuntimeError("the result already has the most UV maps Blender allows (8): remove one")
    layers.active = layer
    layer.active_render = True
    _select_only(context, (result,), result)
    bpy.ops.object.mode_set(mode="EDIT")
    try:
        bpy.ops.mesh.reveal(select=True)
        bpy.ops.mesh.select_all(action="SELECT")
        bpy.ops.uv.smart_project(angle_limit=SMART_UV_ANGLE, island_margin=ISLAND_MARGIN)
    finally:
        bpy.ops.object.mode_set(mode="OBJECT")


def _image(name, size, color, non_color, existing):
    """The image to bake into: the earlier one resized, or a new one. The
    normal map is 32-bit float and Non-Color, as the guide's steps."""
    if existing is not None and existing.get(MADE_PROPERTY) and existing.size[:] != (0, 0):
        if tuple(existing.size) != (size, size):
            existing.scale(size, size)
        return existing
    image = bpy.data.images.new(name, size, size, alpha=False, float_buffer=non_color)
    image.generated_color = color
    if non_color:
        image.colorspace_settings.name = "Non-Color"
    image[MADE_PROPERTY] = True
    return image


def _material(result, size):
    """One material on the result: Principled BSDF with a colour image to
    Base Color and a normal image through a tangent Normal Map, both reading
    the bake UV map. The copied materials leave the result's slots (they
    stay in the file; the original still uses them). The colour image node
    is the active one, so Bake writes there first."""
    mesh = result.data
    material = next((m for m in mesh.materials if m is not None and m.get(MADE_PROPERTY)), None)
    nodes = material.node_tree.nodes if material is not None else None
    color_node = nodes.get("Quadami Color") if nodes is not None else None
    normal_node = nodes.get("Quadami Normal") if nodes is not None else None
    if color_node is None or normal_node is None:
        material = bpy.data.materials.new(result.name + " Baked")
        material[MADE_PROPERTY] = True
        material.use_nodes = True
        tree = material.node_tree
        nodes, links = tree.nodes, tree.links
        bsdf = next((n for n in nodes if n.type == "BSDF_PRINCIPLED"), None) or \
            nodes.new("ShaderNodeBsdfPrincipled")
        output = next((n for n in nodes if n.type == "OUTPUT_MATERIAL"), None) or \
            nodes.new("ShaderNodeOutputMaterial")
        if not output.inputs["Surface"].is_linked:
            links.new(bsdf.outputs["BSDF"], output.inputs["Surface"])
        uv = nodes.new("ShaderNodeUVMap")
        uv.name = "Quadami UV"
        uv.uv_map = UV_NAME
        uv.location = (bsdf.location.x - 900, bsdf.location.y - 150)
        color_node = nodes.new("ShaderNodeTexImage")
        color_node.name = color_node.label = "Quadami Color"
        color_node.location = (bsdf.location.x - 600, bsdf.location.y)
        normal_node = nodes.new("ShaderNodeTexImage")
        normal_node.name = normal_node.label = "Quadami Normal"
        normal_node.location = (bsdf.location.x - 600, bsdf.location.y - 300)
        normal_map = nodes.new("ShaderNodeNormalMap")
        normal_map.space = "TANGENT"
        normal_map.uv_map = UV_NAME
        normal_map.location = (bsdf.location.x - 300, bsdf.location.y - 300)
        for node in (color_node, normal_node):
            links.new(uv.outputs["UV"], node.inputs["Vector"])
        links.new(color_node.outputs["Color"], bsdf.inputs["Base Color"])
        links.new(normal_node.outputs["Color"], normal_map.inputs["Color"])
        links.new(normal_map.outputs["Normal"], bsdf.inputs["Normal"])
    color_node.image = _image(result.name + " color", size, NEUTRAL_COLOR, False, color_node.image)
    normal_node.image = _image(result.name + " normal", size, FLAT_NORMAL, True, normal_node.image)
    for node in nodes:
        node.select = node == color_node
    nodes.active = color_node
    mesh.materials.clear()
    mesh.materials.append(material)
    mesh.polygons.foreach_set("material_index", np.zeros(len(mesh.polygons), dtype=np.int32))
    mesh.update()
    return material


def _paint_material(source):
    """A painted original whose materials do not read its colours: every
    slot (one added if it has none) gets a material that feeds the active
    colour attribute to Base Color. Returns the colour attribute's name and
    the slots' materials before (empty: a slot was added), or None when the
    original needs no such material."""
    mesh = source.data
    attributes = mesh.color_attributes
    if not textures.needs_paint_material([slot.material for slot in source.material_slots], len(attributes) > 0):
        return None
    paint = attributes.active_color or attributes[0]
    material = bpy.data.materials.get(PAINT_MATERIAL)
    if material is None or not material.get(MADE_PROPERTY):
        material = bpy.data.materials.new(PAINT_MATERIAL)
        material[MADE_PROPERTY] = True
        material.use_nodes = True
        tree = material.node_tree
        bsdf = next(n for n in tree.nodes if n.type == "BSDF_PRINCIPLED")
        reader = tree.nodes.new("ShaderNodeVertexColor")
        reader.name = "Quadami Paint"
        reader.location = (bsdf.location.x - 300, bsdf.location.y)
        tree.links.new(reader.outputs["Color"], bsdf.inputs["Base Color"])
    material.node_tree.nodes["Quadami Paint"].layer_name = paint.name
    previous = [slot.material for slot in source.material_slots]
    if not source.material_slots:
        mesh.materials.append(material)
    for slot in source.material_slots:
        slot.material = material
    return paint.name, previous


def _bake_settings(context, result):
    """Cycles, Diffuse colour only, Selected to Active from the original,
    extrusion one mean edge of the result (0.25x and 10x measured worse),
    no ray limit, 8 px Extend margin, into the active image nodes."""
    scene = context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.bake_type = "DIFFUSE"
    bake = scene.render.bake
    bake.use_pass_direct = False
    bake.use_pass_indirect = False
    bake.use_pass_color = True
    bake.normal_space = "TANGENT"
    bake.use_selected_to_active = True
    bake.use_cage = False
    bake.cage_extrusion = mean_edge(result)
    bake.max_ray_distance = 0.0
    bake.margin = BAKE_MARGIN
    bake.margin_type = "EXTEND"
    bake.target = "IMAGE_TEXTURES"
    bake.use_clear = True
    return bake.cage_extrusion


def prepare(context, result, source, size):
    """Sets everything up; returns what the user should know: the extrusion,
    the painted colour attribute the bake reads (or None) and the
    original's materials the colour bake cannot read."""
    _unwrap(context, result)
    _material(result, size)
    painted = _paint_material(source)
    unbakeable = textures.unbakeable_materials([slot.material for slot in source.material_slots])
    # Shown for the bake (renders keep leaving it out); "disabled in
    # viewports" and "disable selection" would stop it too.
    source.hide_viewport = False
    source.hide_set(False)
    source.hide_select = False
    _select_only(context, (source, result), result)
    extrusion = _bake_settings(context, result)
    return {"extrusion": extrusion, "paint": painted[0] if painted else None,
            "paint_slots": painted[1] if painted else None, "unbakeable": unbakeable}


def problem(context, result, source):
    """Why Prepare Bake cannot run on this result, or None."""
    if source is None:
        return "Select a remesh result whose Source is set"
    if source.type != "MESH":
        return "\"%s\" is not a mesh" % source.name
    if source.name not in context.view_layer.objects:
        return "\"%s\" is not in this view layer" % source.name
    if not len(result.data.polygons):
        return "The result has no faces"
    return None


class OBJECT_OT_prepare_bake(bpy.types.Operator):
    """Set the result up to bake the original's colour and normal map onto it: a fresh UV map, a new
    material with two empty images, the original shown and selected, Cycles bake settings. Then press Bake
    in Render Properties > Bake (User Guide, Textures). Ctrl Z undoes it"""
    bl_idname = "object." + ID + "_prepare_bake"
    bl_label = "Prepare Bake"
    bl_options = {"REGISTER", "UNDO"}

    size: EnumProperty(name="Image Size", items=SIZES, default="1024",
                       description="Width and height of the colour and normal images")

    @classmethod
    def poll(cls, context):
        obj = context.active_object
        return (context.mode == "OBJECT" and obj is not None and obj.type == "MESH"
                and source_of is not None and source_of(obj) is not None)

    def execute(self, context):
        result = context.active_object
        source = source_of(result)
        why = problem(context, result, source)
        if why:
            self.report({"ERROR"}, why)
            return {"CANCELLED"}
        try:
            notes = prepare(context, result, source, int(self.size))
        except RuntimeError as error:
            self.report({"ERROR"}, str(error))
            return {"CANCELLED"}
        if notes["unbakeable"]:
            self.report({"WARNING"}, "%s: only Principled BSDF and Diffuse materials bake right, these bake black "
                        "or wrong colours" % ", ".join(notes["unbakeable"]))
        if notes["paint"]:
            self.report({"INFO"}, "The original's material slots now show its paint (%s), so the bake reads it"
                        % notes["paint"])
        self.report({"INFO"}, "Ready: Render Properties > Bake, Bake (colour). For the normal map click the "
                    "Quadami Normal image node, Bake Type Normal, Bake. Then save or pack both images")
        for area in context.screen.areas if context.screen else ():
            area.tag_redraw()
        return {"FINISHED"}


# Samples for the one-click bake: the colour pass needs only anti-aliasing
# (the measured bakes used 4), and the render's 4096 made a 1024 px colour
# bake about 6x slower on the test spheres.
BAKE_SAMPLES = 16
# The two bakes, in order: (Bake Type, image node).
STEPS = (("DIFFUSE", "Quadami Color"), ("NORMAL", "Quadami Normal"))


def _remember(context, source):
    """What the one-click bake changes besides the result, to put back."""
    scene = context.scene
    return {"hidden": source.hide_get(), "hide_viewport": source.hide_viewport,
            "hide_select": source.hide_select, "engine": scene.render.engine, "samples": scene.cycles.samples,
            "selected": [obj.name for obj in context.view_layer.objects if obj.select_get()],
            "active": context.view_layer.objects.active.name if context.view_layer.objects.active else None}


def _restore(context, source, state, paint_slots):
    """Puts the original and the scene back as they were before the bake:
    visibility, selection, render engine and samples, and the original's own
    materials after the paint route. The bake settings stay (Prepare Bake's)."""
    scene = context.scene
    if paint_slots is not None:
        if not paint_slots:
            source.data.materials.pop()
        for slot, material in zip(source.material_slots, paint_slots):
            slot.material = material
    scene.render.engine = state["engine"]
    scene.cycles.samples = state["samples"]
    objects = context.view_layer.objects
    for obj in objects:
        obj.select_set(obj.name in state["selected"])
    objects.active = objects.get(state["active"]) if state["active"] else None
    source.hide_select = state["hide_select"]
    source.hide_viewport = state["hide_viewport"]
    source.hide_set(state["hidden"])


def _activate(material, name):
    """Makes the image node the one Bake writes to: active and selected
    (Blender 5 needs both, as a click gives)."""
    nodes = material.node_tree.nodes
    for node in nodes:
        node.select = node.name == name
    nodes.active = nodes[name]
    return nodes[name].image


class OBJECT_OT_bake_from_original(bpy.types.Operator):
    """Bake the original's colour and normal map onto this result in one go: Prepare Bake, both bakes with
    Cycles, the images packed into the .blend, the original hidden again with its own materials. Blender
    shows the bake's progress at the bottom; Esc stops it"""
    bl_idname = "object." + ID + "_bake"
    bl_label = "Bake from Original"
    bl_options = {"REGISTER", "UNDO"}

    size: EnumProperty(name="Image Size", items=SIZES, default="1024",
                       description="Width and height of the colour and normal images")

    @classmethod
    def poll(cls, context):
        return OBJECT_OT_prepare_bake.poll(context)

    def invoke(self, context, event):
        return self.execute(context)

    def execute(self, context):
        result = context.active_object
        source = source_of(result)
        why = problem(context, result, source)
        if why:
            self.report({"ERROR"}, why)
            return {"CANCELLED"}
        self._result, self._source = result, source
        self._state = _remember(context, source)
        try:
            self._notes = prepare(context, result, source, int(self.size))
        except RuntimeError as error:
            _restore(context, source, self._state, None)
            self.report({"ERROR"}, str(error))
            return {"CANCELLED"}
        if self._notes["unbakeable"]:
            self.report({"WARNING"}, "%s: only Principled BSDF and Diffuse materials bake right, these bake "
                        "black or wrong colours" % ", ".join(self._notes["unbakeable"]))
        context.scene.cycles.samples = BAKE_SAMPLES
        self._material = result.data.materials[0]
        self._step = 0
        self._timer = None
        return self._advance(context)

    def _advance(self, context):
        """Starts the next bake. In the background the bake runs before
        bpy.ops returns; in the UI it runs as a job, and the timer waits for
        it to end before the next step."""
        while self._step < len(STEPS):
            kind, node = STEPS[self._step]
            _activate(self._material, node)
            context.scene.cycles.bake_type = kind
            self._step += 1
            outcome = bpy.ops.object.bake("INVOKE_DEFAULT", type=kind)
            if "CANCELLED" in outcome:
                return self._finish(context, "The bake did not start (Blender's message is in the status bar)")
            if bpy.app.is_job_running("OBJECT_BAKE"):
                if self._timer is None:
                    self._timer = context.window_manager.event_timer_add(0.25, window=context.window)
                    context.window_manager.modal_handler_add(self)
                return {"RUNNING_MODAL"}
        return self._finish(context, None)

    def modal(self, context, event):
        if event.type != "TIMER" or bpy.app.is_job_running("OBJECT_BAKE"):
            return {"PASS_THROUGH"}
        return self._advance(context)

    def _finish(self, context, error):
        if self._timer is not None:
            context.window_manager.event_timer_remove(self._timer)
            self._timer = None
        nodes = self._material.node_tree.nodes
        images = [nodes[name].image for _kind, name in STEPS]
        if error is None:
            for image in images:
                image.pack()
        _activate(self._material, STEPS[0][1])
        _restore(context, self._source, self._state, self._notes["paint_slots"])
        for area in context.screen.areas if context.screen else ():
            area.tag_redraw()
        if error:
            self.report({"ERROR"}, error)
            return {"CANCELLED"}
        self.report({"INFO"}, "Baked %s and %s, packed into the .blend" % tuple(image.name for image in images))
        return {"FINISHED"}


def register():
    bpy.utils.register_class(OBJECT_OT_prepare_bake)
    bpy.utils.register_class(OBJECT_OT_bake_from_original)


def unregister():
    bpy.utils.unregister_class(OBJECT_OT_bake_from_original)
    bpy.utils.unregister_class(OBJECT_OT_prepare_bake)
