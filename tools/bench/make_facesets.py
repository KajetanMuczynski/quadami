#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Quadami contributors
"""Write the "facesets" and "facesets_off" A/B sets (TODO 5.4, issue #206): public sculpts and scans
with Sculpt Mode face sets laid on their polygons, the borders written as OBJ `l` lines as Follow
Marks > Face Sets hands them to the CLI ("facesets"), and the same meshes without them
("facesets_off", Face Sets unticked). No real sculpt with painted face sets is public, so the sets
are grown here the way a brush paints them: whole polygons, so every border on a triangle mesh is
a staircase of triangle edges, with corners where three sets meet.

    python make_facesets.py --meshes <work>/meshes     # needs external/ from fetch_external.py

Two layouts per mesh, each as painted and relaxed:
  blobs    6 sets grown from farthest-point seeds over the surface (geodesic Voronoi of the
           polygons): closed staircase borders and corners of three sets.
  belt     the polygons above and below the plane through the median height of the model's long
           axis: one staircase across the model, what "paint the head a different set" gives.
  *_relax  the same sets after smoothing their borders, as issue #206 does in Sculpt Mode
           (Shift + Draw Face Sets): each border vertex between two sets moves halfway to its two
           border neighbours, 10 times, its move along the vertex normal removed; then 5 rounds
           of the same along all edges for the vertices within two rings; the corners of any
           triangle that turned over go back.
Each `l` line is a border edge (its triangles in different sets). Both folders also get
<name>.borders.obj with only those lines, so both arms can measure the borders without the off arm
following them (CLI --guide-edges measures only):

    ab.py run <ref> --set facesets --replicates 5 --cli-arg=--guide-edges={input_stem}.borders.obj
    ab.py run <ref> --set facesets_off --replicates 5 --cli-arg=--guide-edges={input_stem}.borders.obj
    python make_facesets.py --meshes <work>/meshes --report <work>/runs/<key>   # both arms side by side

--extra PATH ... adds meshes outside the corpus (private sculpts: run them through AR_CORPUS and
keep their files and numbers out of the repository).
"""
import argparse
import heapq
import json
import os

import numpy as np

MESHES = ("ext_goathead", "ext_leeperrysmith", "ext_makehuman", "ext_lionstatue", "ext_washington")
BLOB_SETS = 6
RELAX_ROUNDS = 10
SPREAD_ROUNDS = 5


def read_obj(path):
    """Vertices, triangles (fans of the polygons, as Blender's loop triangles of a convex polygon)
    and each triangle's polygon: face sets are painted on polygons."""
    vertices, faces, polygon = [], [], []
    with open(path) as f:
        for line in f:
            if line.startswith("v "):
                vertices.append([float(x) for x in line.split()[1:4]])
            elif line.startswith("f "):
                corners = [int(c.split("/")[0]) - 1 for c in line.split()[1:]]
                index = polygon[-1] + 1 if polygon else 0
                faces.extend([corners[0], corners[i], corners[i + 1]] for i in range(1, len(corners) - 1))
                polygon.extend([index] * (len(corners) - 2))
    return np.array(vertices), np.array(faces, dtype=np.int64), np.array(polygon, dtype=np.int64)


def triangle_edges(faces):
    """Unique edges (E, 2) and, per triangle corner (F, 3), the edge index of side (i, i+1)."""
    sides = np.sort(np.stack([faces, np.roll(faces, -1, axis=1)], axis=2).reshape(-1, 2), axis=1)
    edges, inverse = np.unique(sides, axis=0, return_inverse=True)
    return edges, inverse.reshape(-1, 3)


