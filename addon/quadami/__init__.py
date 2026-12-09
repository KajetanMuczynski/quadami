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

"""Quad remeshing for Blender in a separate worker process.

The remesher never runs inside Blender: the operator writes the mesh to a
temporary folder, starts the headless AutoRemesher CLI (worker.py), shows its
progress, cancels it on Esc, and imports the result with its quality report.
The add-on's name and ids come from names.py.
"""

import collections
import contextlib
import json
import math
import os
import tempfile

import blf
import bpy
import numpy as np
from bpy.props import BoolProperty, EnumProperty, FloatProperty, IntProperty, PointerProperty, StringProperty

from . import bake
from . import density
from . import guide_tool
from . import handles
from . import input_cache
from . import panel_context
from . import plan_store
from . import transfer
from . import worker
from . import raise_hint
from . import report as report_rows
from . import symmetry
from . import textures
from .names import ID, NAME

REPORT_PROPERTY = ID + "_report"
# Object property (a pointer, so it survives renames): the object a result was
# made from. Remesh and "Repair Folds and Re-run" on a result run on it.
SOURCE_PROPERTY = ID + "_source"
# On a source object: its runs, for the Raise Target Quads hint (raise_hint.py).
HISTORY_PROPERTY = ID + "_history"
# On a result: panel_context.fingerprint() of its mesh as the run built it, so
# the panel can say when the result was changed since (TODO G16 c).
BUILT_PROPERTY = ID + "_built"
# Above this ratio of the largest to the smallest scale axis the panel and the
# report warn that the quads come out stretched (the core works in object space).
UNEVEN_SCALE_RATIO = 1.05

# The one running job and the last result, shared by the operator and the panel.
_job = None
_cancel_from_panel = False
_last_status = ""
_last_message = ""
_last_report = None
# The running density plan (Preview Density), and whether the panel's Cancel asked to stop it.
_plan_job = None
_cancel_plan_from_panel = False
# The plans of this session and the preview's run waiting for Remesh (plan_store.py).
_plans = plan_store.Store()
# The last run of this session, for Copy Report: the panel's settings, the
# input's triangle count, the worker's last lines and the result's name.
_last_run = None


def _worker_key(executable):
    return input_cache.worker_key(executable, worker.worker_build_id(executable) or "")


def _input_cache_path(executable, positions, triangles, marked, digest=None):
    """The worker's prepared-input file for this mesh (input_cache.py), or
    None when the worker cannot keep one. Prunes the folder."""
    if (worker.worker_interface(executable) or (0, 0)) < worker.INPUT_CACHE_INTERFACE:
        return None
    try:
        directory = bpy.utils.extension_path_user(__package__, path="input-cache", create=True)
    except (AttributeError, ValueError, OSError):
        # Installed as a legacy add-on, where the extension folder does not exist.
        directory = os.path.join(tempfile.gettempdir(), "quadami-input-cache")
        try:
            os.makedirs(directory, exist_ok=True)
        except OSError:
            return None
    path = input_cache.path_for(directory, positions, triangles, marked, _worker_key(executable), digest)
    input_cache.touch(path)
    input_cache.prune(directory, keep=path)
    return path


def _preferences(context):
    addon = context.preferences.addons.get(__package__)
    return addon.preferences if addon else None


def _settings(context):
    return getattr(context.scene, ID)


def _preview_state(context):
    """(preview on show, why it is not drawn now or None) for the panel and the overlay."""
    preview = density.current()
    if preview is None:
        return None, None
    settings = _settings(context)
    if bpy.data.objects.get(preview.object_name) is None:
        return preview, "The previewed object is gone"
    if density.settings_key(settings) != preview.key:
        return preview, "Settings changed since the preview"
    planned = preview.plan.quads
    if not density.in_band(planned, settings.target_quads):
        return preview, "Target Quads is outside the preview's range"
    return preview, None


def _overlay_state():
    context = bpy.context
    if getattr(context, "scene", None) is None:
        return None
    preview, stale = _preview_state(context)
    if preview is None or stale:
        return None
    settings = _settings(context)
    return settings.target_quads, settings.preview_grid, settings.preview_tint


def _target_changed(settings, context):
    # The density preview follows Target Quads inside its range; it never
    # sets Target Quads itself.
    if density.current() is not None:
        _redraw(context)


class RemeshPreferences(bpy.types.AddonPreferences):
    bl_idname = __package__

    executable: StringProperty(
        name="Remesher executable",
        description="The remesher program (autoremesher-cli). Empty: "
                    "$AUTOREMESHER_EXECUTABLE, then the copy bundled with the add-on, "
                    "then autoremesher-cli on PATH",
        subtype="FILE_PATH",
    )

    def draw(self, context):
        self.layout.prop(self, "executable")
        found = worker.find_executable(bpy.path.abspath(self.executable))
        self.layout.label(text="Using: " + (found or "not found"),
                          icon="CHECKMARK" if found else "ERROR")
        _draw_build(self.layout, found, always_both=True)


def _draw_build(layout, executable, always_both=False):
    """The add-on's build id in grey, and the remesher's too when they differ
    (then in red: the add-on and its worker come from different builds)."""
    addon_id = worker.addon_build_id()
    worker_id = worker.worker_build_id(executable) if executable else None
    mismatch = executable is not None and worker_id != addon_id
    column = layout.column(align=True)
    row = column.row()
    row.enabled = mismatch
    row.alert = mismatch
    row.label(text="Add-on build " + addon_id, icon="ERROR" if mismatch else "NONE")
    if mismatch or (always_both and executable):
        row = column.row()
        row.enabled = mismatch
        row.alert = mismatch
        row.label(text="Remesher build " + (worker_id or "unknown"))


