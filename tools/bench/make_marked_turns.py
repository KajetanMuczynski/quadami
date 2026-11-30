#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Quadami contributors
"""Plates with marked lines that turn (research, TODO 5.7).

    make_marked_turns.py OUT_DIR [--set NAME --targets 2000,8000]

A 20 x 20 x 1 slab whose top face carries marked lines (OBJ `l` elements, as the add-on's Follow
Marks hands them to the CLI) that turn within the flat face. No other public set has that: the
`marked` set's lines are circles or cross a crease, and a hard-surface model whose marked rim turned
63 times lost its lines in 22 of 24 runs (docs/sessions/2026-11-29-marked-line-turns.md).

The top face is a lattice of 0.25 edges, square with diagonals (turns of 45, 90 and 135 degrees) or
triangular (60 and 120), so every line runs along mesh edges. A zigzag has 11 straight pieces of 6
edges and 10 turns of the one angle; `x4` is four of them 10 edges apart.

    turns_straight, turns_straightx4      controls: the same length without a turn
    turns_zig45 / 60 / 90 / 120 / 135     one zigzag
    turns_zig60x4, turns_zig90x4          four zigzags
    turns_rect                            closed, 4 turns of 90
    turns_octagon, turns_hexagon          closed, 8 turns of 45 / 6 turns of 60: a ring drawn coarsely

On a flat face master keeps those lines as often as the straight ones (2026-11-30), so the second
half puts the lines on creases. A band between a zigzag and its shifted copy is raised by 0.45
with upright walls; `top` marks the band's upper outline, `both` the upper and the lower one (two
marked lines 0.45 apart with a strip between them, as on that model's rim).

    turns_band0_both                      control: a straight band (4 turns of 90)
    turns_band60_top/both, turns_band90_top/both, turns_band135_top/both

Prints one line per mesh, and with `--set` the corpus.json entries (paths relative to OUT_DIR's parent).
"""
import argparse
import json
import math
import os

import numpy as np

SPACING = 0.25
SIZE = 20.0
THICKNESS = 1.0
RAISE = 0.45
PIECE = 6
PIECES = 11
MARGIN = 6

# Lattice steps in index space. With the square basis (1, 0) is 0 degrees, (1, 1) 45, (0, 1) 90 and
# (-1, 1) 135; with the triangular basis (1, 0) is 0, (0, 1) 60 and (-1, 1) 120.
SQUARE = ((SPACING, 0.0), (0.0, SPACING))
TRIANGULAR = ((SPACING, 0.0), (SPACING / 2.0, SPACING * math.sqrt(3.0) / 2.0))


def zigzag(first, second, pieces=PIECES, piece=PIECE):
    path = [(0, 0)]
    for index in range(pieces):
        step = first if index % 2 == 0 else second
        for _ in range(piece):
            path.append((path[-1][0] + step[0], path[-1][1] + step[1]))
    return path


def closed(steps_and_counts):
    path = [(0, 0)]
    for step, count in steps_and_counts:
        for _ in range(count):
            path.append((path[-1][0] + step[0], path[-1][1] + step[1]))
    assert path[-1] == path[0], path[-1]
    return path


def band(first, second, step, count):
    """The closed outline of the band between zigzag(first, second) and its copy `count` steps away."""
    near = zigzag(first, second)
    far = shifted(near, (step[0] * count, step[1] * count))
    across = [(near[-1][0] + step[0] * k, near[-1][1] + step[1] * k) for k in range(1, count)]
    back = [(far[0][0] - step[0] * k, far[0][1] - step[1] * k) for k in range(1, count + 1)]
    return near + across + far[::-1] + back


def shifted(path, offset):
    return [(i + offset[0], j + offset[1]) for i, j in path]


