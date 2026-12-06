#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Quadami contributors
"""Why line T1f fails after rule S4: where the thin map triangles lie and what makes them thin (research, TODO 5.7).

    why_thin.py RUN_DIR SET [NAME] [--arm split] [--exact N] [--limit N]

For every cell that has a map triangle of area zero or less or of energy above 1e20 (line T1f), the script says:

  where    how many vertex steps each such triangle is from each side of the cell, and its height above the
           nearest side;
  exactly  the same system solved in exact rational arithmetic (cells of at most N inner vertices, default
           400): triangles of area zero or less, and triangles whose energy is still above 1e20. If the exact
           solution fails T1f too, the cause is the system (the mesh and the weights), not double precision;
  decay    the exact height above the nearest side of the inner vertices, by their number of steps from the
           border vertices that are not on that side. In a map where every inner vertex is the mean of its
           neighbours, the height of a vertex above a side is at most the chance that a random walk from it
           leaves the cell elsewhere than on that side, times the cell's size;
  origin   the mesh triangles of the cell with all three corners on that one side, the cells (as the quantizer
           numbered and sized them) they belonged to before step Z, and how many corners of the thin triangles
           are midpoints made by P4;
  trial    (in memory, not a rule) the same cell with mean value weights taken from the surface triangles
           instead of equal weights, solved in double precision.
"""
import collections
import json
import math
import os
import statistics
import sys
from fractions import Fraction

import numpy as np
import scipy.sparse
import scipy.sparse.linalg

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", ".."))
import tmesh_embed as E   # noqa: E402
import tmesh_floor as F   # noqa: E402
import tmesh_zero as Z    # noqa: E402
import why_map            # noqa: E402


class Traced(Z.Zero):
    """Step Z that remembers the cell every triangle belonged to before any handover."""

    def replace(self, i, parts):
        before = len(self.tris)
        super().replace(i, parts)
        self.first.extend([self.first[i]] * (len(self.tris) - before))


def neighbours_of(local):
    out = collections.defaultdict(set)
    for t in local:
        for k in range(3):
            out[t[k]].update((t[(k + 1) % 3], t[(k + 2) % 3]))
    return out


def steps_from(sources, neighbours):
    dist, queue = {s: 0 for s in sources}, collections.deque(sources)
    while queue:
        x = queue.popleft()
        for o in neighbours[x]:
            if o not in dist:
                dist[o] = dist[x] + 1
                queue.append(o)
    return dist


def energies(local, place3, uv, scale):
    out = []
    for t in local:
        f = F.flat(*(place3[x] for x in t))
        q = [uv[x] for x in t]
        q1 = (float(q[1][0] - q[0][0]), float(q[1][1] - q[0][1]))
        q2 = (float(q[2][0] - q[0][0]), float(q[2][1] - q[0][1]))
        if f is None or f[0][0] * f[1][1] <= 0.0:
            out.append(None)
        else:
            out.append(F.energy((f[0][0] * scale, 0.0), (f[1][0] * scale, f[1][1] * scale), q1, q2))
    return out


def scale_of(maps):
    surface = mapped = 0.0
    for cell, uv, local, reference, vertex_of, place3, fixed, on_side in maps.out:
        for t in local:
            f = F.flat(*(place3[x] for x in t))
            q = [uv[x] for x in t]
            mapped += 0.5 * ((q[1][0] - q[0][0]) * (q[2][1] - q[0][1]) - (q[1][1] - q[0][1]) * (q[2][0] - q[0][0]))
            if f is not None:
                surface += 0.5 * f[0][0] * f[1][1]
    return math.sqrt(mapped / surface) if surface > 0 and mapped > 0 else 1.0