def blobs(vertices, faces, face_edges, polygon, count):
    """Face sets 1..count per triangle, one per polygon: each polygon joins the seed nearest over the
    surface (Dijkstra over polygon adjacency, centroid distances); seeds by farthest-point sampling."""
    polygons = int(polygon.max()) + 1
    centroids = np.zeros((polygons, 3))
    np.add.at(centroids, polygon, vertices[faces].mean(axis=1))
    centroids /= np.bincount(polygon, minlength=polygons)[:, None]
    owners = {}
    for f, sides in enumerate(face_edges):
        for e in sides:
            owners.setdefault(int(e), set()).add(int(polygon[f]))
    neighbours = [set() for _ in range(polygons)]
    for adjacent in owners.values():
        for a in adjacent:
            neighbours[a].update(adjacent - {a})

    def distances(sources):
        best = np.full(polygons, np.inf)
        label = np.zeros(polygons, dtype=np.int32)
        queue = []
        for i, s in enumerate(sources):
            best[s] = 0.0
            label[s] = i + 1
            queue.append((0.0, s))
        heapq.heapify(queue)
        while queue:
            d, f = heapq.heappop(queue)
            if d > best[f]:
                continue
            for g in neighbours[f]:
                step = d + float(np.linalg.norm(centroids[g] - centroids[f]))
                if step < best[g]:
                    best[g] = step
                    label[g] = label[f]
                    heapq.heappush(queue, (step, g))
        return best, label

    seeds = [0]
    for _ in range(count - 1):
        best, _label = distances(seeds)
        best[~np.isfinite(best)] = -1.0  # never seed another island: it keeps set 0
        seeds.append(int(np.argmax(best)))
    _best, label = distances(seeds)
    return label[polygon]  # 0 on islands no seed reaches: a set of their own


def belt(vertices, faces, polygon):
    up = int(np.argmax(np.ptp(vertices, axis=0)))  # the model's long axis
    height = np.bincount(polygon, weights=vertices[faces][:, :, up].mean(axis=1)) / np.bincount(polygon)
    return np.where(height[polygon] > np.median(vertices[:, up]), 2, 1).astype(np.int32)


def borders(edges, face_edges, sets):
    low = np.full(len(edges), np.iinfo(np.int64).max)
    high = np.full(len(edges), np.iinfo(np.int64).min)
    loop_sets = np.repeat(sets.astype(np.int64), 3)
    np.minimum.at(low, face_edges.ravel(), loop_sets)
    np.maximum.at(high, face_edges.ravel(), loop_sets)
    return edges[low < high]


def vertex_normals(vertices, faces):
    n = np.cross(vertices[faces[:, 1]] - vertices[faces[:, 0]], vertices[faces[:, 2]] - vertices[faces[:, 0]])
    normals = np.zeros_like(vertices)
    for i in range(3):
        np.add.at(normals, faces[:, i], n)
    return normals / np.maximum(np.linalg.norm(normals, axis=1, keepdims=True), 1e-300)


def tangential_step(vertices, normals, moving, targets, weight=0.5):
    step = weight * (targets - vertices[moving])
    step -= np.sum(step * normals[moving], axis=1, keepdims=True) * normals[moving]
    vertices[moving] += step


def relax(vertices, faces, edges, lines):
    """Smoothed borders (see the module notes); junctions of three or more sets and line ends stay."""
    original, vertices = vertices, vertices.copy()
    normals = vertex_normals(vertices, faces)
    degree = np.bincount(lines.ravel(), minlength=len(vertices))
    chain = np.flatnonzero(degree == 2)
    sums = np.zeros_like(vertices)
    for _ in range(RELAX_ROUNDS):
        sums[:] = 0
        np.add.at(sums, lines[:, 0], vertices[lines[:, 1]])
        np.add.at(sums, lines[:, 1], vertices[lines[:, 0]])
        tangential_step(vertices, normals, chain, sums[chain] / 2)
    near = np.zeros(len(vertices), bool)
    near[lines.ravel()] = True
    for _ in range(2):
        near[edges[near[edges[:, 0]] | near[edges[:, 1]]].ravel()] = True
    near[lines.ravel()] = False
    moving = np.flatnonzero(near)
    valence = np.bincount(edges.ravel(), minlength=len(vertices))
    for _ in range(SPREAD_ROUNDS):
        sums[:] = 0
        np.add.at(sums, edges[:, 0], vertices[edges[:, 1]])
        np.add.at(sums, edges[:, 1], vertices[edges[:, 0]])
        tangential_step(vertices, normals, moving, sums[moving] / valence[moving, None])
    # Where a triangle turned over, its corners go back (a sculptor would see and undo such a spot).
    for _ in range(20):
        turned = turned_triangles(original, vertices, faces)
        if not len(turned):
            break
        corners = np.unique(faces[turned])
        vertices[corners] = original[corners]
    return vertices


