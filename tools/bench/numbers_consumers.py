#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Quadami contributors
"""What do OBJ, OpenMesh and Blender make of a quad complex that is not a simple mesh? (track numbers-are-a-mesh, point 2)

    numbers_consumers.py write OUT_DIR [FIXTURES_DIR]     # the cases as OBJ files (+ the fixtures' complexes)
    numbers_consumers.py blender OUT_DIR                  # needs bpy: the add-on's own path, then Blender's OBJ importer

Cases (combinatorial; positions only need to be distinct points):
  torus_n_by_m  an n x m grid on a torus, n quads round the tube: n = 1 gives edges from a point to itself and
                quads with a corner twice, n = 2 gives pairs of points joined by two edges, n = 3 is simple
  cube_valence2 a cube whose top is two quads sharing two edges at a vertex of valence 2
  pillow        two quads glued along all four sides (a sphere of two faces, four vertices of valence 2)
  same_corners  two quads on the same four corners in another order (open)
  fixture_*     the quad complex of every fixture, from numbers_mesh.build (vertex = corner orbit)
For each case, the 'expected' counts (V, E, F of the complex) are written to cases.json; a consumer that ends
with other counts did not hold the complex as it is.
"""
import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)


def torus(n, m):
    def v(i, j):
        return (i % n) * m + (j % m)
    pos = []
    for i in range(n):
        for j in range(m):
            a, b = 2 * math.pi * (i + 0.3) / n, 2 * math.pi * j / m
            pos.append(((2 + math.cos(a)) * math.cos(b), (2 + math.cos(a)) * math.sin(b), math.sin(a)))
    faces = [(v(i, j), v(i, j + 1), v(i + 1, j + 1), v(i + 1, j)) for i in range(n) for j in range(m)]
    # complex counts: V = n m, E = 2 n m, F = n m
    return pos, faces, (n * m, 2 * n * m, n * m)


def cube_valence2():
    pos = [(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0), (0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1), (0.6, 0.4, 1)]
    faces = [(0, 3, 2, 1), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7), (4, 5, 6, 8), (4, 8, 6, 7)]
    return pos, faces, (9, 14, 7)


def pillow():
    pos = [(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0)]
    return pos, [(0, 1, 2, 3), (3, 2, 1, 0)], (4, 4, 2)


def same_corners():
    pos = [(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0)]
    return pos, [(0, 1, 2, 3), (0, 2, 1, 3)], (4, 6, 2)


def fixture_cases(fixtures):
    import random
    import numbers_mesh as N
    import tmesh_embed as E
    for set_name in ("closed", "primitives"):
        for name, index, record in E.records(fixtures, set_name):
            out, corners, vertex = N.build(json.loads(record["tq_dump"]))
            rng = random.Random(1)
            nv = 1 + max(max(c) for c in corners)
            pos = [(rng.random(), rng.random(), rng.random()) for _ in range(nv)]
            yield "fixture_" + set_name + "_" + name.replace("/", "_"), pos, [list(c) for c in corners], (out["V"], out["E"], out["quads"])


def write(out_dir, fixtures=None):
    os.makedirs(out_dir, exist_ok=True)
    cases = [("torus_%d_by_4" % n,) + torus(n, 4) for n in (1, 2, 3)]
    cases += [("cube_valence2",) + cube_valence2(), ("pillow",) + pillow(), ("same_corners",) + same_corners()]
    if fixtures:
        cases += list(fixture_cases(fixtures))
    index = {}
    for name, pos, faces, (V, Ecount, F) in cases:
        with open(os.path.join(out_dir, name + ".obj"), "w") as f:
            for p in pos:
                f.write("v %r %r %r\n" % tuple(float(c) for c in p))
            for face in faces:
                f.write("f " + " ".join(str(i + 1) for i in face) + "\n")
        index[name] = {"V": V, "E": Ecount, "F": F, "faces": [list(face) for face in faces], "pos": [list(map(float, p)) for p in pos]}
    json.dump(index, open(os.path.join(out_dir, "cases.json"), "w"))
    print(len(index), "cases in", out_dir)


def blender(out_dir):
    import bpy
    import bmesh
    index = json.load(open(os.path.join(out_dir, "cases.json")))
    print("case | complex V E F | from_pydata V E F | validate changed | then V E F | non-manifold edges, verts (bmesh) | OBJ import V E F | non-manifold edges")
    for name, case in sorted(index.items()):
        mesh = bpy.data.meshes.new(name)
        mesh.from_pydata(case["pos"], [], case["faces"])
        before = (len(mesh.vertices), len(mesh.edges), len(mesh.polygons))
        changed = mesh.validate(verbose=False)
        after = (len(mesh.vertices), len(mesh.edges), len(mesh.polygons))
        bm = bmesh.new()
        bm.from_mesh(mesh)
        nm = (sum(not e.is_manifold for e in bm.edges), sum(not v.is_manifold for v in bm.verts))
        bm.free()
        for obj in list(bpy.data.objects):
            bpy.data.objects.remove(obj)
        bpy.ops.wm.obj_import(filepath=os.path.join(out_dir, name + ".obj"))
        imported = [o for o in bpy.data.objects if o.type == "MESH"]
        if imported:
            m = imported[0].data
            obj_counts = (len(m.vertices), len(m.edges), len(m.polygons))
            bm = bmesh.new()
            bm.from_mesh(m)
            obj_nm = sum(not e.is_manifold for e in bm.edges)
            bm.free()
        else:
            obj_counts, obj_nm = "nothing", "-"
        print(f"{name} | {case['V']} {case['E']} {case['F']} | {before} | {changed} | {after} | {nm} | {obj_counts} | {obj_nm}")
    print("Blender", bpy.app.version_string)


if __name__ == "__main__":
    if sys.argv[1] == "write":
        write(sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else None)
    else:
        blender(sys.argv[2])
