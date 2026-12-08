#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Quadami contributors
"""Review of track lines-followed (f2a51df8): an independent 3D route.

    route3d.py run RUN_DIR SET OUT.jsonl --qex PATH/qex_map
    route3d.py summary OUT.jsonl

Not route P: no whole points, no step-Z walls, no map. H is taken *before* the T-mesh: every flagged mesh edge
of the traced record (`G`, border + hard edges with a constraint), as 3D segments of the input triangle mesh.
Also, for the stage before that, the mesh edges whose normal angle is >= 89.9 deg (the product's sharp rule at
the default 90) or that are borders, and which of them are not flagged.
On the extractor's quad mesh (made by the same pipeline as lines_followed.py: Z, maps, slice, qex_map):
1. quad vertices on H: 3D distance to H's segments <= ON x diag; each gets its arc length along its piece of H
   (H split at vertices of H-degree != 2);
2. along each piece, consecutive quad vertices: *covered* if they share a quad edge, else *uncovered (inside)*;
   before the first / after the last on an open piece: *end stub*; a piece with no quad vertex: *whole piece lost*;
3. for each covered pair, the largest distance of H between them from the quad edge's chord (x chord length);
4. near-misses: quad vertices with ON x diag < distance <= 1e-3 x diag (a loop running next to H, not on it).
The only code shared with the tool under review is the pipeline that makes the quads (the thing reviewed).
"""
import collections
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", ".."))
import tmesh_embed as E  # noqa: E402
import tmesh_slice as S  # noqa: E402
import tmesh_zero as Z  # noqa: E402

ON = 1e-9


def quads_of(record, qex, argv):
    g, dump = E.parse(record["tgeom"]), json.loads(record["tq_dump"])
    zero = Z.options(Z.Zero(g, *Z.embeddings(g, "split"), dump), argv)
    if zero.run():
        return g, None, None, "stuck"
    reading = zero.read()[0]
    if reading is None or len(reading) != sum(0 not in s for s in zero.size):
        return g, None, None, "no reading"
    maps = Z.options(Z.ZeroMaps(zero, g["unit"]), argv)
    maps.run(reading)
    points, tris = S.assemble(maps)
    V, Q = S.extract(qex, points, tris)
    if V is None:
        return g, None, None, "X1"
    return g, np.array(V, float), Q, None


def flagged_edges(g):
    faces = g["faces"]
    out = set()
    for c, _, _ in g["flagged"]:
        f, k = divmod(c, 3)
        out.add(frozenset((faces[f][k], faces[f][(k + 1) % 3])))
    return out


def sharp_edges(g, degrees=90.0, tol=0.1):
    P = np.array(g["pos"], float)
    faces = g["faces"]
    side = collections.defaultdict(list)
    for f, t in enumerate(faces):
        for k in range(3):
            side[frozenset((t[k], t[(k + 1) % 3]))].append(f)
    n = []
    for t in faces:
        v = np.cross(P[t[1]] - P[t[0]], P[t[2]] - P[t[0]])
        L = np.linalg.norm(v)
        n.append(v / L if L > 0 else v)
    border, sharp, angle = set(), set(), {}
    for e, fs in side.items():
        if len(fs) == 1:
            border.add(e)
        elif len(fs) == 2:
            a = float(np.degrees(np.arccos(np.clip(np.dot(n[fs[0]], n[fs[1]]), -1, 1))))
            angle[e] = a
            if a >= degrees - tol:
                sharp.add(e)
    return border, sharp, angle