def mean_value(local, place3, fixed):
    """Tutte's map with mean value weights of the surface triangles (Floater 2003), in double precision."""
    weight = collections.defaultdict(float)
    for t in local:
        p = [np.array(place3[x], dtype=float) for x in t]
        for k in range(3):
            i, j, o = t[k], t[(k + 1) % 3], t[(k + 2) % 3]
            a, b = p[(k + 1) % 3] - p[k], p[(k + 2) % 3] - p[k]
            la, lb = np.linalg.norm(a), np.linalg.norm(b)
            if la == 0.0 or lb == 0.0:
                return None
            angle = math.acos(max(-1.0, min(1.0, float(a @ b) / (la * lb))))
            half = math.tan(angle / 2)
            weight[(i, j)] += half / la
            weight[(i, o)] += half / lb
    nb = neighbours_of(local)
    inner = [c for c in nb if c not in fixed]
    index = {c: n for n, c in enumerate(inner)}
    rows, cols, values, rhs = [], [], [], np.zeros((len(inner), 2))
    for c in inner:
        n, total = index[c], 0.0
        for o in nb[c]:
            w = weight[(c, o)]
            if w <= 0.0:
                return None
            total += w
            if o in index:
                rows.append(n), cols.append(index[o]), values.append(-w)
            else:
                rhs[n] += w * np.array(fixed[o])
        rows.append(n), cols.append(n), values.append(total)
    uv = dict(fixed)
    if inner:
        solved = scipy.sparse.linalg.splu(scipy.sparse.csc_matrix((values, (rows, cols)), shape=(len(inner),) * 2)).solve(rhs)
        for c in inner:
            uv[c] = (float(solved[index[c]][0]), float(solved[index[c]][1]))
    return uv


def judge(local, place3, uv, scale):
    e = energies(local, place3, uv, scale)
    return sum(1 for x in e if x is not None and (x == math.inf or x > F.LIMIT))


