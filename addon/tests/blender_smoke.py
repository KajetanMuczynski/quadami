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

"""Headless check of the add-on inside Blender.

From the source tree, with a remesher given by path:

    AUTOREMESHER_EXECUTABLE=build/cli/autoremesher-cli \
        blender -b --factory-startup --python-exit-code 1 --python addon/tests/blender_smoke.py

Or the installed extension zip with its bundled remesher (what CI runs):

    blender --command extension install-file -r user_default -e build/addon/quadami-...zip
    blender -b --factory-startup --python-exit-code 1 --python addon/tests/blender_smoke.py -- --installed

Background mode has no window, so the modal operator cannot run; this drives
the same steps it does: read the mesh, run the worker, build the object.
"""

import importlib
import json
import math
import os
import sys
import types

import addon_utils
import bmesh
import bpy
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import blender_bake  # noqa: E402
import blender_checks  # noqa: E402

def sharp_ring_modifier(obj, z):
    """A Geometry Nodes modifier that marks the edges at height z Sharp and
    keeps the mesh's edges: what Smooth by Angle does to the edges above its
    angle, built here so the test needs no asset library."""
    tree = bpy.data.node_groups.new("Mark Ring Sharp", "GeometryNodeTree")
    tree.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    tree.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    group_input = tree.nodes.new("NodeGroupInput")
    group_output = tree.nodes.new("NodeGroupOutput")
    position = tree.nodes.new("GeometryNodeInputPosition")
    split = tree.nodes.new("ShaderNodeSeparateXYZ")
    at_height = tree.nodes.new("FunctionNodeCompare")
    at_height.data_type = "FLOAT"
    at_height.operation = "EQUAL"
    at_height.inputs[1].default_value = z
    at_height.inputs["Epsilon"].default_value = 1e-4
    shade = tree.nodes.new("GeometryNodeSetShadeSmooth")
    shade.domain = "EDGE"
    shade.inputs["Shade Smooth"].default_value = False
    tree.links.new(position.outputs[0], split.inputs[0])
    tree.links.new(split.outputs["Z"], at_height.inputs[0])
    tree.links.new(at_height.outputs[0], shade.inputs["Selection"])
    tree.links.new(group_input.outputs[0], shade.inputs["Geometry"])
    tree.links.new(shade.outputs[0], group_output.inputs[0])
    modifier = obj.modifiers.new("Mark Ring Sharp", "NODES")
    modifier.node_group = tree
    return modifier


def check_face_set_borders():
    """Follow Marks > Face Sets (TODO 5.4): the edges between two face sets
    are sent, through modifiers that keep face attributes, and counted."""
    # border_mask: open and loose edges are no borders, a non-manifold edge
    # is one if two of its faces differ.
    loop_edges = np.array([0, 1, 1, 2, 2, 3, 2, 4])
    loop_sets = np.array([1, 1, 2, 1, 2, 2, 3, 3])
    assert addon.transfer.border_mask(6, loop_edges, loop_sets).tolist() == [False, True, True, False, False, False]

    bpy.ops.mesh.primitive_uv_sphere_add(segments=32, ring_count=16, location=(0.0, 0.0, -20.0))
    sphere = bpy.context.active_object
    mesh = sphere.data
    assert addon.transfer.face_set_borders(mesh) is None and "face_set" not in addon._mark_counts(mesh)
    centers = np.array([p.center for p in mesh.polygons])
    # Upper half set 2, lower half set 1, and the lower half's x > 0, y > 0
    # quarter set 3: 32 equator edges plus two 8-edge meridian arcs, with a
    # corner of three sets at two equator vertices.
    sets = np.where(centers[:, 2] > 0, 2, np.where((centers[:, 0] > 0) & (centers[:, 1] > 0), 3, 1))
    mesh.attributes.new(addon.transfer.FACE_SET_ATTRIBUTE, "INT", "FACE").data.foreach_set("value", sets.astype(np.int32))
    bpy.context.view_layer.update()
    assert addon._mark_counts(mesh) == {"face_set": 48}, addon._mark_counts(mesh)
    line = addon._mark_line(sphere, {"SHARP"})
    assert line and line[0] == "Marked: Face Set borders 48" and not line[1], line
    # Off by default; on, the borders go out as vertex pairs.
    assert "FACE_SET" not in getattr(bpy.context.scene, names.ID).follow_marks
    assert len(addon._mesh_arrays(bpy.context, sphere, {"SHARP"})[3]) == 0
    assert len(addon._mesh_arrays(bpy.context, sphere, {"FACE_SET"})[3]) == 48
    # Not copied onto the result as an edge mark.
    assert "face_set" not in addon.transfer.copied_marks(mesh)
    # Through a Subdivision Surface modifier (measured in Blender 4.2 and
    # 5.2: face sets survive it, Mirror, Solidify, Bevel, Multires and
    # Geometry Nodes, not Remesh) each border edge becomes two.
    modifier = sphere.modifiers.new("Subdivision", "SUBSURF")
    modifier.levels = 1
    bpy.context.view_layer.update()
    assert len(addon._mesh_arrays(bpy.context, sphere, {"FACE_SET"})[3]) == 96
    assert len(addon._mesh_arrays(bpy.context, sphere, {"FACE_SET"}, use_modifiers=False)[3]) == 48
    sphere.modifiers.remove(modifier)
    # A face set per face floods the mesh: left out, with a warning that
    # says how to reset them.
    grid = bpy.data.meshes.new("FaceSetFlood")
    grid.from_pydata([(x, y, 0.0) for y in range(30) for x in range(30)], [],
                     [(30 * y + x, 30 * y + x + 1, 30 * y + x + 31, 30 * y + x + 30) for y in range(29) for x in range(29)])
    grid.attributes.new(addon.transfer.FACE_SET_ATTRIBUTE, "INT", "FACE").data.foreach_set(
        "value", np.arange(1, len(grid.polygons) + 1, dtype=np.int32))
    assert addon._flooded_marks(grid, addon._mark_counts(grid), {"SHARP", "FACE_SET"}) == ["FACE_SET"]
    warning = addon._flood_warning(["FACE_SET"])
    assert warning.startswith("Follow Marks left out Face Set borders") and addon.FACE_SET_RESET_STEP in warning, warning
    assert "Edge >" not in warning and "Edge > Clear Sharp" in addon._flood_warning(["SHARP", "FACE_SET"])
    bpy.data.meshes.remove(grid)
    bpy.data.objects.remove(sphere)
    bpy.data.meshes.remove(mesh)


