#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Quadami contributors
"""Track lines-followed (research, TODO 5.7): do the extractor's quads follow the held lines, and where is a
held line lost? Plan and lines: docs/research/tracks/lines-followed.md (route P, lines 2 to 4).

    lines_followed.py run RUN_DIR SET OUT.jsonl --qex PATH/qex_map [--only NAME] [--damage]
    lines_followed.py summary OUT.jsonl

Route P works in the slice's map, not in 3D: a held wall of step Z is collapsed, on a whole line, or off; the
whole points along each piece of H, a unit apart, are the quad edges the extractor must give; each is matched
to the extractor's output by its 3D place. `--damage` adds the control of line 2 (quads deleted).
"""
import collections
import json
import os
import sys

import numpy as np
from scipy.spatial import cKDTree

import tmesh_embed as E
import tmesh_slice as S
import tmesh_zero as Z

WHOLE = 1e-9
SAME = 1e-9      # x diag: two whole points are one
MATCH = 1e-7     # x diag: a whole point and an extractor vertex are one


def point_index(maps):
    """Slice point index of every step-Z vertex name (tmesh_slice.assemble's order)."""
    index = {}
    for cell, uv, local, _, vertex_of, place3, _, _ in maps.out:
        for t in local:
            for key in t:
                name = vertex_of[key] if vertex_of[key] is not None else ("cut by P4", cell, key)
                if name not in index:
                    index[name] = len(index)
    return index


def is_whole(x):
    return abs(x - round(x)) <= WHOLE


def classify(pa, pb):
    """('collapsed' | 'on' | 'off', axis that is constant, along-coordinate at a and b)."""
    if abs(pa[0] - pb[0]) <= WHOLE and abs(pa[1] - pb[1]) <= WHOLE:
        return "collapsed", None, None
    for axis in (0, 1):
        if abs(pa[axis] - pb[axis]) <= WHOLE and is_whole(pa[axis]) and is_whole(pb[axis]):
            return "on", axis, (pa[1 - axis], pb[1 - axis])
    return "off", None, None


def walls_of(zero, index, tris, *maps_points):
    """Held walls as slice point pairs, each with its images in every slice triangle that has it."""
    side = collections.defaultdict(list)
    for n, (corner, uv, _) in enumerate(tris):
        for k in range(3):
            a, b = corner[k], corner[(k + 1) % 3]
            side[frozenset((a, b))].append((n, {a: uv[k], b: uv[(k + 1) % 3]}))
    walls, missing = [], 0
    points = maps_points[0]
    for e in sorted(zero.wall, key=lambda e: tuple(sorted(e))):
        kind, held = zero.wall[e]
        if not held:
            continue
        a, b = sorted(e)
        if a not in index or b not in index or frozenset((index[a], index[b])) not in side:
            missing += 1
            continue
        pa, pb = index[a], index[b]
        images = [(img[pa], img[pb]) for _, img in sorted(side[frozenset((pa, pb))], key=lambda s: s[0])]
        walls.append({"pa3": np.array(points[pa], float), "pb3": np.array(points[pb], float), "a": pa, "b": pb, "kind": kind, "length": zero.length(a, b), "images": images})
    return walls, missing


def pieces(walls):
    """H split at vertices whose degree in H is not 2: lists of (wall number, forward) in order."""
    at = collections.defaultdict(list)
    for i, w in enumerate(walls):
        at[w["a"]].append(i)
        at[w["b"]].append(i)
    used, out = set(), []

    def follow(v, i):
        chain = []
        while i not in used:
            used.add(i)
            w = walls[i]
            forward = w["a"] == v
            chain.append((i, forward))
            v = w["b"] if forward else w["a"]
            if len(at[v]) != 2:
                break
            i = at[v][0] if at[v][1] == i else at[v][1]
        return chain

    for v in sorted(at):
        if len(at[v]) != 2:
            for i in at[v]:
                if i not in used:
                    out.append(follow(v, i))
    for i in range(len(walls)):          # closed loops
        if i not in used:
            out.append(follow(walls[i]["a"], i))
    return out


