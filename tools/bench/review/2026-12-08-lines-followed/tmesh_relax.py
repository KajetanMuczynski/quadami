#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Quadami contributors
"""Squaring the extractor's quads on the surface, a move that makes a quad bad refused (research, TODO 5.7).

Track quad-relax-guard: docs/research/tracks/quad-relax-guard.md holds the rule, its lines and its arms (written
before this code). Runs after the slice's step X (tmesh_slice.py), on its quad mesh; nothing of the slice changes.

    tmesh_relax.py run RUN_DIR SET OUT.jsonl --qex PATH_TO_qex_map [--arm guarded|unguarded] [--keep DIR] [--only NAME]
    tmesh_relax.py summary OUT.jsonl

One JSON line per solve (solves already in the file are skipped). Single thread, fixed order: the output depends
on nothing but the input.
"""
import collections
import hashlib
import json
import math
import os
import sys
import time

import numpy as np

import tmesh_embed as E
import tmesh_slice as S
import tmesh_zero as Z

HELD_DISTANCE = 1e-9        # x bounding-box diagonal: a quad vertex this close to H is held (line 2)
ON_SURFACE = 1e-9           # x bounding-box diagonal (line 3)
COVER = 1e-6                # relative (line 2)
SWEEPS, STILL, STEPS = 50, 1e-7, (1.0, 0.5, 0.25, 0.125)
DEGENERATE = 1e-12          # as metrics.folded_mask
SQUARE = (complex(-0.5, -0.5), complex(0.5, -0.5), complex(0.5, 0.5), complex(-0.5, 0.5))


def named_points(maps):
    """The slice's point index of every vertex name, in tmesh_slice.assemble's order."""
    index = {}
    for cell, uv, local, _, vertex_of, place3, _, _ in maps.out:
        for t in local:
            for key in t:
                name = vertex_of[key] if vertex_of[key] is not None else ("cut by P4", cell, key)
                if name not in index:
                    index[name] = len(index)
    return index


def held_segments(zero, index, faces):
    """H (step 1): held walls of step Z and border edges of the slice mesh, as sorted point-index pairs."""
    held, missing = set(), 0
    for e, (_, is_held) in zero.wall.items():
        if is_held:
            a, b = sorted(e)
            if a in index and b in index:
                held.add(tuple(sorted((index[a], index[b]))))
            else:
                missing += 1
    directed = set()
    for f in faces:
        for k in range(3):
            directed.add((f[k], f[(k + 1) % 3]))
    held.update(tuple(sorted(e)) for e in directed if (e[1], e[0]) not in directed)
    return sorted(held), missing


def segment_distance(P, A, B):
    """Distance from each point of P to the nearest segment (A[j], B[j])."""
    best = np.full(len(P), np.inf)
    if not len(A):
        return best
    D = B - A
    dd = np.maximum(np.einsum("ij,ij->i", D, D), 1e-300)
    for start in range(0, len(P), 256):
        p = P[start:start + 256, None, :]
        t = np.clip(np.einsum("pij,ij->pi", p - A[None], D) / dd, 0.0, 1.0)
        near = A[None] + t[..., None] * D[None]
        best[start:start + 256] = np.sqrt(np.min(np.sum((p - near) ** 2, axis=2), axis=1))
    return best


def sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def add(a, b, s=1.0):
    return (a[0] + s * b[0], a[1] + s * b[1], a[2] + s * b[2])


def dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def closest_on_triangle(p, a, b, c):
    """Closest point to p on triangle abc (Ericson, Real-Time Collision Detection, 5.1.5)."""
    ab, ac, ap = sub(b, a), sub(c, a), sub(p, a)
    d1, d2 = dot(ab, ap), dot(ac, ap)
    if d1 <= 0 and d2 <= 0:
        return a
    bp = sub(p, b)
    d3, d4 = dot(ab, bp), dot(ac, bp)
    if d3 >= 0 and d4 <= d3:
        return b
    vc = d1 * d4 - d3 * d2
    if vc <= 0 and d1 >= 0 and d3 <= 0:
        return add(a, ab, d1 / (d1 - d3))
    cp = sub(p, c)
    d5, d6 = dot(ab, cp), dot(ac, cp)
    if d6 >= 0 and d5 <= d6:
        return c
    vb = d5 * d2 - d1 * d6
    if vb <= 0 and d2 >= 0 and d6 <= 0:
        return add(a, ac, d2 / (d2 - d6))
    va = d3 * d6 - d5 * d4
    if va <= 0 and (d4 - d3) >= 0 and (d5 - d6) >= 0:
        return add(b, sub(c, b), (d4 - d3) / ((d4 - d3) + (d5 - d6)))
    denom = 1.0 / (va + vb + vc)
    return add(add(a, ab, vb * denom), ac, vc * denom)