class RemeshSettings(bpy.types.PropertyGroup):
    # Exactly the parameters of the core's remesh() (docs/INTERFACE.md section 3),
    # with the ranges of AutoRemesher's original app. Tooltips state measured behaviour
    # (research/baseline-and-profiling.md section 4.5, code-to-math-spec.md).
    target_quads: IntProperty(
        name="Target Quads", default=5000, min=1, max=worker.MAXIMUM_TARGET_QUADS,
        soft_min=100, soft_max=worker.LARGE_TARGET_QUADS,
        description="Number of quads to aim for. Memory use grows with it, about 2 GB "
                    "per 100,000 quads; above %s quads the add-on asks first"
                    % format(worker.LARGE_TARGET_QUADS, ","),
        update=_target_changed)
    shape: EnumProperty(
        name="Shape",
        items=(
            ("ORGANIC", "Organic", "Quad size follows the Adaptivity setting: smaller quads where the "
                                   "surface curves strongly"),
            ("HARD_SURFACE", "Hard Surface", "Even quad size (Adaptivity 0), for machined and CAD-like shapes: "
                                             "on boxes and cylinders, square quads along sharp edges instead "
                                             "of thin strips. Small holes and rims can lose their sharp edges at "
                                             "low counts; not for sculpts, which lose detail"),
        ),
        default="ORGANIC",
        description="What kind of shape is remeshed. Hard Surface sets Adaptivity to 0")
    adaptivity: FloatProperty(
        name="Adaptivity", default=0.5, min=0.0, max=1.0,
        description="Smaller quads where the surface curves strongly, larger where it is "
                    "flat. 0: even quad size and the fewest flipped quads. "
                    "1: strongest variation, about twice the flipped quads of the default")
    sharp_edge_degrees: FloatProperty(
        name="Sharp Edge", default=90.0, min=30.0, max=180.0,
        description="Edges where the surface bends by more than this angle (degrees) "
                    "are kept as creases. Lower keeps more edges but makes more broken quads "
                    "(60: about twice the triangles and other non-quads)")
    anisotropy: FloatProperty(
        name="Anisotropy", default=1.0, min=0.0, max=1.0,
        description="Lets quads stretch along the direction in which the surface curves "
                    "least, as on a cylinder (aspect up to 2.3:1). 0: square quads, but the surface "
                    "is followed 25–35 % less closely and creases less well. "
                    "Almost no effect on quad count or on broken and flipped quads")
    edge_scaling: FloatProperty(
        name="Edge Scaling", default=1.0, min=1.0, max=4.0,
        description="Multiplies the quad edge length, so the quad count falls with its "
                    "square (2 gives about a quarter of the quads). Same effect as "
                    "lowering Target Quads, which is the clearer control")
    smooth_normal_degrees: FloatProperty(
        name="Smooth Normal", default=0.0, min=0.0, max=180.0,
        description="0: the result follows the input's flat triangles. Above 0: it follows "
                    "a smooth curved surface through them instead (helps on low-poly "
                    "input); faces turned more than this angle (degrees) from a vertex's "
                    "average normal are left out of its smoothing, so creases stay")
    resolution: EnumProperty(
        name="Resolution",
        items=(
            ("quality", "Quality", "Solves on a finer triangle mesh: cleaner quads and fewer "
                                   "flipped quads, about twice as long as Fast"),
            ("fast", "Fast", "Solves on a coarser triangle mesh: quicker, rougher quads"),
        ),
        default="quality",
        description="Triangle mesh the quads are solved on. The quad count is the same either way")
    quad_smoothing: EnumProperty(
        name="Quad Smoothing",
        items=(
            ("thin-part", "Keep Thin Parts", "Evens out the quads in 3D, but slides them along the surface "
                                             "where the model is thinner than about one quad or has a "
                                             "narrow gap, so vines, laces and ear rims stay"),
            ("laplacian", "Standard", "Evens out the quads by moving them in 3D, which rounds off "
                                      "ridges, swirls and sharp edges and thins out vines and laces"),
            ("tangential", "Keep Ridges", "Evens out the quads by sliding them along the surface "
                                          "everywhere: keeps the most of ridges and thin parts, but "
                                          "twists more quads"),
        ),
        default="thin-part",
        description="How the quads are evened out after they are found")
    surface_fit: BoolProperty(
        name="Fit Surface",
        default=False,
        description="Moves each vertex a little in or out so the quads follow the original's curves and "
                    "sharp edges more closely (about a third nearer where they are farthest). The vertices "
                    "then no longer lie exactly on the original, up to half a quad off it. Same quads "
                    "either way (experimental)")

    # Not a CLI parameter: which marks go to the remesher as marked edges
    # (`l` lines of the input OBJ, RemeshRequest::featureEdges).
    follow_marks: EnumProperty(
        name="Follow Marks",
        items=(
            ("SHARP", "Sharp", "Edges marked Sharp"),
            ("CREASE", "Crease", "Edges with a subdivision crease"),
            ("SEAM", "Seam", "UV seams"),
            ("FACE_SET", "Face Sets", "Borders between Sculpt Mode face sets (experimental: a part "
                                     "whose borders fold the quads is remeshed without them)"),
        ),
        options={"ENUM_FLAG"},
        # On (Kajetan, 2026-10-27). An FBX or OBJ import often marks nearly
        # every edge Sharp (93 % of a sculpt's edges checked): such floods are
        # not sent (_flooded_marks) and the panel shows the counts. Face Sets
        # off: sculptors also use them to mask and hide parts (TODO 5.4).
        default={"SHARP"},
        description="Marked edges the result keeps a row of edges along, whatever their "
                    "angle (Sharp Edge decides only for unmarked edges)")

    # Not a remesh parameter: whether the object's modifiers go into the
    # remesh (TODO G14). The result is built from plain arrays, so it never
    # carries a modifier either way.
    use_modifiers: BoolProperty(
        name="Use Modifiers", default=True,
        description="On: remesh the object as the viewport shows it, its modifiers (Mirror, Subdivision "
                    "Surface, Armature ...) applied; the result has none of them. Off: remesh the object's "
                    "own mesh without its modifiers. To leave out only some modifiers, turn off their "
                    "viewport display (monitor icon in the modifier's header)")

    # Not a remesh parameter: draws the active object's guides (guide_tool.py).
    show_guides: BoolProperty(
        name="Show Guides", default=True,
        description="Show the active object's guides in the viewport (Object Mode)")

    # Not a remesh parameter: a choice next to Repair Folds and Re-run.
    flatten_spikes: BoolProperty(
        name="Also Flatten Needle Spikes", default=False,
        description="Where a fold sits on a needle-like spike and cannot be smoothed out, "
                    "lower the spike's tip to its base. This changes the shape: the panel "
                    "says how many tips moved and how far")

    # Not remesh parameters: what the result copies from the original
    # (transfer.py). The quads do not follow seams, so UVs are opt-in.
    keep_attributes: BoolProperty(
        name="Materials, Groups, Marks", default=True,
        description="Copy the original's materials, vertex groups, colour attributes and "
                    "sharp, crease and seam marks onto the result. Material borders zigzag "
                    "along the quads; marks follow the quads nearest to the marked line")
    keep_uvs: BoolProperty(
        name="UV Maps", default=False,
        description="Copy the original's UV maps. Faces that cross a UV seam reach a little "
                    "past the island's border (on test meshes with many seams up to 6 % of the "
                    "faces come out distorted). For a fresh map, keep the seams (above) and unwrap "
                    "the result again instead")

    # Not remesh parameters: how the density preview is drawn.
    preview_grid: BoolProperty(
        name="Grid", default=True, update=lambda self, context: _redraw(context),
        description="Draw lines along the planned quad directions, about one planned quad apart")
    preview_tint: BoolProperty(
        name="Tint", default=False, update=lambda self, context: _redraw(context),
        description="Tint where the plan puts smaller quads than the median orange, larger ones blue")

    # Mirror symmetry (symmetry.py; sent as run flags, not core parameters
    # of every run).
    symmetry_x: BoolProperty(name="X", description="Remesh the +X half (or -X, see Keep) and mirror it across "
                             "the object's YZ plane, so the result is exactly symmetric in X")
    symmetry_y: BoolProperty(name="Y", description="Remesh one half in Y and mirror it across the XZ plane")
    symmetry_z: BoolProperty(name="Z", description="Remesh one half in Z and mirror it across the XY plane")
    symmetry_side: EnumProperty(
        name="Keep", default="POSITIVE",
        items=(("POSITIVE", "+", "Keep the + side of each plane and mirror it onto the - side"),
               ("NEGATIVE", "-", "Keep the - side of each plane and mirror it onto the + side")),
        description="Which side of the mirror planes is remeshed and copied. Where the sides differ, the "
                    "result copies this one, and its folds or lost parts with it")
    symmetry_fit: BoolProperty(
        name="Fit Plane",
        description="Put each mirror plane where the mesh is most symmetric along its axis, instead of "
                    "through the object's origin (for a mesh whose origin is off its middle)")

    def symmetry_axes(self):
        return {axis for axis, on in enumerate((self.symmetry_x, self.symmetry_y, self.symmetry_z)) if on}

    def symmetry_negative(self):
        return self.symmetry_axes() if self.symmetry_side == "NEGATIVE" else set()

    def parameters(self):
        values = {name: getattr(self, name) for name in worker.PARAMETER_FLAGS}
        if self.shape == "HARD_SURFACE":
            values["adaptivity"] = HARD_SURFACE_ADAPTIVITY
        return values


# Shape > Hard Surface: even quad size. Curvature sizing reads a crease as
# strong curvature and packs thin quads along it (research/cad-layout-plan-2026-12-07.md).
HARD_SURFACE_ADAPTIVITY = 0.0

# How the panel shows the parameters: the main ones, then a collapsed
# "Advanced" section. Every parameter appears exactly once (blender_smoke.py).
MAIN_PARAMETERS = ("target_quads", "adaptivity", "sharp_edge_degrees")
ADVANCED_PARAMETERS = ("resolution", "anisotropy", "edge_scaling", "smooth_normal_degrees", "quad_smoothing",
                       "surface_fit")
# Shown under Fit Surface while it is ticked.
SURFACE_FIT_NOTE = "Vertices will no longer lie exactly on the original: up to half a quad off it."
KEEP_OPTIONS = ("keep_attributes", "keep_uvs")


def _followable(mesh):
    """{kind: per-edge bools} of the mesh's marks and face-set borders,
    kinds that mark some edge only. Borders are followed, never copied onto
    the result as marks (transfer.copied_marks)."""
    if not len(mesh.edges):
        return {}
    edges = {kind: values > 0 for kind, values in transfer.marked_edges(mesh).items()}
    borders = transfer.face_set_borders(mesh)
    if borders is not None and borders.any():
        edges["face_set"] = borders
    return edges


def _marked_pairs(mesh, kinds):
    """Vertex pairs (E, 2) of the mesh's edges that carry any of the marks
    in kinds (follow_marks values)."""
    marks = _followable(mesh)
    wanted = np.zeros(len(mesh.edges), dtype=bool)
    for kind in kinds:
        values = marks.get(kind.lower())
        if values is not None:
            wanted |= values
    return transfer.edge_vertices(mesh)[wanted]


MARK_NAMES = (("sharp", "Sharp"), ("crease", "Crease"), ("seam", "Seam"), ("face_set", "Face Set borders"))


def _mark_counts(mesh):
    """{kind: number of edges} of mesh's marks and face-set borders, marked
    kinds only."""
    return {kind: int(np.count_nonzero(values)) for kind, values in _followable(mesh).items()}


def _flooded_marks(mesh, counts, kinds):
    """The followed kinds (follow_marks values) that flood the mesh
    (transfer.flooded)."""
    return [kind for kind in kinds if transfer.flooded(len(mesh.edges), counts.get(kind.lower(), 0))]


# Edit Mode steps that clear and set each mark, as Blender 4.2 and 5.0 name
# them in the Edit Mode header's Edge menu (VIEW3D_MT_edit_mesh_edges).
MARK_EDIT_STEPS = {
    "SHARP": ("Edge > Clear Sharp", "Edge > Mark Sharp"),
    "SEAM": ("Edge > Clear Seam", "Edge > Mark Seam"),
    "CREASE": ("Edge > Edge Crease, type -1, Enter", "Edge > Edge Crease, type 1, Enter"),
}


# Sculpt Mode header menu that resets face sets, as Blender 4.2 and 5.2
# name it (VIEW3D_MT_face_sets, VIEW3D_MT_face_sets_init).
FACE_SET_RESET_STEP = "Face Sets > Initialize Face Sets > By Loose Parts"


def _flood_hint(flooded, from_result=False):
    """How to replace flooded marks by edges the user chooses, with no
    numpad or other shortcut beyond Tab and A (both on every keyboard)."""
    edits = [kind for kind in flooded if kind in MARK_EDIT_STEPS]
    hints = []
    if edits:
        steps = [MARK_EDIT_STEPS[kind] for kind in edits]
        text = "To follow chosen edges instead: "
        if from_result:
            text += "show the original (eye icon in the Outliner) and click it, then "
        text += ("Tab into Edit Mode, A to select all, %s; select the edges to keep, %s; Tab back and Remesh"
                 % (" and ".join(clear for clear, _ in steps), " and ".join(mark for _, mark in steps)))
        if "SHARP" in edits:
            text += ". Clearing Sharp can change how the original is shaded"
        hints.append(text)
    if "FACE_SET" in flooded:
        hints.append("To follow face sets: in Sculpt Mode, %s gives one face set per part; paint the "
                     "few you want (Draw Face Sets brush) and Remesh" % FACE_SET_RESET_STEP)
    return ". ".join(hints)


def _flood_warning(flooded):
    if not flooded:
        return None
    labels = dict((kind.upper(), label) for kind, label in MARK_NAMES)
    edits = [kind for kind in flooded if kind in MARK_EDIT_STEPS]
    reasons = []
    if edits:
        reasons.append("%s: more than half of the edges carry it, as after an FBX or OBJ import, rather "
                       "than the edges to keep; Keep from Original does not copy it either"
                       % " and ".join(labels[kind] for kind in edits))
    if "FACE_SET" in flooded:
        reasons.append("Face Set borders: more than half of the edges lie on one, so the face sets are "
                       "noise rather than parts")
    return "Follow Marks left out %s. %s" % ("; ".join(reasons), _flood_hint(flooded, from_result=True))


def _mark_line(obj, kinds):
    """Panel line with how many edges of obj carry each mark, and, when a
    followed mark floods the mesh, how to replace it (else None)."""
    if obj is None or obj.type != "MESH":
        return None
    counts = _mark_counts(obj.data)
    if not counts:
        return None
    text = "Marked: " + ", ".join("%s %d" % (label, counts[kind]) for kind, label in MARK_NAMES if kind in counts)
    flooded = _flooded_marks(obj.data, counts, kinds)
    if flooded:
        text += " (most edges: not followed, Remesh runs without them)"
    return text, _flood_hint(flooded) if flooded else None