def pieces(edges):
    at = collections.defaultdict(list)
    E_ = sorted(tuple(sorted(e)) for e in edges)
    for i, (a, b) in enumerate(E_):
        at[a].append(i)
        at[b].append(i)
    used, out = set(), []

    def follow(v, i):
        verts = [v]
        while i not in used:
            used.add(i)
            a, b = E_[i]
            v = b if a == v else a
            verts.append(v)
            if len(at[v]) != 2:
                break
            i = at[v][0] if at[v][1] == i else at[v][1]
        return verts

    for v in sorted(at):
        if len(at[v]) != 2:
            for i in at[v]:
                if i not in used:
                    out.append(follow(v, i))
    for i in range(len(E_)):
        if i not in used:
            out.append(follow(E_[i][0], i))
    return out, at


def seg_dist(X, A, B):
    """Distance from points X (n,3) to segment AB, and the parameter t in [0,1]."""
    d = B - A
    L2 = float(np.dot(d, d))
    t = np.clip(((X - A) @ d) / L2, 0.0, 1.0) if L2 > 0 else np.zeros(len(X))
    return np.linalg.norm(X - (A + t[:, None] * d), axis=1), t


def solve(name, idx, record, qex, argv):
    g, V, Q, why = quads_of(record, qex, argv)
    row = {"solve": f"{name}#{idx}"}
    P = np.array(g["pos"], float)
    diag = float(np.linalg.norm(P.max(0) - P.min(0)))
    H = flagged_edges(g)
    border, sharp, angle = sharp_edges(g)
    row["flagged"] = len(H)
    row["sharp or border"] = len(sharp | border)
    row["sharp or border not flagged"] = len((sharp | border) - H)
    row["flagged, neither sharp nor border"] = len(H - sharp - border)
    row["largest normal angle not flagged"] = max((a for e, a in angle.items() if e not in H), default=0.0)
    row["smallest normal angle flagged"] = min((a for e, a in angle.items() if e in H), default=None)
    if why:
        row["skipped"] = why
        return row
    qcount = collections.Counter(frozenset((q[k], q[(k + 1) % 4])) for q in Q for k in range(4))
    qedges = set(qcount)
    on_border = {e for e in H if e in border}
    chains, at = pieces(H)
    total_len = 0.0
    tally = collections.Counter()
    near = set()
    worst_chord = 0.0
    lost_pieces, inside, stubs = [], [], []
    open_ends_no_vertex = collections.Counter()
    for chain in chains:
        Ppts = P[chain]
        seglen = np.linalg.norm(Ppts[1:] - Ppts[:-1], axis=1)
        s0 = np.concatenate([[0.0], np.cumsum(seglen)])
        L = float(s0[-1])
        total_len += L
        closed = chain[0] == chain[-1]
        # quad vertices on this piece
        on = {}
        lo_box, hi_box = Ppts.min(0) - 1e-3 * diag, Ppts.max(0) + 1e-3 * diag
        cand = np.where(np.all((V >= lo_box) & (V <= hi_box), axis=1))[0]
        best = np.full(len(cand), np.inf)
        best_s = np.zeros(len(cand))
        for k in range(len(chain) - 1):
            d, t = seg_dist(V[cand], Ppts[k], Ppts[k + 1])
            better = d < best
            best[better] = d[better]
            best_s[better] = s0[k] + t[better] * seglen[k]
        for j, v in enumerate(cand):
            if best[j] <= ON * diag:
                on[int(v)] = float(best_s[j])
            elif best[j] <= 1e-3 * diag:
                near.add(int(v))
        seq = sorted(on.items(), key=lambda kv: (kv[1], kv[0]))
        if closed and seq and seq[-1][1] >= L - 1e-12 * max(L, 1) and seq[0][1] <= 1e-12 * max(L, 1) and len(seq) > 1:
            seq = seq[:-1] if seq[-1][0] == seq[0][0] else seq
        if not seq:
            lost_pieces.append((chain[0], chain[-1], L))
            tally["lost whole piece"] += L
            continue
        pairs = list(zip(seq, seq[1:]))
        if closed:
            pairs.append((seq[-1], (seq[0][0], seq[0][1] + L)))
        for (v1, s1), (v2, s2) in pairs:
            if v1 == v2:
                continue
            if frozenset((v1, v2)) in qedges:
                tally["covered"] += s2 - s1
                tally["covered edges held by != 2 quads"] += int(qcount[frozenset((v1, v2))] != 2)
                tally["covered edges"] += 1
                # chord deviation: H between s1 and s2 against the segment V[v1] V[v2]
                ks = [k for k in range(len(chain)) if s1 < (s0[k] if s0[k] >= s1 or not closed else s0[k] + L) < s2]
                pts = [P[chain[k]] for k in ks]
                if pts:
                    d, _ = seg_dist(np.array(pts), V[v1], V[v2])
                    worst_chord = max(worst_chord, float(d.max() / np.linalg.norm(V[v2] - V[v1])))
            else:
                tally["uncovered inside"] += s2 - s1
                inside.append((v1, v2, s2 - s1, L))
        if not closed:
            a, b = seq[0][1], L - seq[-1][1]
            for s, end, vlast in ((a, chain[0], seq[0][0]), (b, chain[-1], seq[-1][0])):
                if s > 1e-12 * max(L, 1):
                    tally["end stub"] += s
                    # does a quad edge out of the end-most quad vertex on H run over the stub's end point?
                    # distance of H's end point from that edge's segment, x the edge's length (smallest over edges)
                    nb = [w for e in qedges if vlast in e for w in e if w != vlast]
                    under = min(float(seg_dist(P[end][None, :], V[vlast], V[w])[0][0] / np.linalg.norm(V[w] - V[vlast]))
                                for w in nb)
                    stubs.append({"end vertex H-degree": len(at[end]), "length": s, "piece length": L, "under": under})
    if total_len == 0.0:
        row.update(quads=len(Q), H_length=0.0, shares={"covered": None}, uncovered_inside_pairs=0)
        return row
    row["covered quad edges"] = int(tally["covered edges"])
    row["covered quad edges held by != 2 quads"] = int(tally["covered edges held by != 2 quads"])
    row["H edges that are input borders"] = len(on_border)
    row.update(quads=len(Q), H_length=total_len, pieces=len(chains),
               shares={k: tally[k] / total_len for k in ("covered", "uncovered inside", "end stub", "lost whole piece")},
               lost_pieces=len(lost_pieces), uncovered_inside_pairs=len(inside),
               stubs=len(stubs), stub_end_degrees=dict(collections.Counter(s["end vertex H-degree"] for s in stubs)),
               stub_end_off_nearest_quad_edge=[round(x["under"], 4) for x in stubs],
               stub_lengths_x_diag=sorted(round(s["length"] / diag, 6) for s in stubs),
               worst_chord_deviation=worst_chord, near_miss_vertices=len(near),
               inside_lengths_x_diag=sorted(round(x[2] / diag, 6) for x in inside),
               lost_piece_lengths_x_diag=sorted(round(x[2] / diag, 6) for x in lost_pieces))
    # every H junction (degree >= 3) and every corner of H must be a quad vertex: is it?
    junctions = [v for v, es in at.items() if len(es) >= 3]
    Vt = V
    row["H junctions"] = len(junctions)
    row["H junctions without a quad vertex"] = sum(1 for v in junctions if np.min(np.linalg.norm(Vt - P[v], axis=1)) > ON * diag)
    return row


def run(argv):
    run_dir, set_name, out_path = argv[1], argv[2], argv[3]
    qex = argv[argv.index("--qex") + 1]
    with open(out_path, "w") as out:
        for name, idx, record in E.records(run_dir, set_name):
            if not record.get("tq_dump"):
                continue
            out.write(json.dumps(solve(name, idx, record, qex, argv)) + "\n")
            out.flush()


def summary(argv):
    for line in open(argv[1]):
        r = json.loads(line)
        print(json.dumps(r))


if __name__ == "__main__":
    {"run": run, "summary": summary}[sys.argv[1]](sys.argv[1:])
