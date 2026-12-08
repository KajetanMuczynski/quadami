#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Quadami contributors
"""A thin slice to the end: steps S, O, X after steps E, Z, T (research, TODO 5.7).

Addendum 16 of docs/sessions/2026-12-02-plan-part-d-realization.md. S, thin: the cells' maps written out as
one triangle mesh with a place in the plane per triangle corner. O, thin: none. X, thin: the vendored
extractor (Ebke 2013) through the driver `bench/qex_map.cpp`, with none of the product's cleanup.

    tmesh_slice.py run RUN_DIR SET OUT.jsonl --qex PATH_TO_qex_map [--optimise newton] [--keep DIR] [--only NAME] [step Z's switches]
    tmesh_slice.py summary OUT.jsonl

`run` writes one JSON line per solve and skips solves already in the file. Lines:
  S1t  the written mesh is edge-manifold, has the Euler characteristic, the border loops and the area of the
       mesh after step Z, and across every edge between two triangles the two images of the edge differ by a
       quarter turn and a shift whole within 1e-9
  X1   the extractor returns; quads are the quantizer's; the quad mesh is edge-manifold with the Euler
       characteristic and border loops of the triangle mesh
  X2   reported: quads with a corner turned against the face (`metrics.folded_faces`)
With `--optimise newton`, step O version 1 (`tmesh_optimise.py`, track step-o) runs on the maps before S, and each
row gets lines O1 and O2 and the energy before and after (`docs/research/tracks/step-o.md`).
"""
import collections
import json
import math
import os
import subprocess
import sys
import tempfile

import numpy as np

import tmesh_embed as E
import tmesh_zero as Z

WHOLE = 1e-9


def assemble(maps):
    """S, thin: points, and per triangle (its three point indices, its three places, its cell)."""
    index, points, tris = {}, [], []
    for cell, uv, local, _, vertex_of, place3, _, _ in maps.out:
        for t in local:
            corner = []
            for key in t:
                name = vertex_of[key] if vertex_of[key] is not None else ("cut by P4", cell, key)
                if name not in index:
                    index[name] = len(points)
                    points.append(place3[key])
                corner.append(index[name])
            tris.append((tuple(corner), tuple(uv[key] for key in t), cell))
    return points, tris


def shape(faces):
    """(edges used more than twice or twice in one direction, Euler characteristic, border loops)."""
    directed, vertices = collections.Counter(), set()
    for f in faces:
        vertices.update(f)
        for k in range(len(f)):
            directed[f[k], f[(k + 1) % len(f)]] += 1
    edges = {tuple(sorted(e)) for e in directed}
    bad = sum(1 for e in directed if directed[e] > 1) + sum(1 for a, b in edges if directed[a, b] + directed[b, a] > 2)
    border = {a: b for (a, b) in directed if (b, a) not in directed}
    loops, seen = 0, set()
    for start in border:
        if start in seen:
            continue
        loops += 1
        v = start
        while v not in seen and v in border:
            seen.add(v)
            v = border[v]
    return bad, len(vertices) - len(edges) + len(faces), loops


def area3(points, faces):
    total = 0.0
    for f in faces:
        a, b, c = (np.array(points[v]) for v in f[:3])
        total += 0.5 * float(np.linalg.norm(np.cross(b - a, c - a)))
    return total


def transitions(tris):
    """Edges between two triangles whose two images are not a quarter turn and a whole shift apart."""
    side = {}
    for n, (corner, uv, _) in enumerate(tris):
        for k in range(3):
            side[corner[k], corner[(k + 1) % 3]] = (uv[k], uv[(k + 1) % 3])
    bad = turned = 0
    for (a, b), (pa, pb) in side.items():
        if a > b or (b, a) not in side:
            continue
        qb, qa = side[b, a]
        e1, best = (pb[0] - pa[0], pb[1] - pa[1]), None
        for turn in range(4):
            def r(p, turn=turn):
                for _ in range(turn):
                    p = (-p[1], p[0])
                return p
            e2 = r(e1)
            miss = max(abs(e2[0] - (qb[0] - qa[0])), abs(e2[1] - (qb[1] - qa[1])))
            shift = (qa[0] - r(pa)[0], qa[1] - r(pa)[1])
            miss = max(miss, abs(shift[0] - round(shift[0])), abs(shift[1] - round(shift[1])))
            best = miss if best is None else min(best, miss)
            if miss <= WHOLE:
                turned += turn != 0 or shift != (0.0, 0.0)
                break
        bad += best > WHOLE
    return bad, turned