def turned_triangles(before, after, faces):
    def normal(v):
        return np.cross(v[faces[:, 1]] - v[faces[:, 0]], v[faces[:, 2]] - v[faces[:, 0]])
    return np.flatnonzero(np.sum(normal(before) * normal(after), axis=1) <= 0)


def write_obj(path, vertices, faces, lines):
    with open(path, "w") as f:
        f.write("# make_facesets.py\n")
        np.savetxt(f, vertices.astype(np.float32), fmt="v %.9g %.9g %.9g")
        np.savetxt(f, faces + 1, fmt="f %d %d %d")
        if len(lines):
            np.savetxt(f, lines + 1, fmt="l %d %d")


def border_chains(lines):
    """The border edges as vertex polylines, split where three or more meet or a line ends."""
    neighbours = {}
    for a, b in lines.tolist():
        neighbours.setdefault(a, []).append(b)
        neighbours.setdefault(b, []).append(a)
    used, chains = set(), []
    starts = [v for v, n in neighbours.items() if len(n) != 2] + list(neighbours)
    for start in starts:
        for following in neighbours[start]:
            if (min(start, following), max(start, following)) in used:
                continue
            chain, previous, vertex = [start], start, following
            while True:
                used.add((min(previous, vertex), max(previous, vertex)))
                chain.append(vertex)
                if vertex == start or len(neighbours[vertex]) != 2:
                    break
                previous, vertex = vertex, [n for n in neighbours[vertex] if n != previous][0]
            chains.append(chain)
    return chains


def smooth_coverage(vertices, lines, out_vertices, out_edges, h, dist_tol=0.2, ang_tol=20.0):
    """Share of the border length an output edge runs along, measured on the border smoothed over
    one output edge (a staircase of triangle edges has no direction of its own; metrics.py's
    crease coverage asks every stair step for an edge along it and so scores a followed staircase
    near 0). A sample counts when an output edge lies within dist_tol h and turns at most ang_tol
    degrees from the smoothed border there. Independent of the core's guide report."""
    from scipy.spatial import cKDTree
    a, b = out_vertices[out_edges[:, 0]], out_vertices[out_edges[:, 1]]
    lengths = np.linalg.norm(b - a, axis=1)
    counts = np.maximum(1, np.ceil(lengths / (h / 8)).astype(int))
    index = np.repeat(np.arange(len(out_edges)), counts)
    along = (np.concatenate([np.arange(k) for k in counts]) + 0.5) / counts[index]
    tree = cKDTree(a[index] + along[:, None] * (b - a)[index])
    directions = (b - a) / np.maximum(lengths, 1e-300)[:, None]
    covered = total = 0.0
    for chain in border_chains(lines):
        points = vertices[chain]
        steps = np.linalg.norm(np.diff(points, axis=0), axis=1)
        arc = np.concatenate([[0.0], np.cumsum(steps)])
        if arc[-1] <= 0:
            continue
        samples = np.arange(h / 8, arc[-1], h / 4)
        if not len(samples):
            continue
        position = np.stack([np.interp(samples, arc, points[:, i]) for i in range(3)], axis=1)
        smooth = np.empty_like(position)
        for i, t in enumerate(samples):
            window = np.linspace(max(0.0, t - h / 2), min(arc[-1], t + h / 2), 9)
            smooth[i] = np.stack([np.interp(window, arc, points[:, j]) for j in range(3)], axis=1).mean(axis=0)
        tangent = np.gradient(smooth, axis=0) if len(smooth) > 1 else np.zeros_like(smooth)
        tangent /= np.maximum(np.linalg.norm(tangent, axis=1, keepdims=True), 1e-300)
        near = tree.query_ball_point(smooth, dist_tol * h)
        for i, hits in enumerate(near):
            total += 1
            if hits and np.max(np.abs(directions[index[hits]] @ tangent[i])) >= np.cos(np.radians(ang_tol)):
                covered += 1
    return covered / total if total else None


