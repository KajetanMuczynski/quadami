#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Quadami contributors
"""Review of the numbers-are-a-mesh condition: every small quad map, against an index-storage model.

    enumerate_maps.py [--closed F] [--open F] [--nonorientable F] [--sample F N SEED]

Independent of numbers_mesh.py (no shared code). A quad map is F quads with sides 4q+k; a gluing pairs
sides (an involution, fixed points = border sides) and, for non-orientable maps, says per pair whether the
two sides run opposite ways (orientable gluing) or the same way. Vertices are corner orbits (union-find).
For each connected map it compares
  C  = the claimed condition: edge graph simple (no loop, no two edges on one pair of points) and not a
       pillow (definition numbers-are-a-mesh-1 (b) and (c)), and separately C' = C and F > 2 (the session
       note's wording);
  H  = what a reader that stores faces by vertex indices gets back unchanged (OBJ / from_pydata model):
       4 different corners per quad, no directed side twice, the same edge count, no two quads on the same
       vertex set (Blender's validate drops those), and every vertex link one cycle or one path.
It prints every map where C and H disagree (smallest first), and, for closed orientable maps, the inner
valence defect on each side of every separating closed path of length 1 or 2 (curvature bound check).
"""
import itertools
import random
import sys
from collections import Counter, defaultdict


def gluings(n, allow_fixed):
    """All involutions on range(n) (as pair lists + fixed list)."""
    def rec(rest):
        if not rest:
            yield [], []
            return
        a, tail = rest[0], rest[1:]
        if allow_fixed:
            for p, f in rec(tail):
                yield p, f + [a]
        for i, b in enumerate(tail):
            for p, f in rec(tail[:i] + tail[i + 1:]):
                yield [(a, b)] + p, f
    yield from rec(list(range(n)))


class UF:
    def __init__(self, n):
        self.p = list(range(n))

    def f(self, a):
        while self.p[a] != a:
            self.p[a] = self.p[self.p[a]]
            a = self.p[a]
        return a

    def u(self, a, b):
        self.p[self.f(a)] = self.f(b)