class Surface:
    """The slice's triangle mesh, with walks that never cross an edge of H (step 2)."""

    def __init__(self, points, faces, held):
        self.P, self.F = np.array(points, float), np.array(faces, np.int64)
        self.corners = [tuple(tuple(self.P[v].tolist()) for v in f) for f in faces]
        H = set(held)
        by_edge = collections.defaultdict(list)
        for t, f in enumerate(faces):
            for k in range(3):
                by_edge[tuple(sorted((f[k], f[(k + 1) % 3])))].append(t)
        self.across = [[] for _ in faces]
        for e in sorted(by_edge):
            ts = by_edge[e]
            if e in H or len(ts) != 2:
                continue
            self.across[ts[0]].append(ts[1])
            self.across[ts[1]].append(ts[0])
        n = np.cross(self.P[self.F[:, 1]] - self.P[self.F[:, 0]], self.P[self.F[:, 2]] - self.P[self.F[:, 0]])
        self.normal = n / np.maximum(np.linalg.norm(n, axis=1), 1e-300)[:, None]
        self.unit = [tuple(x) for x in self.normal.tolist()]

    def closest(self, p, t):
        q = closest_on_triangle(p, *self.corners[t])
        d = sub(p, q)
        return q, dot(d, d)

    def project(self, p, host):
        q, d = self.closest(p, host)
        for _ in range(10000):
            best = None
            for t in self.across[host]:
                qt, dt = self.closest(p, t)
                if dt < d and (best is None or dt < best[2] or (dt == best[2] and t < best[0])):
                    best = (t, qt, dt)
            if best is None:
                return q, host
            host, q, d = best
        return q, host


def area_vector(p):
    n = (0.0, 0.0, 0.0)
    for k in range(4):
        n = add(n, cross(p[k], p[(k + 1) % 4]))
    return n


def quad_bad(p, ids, n):
    """Step 5: degenerate, folded or facing against n."""
    if len(set(ids)) != len(ids):
        return True
    N = area_vector(p)
    longest = max(dot(sub(p[(k + 1) % 4], p[k]), sub(p[(k + 1) % 4], p[k])) for k in range(4))
    if 0.5 * math.sqrt(dot(N, N)) <= DEGENERATE * longest:
        return True
    for k in range(4):
        if dot(cross(sub(p[(k + 1) % 4], p[k]), sub(p[(k + 3) % 4], p[k])), N) <= 0:
            return True
    return dot(N, n) < 0


def square_targets(p):
    """Step 3: the best rotated and scaled square in the quad's plane, its corners, and the quad's energy."""
    N = area_vector(p)
    length = math.sqrt(dot(N, N))
    mean = tuple(0.25 * (p[0][i] + p[1][i] + p[2][i] + p[3][i]) for i in range(3))
    if length == 0.0:
        return list(p), 0.0
    N = (N[0] / length, N[1] / length, N[2] / length)
    d = sub(p[1], p[0])
    e1 = add(d, N, -dot(d, N))
    l1 = math.sqrt(dot(e1, e1))
    if l1 == 0.0:
        return list(p), 0.0
    e1 = (e1[0] / l1, e1[1] / l1, e1[2] / l1)
    e2 = cross(N, e1)
    c = 0j
    for w, x in zip(SQUARE, p):
        r = sub(x, mean)
        c += w.conjugate() * complex(dot(r, e1), dot(r, e2))
    c /= 2.0                                     # sum |w|^2 over the unit square's corners: 4 x 0.5
    t, energy = [], 0.0
    for w, x in zip(SQUARE, p):
        cw = c * w
        y = add(add(mean, e1, cw.real), e2, cw.imag)
        t.append(y)
        r = sub(x, y)
        energy += dot(r, r)
    return t, energy