def extract(qex, points, tris, keep=None):
    """X, thin. Returns (quad mesh points, quads), or (None, the reason)."""
    with tempfile.TemporaryDirectory() as folder:
        source, target = os.path.join(folder, "in.txt"), keep or os.path.join(folder, "out.obj")
        with open(source, "w") as out:
            out.write(f"V {len(points)}\n" + "".join(f"{p[0]!r} {p[1]!r} {p[2]!r}\n" for p in points))
            out.write(f"T {len(tris)}\n")
            for corner, uv, _ in tris:
                out.write(" ".join(str(v) for v in corner) + " " + " ".join(f"{float(p[0])!r} {float(p[1])!r}" for p in uv) + "\n")
        try:
            done = subprocess.run([qex, source, target], capture_output=True, text=True, timeout=600)
        except subprocess.TimeoutExpired:
            return None, "the extractor did not return in 600 s"
        if done.returncode:
            return None, f"the extractor ended with status {done.returncode}: {(done.stderr or done.stdout)[-200:]}"
        V, Q = [], []
        for line in open(target):
            part = line.split()
            if part and part[0] == "v":
                V.append(tuple(float(x) for x in part[1:4]))
            elif part and part[0] == "f":
                Q.append(tuple(int(x) - 1 for x in part[1:]))
        return V, Q


def run(argv):
    import metrics
    run_dir, set_name, out_path = argv[1], argv[2], argv[3]
    qex = argv[argv.index("--qex") + 1]
    keep = argv[argv.index("--keep") + 1] if "--keep" in argv else None
    only = [argv[i + 1] for i, a in enumerate(argv) if a == "--only"]
    optimise = argv[argv.index("--optimise") + 1] if "--optimise" in argv else None
    if optimise not in (None, "newton"):
        raise SystemExit("--optimise takes newton (step O version 1)")
    if optimise:
        import tmesh_optimise as O
    done = set()
    if os.path.exists(out_path):
        for line in open(out_path):
            try:
                done.add(json.loads(line)["solve"])
            except ValueError:
                pass
    with open(out_path, "a") as out:
        for name, index, record in E.records(run_dir, set_name):
            if not record.get("tq_dump") or f"{name}#{index}" in done or (only and not any(o in name for o in only)):
                continue
            g, dump = E.parse(record["tgeom"]), json.loads(record["tq_dump"])
            zero = Z.options(Z.Zero(g, *Z.embeddings(g, "split"), dump), argv)
            row = {"solve": f"{name}#{index}", "stuck": zero.run()}
            reading = None if row["stuck"] else zero.read()[0]
            if reading is not None and len(reading) == sum(0 not in s for s in zero.size):
                maps = Z.options(Z.ZeroMaps(zero, g["unit"]), argv)
                maps.run(reading)
                if optimise:
                    before, ocount = O.snapshot(maps), collections.Counter()
                    report = O.optimise(maps, ocount)
                    lines = O.check(maps, before)
                    row["o1"] = {k[4:]: v for k, v in lines.items() if k.startswith("O1")}
                    row["o2"] = {k[4:]: v for k, v in lines.items() if k.startswith("O2")}
                    row["o"] = {"before": O.summary_of(report["before"]), "after": O.summary_of(report["after"]),
                                "seconds": round(report["seconds"], 3), "count": dict(ocount)}
                points, tris = assemble(maps)
                faces = [t[0] for t in tris]
                live = [zero.tris[i] for i, c in enumerate(zero.label) if c is not None]
                bad, euler, loops = shape(faces)
                bad0, euler0, loops0 = shape(live)
                area, area0 = area3(points, faces), area3(zero.pos, live)
                off, turned = transitions(tris)
                row["s1t"] = {"edges not manifold": bad, "Euler characteristic differs": int(euler != euler0),
                              "border loops differ": int(loops != loops0), "area differs": int(abs(area - area0) > 1e-9 * area0),
                              "edges not a quarter turn and a whole shift apart": off,
                              "triangles not positive": maps.count["triangles not positive"]}
                row.update(triangles=len(tris), cells=len(maps.out), edges_between_charts=turned, euler=euler, loops=loops)
                wanted = int(round(float(record["tq_implied_quads"])))
                target = os.path.join(keep, f"{name.replace('/', '_')}_{index}.obj") if keep else None
                V, Q = extract(qex, points, tris, target)
                if V is None:
                    row["x1"] = {"the extractor failed": 1}
                    row["reason"] = Q
                else:
                    qbad, qeuler, qloops = shape(Q)
                    row["x1"] = {"quads differ from the quantizer's": int(len(Q) != wanted), "faces that are not quads": sum(len(q) != 4 for q in Q),
                                 "edges not manifold": qbad, "Euler characteristic differs": int(qeuler != euler), "border loops differ": int(qloops != loops)}
                    row.update(quads=len(Q), wanted=wanted, quad_euler=qeuler)
                    if Q:
                        row["folded"] = metrics.folded_faces(np.array(V), [list(q) for q in Q], np.array([len(q) for q in Q]))
            out.write(json.dumps(row) + "\n")
            out.flush()