installed = "--installed" in (sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
if installed:
    # The id is the extension's folder name; read it from the source tree.
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "quadami"))
    from names import ID  # noqa: E402
    module_name = "bl_ext.user_default." + ID
    addon_utils.enable(module_name, default_set=True, handle_error=None)
    addon = sys.modules[module_name]
    names = importlib.import_module(module_name + ".names")
    density_module = importlib.import_module(module_name + ".density")
    report = importlib.import_module(module_name + ".report")
    worker = importlib.import_module(module_name + ".worker")
    guide_tool = importlib.import_module(module_name + ".guide_tool")
else:
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
    import quadami as addon  # noqa: E402
    from quadami import density as density_module  # noqa: E402
    from quadami import guide_tool, names, report, worker  # noqa: E402

    addon.register()
try:
    shown = addon.MAIN_PARAMETERS + addon.ADVANCED_PARAMETERS
    assert sorted(shown) == sorted(worker.PARAMETER_FLAGS), (shown, worker.PARAMETER_FLAGS)
    # Prepare Bake and Blender's Bake button after it (needs no remesher).
    blender_bake.check(addon)

    # The source: smooth shaded, in its own collection, parented to a rotated
    # and scaled empty, with a delta transform, so the result's placement is
    # checked against everything that makes up a world matrix.
    bpy.ops.object.empty_add(location=(0.0, 0.0, 1.0), rotation=(0.3, 0.0, 0.5))
    rig = bpy.context.active_object
    rig.scale = (2.0, 2.0, 2.0)
    bpy.ops.mesh.primitive_uv_sphere_add(segments=128, ring_count=64)
    source = bpy.context.active_object
    source.data.shade_smooth()
    parts = bpy.data.collections.new("Parts")
    bpy.context.scene.collection.children.link(parts)
    for collection in source.users_collection:
        collection.objects.unlink(source)
    parts.objects.link(source)
    source.parent = rig
    source.matrix_parent_inverse = rig.matrix_world.inverted()
    source.location = (1.0, 2.0, 3.0)
    source.rotation_mode = "XYZ"
    source.rotation_euler = (0.1, 0.2, 0.3)
    source.delta_location = (0.0, 0.5, 0.0)
    # Data the result copies (transfer.py): two materials split at the
    # equator, which is also marked sharp, crease and seam; a vertex group
    # and a colour attribute that grow with x; the sphere's own UV map; face
    # sets 7 (x > 0) and 3 (x < 0), split along a meridian.
    mesh = source.data
    for name in ("Top", "Bottom"):
        mesh.materials.append(bpy.data.materials.new(name))
    for polygon in mesh.polygons:
        polygon.material_index = int(polygon.center.z < 0)
    weights = source.vertex_groups.new(name="Weights")
    for vertex in mesh.vertices:
        weights.add([vertex.index], max(vertex.co.x, 0.0), "REPLACE")
    density = mesh.color_attributes.new("Density", "FLOAT_COLOR", "POINT")
    for vertex in mesh.vertices:
        density.data[vertex.index].color = (max(vertex.co.x, 0.0), 0.0, 0.0, 1.0)
    # Each layer written right after it is looked up: adding a layer (the
    # first use_seam adds one) can move the others in Blender 4.2.
    equator = [all(abs(mesh.vertices[v].co.z) < 1e-4 for v in edge.vertices) for edge in mesh.edges]
    mesh.edges.foreach_set("use_seam", equator)
    mesh.attributes.new("sharp_edge", "BOOLEAN", "EDGE").data.foreach_set("value", equator)
    mesh.attributes.new("crease_edge", "FLOAT", "EDGE").data.foreach_set("value", [0.5 * e for e in equator])
    mesh.attributes.new(addon.transfer.FACE_SET_ATTRIBUTE, "INT", "FACE").data.foreach_set(
        "value", [7 if polygon.center.x > 0 else 3 for polygon in mesh.polygons])
    bpy.context.view_layer.update()

    positions, triangles, smooth, marked, flooded, _guide_edges = addon._mesh_arrays(bpy.context, source, {"SHARP"})
    assert positions.shape[1] == 3 and triangles.shape[1] == 3, (positions.shape, triangles.shape)
    assert len(triangles) == 128 * 2 + 128 * 62 * 2, len(triangles)
    assert smooth
    # Follow Marks: the equator's 128 edges, as vertex pairs; none when off.
    assert marked.shape == (128, 2) and abs(positions[marked.ravel(), 2]).max() < 1e-4, marked.shape
    assert len(addon._mesh_arrays(bpy.context, source)[3]) == 0 and not flooded
    # Sharp by default; the panel counts the marks (a small share of the edges: no flood).
    assert getattr(bpy.context.scene, names.ID).follow_marks == {"SHARP"}
    line = addon._mark_line(source, {"SHARP"})
    assert line and "Sharp 128" in line[0] and "Seam 128" in line[0] and not line[1], line
    # Every edge marked Sharp on a mesh of over 1000 edges: left out, with a warning.
    flood = bpy.data.meshes.new("Flood")
    flood.from_pydata([(x, y, 0.0) for y in range(30) for x in range(30)], [],
                      [(30 * y + x, 30 * y + x + 1, 30 * y + x + 31, 30 * y + x + 30) for y in range(29) for x in range(29)])
    flood.attributes.new("sharp_edge", "BOOLEAN", "EDGE").data.foreach_set("value", [True] * len(flood.edges))
    assert addon._flooded_marks(flood, addon._mark_counts(flood), {"SHARP"}) == ["SHARP"], len(flood.edges)
    assert addon._flood_warning(["SHARP"]).startswith("Follow Marks left out Sharp")
    # Both the panel line and the warning say how to clear the imported marks.
    assert "Edge > Clear Sharp" in addon._flood_warning(["SHARP"]) and "Outliner" in addon._flood_warning(["SHARP"])
    hint = addon._flood_hint(["SHARP", "SEAM"])
    assert "Clear Sharp and Edge > Clear Seam" in hint and "Outliner" not in hint, hint
    flooded_object = bpy.data.objects.new("Flood", flood)
    line = addon._mark_line(flooded_object, {"SHARP"})
    assert "not followed" in line[0] and "Edge > Mark Sharp" in line[1], line
    bpy.data.objects.remove(flooded_object)
    # Nor are such marks copied onto the result (zigzag paths all over it).
    assert "sharp" in addon.transfer.marked_edges(flood) and "sharp" not in addon.transfer.copied_marks(flood)
    assert "sharp" in addon.transfer.copied_marks(mesh)
    bpy.data.meshes.remove(flood)
    check_face_set_borders()
    bpy.context.view_layer.objects.active = source
    source.select_set(True)

    # Uneven scale warns (shear from a rotated parent counts too); even scale does not.
    assert addon._uneven_scale_warning(source) is None
    source.scale = (3.0, 1.0, 1.0)
    bpy.context.view_layer.update()
    assert addon._uneven_scale_warning(source) is not None
    source.scale = (1.0, 1.0, 1.0)
    bpy.context.view_layer.update()

    settings = getattr(bpy.context.scene, names.ID)
    settings.target_quads = 2000
    preferences = addon._preferences(bpy.context)
    executable = worker.find_executable(bpy.path.abspath(preferences.executable) if preferences else "")
    if installed:
        assert executable == worker.bundled_executable(), (executable, worker.bundled_executable())
    assert executable, "set AUTOREMESHER_EXECUTABLE"
    print("blender_smoke: remesher %s" % executable)
    build = worker.addon_build_id()
    print("blender_smoke: add-on build %s, remesher build %s" % (build, worker.worker_build_id(executable)))
    if installed:
        # package.py copies the bundled program's id, so the panel shows no mismatch.
        assert build != "dev" and worker.worker_build_id(executable) == build, build
        # And it is the commit CI checked out, with nothing uncommitted.
        blender_checks.check_build(build)
    outcome = worker.remesh(executable, positions, triangles, settings.parameters(), marked_edges=marked)
    assert outcome.ok, (outcome.status, outcome.message, outcome.log)
    assert outcome.report["input"]["feature_edges"] == 128, outcome.report["input"]
    assert outcome.report["input"]["ignored_feature_edges"] == 0, outcome.report["input"]

    obj, final_report = addon._build_object(bpy.context, source, outcome, smooth, ["test warning"],
                                           addon._addon_settings(settings))
    addon._show_result(bpy.context, obj, (source,))
    bpy.context.view_layer.update()
    output = outcome.report["output"]
    quads = sum(1 for polygon in obj.data.polygons if polygon.loop_total == 4)
    assert len(obj.data.polygons) == output["faces"], (len(obj.data.polygons), output)
    assert quads == output["quads"], (quads, output)
    assert len(obj.data.vertices) == output["vertices"]
    blender_checks.check_quad_count(output, settings.target_quads)
    assert all(polygon.use_smooth for polygon in obj.data.polygons)
    assert obj.parent == rig and obj.users_collection == source.users_collection == (parts,)

    # Show Original: shows the hidden original for baking (still out of
    # renders), and hides it again; also clears "disabled in viewports".
    assert source.hide_get() and source.hide_render
    assert bpy.ops.object.quadami_toggle_original() == {"FINISHED"}
    assert not source.hide_get() and source.hide_render
    assert bpy.ops.object.quadami_toggle_original() == {"FINISHED"} and source.hide_get()
    source.hide_viewport = True
    assert bpy.ops.object.quadami_toggle_original() == {"FINISHED"}
    assert not source.hide_viewport and not source.hide_get()
    source.hide_set(True)
    assert max(abs(a - b) for row_a, row_b in zip(obj.matrix_world, source.matrix_world)
               for a, b in zip(row_a, row_b)) < 1e-5, (obj.matrix_world, source.matrix_world)
    assert addon.REPORT_PROPERTY in obj and final_report["warnings"][-1] == "test warning"
    # Remesh on the result runs on the source, which is hidden but still readable.
    assert addon._source(obj) == source and addon._source(source) is None
    assert addon._source_problem(bpy.context, source) is None
    assert not source.visible_get() and source.hide_render
    assert bpy.context.view_layer.objects.active == obj and obj.select_get()
    assert len(addon._mesh_arrays(bpy.context, source)[1]) == len(triangles)
    flat, _ = addon._build_object(bpy.context, source, outcome, False)
    assert not any(polygon.use_smooth for polygon in flat.data.polygons)

    # The panel warns while the materials read an image texture through the
    # UV map and UV Maps is off (textures.py on real node trees).
    textures = addon.textures
    assert not textures.needs_uv_warning(source.data, obj.data, True, False)
    top = source.data.materials[0]
    top.use_nodes = True
    image = top.node_tree.nodes.new("ShaderNodeTexImage")
    image.image = bpy.data.images.new("Smoke", 4, 4)
    assert textures.needs_uv_warning(source.data, obj.data, True, False)
    assert not textures.needs_uv_warning(source.data, obj.data, True, True)
    coordinates = top.node_tree.nodes.new("ShaderNodeTexCoord")
    top.node_tree.links.new(coordinates.outputs["Generated"], image.inputs["Vector"])
    assert not textures.needs_uv_warning(source.data, obj.data, True, False)
    top.node_tree.links.new(coordinates.outputs["UV"], image.inputs["Vector"])
    assert textures.needs_uv_warning(source.data, obj.data, True, False)

    # Keep from Original: everything, UVs included.
    settings.keep_uvs = True
    addon._keep(bpy.context, source, obj, final_report, settings)
    kept = final_report["kept"]
    assert kept["materials"] == 2 and kept["vertex_groups"] == 1 and kept["colors"] == 1, kept
    assert kept["uv_maps"] == 1 and kept["sharp"] == kept["seam"] == kept["crease"] > 0, kept
    assert kept["face_sets"] == 2, kept
    result_mesh = obj.data
    assert [m.name for m in result_mesh.materials] == ["Top", "Bottom"]

    # The normal-map note, on real node trees: a Normal Map fed by an image in
    # a copied material; gone once the result's slot holds a new material.
    assert not textures.needs_normal_map_note(source.data, source.data, True)
    assert not textures.needs_normal_map_note(source.data, result_mesh, True)
    bottom = source.data.materials[1]
    bottom.use_nodes = True
    normal_image = bottom.node_tree.nodes.new("ShaderNodeTexImage")
    normal_image.image = bpy.data.images.new("SmokeNormal", 4, 4)
    normal_map = bottom.node_tree.nodes.new("ShaderNodeNormalMap")
    reroute = bottom.node_tree.nodes.new("NodeReroute")
    bottom.node_tree.links.new(normal_image.outputs["Color"], reroute.inputs[0])
    bottom.node_tree.links.new(reroute.outputs[0], normal_map.inputs["Color"])
    assert textures.needs_normal_map_note(source.data, source.data, True)
    assert not textures.needs_normal_map_note(source.data, source.data, False)
    assert textures.needs_normal_map_note(source.data, result_mesh, False)
    result_mesh.materials[1] = bpy.data.materials.new("Baked")
    assert not textures.needs_normal_map_note(source.data, result_mesh, True)
    result_mesh.materials[1] = bottom
    group = obj.vertex_groups["Weights"]
    for polygon in result_mesh.polygons:
        if abs(polygon.center.z) > 0.1:
            assert polygon.material_index == int(polygon.center.z < 0), polygon.center
    # Face sets come back by the nearest source face, as Sculpt Mode reads them.
    face_sets = result_mesh.attributes[addon.transfer.FACE_SET_ATTRIBUTE]
    assert face_sets.domain == "FACE" and face_sets.data_type == "INT"
    for polygon in result_mesh.polygons:
        if abs(polygon.center.x) > 0.1:
            assert face_sets.data[polygon.index].value == (7 if polygon.center.x > 0 else 3), polygon.center
    for vertex in result_mesh.vertices:
        weight = next((g.weight for g in vertex.groups if g.group == group.index), 0.0)
        assert abs(weight - max(vertex.co.x, 0.0)) < 0.02, (vertex.co, weight)
        color = result_mesh.color_attributes["Density"].data[vertex.index].color[0]
        assert abs(color - max(vertex.co.x, 0.0)) < 0.02, (vertex.co, color)
    # The equator seam comes back as one closed line: it cuts the sphere in two.
    seams = {edge.key for edge in result_mesh.edges if edge.use_seam}
    owner, parent = {}, list(range(len(result_mesh.polygons)))

    def root(i):
        while parent[i] != i:
            i = parent[i]
        return i

    for polygon in result_mesh.polygons:
        for key in polygon.edge_keys:
            if key not in seams:
                if key in owner:
                    parent[root(polygon.index)] = root(owner[key])
                owner.setdefault(key, polygon.index)
    halves = {root(i) for i in range(len(parent))}
    assert len(halves) == 2, len(halves)
    for vertex_index in {v for key in seams for v in key}:
        assert abs(result_mesh.vertices[vertex_index].co.z) < 0.1, result_mesh.vertices[vertex_index].co
    assert result_mesh.uv_layers.active.name == "UVMap"
    # A modifier that marks edges Sharp on the evaluated mesh and keeps the
    # edges, as Smooth by Angle (Shade Auto Smooth) does: the marks sent to
    # the remesher and the marks copied onto the result stay the original's
    # own (a model's 284 marked edges came back as 1,770 Sharp edges).
    marker = sharp_ring_modifier(source, math.cos(21.0 * math.pi / 64.0))
    bpy.context.view_layer.update()
    depsgraph = bpy.context.evaluated_depsgraph_get()
    evaluated = source.evaluated_get(depsgraph)
    try:
        evaluated_mesh = evaluated.to_mesh()
        by_modifier = int((addon.transfer.marked_edges(evaluated_mesh)["sharp"] > 0).sum())
        assert addon.transfer.own_marks_mesh(source, evaluated_mesh) == mesh
    finally:
        evaluated.to_mesh_clear()
    # The equator's own 128 marks and the 128 of the ring the modifier adds.
    assert by_modifier == 2 * 128, by_modifier
    assert len(addon._mesh_arrays(bpy.context, source, {"SHARP"})[3]) == 128
    assert addon.transfer._copy_edge_marks(depsgraph, source, result_mesh)["sharp"] == kept["sharp"], kept
    source.modifiers.remove(marker)
    bpy.context.view_layer.update()
    for label, value, problem in report.summary_rows(final_report):
        print("  %-20s %s%s" % (label, value, "  <-" if problem else ""))
    for text, first, problem in report.warning_lines(final_report):
        print("  %s%s" % ("" if first else "  ", text))
    # "Repair Folds and Re-run" runs the same worker with the repair on.
    repaired = worker.remesh(executable, positions, triangles, dict(settings.parameters(), repair_folds=True))
    assert repaired.ok and repaired.report["parameters"]["repair_folds"] is True, (repaired.status, repaired.log)
    assert not report.offers_fold_repair(repaired.report)

    # The panel cannot draw without a window; run its draw() on a layout that
    # accepts every call and records the labels, to catch errors in it.
    class Layout:
        def __init__(self, labels):
            self.labels = labels

        def __getattr__(self, name):
            def call(*args, **kwargs):
                if name == "label":
                    self.labels.append(kwargs.get("text", ""))
                return (Layout(self.labels), Layout(self.labels)) if name == "panel" else Layout(self.labels)
            return call

    def panel_labels():
        labels = []
        addon.VIEW3D_PT_remesh_quads.draw(types.SimpleNamespace(layout=Layout(labels)), bpy.context)
        return " ".join(labels)

    labels = panel_labels()
    assert "test warning" in labels and "Copied from the original" in labels, labels
    copied = addon.copy_report_text(bpy.context)
    assert copied.startswith("Quadami report\nResult: Done\n"), copied
    assert "follow_marks=SHARP" in copied and "shape=ORGANIC" in copied and "target_quads=2000" in copied and "test warning" in copied, copied
    assert "Blender: " + bpy.app.version_string in copied and "Full report: " in copied, copied
    assert "Add-on build: %s\n" % build in copied, copied
    assert not installed or "Remesher build: same\n" in copied, copied
    blender_checks.check_copy_report(copied, final_report)
    assert addon.OBJECT_OT_copy_report.poll(bpy.context)
    bpy.context.view_layer.objects.active = source
    source.scale = (1.0, 1.0, 3.0)
    bpy.context.view_layer.update()
    assert "scaled unevenly" in panel_labels()
    source.scale = (1.0, 1.0, 1.0)
    bpy.context.view_layer.update()

    # Too few quads for the handles (handles.py, TODO 2.34): a grid with
    # holes is an open sheet (holes in a sheet need no quads), and with a
    # Solidify modifier a plate with one handle per hole.
    bpy.ops.mesh.primitive_grid_add(x_subdivisions=12, y_subdivisions=12, location=(0.0, -12.0, 0.0))
    plate = bpy.context.active_object
    sheet = bmesh.new()
    sheet.from_mesh(plate.data)
    sheet.faces.ensure_lookup_table()
    step = math.sqrt(sheet.faces[0].calc_area())
    holes = [f for f in sheet.faces
             if all(round((c + 1.0) / step - 0.5) % 2 == 1 for c in f.calc_center_median()[:2])
             and max(abs(c) for c in f.calc_center_median()[:2]) < 1.0 - 1.5 * step]
    bmesh.ops.delete(sheet, geom=holes, context="FACES_ONLY")
    sheet.to_mesh(plate.data)
    sheet.free()
    settings.use_modifiers = True
    settings.target_quads = 10
    assert "close over" not in panel_labels()
    plate.modifiers.new("Solidify", "SOLIDIFY").thickness = 0.1
    bpy.context.view_layer.update()
    islands = addon._handle_islands(bpy.context, plate, True)
    assert list(islands.chi) == [2 * len(holes) - 2], (list(islands.chi), len(holes))
    labels = panel_labels()
    assert "below %s quads" % format(10 * (2 * len(holes) - 2), ",") in labels, labels
    settings.target_quads = 10 * (2 * len(holes) - 2)
    assert "close over" not in panel_labels()
    settings.target_quads = 2000
    bpy.data.objects.remove(plate)
    bpy.context.view_layer.objects.active = source

    # Use Modifiers (TODO G14). On, a Subdivision goes into the remesh and the
    # panel lists it; off, the cube's own mesh is read, and so is the data
    # the result copies. Either way the cube keeps its modifier, no helper
    # object is left behind and the result has no modifier.
    bpy.ops.mesh.primitive_cube_add(location=(0.0, -6.0, 0.0))
    cube = bpy.context.active_object
    cube.vertex_groups.new(name="Side").add(list(range(8)), 1.0, "REPLACE")
    cube.modifiers.new("Subdivision", "SUBSURF").levels = 1
    bpy.context.view_layer.update()
    objects = len(bpy.data.objects)
    assert len(addon._mesh_arrays(bpy.context, cube)[1]) == 48
    bare = addon._mesh_arrays(bpy.context, cube, use_modifiers=False)
    assert len(bare[1]) == 12 and abs(bare[0]).max() == 1.0, bare[0]
    assert len(bpy.data.objects) == objects and [m.name for m in cube.modifiers] == ["Subdivision"]
    assert settings.use_modifiers and "Modifiers applied into the result, none kept on it: Subdivision." in panel_labels()
    settings.use_modifiers = False
    assert "Modifiers left out (Use Modifiers off): Subdivision." in panel_labels()
    # The symmetry check reads the same mesh as the remesh: the bare cube.
    settings.symmetry_x = True
    lines, _center = addon._symmetry_lines(bpy.context, cube, settings, bare[0])
    assert lines and len(bpy.data.objects) == objects, lines
    assert addon._symmetry_checked[cube.name][3] is False
    settings.symmetry_x = False
    plain = worker.remesh(executable, bare[0], bare[1], settings.parameters())
    assert plain.ok, (plain.status, plain.log)
    line = addon._modifier_line(cube, settings.use_modifiers)
    cube_result, cube_report = addon._build_object(bpy.context, cube, plain, bare[2], (),
                                                   addon._addon_settings(settings), 0, line)
    addon._keep(bpy.context, cube, cube_result, cube_report, settings, use_modifiers=False)
    assert cube_report["addon"]["use_modifiers"] is False and cube_report["modifiers"] == line, cube_report
    assert cube_report["kept"]["vertex_groups"] == 1, cube_report["kept"]
    side = cube_result.vertex_groups["Side"].index
    assert all(abs(next(g.weight for g in v.groups if g.group == side) - 1.0) < 1e-3
               for v in cube_result.data.vertices)
    assert len(cube_result.modifiers) == 0 and len(bpy.data.objects) == objects + 1
    warnings_text = " ".join(text for text, _first, _problem in report.warning_lines(cube_report))
    assert line in warnings_text, warnings_text
    settings.use_modifiers = True
    bpy.data.objects.remove(cube_result)
    bpy.data.objects.remove(cube)
    bpy.context.view_layer.objects.active = source

    # Density preview: the source planned and shown; it follows Target Quads
    # within the plan's range; another setting or a mesh edit takes it down.
    # (blender_operator.py presses the button itself, and Remesh after it.)
    positions, triangles, smooth, marked, flooded, _guide_edges = addon._mesh_arrays(bpy.context, source, settings.follow_marks)
    planned = worker.remesh(executable, positions, triangles, settings.parameters(), marked_edges=marked, plan=True)
    assert planned.ok and len(planned.plan.edge) == len(positions), (planned.status, planned.message, planned.log)
    assert planned.plan.quads == settings.target_quads == 2000
    density_module.show(density_module.Preview(source.name, density_module.settings_key(settings), planned.plan,
                                               positions, triangles, planned.report))
    assert settings.target_quads == 2000, settings.target_quads  # the preview never sets it
    labels = panel_labels()
    assert "quads planned" in labels and "Quad edge" in labels and "1,600 to 2,400" in labels, labels
    settings.target_quads = 2200
    assert addon._overlay_state() == (2200, True, False)
    settings.target_quads = 1800
    assert addon._overlay_state() == (1800, True, False)
    settings.target_quads = 4500
    assert addon._overlay_state() is None and "outside the preview" in panel_labels()
    settings.target_quads = 2000
    adaptivity = settings.adaptivity
    settings.adaptivity = 0.7 if adaptivity != 0.7 else 0.3
    assert addon._overlay_state() is None and "Settings changed" in panel_labels()
    settings.adaptivity = adaptivity
    assert addon._overlay_state() == (2000, True, False)
    # Shape > Hard Surface sends Adaptivity 0 and leaves the slider as it was.
    settings.shape = "HARD_SURFACE"
    assert settings.parameters()["adaptivity"] == addon.HARD_SURFACE_ADAPTIVITY and settings.adaptivity == adaptivity
    assert addon._overlay_state() is None and "Settings changed" in panel_labels()
    settings.shape = "ORGANIC"
    assert settings.parameters()["adaptivity"] == adaptivity
    assert addon._overlay_state() == (2000, True, False)
    mesh.vertices[0].co.x += 0.01
    mesh.update()
    bpy.context.view_layer.update()
    assert density_module.current() is None, "a mesh edit hides the plan"

    # Symmetry (symmetry.py, --symmetry): a sphere with a Mirror modifier in X
    # asks for Symmetry X; the button turns it on, the check finds the sides
    # equal, and the run comes back closed with the halves welded.
    bpy.ops.mesh.primitive_uv_sphere_add(segments=48, ring_count=24, location=(0.0, 8.0, 0.0))
    mirrored = bpy.context.active_object
    import bmesh
    half = bmesh.new()
    half.from_mesh(mirrored.data)
    bmesh.ops.delete(half, geom=[v for v in half.verts if v.co.x < -1e-6], context="VERTS")
    half.to_mesh(mirrored.data)
    half.free()
    mirrored.modifiers.new("Mirror", "MIRROR")  # merge on by default: the whole sphere again
    bpy.context.view_layer.update()
    assert addon._object_symmetry(mirrored)[0] == {0}
    assert not settings.symmetry_axes()
    hint = addon.symmetry.object_hint(*addon._object_symmetry(mirrored), settings.symmetry_axes())
    assert hint and "Mirror modifier" in hint, hint
    assert bpy.ops.object.quadami_symmetry_from_object() == {"FINISHED"} and settings.symmetry_axes() == {0}
    sym_positions, sym_triangles = addon._mesh_arrays(bpy.context, mirrored)[:2]
    lines, center = addon._symmetry_lines(bpy.context, mirrored, settings, sym_positions)
    assert lines == [("Symmetric across X", False)] and tuple(center) == (0.0, 0.0, 0.0), (lines, center)
    parameters = dict(settings.parameters(), target_quads=1000, symmetry="x",
                      symmetry_center=addon.symmetry.center_text(center))
    outcome = worker.remesh(executable, sym_positions, sym_triangles, parameters)
    assert outcome.ok, (outcome.status, outcome.message, outcome.log)
    assert outcome.report["symmetry"]["open_seam_edges"] == 0, outcome.report["symmetry"]
    assert outcome.report["output"]["boundary_edges"] == 0, outcome.report["output"]
    assert ("Symmetry", "X, welded", False) in addon.report_rows.summary_rows(outcome.report)
    settings.symmetry_x = False
    bpy.data.objects.remove(mirrored)

    # Guides (guide_tool.py). Draw Guide's modal handler, driven with
    # stand-ins for the viewport: each click picks the next vertex of a ring
    # tilted across the sphere's rings, and the last click lands on the
    # first point, which closes the loop.
    import numpy as np
    from mathutils import Vector
    bpy.ops.mesh.primitive_uv_sphere_add(segments=64, ring_count=32, location=(5.0, 0.0, 0.0))
    sphere = bpy.context.active_object
    assert guide_tool.OBJECT_OT_quadami_draw_guide.poll(bpy.context)
    coordinates = np.empty(len(sphere.data.vertices) * 3)
    sphere.data.vertices.foreach_get("co", coordinates)
    coordinates = coordinates.reshape(-1, 3)
    normal = np.array([0.0, 0.5, 0.866])
    across = np.cross(normal, [1.0, 0.0, 0.0])
    clicks = []
    for angle in np.linspace(0.0, 2.0 * np.pi, 24, endpoint=False):
        point = np.cos(angle) * np.array([1.0, 0.0, 0.0]) + np.sin(angle) * across
        clicks.append(int(np.argmin(np.linalg.norm(coordinates - point, axis=1))))
    tool_class = guide_tool.OBJECT_OT_quadami_draw_guide

    class Stroke:
        pass

    for name in ("modal", "_add_point", "_near_first", "_finish", "_cancel", "_end", "_world",
                 "draft_points", "draft_lines", "_over_controls"):
        setattr(Stroke, name, tool_class.__dict__[name])
    stroke = Stroke()
    messages = []
    stroke.report = lambda kind, text: messages.append(text)
    stroke._object = sphere
    stroke._positions = coordinates
    stroke._edges = guide_tool._edge_vertices(sphere.data)
    stroke._graph = guide_tool.guides.EdgeGraph(coordinates, stroke._edges)
    stroke._lifted = coordinates
    stroke._matrix = sphere.matrix_world.copy()
    stroke._points, stroke._legs, stroke._last_mouse, stroke._dragging = [], [], None, False
    pending = iter(clicks)
    stroke._vertex_under = lambda context, event: next(pending)
    stroke._screen = lambda context, vertex: Vector((10.0, 10.0)) if vertex == clicks[0] else Vector((500.0, 500.0))
    area = types.SimpleNamespace(header_text_set=lambda text: None, tag_redraw=lambda: None)
    viewport = types.SimpleNamespace(area=area, view_layer=bpy.context.view_layer, space_data=None,
                                     region=types.SimpleNamespace(width=1000, height=800),
                                     preferences=bpy.context.preferences)

    def event(kind, value, x=300, y=300):
        return types.SimpleNamespace(type=kind, value=value, alt=False, ctrl=False, mouse_region_x=x, mouse_region_y=y)

    for _ in clicks:
        assert stroke.modal(viewport, event("LEFTMOUSE", "PRESS")) == {"RUNNING_MODAL"}
        stroke.modal(viewport, event("LEFTMOUSE", "RELEASE"))
    assert len(stroke._points) == len(clicks) and len(stroke.draft_lines()) == 2 * sum(map(len, stroke._legs))
    assert stroke.modal(viewport, event("LEFTMOUSE", "PRESS", 12, 9)) == {"FINISHED"}, messages
    assert guide_tool.guide_counts(sphere.data) == (1, 0), guide_tool.guide_counts(sphere.data)
    # Remesh sends the guide whatever Follow Marks says.
    sent = addon._mesh_arrays(bpy.context, sphere, set())
    assert len(sent[3]) == len(guide_tool.guide_pairs(sphere.data)) == len(sent[5]) > 0
    labels = panel_labels()
    assert "Guides: 1 loop" in labels, labels
    # Edit Mode: Clear Guide on every selected edge removes it, Mark Guide adds them back.
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    assert bpy.ops.object.quadami_mark_guide(clear=True) == {"FINISHED"}
    bpy.ops.object.mode_set(mode="OBJECT")
    assert guide_tool.guide_counts(sphere.data) == (0, 0)
    assert bpy.ops.object.quadami_clear_guides.poll()
    assert bpy.ops.object.quadami_clear_guides() == {"FINISHED"}
    assert sphere.data.attributes.get(guide_tool.GUIDE) is None
    # On a result, Remesh reads the original's guides: Draw Guide and Mark
    # Guide refuse, and the panel offers to select the original instead.
    result = sphere.copy()
    result.data = sphere.data.copy()
    bpy.context.collection.objects.link(result)
    setattr(result, addon.SOURCE_PROPERTY, sphere)
    # A result whose report has a broken guide counts the red dots.
    result[addon.REPORT_PROPERTY] = json.dumps({"status": "ok", "guides": [
        {"loop": True, "followed_share": 0.98, "unbroken": False, "poles": 1,
         "breaks": [{"kind": "pole", "at": [1, 0, 0]}, {"kind": "turn", "at": [0, 1, 0]}]}]})
    sphere.hide_set(True)
    bpy.context.view_layer.objects.active = result
    assert not guide_tool.OBJECT_OT_quadami_draw_guide.poll(bpy.context)
    labels = panel_labels()
    assert "Draw guides on the original" in labels and sphere.name in labels, labels
    assert "Red dots: 2 guide loop breaks" in labels, labels
    assert bpy.ops.object.quadami_select_source() == {"FINISHED"}
    assert bpy.context.view_layer.objects.active == sphere and not sphere.hide_get() and result.hide_get()
    assert guide_tool.OBJECT_OT_quadami_draw_guide.poll(bpy.context)
    print("blender_smoke: OK, Blender %s" % bpy.app.version_string)
finally:
    if installed:
        addon_utils.disable(module_name, default_set=True)
    else:
        addon.unregister()