def relax(V, Q, surface, held, guarded):
    """Steps 4 to 6. Returns the moved places, the number of sweeps and per-vertex counts."""
    V = [tuple(x) for x in np.array(V, float).tolist()]
    quads = [list(q) for q in Q]
    of_vertex = [[] for _ in range(len(V))]
    for i, q in enumerate(quads):
        for k, v in enumerate(q):
            of_vertex[v].append((i, k))
    free = [v for v in range(len(V)) if not held[v] and of_vertex[v]]
    host = {}
    if free:
        import igl
        _, tri, _ = igl.point_mesh_squared_distance(np.array([V[v] for v in free]), surface.P, surface.F)
        host = {v: int(t) for v, t in zip(free, tri)}

    def corners(i):
        return [V[v] for v in quads[i]]

    def normal(i):
        n = (0.0, 0.0, 0.0)
        for v in quads[i]:
            if v in host:
                n = add(n, surface.unit[host[v]])
        return n

    bad = [quad_bad(corners(i), q, normal(i)) for i, q in enumerate(quads)]
    lengths = [math.sqrt(dot(sub(V[q[(k + 1) % 4]], V[q[k]]), sub(V[q[(k + 1) % 4]], V[q[k]]))) for q in quads for k in range(4)]
    scale = sum(lengths) / len(lengths) if lengths else 1.0
    count, sweeps = collections.Counter(), 0
    for sweeps in range(1, SWEEPS + 1):
        largest = 0.0
        for v in free:
            target, energy0 = (0.0, 0.0, 0.0), 0.0
            for i, k in of_vertex[v]:
                t, e = square_targets(corners(i))
                target = add(target, t[k])
                energy0 += e
            m = 1.0 / len(of_vertex[v])
            old, old_host = V[v], host[v]
            step = sub((target[0] * m, target[1] * m, target[2] * m), old)
            taken = False
            for s in (STEPS if guarded else STEPS[:1]):
                q, h = surface.project(add(old, step, s), old_host)
                V[v], host[v] = q, h
                states = [quad_bad(corners(i), quads[i], normal(i)) for i, _ in of_vertex[v]]
                if guarded:
                    if any(b and not bad[i] for b, (i, _) in zip(states, of_vertex[v])):
                        continue
                    if sum(square_targets(corners(i))[1] for i, _ in of_vertex[v]) > energy0:
                        continue
                for b, (i, _) in zip(states, of_vertex[v]):
                    bad[i] = b
                taken = True
                break
            if not taken:
                V[v], host[v] = old, old_host
                count["moves refused"] += 1
            else:
                d = sub(V[v], old)
                largest = max(largest, math.sqrt(dot(d, d)))
        if largest <= STILL * scale:
            break
    return np.array(V, float), sweeps, count


def cover(V, Q, A, B, tol):
    """Line 2's second route: length of quad edges along H (both ends and midpoint within tol of H)."""
    edges = sorted({tuple(sorted((q[k], q[(k + 1) % 4]))) for q in Q for k in range(4)})
    if not edges or not len(A):
        return 0.0
    E2 = np.array(edges)
    ends = segment_distance(np.concatenate([V[E2[:, 0]], V[E2[:, 1]], 0.5 * (V[E2[:, 0]] + V[E2[:, 1]])]), A, B)
    m = len(E2)
    along = (ends[:m] <= tol) & (ends[m:2 * m] <= tol) & (ends[2 * m:] <= tol)
    return float(np.sum(np.linalg.norm(V[E2[along, 0]] - V[E2[along, 1]], axis=1)))


def cover_along(V, Q, H, P, held, tol):
    """Line 2b (added after the first run, see the track file): for every quad edge with both ends held, the
    length along H between its two ends (shortest path in the graph of H); summed. Equals the length of H when
    every held line is followed by quad edges end to end and no quad edge cuts from one line to another."""
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import dijkstra
    if not H:
        return 0.0
    nodes = sorted({v for e in H for v in e})
    at = {v: i for i, v in enumerate(nodes)}
    A, B = P[[a for a, _ in H]], P[[b for _, b in H]]
    L = np.linalg.norm(B - A, axis=1)
    graph = coo_matrix((L, ([at[a] for a, _ in H], [at[b] for _, b in H])), shape=(len(nodes), len(nodes)))

    def locate(x):
        D = B - A
        t = np.clip(np.einsum("ij,ij->i", x - A, D) / np.maximum(np.einsum("ij,ij->i", D, D), 1e-300), 0.0, 1.0)
        j = int(np.argmin(np.sum((A + t[:, None] * D - x) ** 2, axis=1)))
        return j, float(t[j])

    edges = sorted({tuple(sorted((q[k], q[(k + 1) % 4]))) for q in Q for k in range(4)})
    edges = [e for e in edges if held[e[0]] and held[e[1]]]
    where = {v: locate(V[v]) for v in sorted({v for e in edges for v in e})}
    sources = sorted({at[H[j][0]] for j, _ in where.values()} | {at[H[j][1]] for j, _ in where.values()})
    dist = dijkstra(graph, directed=False, indices=sources)
    row = {s: i for i, s in enumerate(sources)}
    total = 0.0
    for a, b in edges:
        (ja, ta), (jb, tb) = where[a], where[b]
        if ja == jb:
            total += abs(ta - tb) * L[ja]
            continue
        ends_a = ((at[H[ja][0]], ta * L[ja]), (at[H[ja][1]], (1 - ta) * L[ja]))
        ends_b = ((at[H[jb][0]], tb * L[jb]), (at[H[jb][1]], (1 - tb) * L[jb]))
        total += min(da + dist[row[na], nb] + db for na, da in ends_a for nb, db in ends_b)
    return float(total)


