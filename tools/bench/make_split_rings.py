#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Quadami contributors
"""Cuts a mesh open along its guide edges (research, TODO 5.7: a guide loop closed by construction).

    make_split_rings.py IN.obj OUT.obj

IN.obj carries guide edges as OBJ `l` elements along mesh edges. OUT.obj is the same surface with
every guide edge turned into two boundary edges: at each guide vertex the fan of faces is divided
where guide edges pass, and each sector gets its own copy of the vertex. A closed loop that separates
the surface leaves two parts that meet in a seam of coincident boundary vertices; a loop that does
not separate leaves a slit. OUT.obj has no `l` elements. Prints the parts and boundary edges made.

The remesher's input cleanup welds coincident boundary edges, so OUT.obj comes back closed
(`input_welded_edges` in the report); `--parts` writes the parts as separate files for that reason.
"""
import argparse
import collections
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import guides_report as gr  # noqa: E402


def split(positions, faces, lines):
    """(positions, faces) with the fan of every guide vertex divided at the guide edges."""
    guide = {(min(a, b), max(a, b)) for a, b in lines}
    on_guide = {v for e in guide for v in e}
    # corners of each guide vertex, joined across the edges at it that are not guide edges
    parent = {}

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    edge_faces = collections.defaultdict(list)
    for f, face in enumerate(faces):
        for i, v in enumerate(face):
            if v in on_guide:
                parent[(f, v)] = (f, v)
            a, b = face[i], face[(i + 1) % len(face)]
            edge_faces[(min(a, b), max(a, b))].append(f)
    for (a, b), fs in edge_faces.items():
        if (a, b) in guide or 2 != len(fs):
            continue
        for v in (a, b):
            if v in on_guide:
                parent[find((fs[0], v))] = find((fs[1], v))
    positions = [tuple(p) for p in positions]
    copy_of = {}
    kept = set()   # guide vertices whose original index is taken by a sector
    out_faces = []
    for f, face in enumerate(faces):
        corners = []
        for v in face:
            if v not in on_guide:
                corners.append(v)
                continue
            root = find((f, v))
            if root not in copy_of:
                if v in kept:
                    copy_of[root] = len(positions)
                    positions.append(positions[v])
                else:
                    copy_of[root] = v
                    kept.add(v)
            corners.append(copy_of[root])
        out_faces.append(corners)
    return np.array(positions, float), out_faces


def parts(positions, faces):
    """The connected parts as [(positions, faces)], largest first."""
    parent = list(range(len(positions)))

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for face in faces:
        for v in face[1:]:
            parent[find(v)] = find(face[0])
    groups = collections.defaultdict(list)
    for face in faces:
        groups[find(face[0])].append(face)
    out = []
    for group in sorted(groups.values(), key=len, reverse=True):
        used = sorted({v for face in group for v in face})
        index = {v: i for i, v in enumerate(used)}
        out.append((positions[used], [[index[v] for v in face] for face in group]))
    return out


def write_obj(path, positions, faces):
    with open(path, "w") as f:
        for p in positions:
            f.write("v %.9g %.9g %.9g\n" % tuple(p))
        for face in faces:
            f.write("f " + " ".join(str(v + 1) for v in face) + "\n")


def parts_and_boundaries(faces):
    parent = {}

    def find(x):
        parent.setdefault(x, x)
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    count = collections.Counter()
    for face in faces:
        for i, v in enumerate(face):
            parent[find(v)] = find(face[0])
            a, b = v, face[(i + 1) % len(face)]
            count[(min(a, b), max(a, b))] += 1
    boundary = [e for e, n in count.items() if 1 == n]
    return len({find(v) for v in parent}), len(boundary)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("input")
    ap.add_argument("output")
    ap.add_argument("--parts", action="store_true",
                    help="also write each part as OUT_<i>.obj (the remesher welds coincident seams of one file)")
    a = ap.parse_args()
    positions, faces, lines = gr.load_obj(a.input)
    faces = [list(f) for f in faces]
    before = parts_and_boundaries(faces)
    positions, faces = split(positions, faces, lines)
    after = parts_and_boundaries(faces)
    write_obj(a.output, positions, faces)
    if a.parts:
        for i, (part_positions, part_faces) in enumerate(parts(positions, faces)):
            write_obj("%s_%d.obj" % (os.path.splitext(a.output)[0], i), part_positions, part_faces)
    print("%s: guide edges %d; parts %d -> %d; boundary edges %d -> %d" % (
        os.path.basename(a.output), len(lines), before[0], after[0], before[1], after[1]))


if __name__ == "__main__":
    main()