def read_mesh(path):
    vertices, faces, edges = [], [], set()
    with open(path) as f:
        for line in f:
            if line.startswith("v "):
                vertices.append([float(x) for x in line.split()[1:4]])
            elif line.startswith("f "):
                corners = [int(c.split("/")[0]) - 1 for c in line.split()[1:]]
                faces.append(corners)
                edges.update((min(p, q), max(p, q)) for p, q in zip(corners, corners[1:] + corners[:1]))
    return np.array(vertices), faces, np.array(sorted(edges))


def run_row(folder, meshes, stem):
    """Numbers of one run (folder of ab.py's u<k>): output, guide report and smoothed coverage."""
    report = json.load(open(os.path.join(folder, "report.json")))
    output = report["output"]
    guides = report.get("guides") or []
    length = sum(g["length_quads"] for g in guides)
    row = {"quads": output["quads"], "non_quads": output["non_quads"],
           "folded": output["folded_or_twisted_faces"], "time": report["time"].get("total_seconds")
           if isinstance(report.get("time"), dict) else None,
           "followed": sum(g["followed_share"] * g["length_quads"] for g in guides) / length if length else None,
           "unbroken": sum(bool(g["unbroken"]) for g in guides), "loops": len(guides),
           "guide_poles": sum(g["poles"] for g in guides),
           "fallback": int(any("not followed" in w for w in report.get("warnings", [])))}
    metrics_path = os.path.join(folder, "metrics.json")
    if os.path.exists(metrics_path):
        m = json.load(open(metrics_path))
        row["irregular"] = m["valence"]["irregular_interior"]
        row["flipped"] = m["flipped"]["faces_off_input_folds"]
    vertices, _faces, _edges = read_mesh(os.path.join(meshes, "facesets", stem + ".obj"))
    lines = np.loadtxt(os.path.join(meshes, "facesets", stem + ".borders.obj"), usecols=(1, 2), dtype=np.int64) - 1
    out_vertices, out_faces, out_edges = read_mesh(os.path.join(folder, "out.obj"))
    h = float(np.median(np.linalg.norm(out_vertices[out_edges[:, 1]] - out_vertices[out_edges[:, 0]], axis=1)))
    row["smooth_cov"] = smooth_coverage(vertices, lines, out_vertices, out_edges, h)
    return row