def cases():
    straight = zigzag((1, 0), (1, 0))
    four = lambda path, offset: [shifted(path, (offset[0] * k, offset[1] * k)) for k in range(4)]  # noqa: E731
    flat = {
        "turns_straight": (SQUARE, [straight]),
        "turns_straightx4": (SQUARE, four(straight, (0, 10))),
        "turns_zig45": (SQUARE, [zigzag((1, 0), (1, 1))]),
        "turns_zig90": (SQUARE, [zigzag((1, 0), (0, 1))]),
        "turns_zig135": (SQUARE, [zigzag((1, 0), (-1, 1))]),
        "turns_zig60": (TRIANGULAR, [zigzag((1, 0), (0, 1))]),
        "turns_zig120": (TRIANGULAR, [zigzag((1, 0), (-1, 1))]),
        "turns_zig90x4": (SQUARE, four(zigzag((1, 0), (0, 1)), (10, -10))),
        "turns_zig60x4": (TRIANGULAR, four(zigzag((1, 0), (0, 1)), (10, -10))),
        "turns_rect": (SQUARE, [closed([((1, 0), 16), ((0, 1), 16), ((-1, 0), 16), ((0, -1), 16)])]),
        "turns_octagon": (SQUARE, [closed([((1, 0), 6), ((1, 1), 4), ((0, 1), 6), ((-1, 1), 4),
                                           ((-1, 0), 6), ((-1, -1), 4), ((0, -1), 6), ((1, -1), 4)])]),
        "turns_hexagon": (TRIANGULAR, [closed([((1, 0), 8), ((0, 1), 8), ((-1, 1), 8),
                                               ((-1, 0), 8), ((0, -1), 8), ((1, -1), 8)])]),
    }
    result = {name: (basis, paths, None) for name, (basis, paths) in flat.items()}
    bands = {
        "turns_band0": (SQUARE, band((1, 0), (1, 0), (0, 1), 12)),
        "turns_band60": (TRIANGULAR, band((1, 0), (0, 1), (1, -1), 10)),
        "turns_band90": (SQUARE, band((1, 0), (0, 1), (1, -1), 10)),
        "turns_band135": (SQUARE, band((-1, 1), (1, 0), (1, 0), 12)),
    }
    for name, (basis, outline) in bands.items():
        for mark in ("top", "both"):
            if "turns_band0" != name or "both" == mark:
                result["%s_%s" % (name, mark)] = (basis, [outline], mark)
    return result


