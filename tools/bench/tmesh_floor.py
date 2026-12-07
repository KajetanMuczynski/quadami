#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Quadami contributors
"""Two measurements on the maps of step T after step Z (part D, addendum 10; research, TODO 5.7).

    tmesh_floor.py RUN_DIR SET [--arm split|snap|mix10] [--runs] [--limit N]

(a) For rule R7: on every stretch of a cell's border between two nodes, the number of mesh edges against the
    places a grid of 2^-20 of a cell offers there. R7 is stuck on a stretch with more inner vertices than places.
(b) For line T1f (rule R9, part 1): a map triangle is invalid if its area is zero or less, or the symmetric
    Dirichlet energy of the map from its surface triangle is above 1e20 (Shen et al. 2019, their test and value).
    Surface lengths are brought to cells by one factor per solve, the square root of map area over surface area,
    so that the map is area-preserving on average; the addendum left this factor open and it is fixed here.
    Also, for line T1: every map triangle under 1e-9 cells has the sign of its area taken exactly from the stored
    doubles, since an area that small computed in doubles may have the wrong sign.
Nothing is changed by this script; it reads the result of `tmesh_zero.py`'s step Z and maps.
"""
import collections
import json
import math
import sys
from fractions import Fraction

import tmesh_embed as E
import tmesh_zero as Z

GRID = 2.0 ** -20
LIMIT = 1e20
SMALL = 1e-9
STEPS = (1e3, 1e6, 1e10, 1e15, 1e20)


def flat(a, b, c):
    """A surface triangle laid into the plane, lengths kept."""
    u = [b[i] - a[i] for i in range(3)]
    v = [c[i] - a[i] for i in range(3)]
    lu = math.sqrt(sum(x * x for x in u))
    if lu == 0.0:
        return None
    x = sum(u[i] * v[i] for i in range(3)) / lu
    y2 = sum(x_ * x_ for x_ in v) - x * x
    return (lu, 0.0), (x, math.sqrt(max(y2, 0.0)))


def energy(p1, p2, q1, q2):
    """Symmetric Dirichlet energy |J|^2 + |J^-1|^2 of the linear map taking edges p1, p2 to q1, q2."""
    dp = p1[0] * p2[1] - p1[1] * p2[0]
    dq = q1[0] * q2[1] - q1[1] * q2[0]
    if dp <= 0.0 or dq <= 0.0:
        return math.inf
    # J = Q P^-1, J^-1 = P Q^-1; Frobenius norms through the entries
    j = [(q1[0] * p2[1] - q2[0] * p1[1]) / dp, (q2[0] * p1[0] - q1[0] * p2[0]) / dp,
         (q1[1] * p2[1] - q2[1] * p1[1]) / dp, (q2[1] * p1[0] - q1[1] * p2[0]) / dp]
    k = [(p1[0] * q2[1] - p2[0] * q1[1]) / dq, (p2[0] * q1[0] - p1[0] * q2[0]) / dq,
         (p1[1] * q2[1] - p2[1] * q1[1]) / dq, (p2[1] * q1[0] - p1[1] * q2[0]) / dq]
    return sum(x * x for x in j) + sum(x * x for x in k)


