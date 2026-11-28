#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Quadami contributors
"""Guide ring pairs on a mesh: the same circle as a cut ring and as a staircase loop (research, TODO 5.7).

    make_ring_pairs.py IN.obj OUT_DIR PREFIX [--fractions 0.06,0.09] [--set NAME --targets 1500,6000]

Works on the largest connected part of IN.obj. For each of the six axis directions (see
make_cut_rings.py) and each radius, given as a fraction of the part's bounding-box diagonal, it makes

    <PREFIX>cut_<axis><fraction>.obj    the circle cut into the mesh as new edges (make_cut_rings.cut)
    <PREFIX>stair_<axis><fraction>.obj  the same circle walked along existing edges (make_guides.guide_along)

and keeps a pair only if the cut's length is within 0.8 to 1.5 of the circle's and the staircase is
made of vertices of degree two. Prints one line per candidate, and with `--set` the corpus.json
entries of the kept pairs (file paths relative to OUT_DIR's parent, as corpus.json wants them).

A staircase of degree-two vertices can still be two disjoint loops (spot's ym09); loop_gate.py then
scores each loop.
"""
import argparse
import collections
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "..", "addon", "quadami"))
import guides  # noqa: E402
import make_cut_rings  # noqa: E402
import make_guides  # noqa: E402


def largest_part(vertices, triangles):
    parent = np.arange(len(vertices))

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for a, b, c in triangles:
        root = find(c)
        parent[find(a)] = root
        parent[find(b)] = root
    roots = np.array([find(t[0]) for t in triangles])
    triangles = triangles[roots == collections.Counter(roots).most_common(1)[0][0]]
    used = np.unique(triangles)
    remap = -np.ones(len(vertices), int)
    remap[used] = np.arange(len(used))
    return vertices[used], remap[triangles]


def write(path, vertices, triangles, lines):
    with open(path, "w") as f:
        for p in vertices:
            f.write("v %.9g %.9g %.9g\n" % tuple(p))
        for a, b, c in triangles:
            f.write("f %d %d %d\n" % (a + 1, b + 1, c + 1))
        for a, b in lines:
            f.write("l %d %d\n" % (a + 1, b + 1))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("input")
    ap.add_argument("out_dir")
    ap.add_argument("prefix")
    ap.add_argument("--fractions", default="0.06,0.09")
    ap.add_argument("--set")
    ap.add_argument("--targets", default="")
    a = ap.parse_args()
    vertices, triangles = largest_part(*make_cut_rings.load(a.input))
    size = np.linalg.norm(vertices.max(0) - vertices.min(0))
    edges = make_guides.edges_of(triangles)
    graph = guides.EdgeGraph(vertices, edges)
    centre = vertices.mean(0)
    names = []
    for axis, (k, sign) in make_cut_rings.AXES.items():
        apex = vertices[np.argmax(sign * vertices[:, k])]
        for fraction in (float(t) for t in a.fractions.split(",")):
            radius = fraction * size
            tag = "%s%02d" % (axis, round(fraction * 100))
            cut = make_cut_rings.cut(vertices, triangles, apex, radius)
            try:
                normal = (apex - centre) / np.linalg.norm(apex - centre)
                stair = sorted(set(make_guides.guide_along(vertices, graph,
                                                           make_guides.circle(apex, normal, radius, 200))))
                degree = collections.Counter()
                for e in stair:
                    degree[int(edges[e][0])] += 1
                    degree[int(edges[e][1])] += 1
                simple = bool(stair) and all(2 == d for d in degree.values())
            except Exception:  # the walk can fail on a ragged part; the pair is then left out
                stair, simple = [], False
            length = sum(np.linalg.norm(cut[0][i] - cut[0][j]) for i, j in cut[2]) if cut else 0.0
            keep = cut is not None and simple and 0.8 < length / (2 * np.pi * radius) < 1.5
            print("%s circle %.3f | cut %s | staircase %d edges, simple %s%s" % (
                tag, 2 * np.pi * radius, "none" if cut is None else "%d edges, length %.3f" % (len(cut[2]), length),
                len(stair), simple, " | kept" if keep else ""))
            if not keep:
                continue
            write(os.path.join(a.out_dir, "%scut_%s.obj" % (a.prefix, tag)), *cut)
            write(os.path.join(a.out_dir, "%sstair_%s.obj" % (a.prefix, tag)), vertices, triangles,
                  [edges[e] for e in stair])
            names += ["%scut_%s" % (a.prefix, tag), "%sstair_%s" % (a.prefix, tag)]
    print("part: %d triangles; pairs kept: %d" % (len(triangles), len(names) // 2))
    if a.set:
        folder = os.path.basename(os.path.normpath(a.out_dir))
        print(json.dumps({"sets": {a.set: {"targets": [int(t) for t in a.targets.split(",") if t],
                                           "resolutions": ["quality"]}},
                          "meshes": [{"id": n, "file": "%s/%s.obj" % (folder, n), "category": "generated ring",
                                      "set": a.set} for n in names]}, indent=1))


if __name__ == "__main__":
    main()