def slab(basis, paths, raised=None):
    """(vertices, triangles, marked edges) of the slab with `paths` centred on its top face. With
    `raised` ("top" or "both") the inside of the one closed path is lifted by RAISE and the marks are
    its upper outline, or the upper and the lower one."""
    (ax, ay), (bx, by) = basis
    columns = int(round(SIZE / ax))
    rows = int(round(SIZE / by))
    points = [p for path in paths for p in path]
    low = np.min(points, axis=0)
    high = np.max(points, axis=0)
    offset = ((columns - (high[0] - low[0])) // 2 - low[0], (rows - (high[1] - low[1])) // 2 - low[1])
    paths = [shifted(path, offset) for path in paths]
    for path in paths:
        for i, j in path:
            assert MARGIN <= i <= columns - MARGIN and MARGIN <= j <= rows - MARGIN, (i, j, columns, rows)

    # A step of (1, 1) needs its cell split from (i, j) to (i + 1, j + 1), a step of (-1, 1) the other
    # way; every other cell takes the lattice's own diagonal (the short one of the triangular lattice).
    rising = np.zeros((columns, rows), bool)
    if basis is SQUARE:
        rising[:] = True
    marks = []
    for path in paths:
        for (i0, j0), (i1, j1) in zip(path, path[1:]):
            di, dj = i1 - i0, j1 - j0
            if di != 0 and dj != 0:
                cell = (min(i0, i1), min(j0, j1))
                rising[cell] = (di > 0) == (dj > 0)
            marks.append(((i0, j0), (i1, j1)))

    def top(i, j):
        return j * (columns + 1) + i

    count = (columns + 1) * (rows + 1)
    vertices = np.zeros((2 * count, 3))
    for j in range(rows + 1):
        for i in range(columns + 1):
            vertices[top(i, j)] = (i * ax + j * bx, j * by, 0.0)
    vertices[count:] = vertices[:count] - (0.0, 0.0, THICKNESS)
    triangles = []
    for j in range(rows):
        for i in range(columns):
            a, b, c, d = top(i, j), top(i + 1, j), top(i + 1, j + 1), top(i, j + 1)
            pair = ((a, b, c), (a, c, d)) if rising[i, j] else ((a, b, d), (b, c, d))
            for t in pair:
                triangles.append(t)
                triangles.append((t[0] + count, t[2] + count, t[1] + count))
    rim = ([top(i, 0) for i in range(columns)] + [top(columns, j) for j in range(rows)]
           + [top(i, rows) for i in range(columns, 0, -1)] + [top(0, j) for j in range(rows, 0, -1)])
    for a, b in zip(rim, rim[1:] + rim[:1]):
        triangles.append((a, a + count, b + count))
        triangles.append((a, b + count, b))
    edges = [(top(*p), top(*q)) for p, q in marks]
    triangles = np.array(triangles)
    if raised is None:
        return vertices, triangles, edges

    # The top triangles inside the outline move to raised copies of their vertices; a wall closes
    # every outline edge.
    outline = np.array([vertices[top(*p)][:2] for p in paths[0][:-1]])
    centres = vertices[triangles].mean(axis=1)
    inside = np.zeros(len(triangles), bool)
    x, y = centres[:, 0], centres[:, 1]
    for (x0, y0), (x1, y1) in zip(outline, np.roll(outline, -1, axis=0)):
        if y0 != y1:
            crosses = ((y0 > y) != (y1 > y)) & (x < x0 + (y - y0) * (x1 - x0) / (y1 - y0))
            inside ^= crosses
    inside &= centres[:, 2] > -THICKNESS / 2.0
    lifted = {}
    extra = []
    for index in np.flatnonzero(inside):
        for corner in range(3):
            vertex = int(triangles[index, corner])
            if vertex not in lifted:
                lifted[vertex] = len(vertices) + len(extra)
                extra.append(vertices[vertex] + (0.0, 0.0, RAISE))
            triangles[index, corner] = lifted[vertex]
    vertices = np.vstack([vertices, np.array(extra)])
    directed = set()
    for t in triangles[inside]:
        directed.update(((int(t[0]), int(t[1])), (int(t[1]), int(t[2])), (int(t[2]), int(t[0]))))
    walls = []
    upper = []
    for a, b in edges:
        # The inside is on the left of the edge as the lifted triangle runs it.
        assert a in lifted and b in lifted, "the outline touches itself"
        forward = (lifted[a], lifted[b]) in directed
        assert forward != ((lifted[b], lifted[a]) in directed), "the outline touches itself"
        low, high = (a, b) if forward else (b, a)
        walls.append((low, high, lifted[high]))
        walls.append((low, lifted[high], lifted[low]))
        upper.append((lifted[a], lifted[b]))
    triangles = np.vstack([triangles, np.array(walls)])
    used = np.unique(triangles)
    remap = -np.ones(len(vertices), int)
    remap[used] = np.arange(len(used))
    marked = upper + (edges if "both" == raised else [])
    return vertices[used], remap[triangles], [(int(remap[a]), int(remap[b])) for a, b in marked]


def turn_angles(vertices, path_edges):
    """The turns of a marked line in degrees, for the printed summary."""
    neighbours = {}
    for a, b in path_edges:
        neighbours.setdefault(a, []).append(b)
        neighbours.setdefault(b, []).append(a)
    turns = []
    for vertex, around in neighbours.items():
        if len(around) == 2:
            first = vertices[vertex] - vertices[around[0]]
            second = vertices[around[1]] - vertices[vertex]
            cosine = first @ second / np.linalg.norm(first) / np.linalg.norm(second)
            angle = math.degrees(math.acos(max(-1.0, min(1.0, cosine))))
            if angle > 1.0:
                turns.append(angle)
    return turns


def write(path, vertices, triangles, edges):
    with open(path, "w") as f:
        for p in vertices:
            f.write("v %.9g %.9g %.9g\n" % tuple(p))
        for t in triangles:
            f.write("f %d %d %d\n" % tuple(int(v) + 1 for v in t))
        for a, b in edges:
            f.write("l %d %d\n" % (a + 1, b + 1))


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("out_dir")
    parser.add_argument("--set", help="print corpus.json entries for this set name")
    parser.add_argument("--targets", default="2000,8000")
    args = parser.parse_args()
    os.makedirs(args.out_dir, exist_ok=True)
    entries = []
    for name, (basis, paths, raised) in cases().items():
        vertices, triangles, edges = slab(basis, paths, raised)
        write(os.path.join(args.out_dir, name + ".obj"), vertices, triangles, edges)
        turns = turn_angles(vertices, edges)
        print("%-18s triangles %6d, marked lines %d, marked edges %4d, turns %2d%s" % (
            name, len(triangles), len(paths), len(edges), len(turns),
            " of %.0f degrees" % np.median(turns) if turns else ""))
        entries.append({"id": name, "file": "%s/%s.obj" % (os.path.basename(os.path.normpath(args.out_dir)), name),
                        "category": "slab with %d marked line(s)%s, %d turns" % (
                            len(paths) * (2 if "both" == raised else 1),
                            " on a raised band" if raised else "", len(turns)),
                        "set": args.set})
    if args.set:
        print(json.dumps({"sets": {args.set: {"targets": [int(t) for t in args.targets.split(",")],
                                              "resolutions": ["quality"]}}, "meshes": entries}, indent=1))


if __name__ == "__main__":
    main()