def _viewport_modifiers(obj):
    """Names of the modifiers the viewport evaluates on obj, in stack order."""
    return [modifier.name for modifier in obj.modifiers if modifier.show_viewport]


@contextlib.contextmanager
def _read_from(context, obj, use_modifiers=True):
    """The object to read the mesh and its data from: obj itself, or, with
    use_modifiers off and a modifier on show, a copy of obj without
    modifiers (same mesh, vertex groups and material slots), so the remesh
    and the copy onto the result (transfer.py) both see the mesh without
    them. The copy lives only inside the with block."""
    if use_modifiers or not _viewport_modifiers(obj):
        yield obj
        return
    bare = obj.copy()
    bare.modifiers.clear()
    context.scene.collection.objects.link(bare)
    try:
        yield bare
    finally:
        bpy.data.objects.remove(bare)


def _modifier_line(obj, use_modifiers):
    """The panel's and report's sentence on obj's modifiers, or None if the
    viewport shows none."""
    modifiers = _viewport_modifiers(obj)
    if not modifiers:
        return None
    if use_modifiers:
        return "Modifiers applied into the result, none kept on it: %s." % ", ".join(modifiers)
    return "Modifiers left out (Use Modifiers off): %s." % ", ".join(modifiers)


def _mesh_arrays(context, obj, follow_marks=(), use_modifiers=True):
    """Vertex positions and triangles of the evaluated mesh, in object space,
    whether most of its faces are smooth shaded, the vertex pairs of the
    edges carrying the marks in follow_marks or a guide (guide_tool.py;
    guides are always sent and never count as a flood), the marks left
    out because they flood the mesh (_flooded_marks), and the sent edges
    that are guides, (G, 2) vertex pairs (none when the object's guides were
    lost to modifiers that change its edges). With use_modifiers off, the
    mesh without the object's modifiers (_read_from)."""
    with _read_from(context, obj, use_modifiers) as read:
        return _evaluated_arrays(context, read, follow_marks)


def _evaluated_arrays(context, obj, follow_marks):
    depsgraph = context.evaluated_depsgraph_get()
    evaluated = obj.evaluated_get(depsgraph)
    mesh = evaluated.to_mesh()
    try:
        mesh.calc_loop_triangles()
        positions = np.empty(len(mesh.vertices) * 3, dtype=np.float32)
        mesh.vertices.foreach_get("co", positions)
        triangles = np.empty(len(mesh.loop_triangles) * 3, dtype=np.int32)
        mesh.loop_triangles.foreach_get("vertices", triangles)
        smooth_faces = np.empty(len(mesh.polygons), dtype=bool)
        mesh.polygons.foreach_get("use_smooth", smooth_faces)
        marked = np.empty((0, 2), dtype=np.int32)
        flooded = []
        # The user's own marks and guides, not the ones Smooth by Angle
        # adds on the evaluated mesh (transfer.own_marks_mesh); the copy
        # onto the result reads the same mesh.
        source = transfer.own_marks_mesh(obj, mesh)
        if follow_marks:
            flooded = _flooded_marks(source, _mark_counts(source), follow_marks)
            marked = _marked_pairs(source, [kind for kind in follow_marks if kind not in flooded])
        guide_edges = guide_tool.guide_pairs(source)
        if len(guide_edges):
            both = np.sort(np.concatenate([marked, guide_edges]).astype(np.int32), axis=1)
            marked = np.unique(both, axis=0)
    finally:
        evaluated.to_mesh_clear()
    smooth = bool(smooth_faces.size) and 2 * np.count_nonzero(smooth_faces) >= smooth_faces.size
    return positions.reshape(-1, 3), triangles.reshape(-1, 3), smooth, marked, flooded, guide_edges


def _source(obj):
    """The object a result was made from, or None if obj is not a result or
    its source was deleted."""
    source = getattr(obj, SOURCE_PROPERTY, None) if obj is not None else None
    return source if source is not obj else None


def _source_problem(context, source):
    """Why the source object cannot be remeshed now, or None. Only an object
    the depsgraph evaluates can be read: hidden with H is fine, disabled in
    viewports or outside the view layer is not."""
    if source.type != "MESH":
        return "\"%s\" is not a mesh" % source.name
    if source.name not in context.view_layer.objects:
        return "\"%s\" is not in this view layer" % source.name
    if source.hide_viewport:
        return "\"%s\" is disabled in viewports (Outliner: monitor icon)" % source.name
    return None


def _mesh_fingerprint(mesh):
    positions = np.empty(len(mesh.vertices) * 3, dtype=np.float32)
    mesh.vertices.foreach_get("co", positions)
    sizes = np.empty(len(mesh.polygons), dtype=np.int32)
    mesh.polygons.foreach_get("loop_total", sizes)
    return panel_context.fingerprint(positions, sizes)


# (object name, mesh pointer) -> whether that result's mesh differs from its
# BUILT_PROPERTY; emptied on any geometry change, undo or file load, so the
# panel hashes a mesh once per change and not on every redraw.
_edited_cache = {}


def _result_edited(obj, cached=True):
    """Whether the result obj's mesh changed since its run built it. False
    outside Object Mode (Edit and Sculpt Mode keep the changes elsewhere
    until they are left) and for results made before 0.5."""
    built = obj.get(BUILT_PROPERTY)
    if not built or obj.mode != "OBJECT":
        return False
    key = (obj.name, obj.data.as_pointer())
    edited = _edited_cache.get(key) if cached else None
    if edited is None:
        edited = _mesh_fingerprint(obj.data) != built
        _edited_cache[key] = edited
    return edited


@bpy.app.handlers.persistent
def _forget_edits(*_args):
    """depsgraph_update_post (on a geometry change), undo, redo and file load."""
    updates = getattr(_args[1], "updates", None) if len(_args) > 1 else None
    if updates is not None and not any(update.is_updated_geometry for update in updates):
        return
    _edited_cache.clear()


def _poll_blocked(cls, context):
    """Remesh and Preview Density: True when they can run; else the reason
    becomes the greyed button's tooltip (TODO G16 a)."""
    if _job is not None or _plan_job is not None:
        cls.poll_message_set("A remesh or density preview is running")
        return False
    obj = context.active_object
    reason = panel_context.blocker(obj.name if obj else None, obj.type if obj else None, context.mode)
    if reason:
        cls.poll_message_set(reason)
    return reason is None


def _scale_ratio(obj):
    """Largest over smallest stretch of the object's world matrix (singular
    values, so shear from a rotated parent counts too); 0 if degenerate."""
    stretch = np.linalg.svd(np.array(obj.matrix_world.to_3x3()), compute_uv=False)
    return float(stretch[0] / stretch[-1]) if stretch[-1] > 0 else 0.0


def _object_symmetry(obj):
    """The axes an enabled Mirror modifier mirrors, and those of the mesh's
    own symmetry (Sculpt and Edit Mode X/Y/Z)."""
    mirror = set()
    for modifier in obj.modifiers:
        if modifier.type == "MIRROR" and modifier.show_viewport and modifier.mirror_object is None:
            mirror |= {axis for axis in range(3) if modifier.use_axis[axis]}
    mesh = obj.data
    own = {axis for axis, name in enumerate(("use_mirror_x", "use_mirror_y", "use_mirror_z")) if getattr(mesh, name, False)}
    return mirror, own


def _symmetry_rows(context, obj, positions, axes, center=(0.0, 0.0, 0.0), use_modifiers=True):
    """symmetry.check() on the evaluated mesh (object space, as remeshed:
    without the modifiers when use_modifiers is off)."""
    from mathutils.bvhtree import BVHTree
    with _read_from(context, obj, use_modifiers) as read:
        tree = BVHTree.FromObject(read, context.evaluated_depsgraph_get())

    def nearest(point):
        found = tree.find_nearest(point)
        return found[3] if found[0] is not None else 0.0

    return symmetry.check(positions, axes, center, nearest)


# The last symmetry check per object name: (axes, side, fit, use_modifiers, lines).
_symmetry_checked = {}


def _symmetry_lines(context, obj, settings, positions):
    """Panel and report lines of the symmetry check, and the plane centre to
    send (fitted with Fit Plane)."""
    axes, negative = settings.symmetry_axes(), settings.symmetry_negative()
    rows = _symmetry_rows(context, obj, positions, axes, use_modifiers=settings.use_modifiers)
    center = (0.0, 0.0, 0.0)
    lines = []
    if settings.symmetry_fit:
        center = symmetry.fitted_center(rows, center)
        moved = [row for row in rows if row["fit"] is not None]
        if moved:
            rows = _symmetry_rows(context, obj, positions, axes, center, settings.use_modifiers)
            lines += [("Mirror plane fitted at %s = %.4g" % (symmetry.AXES[row["axis"]].upper(), row["fit"]), False)
                      for row in moved]
            rows = [dict(row, fit=None) for row in rows]
    lines = symmetry.check_lines(rows, negative) + lines
    _symmetry_checked[obj.name] = (tuple(sorted(axes)), settings.symmetry_side, settings.symmetry_fit,
                                   settings.use_modifiers, lines)
    return lines, center


def _uneven_scale_warning(obj):
    ratio = _scale_ratio(obj)
    if ratio != 0.0 and ratio <= UNEVEN_SCALE_RATIO:
        return None
    return ("\"%s\" is scaled unevenly (%s), so the quads come out stretched. Apply the "
            "scale first: select it, Ctrl+A > Scale, then remesh."
            % (obj.name, "%.2f : 1" % ratio if ratio else "flattened to zero"))


def _place_like(obj, source):
    """Give obj the source's parent, local transform and collections, so it
    sits where the source is and moves with the source's parent."""
    obj.parent = source.parent
    if source.parent is not None:
        obj.parent_type = source.parent_type
        obj.parent_bone = source.parent_bone
        obj.parent_vertices = source.parent_vertices
        obj.matrix_parent_inverse = source.matrix_parent_inverse.copy()
    obj.rotation_mode = source.rotation_mode
    for name in ("location", "rotation_euler", "rotation_quaternion", "rotation_axis_angle", "scale",
                 "delta_location", "delta_rotation_euler", "delta_rotation_quaternion", "delta_scale"):
        setattr(obj, name, getattr(source, name))