def measure(zero, reading, maps):
    out = collections.Counter()
    tightest = math.inf
    for c, (cyc, at, places, w, h) in reading.items():
        n, around = len(cyc), 2 * (w + h)
        for k in range(len(at)):
            edges = (at[(k + 1) % len(at)] - at[k]) % n or n
            length = (places[(k + 1) % len(at)] - places[k]) % around or (around if len(at) == 1 else 0)
            out["stretches between two nodes"] += 1
            if length == 0:
                out["stretches of length 0 that still have edges"] += 1
                continue
            tightest = min(tightest, length / edges)
            out["stretches with more inner vertices than grid places (R7 would be stuck)"] += edges - 1 > length / GRID - 1
    rows, surface, mapped = [], 0.0, 0.0
    for cell, uv, local, reference, vertex_of, place3, fixed, on_side in maps.out:
        # T1s (addendum 12): Shen 2019's reference, one equilateral triangle of the cell's average triangle area
        w, h = reading[cell][3], reading[cell][4]
        edge = math.sqrt(4.0 * (w * h / len(local)) / math.sqrt(3.0))
        for t in local:
            f = flat(*(place3[x] for x in t))
            q = [uv[x] for x in t]
            q1, q2 = (q[1][0] - q[0][0], q[1][1] - q[0][1]), (q[2][0] - q[0][0], q[2][1] - q[0][1])
            area = 0.5 * (q1[0] * q2[1] - q1[1] * q2[0])
            exact = 1
            if area < SMALL:
                # T1 once more for the smallest triangles: the sign of the area of the stored doubles, taken exactly
                x = [(Fraction(p[0]), Fraction(p[1])) for p in q]
                exact = (x[1][0] - x[0][0]) * (x[2][1] - x[0][1]) - (x[1][1] - x[0][1]) * (x[2][0] - x[0][0])
                out["map triangles under %g cells" % SMALL] += 1
                out["  of them zero or less when the stored doubles are taken exactly"] += exact <= 0
            rows.append((f, q1, q2, edge, exact <= 0))
            mapped += area
            if f is not None:
                surface += 0.5 * (f[0][0] * f[1][1])
    scale = math.sqrt(mapped / surface) if surface > 0 and mapped > 0 else 1.0
    worst = 0.0
    for f, q1, q2, edge, flipped in rows:
        out["map triangles"] += 1
        shen = energy((edge, 0.0), (edge / 2, edge * math.sqrt(3.0) / 2), q1, q2)
        fails_s = flipped or shen > LIMIT
        out["T1s: triangles that fail (area zero or less exactly, or energy above %g against the equilateral reference)" % LIMIT] += fails_s
        if f is None or f[0][0] * f[1][1] <= 0.0:
            out["surface triangles of no area (not judged)"] += 1
            out["triangles that fail T1s where T1f does not judge"] += fails_s
            continue
        e = energy((f[0][0] * scale, 0.0), (f[1][0] * scale, f[1][1] * scale), q1, q2)
        fails_f = e == math.inf or e > LIMIT
        out["triangles that fail T1s and pass T1f"] += fails_s and not fails_f
        out["triangles that fail T1f and pass T1s"] += fails_f and not fails_s
        out["triangles that fail both"] += fails_f and fails_s
        if e == math.inf:
            out["map triangles of area zero or less (in floating point)"] += 1
            continue
        worst = max(worst, e)
        for s in STEPS:
            out["energy above %g" % s] += e > s
    out["T1f fails"] = int(out["energy above %g" % LIMIT] + out["map triangles of area zero or less (in floating point)"] > 0)
    out["T1s fails"] = int(out["T1s: triangles that fail (area zero or less exactly, or energy above %g against the equilateral reference)" % LIMIT] > 0)
    return out, tightest, worst


def main(argv):
    run_dir, set_name = argv[1], argv[2]
    arm = argv[argv.index("--arm") + 1] if "--arm" in argv else "split"
    limit = int(argv[argv.index("--limit") + 1]) if "--limit" in argv else None
    total, solves, mapped, tightest, worst, failing = collections.Counter(), 0, 0, math.inf, 0.0, 0
    for name, index, record in E.records(run_dir, set_name):
        if not record.get("tq_dump") or (limit is not None and solves >= limit):
            continue
        solves += 1
        g, dump = E.parse(record["tgeom"]), json.loads(record["tq_dump"])
        zero = Z.Zero(g, *Z.embeddings(g, arm), dump)
        zero.reembed_all = "--reembed" in argv     # the comparison arm of addendum 12
        line = f"{name}#{index} {arm}: "
        if zero.run():
            print(line + "stuck, no map", flush=True) if "--runs" in argv else None
            continue
        reading, _ = zero.read()
        if len(reading) != sum(0 not in s for s in zero.size):
            print(line + "not every cell read, no map", flush=True) if "--runs" in argv else None
            continue
        maps = Z.ZeroMaps(zero, g["unit"])
        maps.run(reading)
        out, tight, bad = measure(zero, reading, maps)
        mapped += 1
        total.update(out)
        tightest, worst = min(tightest, tight), max(worst, bad)
        failing += out["T1f fails"]
        if "--runs" in argv:
            print(line + f"T1f {'holds' if not out['T1f fails'] else 'FAILS'}; T1s {'holds' if not out['T1s fails'] else 'FAILS'}; highest energy {bad:.3g}; "
                  f"tightest stretch {tight:.3g} cells per edge", flush=True)
    print(f"\n{run_dir}/{set_name}, arm {arm}: {solves} quantized solves, {mapped} with a map")
    print(f"  (a) tightest stretch: {tightest:.3g} cells per mesh edge; the grid is {GRID:.3g}; "
          f"room left: a factor of {tightest / GRID:.3g}")
    print(f"  (b) T1f holds on {mapped - failing} of {mapped}; highest energy {worst:.3g}")
    print(f"      T1s holds on {mapped - total['T1s fails']} of {mapped}")
    for k in sorted(total):
        if k not in ("T1f fails", "T1s fails"):
            print(f"      {k}: {total[k]}")


if __name__ == "__main__":
    main(sys.argv)