def measures(V, Q, surface):
    """Line 5, by code other than the step's: folded (metrics), facing (igl nearest input triangle), quality."""
    import igl
    import metrics
    V = np.array(V, float)
    folded, _ = metrics.folded_mask(V, [list(q) for q in Q])
    Qa = np.array(Q, np.int64)
    P = V[Qa]
    N = sum(np.cross(P[:, k], P[:, (k + 1) % 4]) for k in range(4))
    _, tri, _ = igl.point_mesh_squared_distance(P.mean(axis=1), surface.P, surface.F)
    facing = np.einsum("ij,ij->i", N, surface.normal[tri]) < 0
    Nh = N / np.maximum(np.linalg.norm(N, axis=1), 1e-300)[:, None]
    jac, ratio = np.full(len(Q), np.inf), None
    lengths = []
    for k in range(4):
        e1, e2 = P[:, (k + 1) % 4] - P[:, k], P[:, (k + 3) % 4] - P[:, k]
        l1, l2 = np.linalg.norm(e1, axis=1), np.linalg.norm(e2, axis=1)
        jac = np.minimum(jac, np.einsum("ij,ij->i", np.cross(e1, e2), Nh) / np.maximum(l1 * l2, 1e-300))
        lengths.append(l1)
    L = np.array(lengths)
    ratio = L.min(axis=0) / np.maximum(L.max(axis=0), 1e-300)
    return {"folded": int(folded.sum()), "folded_mask": folded, "facing": int(facing.sum()),
            "jacobian_median": float(np.median(jac)), "jacobian_p5": float(np.percentile(jac, 5)),
            "edge_ratio_median": float(np.median(ratio))}


def solve_one(name, index_, record, qex, arm, keep, argv):
    g, dump = E.parse(record["tgeom"]), json.loads(record["tq_dump"])
    zero = Z.options(Z.Zero(g, *Z.embeddings(g, "split"), dump), argv)
    row = {"solve": f"{name}#{index_}", "arm": arm, "stuck": zero.run()}
    reading = None if row["stuck"] else zero.read()[0]
    if reading is None or len(reading) != sum(0 not in s for s in zero.size):
        row["skipped"] = "step Z or its reading did not end"
        return row
    maps = Z.options(Z.ZeroMaps(zero, g["unit"]), argv)
    maps.run(reading)
    points, tris = S.assemble(maps)
    faces = [t[0] for t in tris]
    index = named_points(maps)
    assert len(index) == len(points)
    V, Q = S.extract(qex, points, tris)
    if V is None:
        row["skipped"] = "X1: " + Q[:120]
        return row
    if any(len(q) != 4 for q in Q):
        row["skipped"] = "X1: faces that are not quads"
        return row
    H, missing = held_segments(zero, index, faces)
    surface = Surface(points, faces, H)
    diag = float(np.linalg.norm(surface.P.max(axis=0) - surface.P.min(axis=0)))
    A, B = surface.P[[a for a, _ in H]], surface.P[[b for _, b in H]]
    V0 = np.array(V, float)
    held = segment_distance(V0, A, B) <= HELD_DISTANCE * diag if H else np.zeros(len(V0), bool)
    length_H = float(np.sum(np.linalg.norm(B - A, axis=1)))
    before = measures(V0, Q, surface)
    start = time.time()
    V1, sweeps, count = relax(V0, Q, surface, held, arm == "guarded")
    seconds = time.time() - start
    after = measures(V1, Q, surface)
    import igl
    dist = np.sqrt(igl.point_mesh_squared_distance(V1, surface.P, surface.F)[0])
    cover0, cover1 = cover(V0, Q, A, B, HELD_DISTANCE * diag), cover(V1, Q, A, B, HELD_DISTANCE * diag)
    along0 = cover_along(V0, Q, H, surface.P, held, HELD_DISTANCE * diag)
    along1 = cover_along(V1, Q, H, surface.P, held, HELD_DISTANCE * diag)
    row["line2b"] = {"cover along H before differs from H": int(abs(along0 - length_H) > COVER * length_H),
                     "cover along H after differs from H": int(abs(along1 - length_H) > COVER * length_H)}
    row["cover_along"] = [round(along0 / length_H, 9) if length_H else None, round(along1 / length_H, 9) if length_H else None]
    row.update(quads=len(Q), vertices=len(V0), held=int(held.sum()), held_walls_not_in_slice=missing, sweeps=sweeps,
               seconds=round(seconds, 2), moves_refused=count["moves refused"],
               sha=hashlib.sha256(V1.tobytes()).hexdigest()[:16])
    row["line1"] = {"quads folded or degenerate after that were not folded before":
                    int(np.sum(~before["folded_mask"] & (after["folded_mask"] | degenerate(V1, Q)))),
                    "more folded after than before": int(after["folded"] > before["folded"])}
    row["line2"] = {"held vertices moved": int(np.sum(np.any(V1[held] != V0[held], axis=1))),
                    "cover before differs from H": int(abs(cover0 - length_H) > COVER * length_H),
                    "cover after differs from H": int(abs(cover1 - length_H) > COVER * length_H)}
    row["line3"] = {"vertices off the surface": int(np.sum(dist > ON_SURFACE * diag))}
    for key in ("folded", "facing", "jacobian_median", "jacobian_p5", "edge_ratio_median"):
        row[key] = [before[key], after[key]]
    row["cover"] = [round(cover0 / length_H, 9) if length_H else None, round(cover1 / length_H, 9) if length_H else None]
    if keep:
        with open(os.path.join(keep, f"{name.replace('/', '_')}_{index_}_{arm}.obj"), "w") as out:
            out.write("".join(f"v {p[0]!r} {p[1]!r} {p[2]!r}\n" for p in V1.tolist()))
            out.write("".join("f " + " ".join(str(v + 1) for v in q) + "\n" for q in Q))
    return row