def report(run_folder, meshes, only=None):
    """Both arms of one ab.py run folder, per mesh and target: median [min-max] over the replicates
    of each number, on | off."""
    keys = ("followed", "smooth_cov", "unbroken", "guide_poles", "folded", "non_quads", "flipped", "irregular",
            "quads", "fallback")
    rows = {}
    for arm, setname in (("on", "facesets"), ("off", "facesets_off")):
        base = os.path.join(run_folder, setname)
        for mesh_id in sorted(os.listdir(base)):
            stem = mesh_id[:-len("_off")] if mesh_id.endswith("_off") else mesh_id
            if only and not any(stem.startswith("fs_%s_" % name) for name in only):
                continue
            for case in sorted(os.listdir(os.path.join(base, mesh_id))):
                for rep in sorted(os.listdir(os.path.join(base, mesh_id, case))):
                    folder = os.path.join(base, mesh_id, case, rep)
                    if os.path.exists(os.path.join(folder, "out.obj")):
                        rows.setdefault((stem, case), {}).setdefault(arm, {})[rep] = run_row(folder, meshes, stem)
    print("mesh case | " + " | ".join(keys) + "   (on / off, median [min-max] over replicates)")
    for (stem, case), arms in sorted(rows.items()):
        cells = []
        for key in keys:
            parts = []
            for arm in ("on", "off"):
                values = [r.get(key) for r in arms.get(arm, {}).values() if r.get(key) is not None]
                parts.append("%.3g [%.3g-%.3g]" % (np.median(values), min(values), max(values)) if values else "-")
            cells.append(" / ".join(parts))
        n = min(len(arms.get("on", {})), len(arms.get("off", {})))
        print("%s %s (n=%d) | %s" % (stem, case, n, " | ".join(cells)))
    print("\nTotals over all runs (on / off); 'kept' = only the on runs whose borders the fold fallback left in,")
    print("each with the off run of the same mesh, target and replicate:")
    for group in ("painted", "relaxed"):
        chosen = {k: v for k, v in rows.items() if k[0].endswith("_relax") == (group == "relaxed")}
        for subset in ("all", "kept"):
            sums = {arm: dict.fromkeys(("runs", "fallback", "folded", "flipped", "non_quads", "irregular",
                                         "unbroken", "loops", "followed", "smooth_cov"), 0.0) for arm in ("on", "off")}
            for arms in chosen.values():
                for rep, on in arms.get("on", {}).items():
                    off = arms.get("off", {}).get(rep)
                    if off is None or (subset == "kept" and on["fallback"]):
                        continue
                    for arm, row in (("on", on), ("off", off)):
                        sums[arm]["runs"] += 1
                        for key in sums[arm]:
                            if key != "runs":
                                sums[arm][key] += row.get(key) or 0
            n = sums["on"]["runs"]
            if not n:
                continue
            print("  %s, %s (%d runs a side): " % (group, subset, n) + ", ".join(
                "%s %s" % (key, " / ".join(("%.3f" % (sums[arm][key] / n)) if key in ("followed", "smooth_cov")
                                           else "%d" % sums[arm][key] for arm in ("on", "off")))
                for key in ("fallback", "unbroken", "loops", "followed", "smooth_cov", "folded", "flipped",
                            "non_quads", "irregular")))
    json.dump({"%s %s" % k: v for k, v in rows.items()}, open(os.path.join(run_folder, "facesets-report%s.json" % ("-" + "-".join(only) if only else "")), "w"),
              indent=1)


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--meshes", required=True, help="the work folder's meshes/ (with external/)")
    parser.add_argument("--report", metavar="RUN_FOLDER",
                        help="instead of writing the sets, compare their two arms in an ab.py run folder")
    parser.add_argument("--only", help="--report: comma list of mesh names (goathead, ...) to include")
    parser.add_argument("--extra", nargs="*", default=[], metavar="OBJ", help="more meshes, by path")
    a = parser.parse_args()
    if a.report:
        report(a.report, a.meshes, a.only.split(",") if a.only else None)
        return
    on_dir, off_dir = os.path.join(a.meshes, "facesets"), os.path.join(a.meshes, "facesets_off")
    os.makedirs(on_dir, exist_ok=True)
    os.makedirs(off_dir, exist_ok=True)
    sources = [(name[len("ext_"):], os.path.join(a.meshes, "external", name + ".obj")) for name in MESHES]
    sources += [(os.path.splitext(os.path.basename(path))[0].lower(), path) for path in a.extra]
    for name, path in sources:
        vertices, faces, polygon = read_obj(path)
        edges, face_edges = triangle_edges(faces)
        for layout, sets in (("blobs", blobs(vertices, faces, face_edges, polygon, BLOB_SETS)),
                             ("belt", belt(vertices, faces, polygon))):
            lines = borders(edges, face_edges, sets)
            relaxed = relax(vertices, faces, edges, lines)
            for variant, positions in ((layout, vertices), (layout + "_relax", relaxed)):
                stem = "fs_%s_%s" % (name, variant)
                write_obj(os.path.join(on_dir, stem + ".obj"), positions, faces, lines)
                write_obj(os.path.join(off_dir, stem + ".obj"), positions, faces, [])
                for folder in (on_dir, off_dir):
                    with open(os.path.join(folder, stem + ".borders.obj"), "w") as f:
                        np.savetxt(f, lines + 1, fmt="l %d %d")
                print("%s: %d triangles, %d sets, %d border edges (%.1f %% of edges), %d triangles turned by relaxing"
                      % (stem, len(faces), len(np.unique(sets)), len(lines), 100.0 * len(lines) / len(edges),
                         len(turned_triangles(vertices, positions, faces))))


if __name__ == "__main__":
    main()