def summary(argv):
    rows = [json.loads(line) for line in open(argv[1])]
    mapped = [r for r in rows if "s1t" in r]
    print(f"{len(rows)} solves; stuck {sum(1 for r in rows if r['stuck'])}; mapped {len(mapped)}")
    for line in ("o1", "o2", "s1t", "x1"):
        if line in ("o1", "o2") and not any(line in r for r in mapped):
            continue
        good = [r for r in mapped if line in r and not any(r[line].values())]
        total = collections.Counter()
        for r in mapped:
            total.update({k: v for k, v in r.get(line, {}).items() if v})
        print(f"  {line.upper()} holds on {len(good)} of {len(rows)}", dict(total))
    done = [r for r in mapped if "quads" in r]
    print(f"  quads out {sum(r['quads'] for r in done)}, the quantizer's {sum(r['wanted'] for r in done)}; "
          f"X2: folded quads {sum(r.get('folded', 0) for r in done)} on {sum(1 for r in done if r.get('folded'))} solves")
    opt = [r for r in mapped if "o" in r]
    if opt:
        for when in ("before", "after"):
            highest = max(r["o"][when]["highest"] for r in opt if r["o"][when]["highest"] is not None)
            medians = sorted(r["o"][when]["median"] for r in opt if r["o"][when]["median"] is not None)
            print(f"  O energy {when}: highest {highest:.4g}; median of the solves' medians {medians[len(medians) // 2]:.4g}")
        stops = collections.Counter()
        for r in opt:
            stops.update({k: v for k, v in r["o"]["count"].items()})
        print(f"  O time {sum(r['o']['seconds'] for r in opt):.1f} s (CPU);", dict(sorted(stops.items())))
    for r in mapped:
        if any(r["s1t"].values()) or any(r.get("x1", {"none": 1}).values()) or r.get("folded"):
            print("   ", r["solve"], {k: v for k, v in r["s1t"].items() if v}, {k: v for k, v in r.get("x1", {}).items() if v},
                  f"quads {r.get('quads')} of {r.get('wanted')}", f"folded {r.get('folded')}", r.get("reason", "")[:120])


if __name__ == "__main__":
    {"run": run, "summary": summary}[sys.argv[1]](sys.argv[1:])