def _keep(context, source, result, report, settings, use_modifiers=True):
    """Copy what the settings ask for from the source onto the result, read
    as the remesh read it (use_modifiers); a failure costs the copy, never
    the result."""
    if not (settings.keep_attributes or settings.keep_uvs):
        return
    try:
        with _read_from(context, source, use_modifiers) as read:
            if settings.keep_attributes:
                report["kept"] = transfer.transfer(context, read, result, uvs=settings.keep_uvs)
            else:
                report["kept"] = transfer.transfer_uvs(context, read, result)
    except Exception as error:  # noqa: BLE001 - any failure here must not lose the result
        report.setdefault("warnings", []).append("Could not copy data from the original: %s" % error)
    result[REPORT_PROPERTY] = json.dumps(report)


def _track(source, key, result, report):
    """Add the run to the source's history and give the result's report the
    Raise Target Quads hint for it (report["raise"])."""
    history = raise_hint.record(raise_hint.load(source.get(HISTORY_PROPERTY)), key, report)
    if history is None:
        return
    source[HISTORY_PROPERTY] = json.dumps(history)
    hint = raise_hint.hint(history, worker.MAXIMUM_TARGET_QUADS)
    if hint:
        report["raise"] = hint
        result[REPORT_PROPERTY] = json.dumps(report)


def _build_object(context, source, outcome, smooth, warnings=(), addon_settings=None, guide_edges=0,
                  modifiers=None):
    """The result object, linked next to the source and placed like it,
    smooth shaded if the source mostly was. No edges are marked sharp: no
    angle threshold suits both sculpts and hard surfaces (at 30 degrees 7-21 %
    of the edges of 5k-quad sculpts, at 90 a few stray edges of a cube)."""
    mesh = bpy.data.meshes.new(source.name + "_remesh")
    offsets = np.concatenate(([0], np.cumsum(outcome.face_sizes, dtype=np.int64)))
    indices = outcome.face_indices.tolist()
    faces = [indices[offsets[i]:offsets[i + 1]] for i in range(len(outcome.face_sizes))]
    mesh.from_pydata(outcome.positions.tolist(), [], faces, shade_flat=not smooth)
    changed = mesh.validate()
    mesh.update()
    obj = bpy.data.objects.new(source.name + "_remesh", mesh)
    _place_like(obj, source)
    for collection in source.users_collection or [context.scene.collection]:
        collection.objects.link(obj)
    report = dict(outcome.report)
    report["warnings"] = list(report.get("warnings", [])) + list(warnings)
    if addon_settings:
        report["addon"] = dict(addon_settings)
    report["guide_edges"] = guide_edges
    if modifiers:
        report["modifiers"] = modifiers
    if changed:
        report["warnings"].append("Blender's mesh validation changed the result")
    obj[REPORT_PROPERTY] = json.dumps(report)
    setattr(obj, SOURCE_PROPERTY, source)
    return obj, report


def _show_result(context, result, hidden):
    """Select the result and hide the objects it replaces, in the viewport
    and in renders (F12 would otherwise draw them on top of each other)."""
    for selected in list(context.view_layer.objects.selected):
        selected.select_set(False)
    for obj in hidden:
        if obj is not None and obj.name in context.view_layer.objects:
            obj.hide_set(True)
            obj.hide_render = True
    result.select_set(True)
    context.view_layer.objects.active = result


def _redraw(context):
    screen = context.screen
    if screen is None:
        return
    for area in screen.areas:
        if area.type == "VIEW_3D":
            area.tag_redraw()


class OBJECT_OT_remesh_quads(bpy.types.Operator):
    """Remesh the active mesh into quads in a separate process (Esc cancels). On a result, remesh its source again"""
    bl_idname = "object." + ID + "_remesh"
    bl_label = "Remesh"
    bl_options = {"REGISTER", "UNDO"}

    # Set by the "Repair Folds and Re-run" button: the fold repair on, which
    # needs a source to run on.
    repair_folds: BoolProperty(default=False, options={"HIDDEN", "SKIP_SAVE"})
    flatten_spikes: BoolProperty(default=False, options={"HIDDEN", "SKIP_SAVE"})

    @classmethod
    def poll(cls, context):
        return _poll_blocked(cls, context)

    def invoke(self, context, event):
        # A stray extra zero in Target Quads can exhaust the machine's memory,
        # and a run that needs more than is free swaps until the computer
        # freezes or the system stops the remesher.
        target = _settings(context).target_quads
        needed = worker.peak_memory_bytes(target)
        available = worker.available_memory_bytes()
        if available is not None and needed > available:
            return context.window_manager.invoke_confirm(
                self, event, title="Not enough free memory for %s quads" % format(target, ","),
                message="This needs about %.1f GB of memory, but only %.1f GB is free now. "
                        "The computer may freeze or the remesher may be stopped: close other "
                        "programs or lower Target Quads." % (needed / 1e9, available / 1e9),
                confirm_text="Remesh Anyway", icon="WARNING")
        if target > worker.LARGE_TARGET_QUADS:
            return context.window_manager.invoke_confirm(
                self, event, title="Remesh to %s quads?" % format(target, ","),
                message="This needs about %.1f GB of memory and can take a long time."
                        % (needed / 1e9),
                confirm_text="Remesh", icon="WARNING")
        return self.execute(context)

    def execute(self, context):
        global _job, _cancel_from_panel, _last_status, _last_message, _last_report, _last_run
        preferences = _preferences(context)
        configured = bpy.path.abspath(preferences.executable) if preferences else ""
        executable = worker.find_executable(configured)
        if executable is None:
            self.report({"ERROR"}, "Remesher executable not found; set it in the %s preferences" % NAME)
            return {"CANCELLED"}
        obj = context.active_object
        self._replaced = None
        # On a result, remesh its unchanged source and hide this result,
        # never the result itself (that would remesh a remesh).
        source = _source(obj)
        if source is not None:
            problem = _source_problem(context, source)
            if problem:
                self.report({"ERROR"}, "Cannot remesh the original: %s. Show it, or clear "
                            "Source in the %s panel to remesh this result itself" % (problem, NAME))
                return {"CANCELLED"}
            self._replaced = obj.name
            if _result_edited(obj, cached=False):
                self.report({"WARNING"}, "\"%s\" was changed since its remesh: Remesh runs on the original "
                            "and hides it (your changes stay in it). Clear Source to remesh it itself" % obj.name)
            obj = source
        elif self.repair_folds:
            self.report({"ERROR"}, "The original object is gone; select it and remesh again")
            return {"CANCELLED"}
        settings = _settings(context)
        positions, triangles, self._smooth, marked, flooded, self._guide_edges = _mesh_arrays(
            context, obj, settings.follow_marks, settings.use_modifiers)
        if len(triangles) == 0:
            self.report({"ERROR"}, "The mesh has no faces")
            return {"CANCELLED"}
        if not len(self._guide_edges) and guide_tool.guide_flags(obj.data) is not None:
            self.report({"WARNING"}, "The guides were not used: a modifier changes the mesh's edges. "
                        "Untick Use Modifiers, or apply the modifiers, then draw the guides")
        # After a run that lost parts, measure this one against that run's
        # quad width too, so the panel can say whether those parts came back.
        parameters, self._history_key = _run_parameters(obj, settings, positions, triangles, marked, executable)
        if self.repair_folds:
            parameters["repair_folds"] = True
            if self.flatten_spikes:
                parameters["flatten_spikes"] = True
        symmetry_warnings = []
        if settings.symmetry_axes():
            if (worker.worker_interface(executable) or (0, 0)) < worker.SYMMETRY_INTERFACE:
                self.report({"ERROR"}, "The configured remesher has no Symmetry; use the one bundled with the add-on")
                return {"CANCELLED"}
            lines, center = _symmetry_lines(context, obj, settings, positions)
            symmetry_warnings = [text for text, warning in lines if warning]
            parameters["symmetry"] = symmetry.planes_text(settings.symmetry_axes(), settings.symmetry_negative())
            parameters["symmetry_center"] = symmetry.center_text(center)
        digest = input_cache.mesh_digest(positions, triangles, marked)
        # The preview's run, if it waits for exactly this one, goes on. A
        # symmetric run never matches (the preview plans the whole mesh,
        # without symmetry), so it starts over.
        job = _plans.take(plan_store.run_key(obj.name, digest, _worker_key(executable), parameters))
        self._continued = job is not None and job.resume()
        if not self._continued:
            if job is not None:
                job.cleanup()
            # The input cache holds the whole mesh; a symmetric run remeshes a cut part.
            job = worker.RemeshJob(executable, positions, triangles, parameters, marked,
                                   input_cache=None if "symmetry" in parameters else
                                   _input_cache_path(executable, positions, triangles, marked, digest),
                                   guide_edges=_measured_guides(executable, self._guide_edges))
            try:
                job.start()
            except (OSError, ValueError) as error:
                job.cleanup()
                self.report({"ERROR"}, "Could not start the remesher: %s" % error)
                return {"CANCELLED"}
        _job = job
        _cancel_from_panel = False
        _last_status, _last_message, _last_report = "running", "", None
        self._addon_settings = _addon_settings(settings)
        _last_run = {"settings": dict(parameters, **self._addon_settings), "input_triangles": len(triangles),
                     "log": None, "result": None}
        self._source_name = obj.name
        self._warnings = [w for w in (_uneven_scale_warning(obj), _flood_warning(flooded)) if w] + symmetry_warnings
        self._modifiers = _modifier_line(obj, settings.use_modifiers)
        self._timer = context.window_manager.event_timer_add(0.1, window=context.window)
        context.window_manager.modal_handler_add(self)
        self._status_text(context)
        return {"RUNNING_MODAL"}

    def _status_text(self, context):
        if _job.cancel_requested:
            text = NAME + ": cancelling..."
        else:
            stall = report_rows.stall_status(_job.silent, _job.elapsed, _job.parameters["target_quads"])
            text = "%s: %d%% %s%s   (Esc to cancel)" % (NAME, round(_job.fraction * 100), _job.step,
                                                       "   " + stall if stall else "")
        context.workspace.status_text_set(text)

    def modal(self, context, event):
        if event.type == "ESC" and event.value == "PRESS":
            _job.cancel()
            self._status_text(context)
            return {"RUNNING_MODAL"}
        if event.type != "TIMER":
            return {"PASS_THROUGH"}
        if _cancel_from_panel:
            _job.cancel()
        _job.poll()
        if not _job.done:
            self._status_text(context)
            _redraw(context)
            return {"PASS_THROUGH"}
        return self._finish(context)

    def _finish(self, context):
        global _job, _last_status, _last_message, _last_report
        outcome = _job.outcome()
        self._stop(context)
        _last_status, _last_message, _last_report = outcome.status, outcome.message, outcome.report
        _last_run["log"] = outcome.log
        if not outcome.ok:
            if outcome.log:
                print(NAME + " worker output:\n" + outcome.log)
            level = {"WARNING"} if outcome.status == "cancelled" else {"ERROR"}
            self.report(level, "%s %s: %s" % (
                NAME, report_rows.STATUS_TEXT.get(outcome.status, outcome.status), outcome.message))
            return {"CANCELLED"}
        source = bpy.data.objects.get(self._source_name)
        if source is None:
            # Deleted while the remesher ran.
            _last_status, _last_report = "failed", None
            _last_message = "\"%s\" was deleted during the remesh" % self._source_name
            self.report({"ERROR"}, "%s: %s" % (NAME, _last_message))
            return {"CANCELLED"}
        # The result is what to look at now; the plan stays kept for later.
        density.hide()
        new_obj, _last_report = _build_object(context, source, outcome, self._smooth, self._warnings,
                                              self._addon_settings, len(self._guide_edges), self._modifiers)
        _last_run["result"] = new_obj.name
        _keep(context, source, new_obj, _last_report, _settings(context), self._addon_settings["use_modifiers"])
        new_obj[BUILT_PROPERTY] = _mesh_fingerprint(new_obj.data)
        _track(source, self._history_key, new_obj, _last_report)
        _show_result(context, new_obj, (source, bpy.data.objects.get(self._replaced) if self._replaced else None))
        output = outcome.report.get("output", {})
        self.report({"INFO"}, "%s: %d quads, %d non-quads%s" % (
            NAME, output.get("quads", 0), output.get("non_quads", 0),
            " (went on from the density preview)" if self._continued else ""))
        return {"FINISHED"}

    def _stop(self, context):
        global _job
        context.window_manager.event_timer_remove(self._timer)
        context.workspace.status_text_set(None)
        _redraw(context)
        _job = None

    def cancel(self, context):
        # Blender removes the handler, e.g. when another file is loaded.
        global _last_status, _last_message
        if _job is not None:
            _job.cleanup()
            _last_status, _last_message = "cancelled", "stopped by Blender"
            if _last_run is not None:
                _last_run["log"] = ""
            self._stop(context)