def route_p(walls, points, V, Q, diag):
    P = np.array(points, float)
    for w in walls:
        w["class"], axis, along = classify(*w["images"][0])
        w["charts_disagree"] = int(any(classify(*img)[0] != w["class"] for img in w["images"][1:]))
        w["whole"] = []                 # (position along the wall in units from its start, 3D place)
        if w["class"] == "on":
            ta, tb = along
            lo, hi = min(ta, tb), max(ta, tb)
            for k in range(int(np.ceil(lo - WHOLE)), int(np.floor(hi + WHOLE)) + 1):
                s = abs(k - ta) / abs(tb - ta)
                s = min(max(s, 0.0), 1.0)
                w["whole"].append((abs(k - ta), (1 - s) * P[w["a"]] + s * P[w["b"]]))
            w["image_length"] = abs(tb - ta)
        elif w["class"] == "off":
            pa, pb = w["images"][0]
            w["image_length"] = float(np.hypot(pb[0] - pa[0], pb[1] - pa[1]))
        else:
            w["image_length"] = 0.0
    # whole points along each piece, by cumulative image length
    expected, gaps, ends = [], [], []
    for chain in pieces(walls):
        s0, seq = 0.0, []
        for i, forward in chain:
            w = walls[i]
            L = w["image_length"]
            for d, x in w["whole"]:
                seq.append((s0 + (d if forward else L - d), x))
            w["s"] = (s0, s0 + L)
            s0 += L
        # fix round 1 (code defect): merge the same whole point given by two walls after sorting, not before
        seq.sort(key=lambda t: t[0])
        merged = []
        for s, x in seq:
            if merged and abs(merged[-1][0] - s) <= SAME and np.linalg.norm(merged[-1][1] - x) <= SAME * diag:
                continue
            merged.append((s, x))
        seq = merged
        ends.append(end_stubs(walls, chain, seq, s0))
        for (s1, x1), (s2, x2) in zip(seq, seq[1:]):
            if abs((s2 - s1) - 1.0) <= 1e-9:
                expected.append((x1, x2, chain, s1, s2))
            else:
                gaps.append((chain, s1, s2))
    V = np.array(V, float)
    tree = cKDTree(V)
    qedges = {frozenset((q[k], q[(k + 1) % 4])) for q in Q for k in range(4)}
    row = collections.Counter()
    worst = 0.0
    matched_ids, expected_ids = set(), set()
    missing = []
    for x1, x2, chain, s1, s2 in expected:
        d1, v1 = tree.query(x1)
        d2, v2 = tree.query(x2)
        worst = max(worst, d1 / diag, d2 / diag)
        ok1, ok2 = d1 <= MATCH * diag, d2 <= MATCH * diag
        row["expected"] += 1
        if ok1:
            matched_ids.add(int(v1))
        if ok2:
            matched_ids.add(int(v2))
        if not (ok1 and ok2):
            row["unmatched ends"] += 1
            missing.append((chain, s1, s2))
        elif frozenset((int(v1), int(v2))) in qedges:
            row["present"] += 1
            expected_ids.add(frozenset((int(v1), int(v2))))
        else:
            row["vertices there, no edge"] += 1
            missing.append((chain, s1, s2))
    row["missing"] = row["unmatched ends"] + row["vertices there, no edge"]
    row["gap"] = len(gaps)
    row["cross edges"] = sum(1 for e in qedges if e <= matched_ids and len(e) == 2 and e not in expected_ids)
    # line 3: classes of held length
    cls = collections.Counter()
    # class per wall: N, S first; then X or gap where a missing/gap interval of its chain overlaps it
    intervals = collections.defaultdict(list)
    for chain, s1, s2 in missing:
        for i, _ in chain:
            intervals[i].append((s1, s2, "X"))
    for chain, s1, s2 in gaps:
        for i, _ in chain:
            intervals[i].append((s1, s2, "gap"))
    for w_i, w in enumerate(walls):
        if w["class"] == "collapsed":
            c = "N"
        elif w["class"] == "off":
            c = "S"
        else:
            c = "ok"
            a, b = w.get("s", (0.0, 0.0))
            for s1, s2, kind in intervals.get(w_i, []):
                if min(b, s2) - max(a, s1) > 1e-9:
                    c = kind
                    if kind == "X":
                        break
        w["final"] = c
        cls[c] += w["length"]
    # Added after the first run (track file): at an end that is not whole, the quad edge out of the end-most
    # whole point that points most along the stub (3D cosine), and whether it is at least as long as the stub.
    piece_of = {}
    chains = pieces(walls)
    for n, chain in enumerate(chains):
        for i, _ in chain:
            for _, x in walls[i]["whole"]:
                d, v = tree.query(x)
                if d <= MATCH * diag:
                    piece_of.setdefault(int(v), set()).add(n)
    nbr = collections.defaultdict(set)
    for e in qedges:
        a, b = tuple(e)
        nbr[a].add(b)
        nbr[b].add(a)
    overshoot = []
    for e in ends:
        for x_end, x_whole, stub in e.get("stub ends", []):
            d, v = tree.query(x_whole)
            if d > MATCH * diag or np.linalg.norm(x_end - x_whole) == 0.0:
                overshoot.append((None, None))
                continue
            u = (x_end - x_whole) / np.linalg.norm(x_end - x_whole)
            best = max(nbr[int(v)], key=lambda w: float(np.dot(V[w] - V[int(v)], u)) / np.linalg.norm(V[w] - V[int(v)]))
            q = V[best] - V[int(v)]
            overshoot.append((float(np.dot(q, u) / np.linalg.norm(q)), float(np.linalg.norm(q) >= np.linalg.norm(x_end - x_whole))))
    row["stub ends"] = len(overshoot)
    row["stub end cosines and long enough"] = [(None if c is None else round(c, 4), l) for c, l in overshoot]
    row["stub ends under a quad edge (cos >= 0.99 and long enough)"] = sum(1 for c, l in overshoot if c is not None and c >= 0.99 and l)
    row["cross edges between two pieces"] = sum(1 for e in qedges if e <= matched_ids and len(e) == 2 and e not in expected_ids
                                                and all(len(piece_of.get(v, ())) for v in e)
                                                and not (piece_of[tuple(e)[0]] & piece_of[tuple(e)[1]]))
    row["open pieces"] = sum(1 for e in ends if e["open"])
    row["piece ends not whole"] = sum(e["ends not whole"] for e in ends)
    return row, worst, cls, ends