def main(argv):
    run_dir, set_name = argv[1], argv[2]
    wanted = argv[3].split(",") if len(argv) > 3 and not argv[3].startswith("--") else [""]
    arm = argv[argv.index("--arm") + 1] if "--arm" in argv else "split"
    most = int(argv[argv.index("--exact") + 1]) if "--exact" in argv else 400
    limit = int(argv[argv.index("--limit") + 1]) if "--limit" in argv else None
    total, solves = collections.Counter(), 0
    for name, index, record in E.records(run_dir, set_name):
        if not any(x in name for x in wanted) or not record.get("tq_dump") or (limit is not None and solves >= limit):
            continue
        solves += 1
        g, dump = E.parse(record["tgeom"]), json.loads(record["tq_dump"])
        zero = Traced(g, *Z.embeddings(g, arm), dump)
        zero.first = list(zero.label)
        was = [tuple(s) for s in zero.size]
        if zero.run():
            continue
        reading, _ = zero.read()
        if len(reading) != sum(0 not in s for s in zero.size):
            continue
        maps = Z.ZeroMaps(zero, g["unit"])
        maps.run(reading)
        scale = scale_of(maps)
        total["solves with a map"] += 1
        seen = False
        for cell, uv, local, reference, vertex_of, place3, fixed, on_side in maps.out:
            e = energies(local, place3, uv, scale)
            thin = [n for n, x in enumerate(e) if x is not None and (x == math.inf or x > F.LIMIT)]
            if not thin:
                continue
            if not seen:
                seen = True
                total["solves that fail T1f"] += 1
            w, h = zero.size[cell]
            nb = neighbours_of(local)
            sides = sorted({s for c in fixed for s in on_side[c]})
            dist = {s: steps_from([c for c in fixed if s in on_side[c]], nb) for s in sides}
            near = collections.Counter()
            for n in thin:
                reach = {s: min(dist[s].get(x, 99) for x in local[n]) for s in sides}
                near[min(reach, key=reach.get)] += 1
            pocket = near.most_common(1)[0][0]
            on_pocket = [c for c in fixed if pocket in on_side[c]]
            axis = 0 if len({fixed[c][0] for c in on_pocket}) == 1 else 1
            level = fixed[on_pocket[0]][axis]
            others = [c for c in fixed if abs(fixed[c][axis] - level) > 0]
            away = steps_from(others, nb)
            total["cells with thin triangles"] += 1
            total["thin triangles"] += len(thin)
            depth = [min(away.get(x, 99) for x in local[n]) for n in thin]
            total["thin triangles 3 or more steps from every other side"] += sum(d >= 3 for d in depth)
            print(f"{name}#{index} {arm}, cell {cell} ({w} x {h}): {len(local)} triangles, {len(nb) - len(fixed)} inner vertices; "
                  f"border vertices per side {[len([c for c in fixed if s in on_side[c]]) for s in sides]}")
            print(f"  where:   {len(thin)} thin triangles, nearest side {dict(near)}; steps from the border off side {pocket}: "
                  f"{min(depth)} to {max(depth)}; height above side {pocket} in doubles: "
                  f"{min(max(abs(uv[x][axis] - level) for x in local[n]) for n in thin):.3g} to "
                  f"{max(max(abs(uv[x][axis] - level) for x in local[n]) for n in thin):.3g}")
            origin = collections.Counter()
            for i in maps.members[maps.cfind(next(i for i in range(len(zero.tris)) if zero.label[i] == cell))]:
                classes = [maps.find(3 * i + k) for k in range(3)]
                if all(c in fixed and pocket in on_side[c] for c in classes):
                    origin[zero.first[i]] += 1
            far = collections.Counter()
            for i in maps.members[maps.cfind(next(i for i in range(len(zero.tris)) if zero.label[i] == cell))]:
                if all(away.get(maps.find(3 * i + k), 99) >= 3 for k in range(3)):
                    far["all"] += 1
                    far["zero"] += zero.first[i] is not None and 0 in was[zero.first[i]]
            total["mesh triangles with every corner 3 or more steps from the other sides"] += far["all"]
            total["  of them from cells of size 0 before step Z"] += far["zero"]
            made = sum(1 for n in thin for x in local[n] if isinstance(x, int) and x < 0)
            zero_cells = sum(v for c, v in origin.items() if c is not None and 0 in was[c])
            total["mesh triangles with all three corners on that one side"] += sum(origin.values())
            total["  of those from cells of size 0 before step Z"] += zero_cells
            total["  of them from the cell itself"] += origin.get(cell, 0)
            total["corners of thin triangles"] += 3 * len(thin)
            total["  of them midpoints made by P4"] += made
            print(f"  origin:  {sum(origin.values())} mesh triangles have all three corners on side {pocket}; they came from cells "
                  f"{ {c: (v, None if c is None else was[c]) for c, v in origin.most_common(6)} } (cell: triangles, size before step Z); "
                  f"{made} of {3 * len(thin)} corners of thin triangles are P4 midpoints; "
                  f"{far['all']} mesh triangles have every corner 3 or more steps from the other sides, {far['zero']} of them from cells of size 0")
            if len(nb) - len(fixed) <= most:
                exact, _ = why_map.solve_exact(local, fixed)
                areas = [why_map.area(*(exact[x] for x in t)) for t in local]
                still = judge(local, place3, exact, scale)
                total["cells solved exactly"] += 1
                total["  triangles of area zero or less, exact"] += sum(a <= 0 for a in areas)
                total["  triangles above 1e20, exact"] += still
                total["  triangles above 1e20 in doubles, same cells"] += len(thin)
                print(f"  exactly: {sum(a <= 0 for a in areas)} triangles of area zero or less; {still} with energy above 1e20 "
                      f"(doubles: {len(thin)}); smallest exact area {float(min(areas)):.3g}")
                by = collections.defaultdict(list)
                for c in nb:
                    if c not in fixed:
                        by[away.get(c, 99)].append(abs(float(exact[c][axis] - Fraction(level))))
                print("  decay:   steps from the border off the side -> inner vertices, exact height (smallest, median, largest)")
                for d in sorted(by):
                    print(f"             {d:2d} -> {len(by[d]):4d}  {min(by[d]):.3g}  {statistics.median(by[d]):.3g}  {max(by[d]):.3g}")
            else:
                total["cells too large for the exact solve"] += 1
            other = mean_value(local, place3, fixed)
            if other is None:
                total["cells where mean value weights are not defined"] += 1
                print("  trial:   mean value weights not defined (a surface edge of no length or a weight not positive)")
            else:
                left = judge(local, place3, other, scale)
                flipped = sum(1 for t in local if why_map.area(*(other[x] for x in t)) <= 0.0)
                total["trial, mean value weights: triangles above 1e20 or of no area"] += left
                total["trial, equal weights (as coded), same cells"] += len(thin)
                print(f"  trial:   mean value weights leave {left} triangles failing T1f ({flipped} of area zero or less); equal weights {len(thin)}")
    print(f"\n{set_name}, arm {arm}: {solves} quantized solves looked at")
    for k, v in total.items():
        print(f"  {k}: {v}")


if __name__ == "__main__":
    main(sys.argv)