def _run_parameters(obj, settings, positions, triangles, marked, executable):
    """(parameters of a Remesh of obj now, the key of its run history):
    the panel's settings and, after a run that lost parts, that run's quad
    width to measure against (raise_hint.py). The same for Preview Density,
    so the preview's run can be the Remesh's."""
    parameters = settings.parameters()
    history_key = raise_hint.input_key(positions, triangles, marked, parameters)
    reference = raise_hint.reference_target(raise_hint.load(obj.get(HISTORY_PROPERTY)), history_key,
                                            parameters["target_quads"])
    if reference and (worker.worker_interface(executable) or (0, 0)) >= worker.LOST_PARTS_REFERENCE_INTERFACE:
        parameters["lost_parts_reference"] = reference
    return parameters, history_key


def _measured_guides(executable, guide_edges):
    """The guide edges to send for the report's per-guide check, or None
    (no guides, or a worker from before GUIDE_REPORT_INTERFACE)."""
    if guide_edges is None or not len(guide_edges):
        return None
    return guide_edges if (worker.worker_interface(executable) or (0, 0)) >= worker.GUIDE_REPORT_INTERFACE else None


def _addon_settings(settings):
    """The panel's settings that are not remesher parameters."""
    return {"shape": settings.shape,
            "follow_marks": sorted(settings.follow_marks), "use_modifiers": settings.use_modifiers,
            "keep_attributes": settings.keep_attributes, "keep_uvs": settings.keep_uvs}


def _shown_report(context):
    """(status, message, report, from_last_run) of the result box: a failed
    or cancelled last run stays on show until the next run; otherwise the
    active object's own report, if it is a result."""
    status, message, report = _last_status, _last_message, _last_report
    obj = context.active_object
    if status in ("", "ok") and obj is not None and REPORT_PROPERTY in obj:
        try:
            report = json.loads(obj[REPORT_PROPERTY])
            status, message = report.get("status", ""), report.get("message", "")
        except ValueError:
            return status, message, report, status != ""
        return status, message, report, _last_run is not None and obj.name == _last_run["result"]
    return status, message, report, status != ""


def copy_report_text(context):
    """The Copy Report text for what the result box shows."""
    status, message, report, last = _shown_report(context)
    preferences = _preferences(context)
    executable = worker.find_executable(bpy.path.abspath(preferences.executable) if preferences else "")
    if report and "parameters" in report:
        settings = dict(report["parameters"], **report.get("addon", {}))
    else:
        settings = _last_run["settings"] if last and _last_run else {}
    info = {
        "addon_build": worker.addon_build_id(),
        "worker_build": worker.worker_build_id(executable) if executable else None,
        "blender": bpy.app.version_string,
        "system": report_rows.system_text(),
        "settings": settings,
        "home": os.path.expanduser("~"),
    }
    if last and _last_run:
        info["input_triangles"] = _last_run["input_triangles"]
        info["log"] = _last_run["log"]
    return report_rows.copy_text(status, message, report, info)


class OBJECT_OT_copy_report(bpy.types.Operator):
    """Copy the result box, settings, build, Blender and system versions and the remesher's last output to the clipboard, for a bug report. No mesh data and no user names"""
    bl_idname = "object." + ID + "_copy_report"
    bl_label = "Copy Report"

    @classmethod
    def poll(cls, context):
        return _shown_report(context)[0] not in ("", "running")

    def execute(self, context):
        context.window_manager.clipboard = copy_report_text(context)
        self.report({"INFO"}, "%s report copied: paste it into the bug report form or an e-mail" % NAME)
        return {"FINISHED"}


class OBJECT_OT_remesh_quads_cancel(bpy.types.Operator):
    """Cancel the running remesh"""
    bl_idname = "object." + ID + "_cancel"
    bl_label = "Cancel"

    @classmethod
    def poll(cls, context):
        return _job is not None and not _job.cancel_requested

    def execute(self, context):
        global _cancel_from_panel
        _cancel_from_panel = True
        return {"FINISHED"}


class OBJECT_OT_density_preview(bpy.types.Operator):
    """Plan the remesh at Target Quads and draw the planned quad size over the mesh: lines """ \
        """about one quad apart. Changing Target Quads by up to 20 % redraws it without planning """ \
        """again, and Remesh at the planned count goes on from the preview instead of starting """ \
        """over. Shows size only: loops and poles appear after Remesh. A region is usually within """ \
        """about 5 % of the result's size; small flat parts and CAD parts can be 10-30 % off; a big """ \
        """low-poly face shows its average. Click again to hide it (Esc cancels)"""
    bl_idname = "object." + ID + "_density_preview"
    bl_label = "Preview Density"

    @classmethod
    def poll(cls, context):
        return _poll_blocked(cls, context)

    def execute(self, context):
        global _plan_job, _cancel_plan_from_panel
        preview, stale = _preview_state(context)
        obj = context.active_object
        # Like Remesh: on a result, its source.
        source = _source(obj)
        target = source if source is not None else obj
        if preview is not None and stale is None and preview.object_name == target.name:
            density.hide()
            return {"FINISHED"}
        preferences = _preferences(context)
        executable = worker.find_executable(bpy.path.abspath(preferences.executable) if preferences else "")
        if executable is None:
            self.report({"ERROR"}, "Remesher executable not found; set it in the %s preferences" % NAME)
            return {"CANCELLED"}
        settings = _settings(context)
        positions, triangles, _smooth, marked, _flooded, guide_edges = _mesh_arrays(
            context, target, settings.follow_marks, settings.use_modifiers)
        if len(triangles) == 0:
            self.report({"ERROR"}, "The mesh has no faces")
            return {"CANCELLED"}
        digest = input_cache.mesh_digest(positions, triangles, marked)
        worker_key = _worker_key(executable)
        self._object_name = target.name
        self._key = density.settings_key(settings)
        self._plan_key = plan_store.plan_key(target.name, digest, worker_key, self._key)
        kept = _plans.plan(self._plan_key)
        if kept is not None and density.in_band(kept.plan.quads, settings.target_quads):
            density.show(kept)
            return {"FINISHED"}
        parameters, _history = _run_parameters(target, settings, positions, triangles, marked, executable)
        # A run that waits after its plan, so Remesh can go on with it; a
        # worker from before that can only plan.
        wait = (worker.worker_interface(executable) or (0, 0)) >= worker.PLAN_WAIT_INTERFACE
        if not wait:
            parameters = settings.parameters()
        self._run_key = plan_store.run_key(target.name, digest, worker_key, parameters)
        job = worker.RemeshJob(executable, positions, triangles, parameters, marked, plan=not wait,
                               wait_after_plan=wait,
                               input_cache=_input_cache_path(executable, positions, triangles, marked, digest),
                               guide_edges=_measured_guides(executable, guide_edges) if wait else None)
        # One preview worker at a time: the one that waited goes.
        _plans.stop_waiting()
        try:
            job.start()
        except (OSError, ValueError) as error:
            job.cleanup()
            self.report({"ERROR"}, "Could not start the remesher: %s" % error)
            return {"CANCELLED"}
        density.hide()
        _plan_job = job
        _cancel_plan_from_panel = False
        self._positions, self._triangles = positions, triangles
        self._guides = guide_tool.guide_pairs(target.data) if len(guide_edges) else None
        self._timer = context.window_manager.event_timer_add(0.1, window=context.window)
        context.window_manager.modal_handler_add(self)
        return {"RUNNING_MODAL"}

    def modal(self, context, event):
        if event.type == "ESC" and event.value == "PRESS":
            _plan_job.cancel()
            return {"RUNNING_MODAL"}
        if event.type != "TIMER":
            return {"PASS_THROUGH"}
        if _cancel_plan_from_panel:
            _plan_job.cancel()
        _plan_job.poll()
        if _plan_job.waiting and not _plan_job.cancel_requested:
            job = _plan_job
            outcome = job.plan_outcome()
            self._stop(context)
            if outcome.ok:
                _plans.park(self._run_key, job)
                if not bpy.app.timers.is_registered(_expire_waiting):
                    bpy.app.timers.register(_expire_waiting, first_interval=60.0)
            else:
                job.cleanup()
            return self._show(outcome)
        if not _plan_job.done:
            context.workspace.status_text_set("%s: planning %d%%   (Esc to cancel)" % (NAME, round(_plan_fraction() * 100)))
            _redraw(context)
            return {"PASS_THROUGH"}
        outcome = _plan_job.outcome()
        self._stop(context)
        return self._show(outcome)

    def _show(self, outcome):
        if not outcome.ok:
            if outcome.log:
                print(NAME + " worker output:\n" + outcome.log)
            level = {"WARNING"} if outcome.status == "cancelled" else {"ERROR"}
            self.report(level, "%s preview %s: %s" % (
                NAME, report_rows.STATUS_TEXT.get(outcome.status, outcome.status), outcome.message))
            return {"CANCELLED"}
        preview = density.Preview(self._object_name, self._key, outcome.plan, self._positions,
                                  self._triangles, outcome.report, self._guides)
        _plans.add_plan(self._plan_key, preview)
        density.show(preview)
        return {"FINISHED"}

    def _stop(self, context):
        global _plan_job
        context.window_manager.event_timer_remove(self._timer)
        context.workspace.status_text_set(None)
        _redraw(context)
        _plan_job = None

    def cancel(self, context):
        if _plan_job is not None:
            _plan_job.cleanup()
            self._stop(context)