def place(walls, step, start):
    """3D place of a piece's end: the start of its first wall or the end of its last."""
    w = walls[step[0]]
    forward = step[1]
    return w["pa3"] if forward == start else w["pb3"]


def end_stubs(walls, chain, seq, total):
    """Added after the first run (track file): per piece, whether it is open, and the 3D length of H before
    its first and after its last whole point (stubs; a stub is covered by no quad edge with both ends on H)."""
    first = walls[chain[0][0]]
    last = walls[chain[-1][0]]
    v0 = first["a"] if chain[0][1] else first["b"]
    v1 = last["b"] if chain[-1][1] else last["a"]
    out = {"open": v0 != v1, "walls": len(chain), "image": total, "ends not whole": 0, "stub": 0.0}
    if not seq:
        out["stub"] = sum(walls[i]["length"] for i, _ in chain)
        out["ends not whole"] = 2 if v0 != v1 else 0
        return out
    lo, hi = seq[0][0], seq[-1][0]
    if v0 == v1:                 # a closed loop: the stretch between the last and the first whole point
        if abs((total - hi + lo) - 1.0) > 1e-9 and total - hi + lo > 1e-9:
            out["stub"] = 0.0     # not a unit apart across the start: counted as a gap only if > 0
        return out
    out["ends not whole"] = int(lo > 1e-9) + int(total - hi > 1e-9)
    out["stub ends"] = []
    if lo > 1e-9:
        out["stub ends"].append((place(walls, chain[0], True), seq[0][1], lo))
        out.setdefault("end vertices", []).append(v0)
    if total - hi > 1e-9:
        out["stub ends"].append((place(walls, chain[-1], False), seq[-1][1], total - hi))
        out.setdefault("end vertices", []).append(v1)
    for i, _ in chain:
        a, b = walls[i]["s"]
        L3, Li = walls[i]["length"], walls[i]["image_length"]
        if Li <= 0.0:
            continue
        outside = max(0.0, min(b, lo) - a) + max(0.0, b - max(a, hi))
        out["stub"] += L3 * min(1.0, outside / Li)
    return out


def second_route_n(walls, zero):
    """Line 3, class N from the numbers alone: the held wall's T-mesh edge has length zero."""
    agree = disagree = no_edge = 0
    for w in walls:
        if w["kind"] is None or w["kind"] < 0:
            no_edge += 1
            continue
        zero_by_numbers = zero.x[w["kind"]] == 0
        if zero_by_numbers == (w["class"] == "collapsed"):
            agree += 1
        else:
            disagree += 1
    return {"agree": agree, "disagree": disagree, "walls with no T-mesh edge (cuts)": no_edge}