def degenerate(V, Q):
    out = np.zeros(len(Q), bool)
    for i, q in enumerate(Q):
        p = [tuple(x) for x in V[list(q)].tolist()]
        N = area_vector(p)
        longest = max(dot(sub(p[(k + 1) % 4], p[k]), sub(p[(k + 1) % 4], p[k])) for k in range(4))
        out[i] = len(set(q)) != 4 or 0.5 * math.sqrt(dot(N, N)) <= DEGENERATE * longest
    return out


def run(argv):
    run_dir, set_name, out_path = argv[1], argv[2], argv[3]
    qex = argv[argv.index("--qex") + 1]
    arm = argv[argv.index("--arm") + 1] if "--arm" in argv else "guarded"
    assert arm in ("guarded", "unguarded")
    keep = argv[argv.index("--keep") + 1] if "--keep" in argv else None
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
            out.write(json.dumps(solve_one(name, index_, record, qex, arm, keep, argv)) + "\n")
            out.flush()


def summary(argv):
    rows = [json.loads(line) for line in open(argv[1])]
    done = [r for r in rows if "quads" in r]
    arms = sorted({r["arm"] for r in rows})
    print(f"{len(rows)} solves, arm {arms}; relaxed {len(done)}; not relaxed {len(rows) - len(done)}")
    for line in ("line1", "line2", "line2b", "line3"):
        total = collections.Counter()
        for r in done:
            total.update({k: v for k, v in r[line].items() if v})
        print(f"  {line} holds on {sum(1 for r in done if not any(r[line].values()))} of {len(done)}", dict(total))
    for key in ("folded", "facing"):
        print(f"  {key} quads: before {sum(r[key][0] for r in done)}, after {sum(r[key][1] for r in done)}"
              f" (solves with any: {sum(1 for r in done if r[key][0])} -> {sum(1 for r in done if r[key][1])})")
    print(f"  quads {sum(r['quads'] for r in done)}, held vertices {sum(r['held'] for r in done)}, "
          f"held walls not in the slice {sum(r['held_walls_not_in_slice'] for r in done)}, time {sum(r['seconds'] for r in done):.1f} s")
    print("   solve | quads | folded | facing | scaled Jacobian median | p5 | edge ratio median | sweeps | refused | sha")
    for r in rows:
        if "quads" not in r:
            print("   ", r["solve"], "not relaxed:", r.get("skipped"))
            continue
        f = lambda k: f"{r[k][0]:.3f} -> {r[k][1]:.3f}"
        print("   ", r["solve"], "|", r["quads"], "|", f"{r['folded'][0]} -> {r['folded'][1]}", "|",
              f"{r['facing'][0]} -> {r['facing'][1]}", "|", f("jacobian_median"), "|", f("jacobian_p5"), "|",
              f("edge_ratio_median"), "|", r["sweeps"], "|", r["moves_refused"], "|", r["sha"])


if __name__ == "__main__":
    {"run": run, "summary": summary}[sys.argv[1]](sys.argv[1:])