def _plan_fraction():
    """How far the running preview's plan is, 0..1."""
    if _plan_job is None:
        return 0.0
    if _plan_job.wait_after_plan:
        return min(1.0, _plan_job.fraction / worker.PLAN_READY_FRACTION)
    return _plan_job.fraction


def _expire_waiting():
    """bpy.app.timers: stops the preview's waiting run after plan_store.WAIT_SECONDS unused."""
    return 60.0 if _plans.expire() else None


class OBJECT_OT_density_preview_cancel(bpy.types.Operator):
    """Stop planning the density preview"""
    bl_idname = "object." + ID + "_density_preview_cancel"
    bl_label = "Cancel"

    @classmethod
    def poll(cls, context):
        return _plan_job is not None and not _plan_job.cancel_requested

    def execute(self, context):
        global _cancel_plan_from_panel
        _cancel_plan_from_panel = True
        return {"FINISHED"}


def _length_text(context, preview, value):
    """value (object units of the previewed object) in the scene's units."""
    obj = bpy.data.objects.get(preview.object_name)
    scale = sum(abs(s) for s in obj.matrix_world.to_scale()) / 3.0 if obj is not None else 1.0
    unit = context.scene.unit_settings
    return bpy.utils.units.to_string(unit.system, "LENGTH", value * scale * unit.scale_length, precision=3)


def _draw_density(layout, context, settings, room):
    box = layout.box()
    preview, stale = _preview_state(context)
    if _plan_job is not None:
        fraction = _plan_fraction()
        text = "Cancelling..." if _plan_job.cancel_requested else "Planning %d%%" % round(fraction * 100)
        box.progress(factor=fraction, type="BAR", text=text)
        box.operator(OBJECT_OT_density_preview_cancel.bl_idname, icon="CANCEL")
        return
    shown = preview is not None and stale is None
    box.operator(OBJECT_OT_density_preview.bl_idname, icon="MOD_REMESH" if not shown else "HIDE_OFF",
                 text="Hide Density Preview" if shown else ("Update Density Preview" if preview else "Preview Density"),
                 depress=shown)
    if preview is None:
        return
    column = box.column(align=True)
    width = room.box - room.pad

    def lines(texts, icon_first=None):
        for text in texts:
            for i, part in enumerate(report_rows.wrap(text, width - (room.icon if icon_first else 0), room.measure)):
                if icon_first:
                    column.label(text=part, icon=icon_first if i == 0 else "BLANK1")
                else:
                    column.label(text=part)

    if stale:
        lines([stale + ": preview again"], "INFO")
        return
    quads = settings.target_quads
    planned = preview.plan.quads
    low, middle, high = preview.edge_range(quads)
    texts = ["About %s quads planned (%s asked)" % (format(round(preview.plan.planned_quads(quads)), ","),
                                                   format(quads, ",")),
             "Quad edge about %s, from %s to %s" % (_length_text(context, preview, middle),
                                                    _length_text(context, preview, low),
                                                    _length_text(context, preview, high))]
    # The core's small-part floor (TODO G13): many tiny loose parts each get a
    # minimum that Target Quads does not lower; the core warns above the same share.
    parts, extra = preview.plan.floor_parts(quads)
    if quads and extra > report_rows.FLOOR_EXTRA_SHARE * quads:
        texts.append("%s small parts get a minimum of quads each, %s of the planned quads; "
                     "separate them (P > By Loose Parts) to stay near the target"
                     % (format(parts, ","), format(round(extra), ",")))
    loops = preview.guide_loops(quads)
    if loops:
        shown_loops = loops[:4]
        counts = ", ".join(format(round(count), ",") for _closed, count in shown_loops)
        closed = all(c for c, _count in shown_loops)
        texts.append("Guides: about %s quads %s%s" % (counts, "around" if closed else "along",
                                                      " (and %d more)" % (len(loops) - 4) if len(loops) > 4 else ""))
    lines(texts)
    lines([_remesh_line(context, preview, quads, planned)], "PLAY")
    lines(["Lines follow the planned quads; exact loops and poles appear after Remesh",
           "Target Quads %s to %s redraws without planning again"
           % (format(math.ceil(planned * (1.0 - density.BAND / 100.0)), ","),
              format(math.floor(planned * (1.0 + density.BAND / 100.0)), ","))])
    row = box.row(align=True)
    grid = row.row(align=True)
    # A plan from a worker before the cover (it can only plan) has no lines.
    grid.enabled = preview.plan.cover is not None
    grid.prop(settings, "preview_grid", toggle=True)
    row.prop(settings, "preview_tint", toggle=True)
    if settings.preview_tint:
        lines(["Orange: smaller quads than the median, blue: larger"])


def _remesh_line(context, preview, quads, planned):
    """What Remesh does now, next to the preview it would go on from."""
    waiting = _plans.waiting_key()
    if waiting is None or waiting[0] != preview.object_name:
        return "Remesh runs from the start (the preview's run has stopped)"
    # The mesh is the preview's while it is drawn (an edit hides it).
    sent = dict(waiting[3])
    changed = [name for name, value in _settings(context).parameters().items()
               if name != "target_quads" and sent.get(name) != value]
    if changed:
        return "Remesh runs from the start (a setting changed since the preview)"
    # A symmetric run remeshes the kept side only, so it never continues the
    # preview's run of the whole mesh (OBJECT_OT_remesh.invoke's run key).
    if _settings(context).symmetry_axes():
        return "Remesh runs from the start (Symmetry remeshes one side; the preview shows the whole mesh)"
    if quads != sent.get("target_quads"):
        return "Remesh at %s goes on from the preview; at %s it runs from the start" % (
            format(planned, ","), format(quads, ","))
    return "Remesh goes on from the preview (about half its time is done)"


# Room for text in the sidebar, in pixels: `panel` is a row of the panel,
# `box` a row inside the report's box, `icon` what an icon in front of a label
# takes, `pad` the margin Blender keeps in front of a label's text and `space`
# the gap between the columns of a split row.  Characters (measure len) where
# Blender gives no region.
TextRoom = collections.namedtuple("TextRoom", "panel box icon pad space measure")


class OBJECT_OT_set_target_quads(bpy.types.Operator):
    """Set Target Quads to this count; press Remesh to try it"""
    bl_idname = "object." + ID + "_set_target"
    bl_label = "Set Target Quads"
    bl_options = {"INTERNAL"}

    target: IntProperty(min=1, max=worker.MAXIMUM_TARGET_QUADS, options={"HIDDEN", "SKIP_SAVE"})

    @classmethod
    def poll(cls, context):
        return _job is None

    def execute(self, context):
        _settings(context).target_quads = self.target
        self.report({"INFO"}, "Target Quads set to %s: press Remesh to try it" % format(self.target, ","))
        return {"FINISHED"}


class OBJECT_OT_toggle_original(bpy.types.Operator):
    """Show or hide the original this result was made from. Remesh hid it; baking from it needs it shown
    (a hidden original stops the bake with "No valid selected objects"). Renders still leave it out"""
    bl_idname = "object." + ID + "_toggle_original"
    bl_label = "Show Original"
    bl_options = {"INTERNAL", "UNDO"}

    @classmethod
    def poll(cls, context):
        source = _source(context.active_object)
        return source is not None and source.name in context.view_layer.objects

    def execute(self, context):
        source = _source(context.active_object)
        if _original_hidden(source):
            # Disabled in viewports (the monitor icon) would keep it hidden.
            source.hide_viewport = False
            source.hide_set(False)
        else:
            source.hide_set(True)
        _redraw(context)
        return {"FINISHED"}


def _original_hidden(source):
    return source.hide_viewport or source.hide_get()


class OBJECT_OT_keep_quads(bpy.types.Operator):
    """Hide the Raise Target Quads hint for this original until its mesh or the settings change"""
    bl_idname = "object." + ID + "_keep_quads"
    bl_label = "Keep These Quads"
    bl_options = {"INTERNAL", "UNDO"}

    @classmethod
    def poll(cls, context):
        obj = context.active_object
        return obj is not None and REPORT_PROPERTY in obj

    def execute(self, context):
        obj = context.active_object
        try:
            report = json.loads(obj[REPORT_PROPERTY])
        except ValueError:
            return {"CANCELLED"}
        if "raise" in report:
            report["raise"]["dismissed"] = True
            obj[REPORT_PROPERTY] = json.dumps(report)
        source = _source(obj)
        history = raise_hint.load(source.get(HISTORY_PROPERTY)) if source is not None else None
        if history is not None:
            history["dismissed"] = True
            source[HISTORY_PROPERTY] = json.dumps(history)
        _redraw(context)
        return {"FINISHED"}