def solve_one(name, index_, record, qex, argv):
    g, dump = E.parse(record["tgeom"]), json.loads(record["tq_dump"])
    zero = Z.options(Z.Zero(g, *Z.embeddings(g, "split"), dump), argv)
    row = {"solve": f"{name}#{index_}", "stuck": zero.run()}
    held_before = zero.held_before
    reading = None if row["stuck"] else zero.read()[0]
    if reading is None or len(reading) != sum(0 not in s for s in zero.size):
        row["skipped"] = "step Z or its reading did not end"
        return row
    maps = Z.options(Z.ZeroMaps(zero, g["unit"]), argv)
    maps.run(reading)
    points, tris = S.assemble(maps)
    index = point_index(maps)
    assert len(index) == len(points)
    V, Q = S.extract(qex, points, tris)
    if V is None:
        row["skipped"] = "X1: " + Q[:120]
        return row
    P = np.array(points, float)
    diag = float(np.linalg.norm(P.max(axis=0) - P.min(axis=0)))
    walls, not_in_slice = walls_of(zero, index, tris, points)
    r, worst, cls, ends = route_p(walls, points, V, Q, diag)
    H = sum(w["length"] for w in walls)
    row.update({k: (v if isinstance(v, list) else int(v)) for k, v in sorted(r.items())})
    row.update(quads=len(Q), held_walls=len(walls), held_walls_not_in_slice=not_in_slice,
               charts_disagree=sum(w["charts_disagree"] for w in walls), worst_match=worst, held_length=H,
               held_length_before_z=held_before,
               z_removed=int(zero.count["held walls removed"]),
               z_lost_length=zero.count["length of held walls lost with zero stretches"]
               + zero.count["length of held walls removed on the side that is not kept (R5)"],
               classes={k: cls.get(k, 0.0) / H if H else None for k in ("ok", "N", "S", "X", "gap")},
               n_second_route=second_route_n(walls, zero),
               stub_share=sum(e["stub"] for e in ends) / H if H else None,
               stub_units=[round(e[2], 6) for x in ends for e in x.get("stub ends", [])])
    # Added after the first run: what the vertex at an end that is not whole is in the T-mesh (dump's nodes)
    name_of = {v: k for k, v in index.items()}
    nodes = set(zero.node_vertex.values())
    kinds = collections.Counter()
    for e in ends:
        for v in e.get("end vertices", []):
            z = name_of[v]
            kinds["critical node" if z in zero.critical else "node, not critical" if z in nodes else "no node"] += 1
    row["ends not whole, by T-mesh vertex"] = dict(sorted(kinds.items()))
    if "--damage" in argv:
        row["damage"] = damage(walls, points, V, Q, diag, r)
    return row


def damage(walls, points, V, Q, diag, base):
    """Line 2's control: delete the quads of the first present expected edge; then those of a quad edge off H."""
    Vn = np.array(V, float)
    tree = cKDTree(Vn)
    qedge = lambda q, k: frozenset((q[k], q[(k + 1) % 4]))
    on_h = set()
    present = None
    for w in walls:
        for _, x in w["whole"]:
            d, v = tree.query(x)
            if d <= MATCH * diag:
                on_h.add(int(v))
    edges = sorted({qedge(q, k) for q in Q for k in range(4)}, key=sorted)
    for e in edges:
        if e <= on_h:
            present = e
            break
    out = {}
    for label, e in (("expected edge's quads deleted", present),
                     ("quads of an edge off H deleted", next((e for e in edges if not (e & on_h)), None))):
        if e is None:
            out[label] = None
            continue
        Q2 = [q for q in Q if not any(qedge(q, k) == e for k in range(4))]
        r, _, _, _ = route_p([dict(w) for w in walls], points, V, Q2, diag)
        out[label] = int(r["missing"] - base["missing"])
    return out


def run(argv):
    run_dir, set_name, out_path = argv[1], argv[2], argv[3]
    qex = argv[argv.index("--qex") + 1]
    only = [argv[i + 1] for i, a in enumerate(argv) if a == "--only"]
    done = set()
    if os.path.exists(out_path):
        for line in open(out_path):
            try:
                done.add(json.loads(line)["solve"])
            except ValueError:
                pass
    with open(out_path, "a") as out:
        for name, index_, record in E.records(run_dir, set_name):
            if not record.get("tq_dump") or f"{name}#{index_}" in done or (only and not any(o in name for o in only)):
                continue
            out.write(json.dumps(solve_one(name, index_, record, qex, argv)) + "\n")
            out.flush()


def summary(argv):
    rows = [json.loads(line) for line in open(argv[1])]
    done = [r for r in rows if "quads" in r]
    print(f"{len(rows)} solves; route P on {len(done)}")
    print("   solve | expected | present | missing (no vertex / no edge) | gap | cross | N agree/disagree | "
          "held length lost in Z | shares ok N S X gap | worst match")
    for r in rows:
        if "quads" not in r:
            print("   ", r["solve"], "skipped:", r.get("skipped"))
            continue
        c = r["classes"]
        print("   ", r["solve"], "|", r.get("expected", 0), "|", r.get("present", 0), "|",
              f"{r.get('missing', 0)} ({r.get('unmatched ends', 0)} / {r.get('vertices there, no edge', 0)})", "|",
              r.get("gap", 0), "|", r.get("cross edges", 0), "|",
              f"{r['n_second_route']['agree']}/{r['n_second_route']['disagree']}", "|",
              f"{r['z_lost_length'] / r['held_length_before_z']:.4f}" if r["held_length_before_z"] else "-", "|",
              " ".join("-" if c[k] is None else f"{c[k]:.4f}" for k in ("ok", "N", "S", "X", "gap")), "|", f"{r['worst_match']:.1e}",
              "| damage", r.get("damage"))


if __name__ == "__main__":
    {"run": run, "summary": summary}[sys.argv[1]](sys.argv[1:])