def analyse(F, pairs, fixed, twists=None):
    nd = 4 * F
    start = lambda d: d  # noqa: E731  corner at the start of side d is corner d
    end = lambda d: 4 * (d // 4) + (d % 4 + 1) % 4  # noqa: E731
    uf = UF(nd)
    conn = UF(F)
    for i, (a, b) in enumerate(pairs):
        conn.u(a // 4, b // 4)
        if twists and twists[i]:
            uf.u(start(a), start(b))
            uf.u(end(a), end(b))
        else:
            uf.u(start(a), end(b))
            uf.u(end(a), start(b))
    if len({conn.f(q) for q in range(F)}) != 1:
        return None
    vid = {}
    vert = [vid.setdefault(uf.f(d), len(vid)) for d in range(nd)]
    V, E = len(vid), len(pairs) + len(fixed)
    orientable = True
    if twists:
        # 2-colour faces: an orientable gluing joins same colours, a twisted one opposite colours
        col = {0: 0}
        adj = defaultdict(list)
        for (a, b), t in zip(pairs, twists):
            adj[a // 4].append((b // 4, t))
            adj[b // 4].append((a // 4, t))
        stack = [0]
        while stack:
            q = stack.pop()
            for r, t in adj[q]:
                c = col[q] ^ t
                if r in col:
                    orientable &= col[r] == c
                else:
                    col[r] = c
                    stack.append(r)
    # edge graph
    edge_ends = [frozenset((vert[a], vert[end(a)])) if not (twists and twists[i]) else frozenset((vert[a], vert[end(a)]))
                 for i, (a, b) in enumerate(pairs)] + [frozenset((vert[a], vert[end(a)])) for a in fixed]
    loops = sum(len(e) == 1 for e in edge_ends)
    multi = sum(n - 1 for e, n in Counter(edge_ends).items() if len(e) == 2 and n > 1)
    pillow = F == 2 and not fixed and V == 4 and loops == 0 and multi == 0
    C = loops == 0 and multi == 0 and not pillow
    # index storage
    faces = [tuple(vert[4 * q + k] for k in range(4)) for q in range(F)]
    why = []
    if any(len(set(f)) < 4 for f in faces):
        why.append("corner twice")
    directed = Counter((f[k], f[(k + 1) % 4]) for f in faces for k in range(4))
    if any(n > 1 for n in directed.values()):
        why.append("directed side twice")
    und = {frozenset(d) for d in directed}
    if len(und) != E:
        why.append(f"edges {len(und)} != {E}")
    sets = Counter(frozenset(f) for f in faces)
    if any(n > 1 for n in sets.values()):
        why.append("two quads on one vertex set")
    if not why:
        for v in range(V):
            arcs = []
            for f in faces:
                for k in range(4):
                    if f[k] == v:
                        arcs.append((f[(k + 1) % 4], f[k - 1]))
            g = UF(V)
            seen = set()
            for a, b in arcs:
                g.u(a, b)
                seen |= {a, b}
            if len({g.f(x) for x in seen}) != 1:
                why.append(f"vertex {v} link in pieces")
                break
    H = not why
    # Eppstein et al. 2008, section 2: any two quads share one edge, one vertex, or nothing
    epp = True
    for q in range(F):
        for r in range(q + 1, F):
            common = set(faces[q]) & set(faces[r])
            if len(common) > 2 or (len(common) == 2 and frozenset(common) not in
                                   ({frozenset((faces[q][k], faces[q][(k + 1) % 4])) for k in range(4)}
                                    & {frozenset((faces[r][k], faces[r][(k + 1) % 4])) for k in range(4)})):
                epp = False
    sc = []
    if not fixed and not twists:
        sc = short_cycle_defects(F, pairs, vert, edge_ends)
    return dict(F=F, V=V, E=E, chi=V - E + F, borders=len(fixed), orientable=orientable, loops=loops,
                multi=multi, pillow=pillow, C=C, H=H, epp=epp, why=why, faces=faces, pairs=pairs, fixed=fixed,
                twists=twists, short=sc)


def short_cycle_defects(F, pairs, vert, edge_ends):
    val = Counter(vert)  # corners per vertex = valence on a closed map
    out = []
    groups = defaultdict(list)
    for i, e in enumerate(edge_ends):
        groups[e].append(i)
    cycles = []
    for e, idx in groups.items():
        if len(e) == 1:
            cycles += [(e, [i]) for i in idx]
        else:
            cycles += [(e, list(c)) for c in itertools.combinations(idx, 2)]
    for e, idx in cycles:
        cut = {pairs[i] for i in idx}
        g = UF(F)
        for a, b in pairs:
            if (a, b) not in cut:
                g.u(a // 4, b // 4)
        parts = sorted({g.f(q) for q in range(F)})
        if len(parts) < 2:
            out.append((len(e) if len(e) == 1 else 2, False, None))
            continue
        d = []
        for p in parts:
            vs = {vert[4 * q + k] for q in range(F) if g.f(q) == p for k in range(4)} - set(e)
            d.append(sum(4 - val[v] for v in vs))
        out.append((1 if len(e) == 1 else 2, True, d))
    return out


def discs(F, nb):
    """Discs of F quads whose whole border is nb sides forming one closed path (nb = 1: a loop at one point;
    nb = 2: two sides between two points). Prints the least sum of (4 - valence) over the inner vertices and
    how many corners the border points have inside (the Gauss-Bonnet bound: inner = 2 + k for nb = 1, k_a + k_b
    for nb = 2, in quarters)."""
    nd = 4 * F
    end = lambda d: 4 * (d // 4) + (d % 4 + 1) % 4  # noqa: E731
    best = {}
    for fixed in itertools.combinations(range(nd), nb):
        rest = [d for d in range(nd) if d not in fixed]
        for pairs, _ in gluings(len(rest), False):
            pairs = [(rest[a], rest[b]) for a, b in pairs]
            uf, conn = UF(nd), UF(F)
            for a, b in pairs:
                conn.u(a // 4, b // 4)
                uf.u(a, end(b))
                uf.u(end(a), b)
            if len({conn.f(q) for q in range(F)}) != 1:
                continue
            vert = [uf.f(d) for d in range(nd)]
            V = len(set(vert))
            if V - (len(pairs) + nb) + F != 1:
                continue
            ends = [(vert[d], vert[end(d)]) for d in fixed]
            bpts = {p for e in ends for p in e}
            if nb == 1 and ends[0][0] != ends[0][1]:
                continue
            if nb == 2 and not (len(bpts) == 2 and ends[0][0] == ends[1][1] and ends[0][1] == ends[1][0]):
                continue
            val = Counter(vert)
            inner = sum(4 - val[v] for v in set(vert) - bpts)
            k = tuple(sorted(val[p] for p in bpts))
            if inner < best.get("inner", 99):
                best = {"inner": inner, "k": k, "faces": [tuple(vert[4 * q + j] for j in range(4)) for q in range(F)],
                        "inner valences": sorted(val[v] for v in set(vert) - bpts)}
    print(f"   discs F={F} border length {nb}: {best or 'none'}")


def report(results, label):
    tally = Counter()
    disagree = []
    minsep = {1: None, 2: None}
    results_seen = []
    for r in results:
        if r is None:
            continue
        results_seen.append({"C": r["C"], "H": r["H"], "epp": r["epp"]})
        tally[(r["C"], r["H"])] += 1
        if r["C"] != r["H"]:
            disagree.append(r)
        for length, sep, d in r["short"]:
            if sep and r["chi"] == 2:  # on a sphere both sides of a separating path are discs
                m = min(d)
                minsep[length] = m if minsep[length] is None else min(minsep[length], m)
    print(f"== {label}: connected maps by (C, H): " + ", ".join(f"C={c} H={h}: {n}" for (c, h), n in sorted(tally.items())))
    print(f"   C and H hold but Eppstein 2008's 'share one edge, one vertex or nothing' fails: "
          f"{sum(1 for r in results_seen if r['C'] and r['H'] and not r['epp'])} of {sum(1 for r in results_seen if r['C'] and r['H'])}")
    if any(v is not None for v in minsep.values()):
        print(f"   sphere maps: least inner valence defect on a side of a closed path: length 1 -> {minsep[1]}, length 2 -> {minsep[2]}")
    kinds = Counter((r["F"], r["C"], r["H"], tuple(sorted(set(w.split()[0] for w in r["why"])))) for r in disagree)
    for k, n in sorted(kinds.items()):
        print(f"   disagree F={k[0]} C={k[1]} H={k[2]} why={k[3]}: {n}")
    shown = set()
    for r in sorted(disagree, key=lambda r: (r["F"], r["borders"])):
        key = (r["F"], r["C"], r["borders"], r["chi"])
        if key in shown:
            continue
        shown.add(key)
        print(f"   e.g. F={r['F']} V={r['V']} E={r['E']} chi={r['chi']} borders={r['borders']} orientable={r['orientable']} "
              f"loops={r['loops']} multi={r['multi']} C={r['C']} H={r['H']} {r['why']} faces={r['faces']} twists={r['twists']}")
    return tally, disagree


def main(argv):
    args = argv[1:]
    i = 0
    while i < len(args):
        a = args[i]
        if a in ("--closed", "--open"):
            F = int(args[i + 1])
            i += 2
            for f in range(1, F + 1):
                res = (analyse(f, p, fx) for p, fx in gluings(4 * f, a == "--open"))
                report(res, f"{a[2:]} orientable F={f}")
        elif a == "--nonorientable":
            F = int(args[i + 1])
            i += 2
            for f in range(1, F + 1):
                def gen():
                    for p, fx in gluings(4 * f, False):
                        for tw in itertools.product((0, 1), repeat=len(p)):
                            if any(tw):
                                yield analyse(f, p, fx, list(tw))
                rs = [r for r in gen() if r is not None and not r["orientable"]]
                report(rs, f"closed non-orientable F={f}")
        elif a == "--sample":
            F, N, seed, border = int(args[i + 1]), int(args[i + 2]), int(args[i + 3]), float(args[i + 4])
            i += 5
            rng = random.Random(seed)

            def gen():
                for _ in range(N):
                    d = list(range(4 * F))
                    rng.shuffle(d)
                    fixed = []
                    pairs = []
                    while d:
                        a = d.pop()
                        if not d or rng.random() < border:
                            fixed.append(a)
                        else:
                            pairs.append((a, d.pop()))
                    yield analyse(F, pairs, fixed)
            report(gen(), f"sample F={F} n={N} seed={seed} border-prob={border}")
        elif a == "--discs":
            F = int(args[i + 1])
            i += 2
            for f in range(1, F + 1):
                for nb in ((1, 2) if f < F else (2,)):
                    discs(f, nb)
        else:
            raise SystemExit(__doc__)


if __name__ == "__main__":
    main(sys.argv)