def _draw_raise_hint(box, hint, room):
    """The Raise Target Quads hint under the warnings, with Set and dismiss."""
    text = raise_hint.text(hint)
    if not text:
        return
    column = box.column(align=True)
    for i, line in enumerate(report_rows.wrap(text, room.box - room.icon - room.pad, room.measure)):
        column.label(text=line, icon="INFO" if i == 0 else "BLANK1")
    if hint["state"] == "back":
        return
    # Beside Set the dismiss is an icon (its tooltip says what it does): two
    # labels side by side would be cut off in a narrow sidebar.
    row = box.row(align=True)
    row.enabled = _job is None
    if hint.get("next"):
        operator = row.operator(OBJECT_OT_set_target_quads.bl_idname, text="Set %s" % format(hint["next"], ","))
        operator.target = hint["next"]
        row.operator(OBJECT_OT_keep_quads.bl_idname, text="", icon="X")
    else:
        row.operator(OBJECT_OT_keep_quads.bl_idname, text="Keep These Quads", icon="X")


def _text_room(context):
    """Blender 4.2 and 5.2 lay a sidebar panel out from the widget unit: tabs
    1 unit (1.4 with 5.x's compact tabs), the panel's background 0.4 unit on
    both sides, panelspace 8 px and a box's boxspace 5 px on both sides, an
    icon 16 + 2 px and a label's text margin 0.4 unit, all times the UI scale.
    Half a unit more is slack for rounding and font hinting.  A label wider
    than its room is cut off with an ellipsis."""
    region = context.region
    system = context.preferences.system
    scale = system.ui_scale
    if region is None or region.width <= 0 or scale <= 0:
        return TextRoom(report_rows.WARNING_WIDTH + 4, report_rows.WARNING_WIDTH + 2, 2, 0, 1, len)
    unit = round(18 * scale) + 2 * system.pixel_size
    tabs = 1.4 if getattr(system, "show_panel_tabs_compact", False) else 1.0
    panel = region.width - (tabs + 0.8 + 0.5) * unit - 2 * int(8 * scale)
    size = context.preferences.ui_styles[0].widget.points * scale

    # Font 0 is Blender's interface font.
    def measure(text):
        blf.size(0, size)
        return blf.dimensions(0, text)[0]

    return TextRoom(panel=max(panel, 10 * size), box=max(panel - 2 * int(5 * scale), 10 * size),
                    icon=round(18 * scale), pad=round(0.4 * unit), space=int(8 * scale), measure=measure)


def _draw_fold_offer(box, settings, room):
    column = box.column(align=True)
    for line in report_rows.fold_offer_lines(room.box - room.pad, room.measure):
        column.label(text=line)
    box.prop(settings, "flatten_spikes")
    operator = box.operator(OBJECT_OT_remesh_quads.bl_idname, text="Repair Folds and Re-run", icon="MOD_SMOOTH")
    operator.repair_folds = True
    operator.flatten_spikes = settings.flatten_spikes


def _draw_modifiers(layout, context, settings):
    """Use Modifiers and the modifiers it covers, only for an object (or a
    result's source) whose viewport shows modifiers."""
    obj = context.active_object
    if obj is None or obj.type != "MESH":
        return
    source = _source(obj)
    line = _modifier_line(source if source is not None else obj, settings.use_modifiers)
    if line is None:
        return
    room = _text_room(context)
    column = layout.column(align=True)
    column.enabled = _job is None
    column.prop(settings, "use_modifiers")
    for i, part in enumerate(report_rows.wrap(line, room.panel - room.icon - room.pad, room.measure)):
        column.label(text=part, icon="MODIFIER" if 0 == i else "BLANK1")


class VIEW3D_PT_remesh_quads(bpy.types.Panel):
    bl_label = NAME
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = NAME

    def draw(self, context):
        layout = self.layout
        settings = _settings(context)
        column = layout.column(align=True)
        column.enabled = _job is None
        column.row(align=True).prop(settings, "shape", expand=True)
        for name in MAIN_PARAMETERS:
            row = column.row(align=True)
            # Hard Surface sends Adaptivity 0 whatever the slider says.
            row.enabled = name != "adaptivity" or settings.shape != "HARD_SURFACE"
            row.prop(settings, name)
        _draw_handles_warning(layout, context, settings)
        _draw_symmetry(layout, context, settings)
        _draw_density(layout, context, settings, _text_room(context))
        # The label on its own line: beside the three toggles the sidebar
        # cut it off with an ellipsis.
        column = layout.column(align=True)
        column.enabled = _job is None
        column.label(text="Follow Marks")
        # Face Sets on a row of its own: a fourth toggle beside the three
        # edge marks cut the labels off in a narrow sidebar.
        row = column.row(align=True)
        for kind in ("SHARP", "CREASE", "SEAM"):
            row.prop_enum(settings, "follow_marks", kind)
        column.prop_enum(settings, "follow_marks", "FACE_SET")
        line = _mark_line(context.active_object, settings.follow_marks)
        if line:
            room = _text_room(context)
            column = layout.column(align=True)
            column.enabled = _job is None
            text, hint = line
            icon = room.icon if hint else 0
            for i, part in enumerate(report_rows.wrap(text, room.panel - icon - room.pad, room.measure)):
                column.label(text=part, icon=("ERROR" if 0 == i else "BLANK1") if hint else "NONE")
            if hint:
                for i, part in enumerate(report_rows.wrap(hint, room.panel - icon - room.pad, room.measure)):
                    column.label(text=part, icon="INFO" if 0 == i else "BLANK1")
        _draw_modifiers(layout, context, settings)
        guide_tool.draw_panel(layout, context, _job is None)
        header, body = layout.panel(ID + "_advanced", default_closed=True)
        header.label(text="Advanced")
        if body is not None:
            body.enabled = _job is None
            for name in ADVANCED_PARAMETERS:
                body.prop(settings, name)
                if "surface_fit" == name and settings.surface_fit:
                    _wrapped(body.column(align=True), SURFACE_FIT_NOTE, "INFO", _text_room(context))
        header, body = layout.panel(ID + "_keep", default_closed=True)
        header.label(text="Keep from Original")
        if body is not None:
            body.enabled = _job is None
            for name in KEEP_OPTIONS:
                body.prop(settings, name)
        _draw_texture_warning(layout, context, settings)

        if _job is not None:
            text = "Cancelling..." if _job.cancel_requested else \
                "%d%% %s" % (round(_job.fraction * 100), _job.step)
            layout.progress(factor=_job.fraction, type="BAR", text=text)
            stall = None if _job.cancel_requested else \
                report_rows.stall_note(_job.silent, _job.elapsed, _job.parameters["target_quads"], _job.step)
            if stall:
                room = _text_room(context)
                column = layout.column(align=True)
                column.alert = True
                for i, part in enumerate(report_rows.wrap(stall, room.panel - room.icon - room.pad, room.measure)):
                    column.label(text=part, icon="ERROR" if 0 == i else "BLANK1")
            layout.operator(OBJECT_OT_remesh_quads_cancel.bl_idname, icon="CANCEL")
            note = report_rows.running_note(_job.elapsed)
            if note:
                room = _text_room(context)
                column = layout.column(align=True)
                for i, part in enumerate(report_rows.wrap(note, room.panel - room.icon - room.pad, room.measure)):
                    column.label(text=part, icon="INFO" if 0 == i else "BLANK1")
        else:
            layout.operator(OBJECT_OT_remesh_quads.bl_idname, icon="MOD_REMESH")
            _draw_remesh_context(layout, context)

        room = _text_room(context)
        obj = context.active_object
        if obj is not None and obj.type == "MESH":
            # What Remesh will run on: a result shows its source, which the
            # user can clear to remesh the result itself. A result's own
            # report already carries the scale warning.
            is_result = _source(obj) is not None or REPORT_PROPERTY in obj
            if is_result:
                layout.prop(obj, SOURCE_PROPERTY, text="Source")
                source = _source(obj)
                if source is not None:
                    hidden = _original_hidden(source)
                    layout.operator(OBJECT_OT_toggle_original.bl_idname,
                                    text="Show Original" if hidden else "Hide Original",
                                    icon="HIDE_ON" if hidden else "HIDE_OFF", depress=not hidden)
                    layout.operator(bake.OBJECT_OT_bake_from_original.bl_idname, icon="RENDER_STILL")
                    layout.operator(bake.OBJECT_OT_prepare_bake.bl_idname, icon="TEXTURE")
                    if _result_edited(obj):
                        _wrapped(layout.column(align=True), panel_context.edited_note(source.name), "INFO", room)
            warning = None if is_result else _uneven_scale_warning(obj)
            if warning:
                column = layout.column(align=True)
                column.alert = True
                for i, line in enumerate(report_rows.wrap(warning, room.panel - room.icon - room.pad, room.measure)):
                    column.label(text=line, icon="ERROR" if i == 0 else "BLANK1")

        status, message, report, _ = _shown_report(context)
        if status not in ("", "running"):
            box = layout.box()
            box.label(text=report_rows.STATUS_TEXT.get(status, status),
                      icon="CHECKMARK" if status == "ok" else "ERROR")
            if message and status != "ok":
                box.label(text=message)
            if report:
                factor, rows = report_rows.summary_columns(report_rows.summary_rows(report), room.box, room.space,
                                                           room.pad, room.measure)
                for labels, values, problem in rows:
                    split = box.split(factor=factor)
                    split.alert = problem
                    for column, lines in ((split.column(align=True), labels), (split.column(align=True), values)):
                        for line in lines:
                            column.label(text=line)
                # Full width, so a sentence is not cut off at the value column.
                column = box.column(align=True)
                for text, first, problem in report_rows.warning_lines(report, room.box - room.icon - room.pad,
                                                                      room.measure):
                    row = column.row()
                    row.alert = problem
                    icon = ("ERROR" if problem else "INFO") if first else "BLANK1"
                    row.label(text=text, icon=icon)
                if report.get("raise") and status == "ok":
                    _draw_raise_hint(box, report["raise"], room)
                if report_rows.offers_fold_repair(report) and _source(obj) is not None:
                    _draw_fold_offer(box, settings, room)
            box.operator(OBJECT_OT_copy_report.bl_idname, icon="COPYDOWN")

        preferences = _preferences(context)
        _draw_build(layout, worker.find_executable(bpy.path.abspath(preferences.executable) if preferences else ""))


