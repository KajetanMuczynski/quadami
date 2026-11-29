#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Quadami contributors
"""Guides that are real edge loops of Blender's own quad models (research, TODO 5.7).

    python3 -I make_primitive_loops.py OUT_DIR      (needs the bpy module)

Makes a UV sphere, a torus, Suzanne at subdivision 2 and 4, a cube at subdivision 5 and a tube, finds
closed edge loops by walking straight through vertices of four edges, keeps three or four per model
that lie apart, and writes one triangulated OBJ per loop with the loop as `l` elements:
<model>_loop<i>.obj. Prints what it kept and writes specs.json (name, loop edges) next to the meshes.

These are the clean case for a guide: a line the mesh's own edges already follow, with even spacing and
no zigzag. The generated rings of make_ring_pairs.py and make_cut_rings.py are the hard case.
"""
import bpy, bmesh, sys, json, math, random
out = sys.argv[-1]
def loops_of(bm, want, seed=1, lo=16, hi=400):
    """Closed edge loops found by walking straight through valence-4 vertices; `want` of them, far apart."""
    bm.edges.ensure_lookup_table(); found = {}
    def walk(e, v):
        loop = [e]; start = e; cur = e; vert = v
        for _ in range(100000):
            if len(vert.link_edges) != 4: return None
            faces = set(cur.link_faces)
            nxt = [x for x in vert.link_edges if x is not cur and not (set(x.link_faces) & faces)]
            if len(nxt) != 1: return None
            cur = nxt[0]; vert = cur.other_vert(vert)
            if cur is start: return loop
            loop.append(cur)
        return None
    rng = random.Random(seed); order = list(bm.edges); rng.shuffle(order)
    for e in order[:4000]:
        if len(e.link_faces) != 2: continue
        lp = walk(e, e.verts[1])
        if lp and lo <= len(lp) <= hi:
            key = frozenset(x.index for x in lp)
            if len(key) == len(lp): found[key] = lp
    loops = list(found.values())
    # pick loops far apart from each other (by centroid), preferring different lengths
    def cen(lp):
        import mathutils
        c = mathutils.Vector()
        for x in lp: c += x.verts[0].co
        return c / len(lp)
    picked = []
    for lp in sorted(loops, key=len):
        c = cen(lp)
        if all((c - cen(p)).length > 0.15 * diag for p in picked): picked.append(lp)
    step = max(1, len(picked) // want)
    return picked[::step][:want], len(loops)
specs = []
def emit(name, obj, want):
    global diag
    dg = bpy.context.evaluated_depsgraph_get(); me = bpy.data.meshes.new_from_object(obj.evaluated_get(dg))
    bm = bmesh.new(); bm.from_mesh(me)
    import mathutils
    xs = [v.co for v in bm.verts]; diag = (mathutils.Vector((max(v.x for v in xs), max(v.y for v in xs), max(v.z for v in xs))) - mathutils.Vector((min(v.x for v in xs), min(v.y for v in xs), min(v.z for v in xs)))).length
    picked, total = loops_of(bm, want)
    quads = sum(len(f.verts) == 4 for f in bm.faces)
    keep = [[(e.verts[0].index, e.verts[1].index) for e in lp] for lp in picked]
    bmesh.ops.triangulate(bm, faces=bm.faces[:])
    for i, lp in enumerate(keep):
        path = '%s/%s_loop%d.obj' % (out, name, i)
        with open(path, 'w') as f:
            for v in bm.verts: f.write('v %.9g %.9g %.9g\n' % tuple(v.co))
            for fc in bm.faces: f.write('f %d %d %d\n' % tuple(v.index + 1 for v in fc.verts))
            for a, b in lp: f.write('l %d %d\n' % (a + 1, b + 1))
        specs.append(('%s_loop%d' % (name, i), len(lp)))
    print('%s: verts %d, faces %d (quads %d), triangles %d, closed loops found %d, kept %s' % (name, len(bm.verts), len(me.polygons), quads, len(bm.faces), total, [len(l) for l in keep]))
    bm.free()
def fresh():
    bpy.ops.wm.read_factory_settings(use_empty=True)
def subsurf(obj, levels):
    m = obj.modifiers.new('s', 'SUBSURF'); m.levels = levels
fresh(); bpy.ops.mesh.primitive_uv_sphere_add(segments=64, ring_count=32); emit('uvsphere', bpy.context.object, 3)
fresh(); bpy.ops.mesh.primitive_torus_add(major_segments=96, minor_segments=32); emit('torus', bpy.context.object, 3)
fresh(); bpy.ops.mesh.primitive_monkey_add(); o = bpy.context.object; subsurf(o, 2); emit('suzanne2', o, 4)
fresh(); bpy.ops.mesh.primitive_monkey_add(); o = bpy.context.object; subsurf(o, 4); emit('suzanne4', o, 4)
fresh(); bpy.ops.mesh.primitive_cube_add(); o = bpy.context.object; subsurf(o, 5); emit('quadsphere', o, 3)
fresh(); bpy.ops.mesh.primitive_cylinder_add(vertices=48, depth=4, end_fill_type='NOTHING'); o = bpy.context.object
bpy.ops.object.mode_set(mode='EDIT'); bpy.ops.mesh.select_all(action='SELECT'); bpy.ops.mesh.subdivide(number_cuts=3); bpy.ops.object.mode_set(mode='OBJECT'); emit('tube', o, 3)
json.dump(specs, open(out + '/specs.json', 'w'))