def _draw_remesh_context(layout, context):
    """Under an idle Remesh button: why it is greyed, or that only the
    active object is remeshed when more are selected (TODO G16 a, b)."""
    obj = context.active_object
    reason = panel_context.blocker(obj.name if obj else None, obj.type if obj else None, context.mode)
    others = 0 if reason or obj is None else sum(1 for other in context.selected_objects if other != obj)
    note = reason or panel_context.others_note(obj.name, others)
    if note:
        _wrapped(layout.column(align=True), note, "INFO", _text_room(context))


def _wrapped(column, text, icon, room):
    for i, part in enumerate(report_rows.wrap(text, room.panel - room.icon - room.pad, room.measure)):
        column.label(text=part, icon=icon if 0 == i else "BLANK1")


# The last mesh _handle_islands() read: (key, handles.Islands).
_handles_checked = [None, None]


def _handle_islands(context, obj, use_modifiers):
    """handles.Islands of the mesh Remesh would read from obj, kept until its
    counts or modifiers change (moving vertices only shifts the area shares a
    little)."""
    mesh = obj.data
    if use_modifiers and _viewport_modifiers(obj):
        try:
            mesh = obj.evaluated_get(context.evaluated_depsgraph_get()).data
        except (AttributeError, RuntimeError):
            pass
    key = (obj.name, use_modifiers, tuple(_viewport_modifiers(obj)) if use_modifiers else (),
           len(mesh.vertices), len(mesh.edges), len(mesh.polygons), len(mesh.loops))
    if _handles_checked[0] == key:
        return _handles_checked[1]
    edges = np.empty(2 * len(mesh.edges), dtype=np.int32)
    mesh.edges.foreach_get("vertices", edges)
    loop_edges = np.empty(len(mesh.loops), dtype=np.int32)
    mesh.loops.foreach_get("edge_index", loop_edges)
    loop_vertices = np.empty(len(mesh.loops), dtype=np.int32)
    mesh.loops.foreach_get("vertex_index", loop_vertices)
    starts = np.empty(len(mesh.polygons), dtype=np.int32)
    mesh.polygons.foreach_get("loop_start", starts)
    areas = np.empty(len(mesh.polygons), dtype=np.float64)
    mesh.polygons.foreach_get("area", areas)
    islands = handles.Islands(len(mesh.vertices), edges.reshape(-1, 2),
                              np.bincount(loop_edges, minlength=len(mesh.edges)), loop_vertices[starts], areas)
    _handles_checked[:] = [key, islands]
    return islands


def _draw_handles_warning(layout, context, settings):
    """A warning under Target Quads when it is too low for the mesh's handles
    (handles.py), with a button that sets the count it needs."""
    obj = context.active_object
    if obj is None or obj.type != "MESH" or context.mode != "OBJECT":
        return
    target = _source(obj) or obj
    islands = _handle_islands(context, target, settings.use_modifiers)
    text = handles.warning_text(islands, settings.target_quads, settings.edge_scaling)
    if not text:
        return
    room = _text_room(context)
    column = layout.column(align=True)
    column.alert = True
    _wrapped(column, text, "ERROR", room)
    row = layout.row(align=True)
    row.enabled = _job is None
    needed = handles.needed_quads(islands, settings.edge_scaling)[0]
    operator = row.operator(OBJECT_OT_set_target_quads.bl_idname, text="Set %s" % format(needed, ","))
    operator.target = min(needed, worker.MAXIMUM_TARGET_QUADS)


def _draw_texture_warning(layout, context, settings):
    """Outside Keep from Original (closed by default): the copied materials
    read image textures through a UV map the result will not have. The
    toggle sits in the line, so one click fixes it. Below it, a note when the
    copied materials carry a normal map, which only a bake replaces."""
    obj = context.active_object
    if obj is None or obj.type != "MESH":
        return
    source = _source(obj) or obj
    if source.type != "MESH":
        return
    uv_warning = textures.needs_uv_warning(source.data, obj.data, settings.keep_attributes, settings.keep_uvs)
    normal_note = textures.needs_normal_map_note(source.data, obj.data, settings.keep_attributes)
    if not uv_warning and not normal_note:
        return
    room = _text_room(context)
    column = layout.column(align=True)
    column.enabled = _job is None
    if uv_warning:
        _wrapped(column, textures.WARNING, "ERROR", room)
        column.prop(settings, "keep_uvs")
    if normal_note:
        _wrapped(column, textures.NORMAL_MAP_NOTE, "INFO", room)


def _draw_symmetry(layout, context, settings):
    # The label on its own line, as Follow Marks: beside the toggles the
    # sidebar cuts it off.
    column = layout.column(align=True)
    column.enabled = _job is None
    column.label(text="Symmetry")
    row = column.row(align=True)
    for name in ("symmetry_x", "symmetry_y", "symmetry_z"):
        row.prop(settings, name, toggle=True)
    axes = settings.symmetry_axes()
    if axes:
        row = column.row(align=True)
        row.prop(settings, "symmetry_side", expand=True)
        row.prop(settings, "symmetry_fit", toggle=True)
    obj = context.active_object
    if obj is None or obj.type != "MESH":
        return
    target = _source(obj) or obj
    room = _text_room(context)
    hint = symmetry.object_hint(*_object_symmetry(target), axes)
    if hint:
        column = layout.column(align=True)
        column.enabled = _job is None
        _wrapped(column, hint, "INFO", room)
        column.operator(OBJECT_OT_symmetry_from_object.bl_idname, icon="MOD_MIRROR")
    if axes:
        column = layout.column(align=True)
        column.enabled = _job is None
        checked = _symmetry_checked.get(target.name)
        if checked and checked[:4] == (tuple(sorted(axes)), settings.symmetry_side, settings.symmetry_fit,
                                       settings.use_modifiers):
            for text, warning in checked[4]:
                _wrapped(column, text, "ERROR" if warning else "INFO", room)
        column.operator(OBJECT_OT_symmetry_check.bl_idname, icon="VIEWZOOM")


class OBJECT_OT_symmetry_from_object(bpy.types.Operator):
    """Turn on Symmetry for the axes of the object's Mirror modifier and of its mesh symmetry"""
    bl_idname = "object." + ID + "_symmetry_from_object"
    bl_label = "Use Object's Symmetry"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        return context.active_object is not None and context.active_object.type == "MESH"

    def execute(self, context):
        obj = _source(context.active_object) or context.active_object
        mirror, own = _object_symmetry(obj)
        settings = _settings(context)
        for axis in mirror | own:
            setattr(settings, "symmetry_" + symmetry.AXES[axis], True)
        return {"FINISHED"}


class OBJECT_OT_symmetry_check(bpy.types.Operator):
    """Measure how far the two sides of each mirror plane differ (the result copies the kept side)"""
    bl_idname = "object." + ID + "_symmetry_check"
    bl_label = "Check Symmetry"

    @classmethod
    def poll(cls, context):
        obj = context.active_object
        return obj is not None and obj.type == "MESH" and context.mode == "OBJECT" and \
            _settings(context).symmetry_axes()

    def execute(self, context):
        obj = _source(context.active_object) or context.active_object
        positions = _mesh_arrays(context, obj, use_modifiers=_settings(context).use_modifiers)[0]
        if len(positions) == 0:
            self.report({"ERROR"}, "The mesh has no vertices")
            return {"CANCELLED"}
        lines, _center = _symmetry_lines(context, obj, _settings(context), positions)
        self.report({"WARNING"} if any(warning for _text, warning in lines) else {"INFO"},
                    "; ".join(text for text, _warning in lines))
        _redraw(context)
        return {"FINISHED"}


classes = (
    RemeshPreferences,
    RemeshSettings,
    OBJECT_OT_remesh_quads,
    OBJECT_OT_remesh_quads_cancel,
    OBJECT_OT_density_preview,
    OBJECT_OT_density_preview_cancel,
    OBJECT_OT_set_target_quads,
    OBJECT_OT_keep_quads,
    OBJECT_OT_toggle_original,
    OBJECT_OT_copy_report,
    OBJECT_OT_symmetry_from_object,
    OBJECT_OT_symmetry_check,
    VIEW3D_PT_remesh_quads,
)


@bpy.app.handlers.persistent
def _file_loaded(_dummy):
    density.hide()
    _plans.clear()


def register():
    for cls in classes:
        bpy.utils.register_class(cls)
    guide_tool.register()
    guide_tool.source_of = _source
    bake.register()
    bake.source_of = _source
    guide_tool.report_of = lambda obj: obj.get(REPORT_PROPERTY)
    density.draw_state = _overlay_state
    bpy.app.handlers.depsgraph_update_post.append(density.geometry_changed)
    bpy.app.handlers.load_post.append(_file_loaded)
    for handlers in (bpy.app.handlers.depsgraph_update_post, bpy.app.handlers.undo_post,
                     bpy.app.handlers.redo_post, bpy.app.handlers.load_post):
        handlers.append(_forget_edits)
    setattr(bpy.types.Scene, ID, PointerProperty(type=RemeshSettings))
    setattr(bpy.types.Object, SOURCE_PROPERTY, PointerProperty(
        type=bpy.types.Object, name="Source",
        description="The object this result was made from. Remesh and Repair Folds run on it "
                    "and replace this result. Clear it to remesh this result itself"))


def unregister():
    if _job is not None:
        _job.cleanup()
    if _plan_job is not None:
        _plan_job.cleanup()
    density.hide()
    _plans.clear()
    if bpy.app.timers.is_registered(_expire_waiting):
        bpy.app.timers.unregister(_expire_waiting)
    density.draw_state = None
    for handlers, function in ((bpy.app.handlers.depsgraph_update_post, density.geometry_changed),
                               (bpy.app.handlers.load_post, _file_loaded),
                               (bpy.app.handlers.depsgraph_update_post, _forget_edits),
                               (bpy.app.handlers.undo_post, _forget_edits),
                               (bpy.app.handlers.redo_post, _forget_edits),
                               (bpy.app.handlers.load_post, _forget_edits)):
        if function in handlers:
            handlers.remove(function)
    delattr(bpy.types.Object, SOURCE_PROPERTY)
    delattr(bpy.types.Scene, ID)
    guide_tool.unregister()
    guide_tool.source_of = None
    bake.unregister()
    bake.source_of = None
    guide_tool.report_of = None
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
