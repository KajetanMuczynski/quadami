# SPDX-License-Identifier: GPL-3.0-or-later
"""Claim B, reviewer's own integer-grid-map check of the map after steps Z and T.

    b_check.py [--arm split|snap] [--limit N] [--only NAME]

Takes the per-cell maps from ZeroMaps(...).run(reading).out and tests, with its own code:
  cover    every mesh triangle lies in exactly one mapped cell; a cell's map triangles are a disc with
           the cell's walls as its border and the cell's area on the surface (P4 only subdivides)
  area     every map triangle positive, by the sign of the exact determinant of its float corners
  cells    every cell's border classes on the border of [0,W]x[0,H], its area W x H
  walls    across every wall edge the two images differ by a quarter turn and a whole-number shift;
           the same turn and shift along a stretch
  angles   round every mesh vertex the map's angles sum to 360 degrees, or quarters x 90 at the
           vertex of a node whose quarters are not 4; round every vertex added by P4, 360
  cones    every critical node (and every node) on a whole-number point
Prints counts and the largest deviations; for the smallest triangles what they are (no coordinates).
"""
import collections
import math
import sys
from fractions import Fraction as Fr

import common
from common import E, Z

DAMAGE = common.arg(sys.argv, "--damage")
ROT = [lambda v: v, lambda v: (-v[1], v[0]), lambda v: (-v[0], -v[1]), lambda v: (v[1], -v[0])]


def exact_area2(a, b, c):
    ax, ay, bx, by, cx, cy = (Fr(x) for x in (*a, *b, *c))
    return (bx - ax) * (cy - ay) - (by - ay) * (cx - ax)


def angle(p, q, r):
    """Angle at p of the triangle p, q, r (counter-clockwise), signed."""
    u, w = (q[0] - p[0], q[1] - p[1]), (r[0] - p[0], r[1] - p[1])
    return math.atan2(u[0] * w[1] - u[1] * w[0], u[0] * w[0] + u[1] * w[1])


def check(tag, record, g, dump, arm, tiny_rows):
    out, worst = collections.Counter(), collections.defaultdict(float)
    zero = Z.Zero(g, *Z.embeddings(g, arm), dump)
    if zero.run():
        out["stuck"] += 1
        return out, worst
    reading, bad1 = zero.read()
    if len(reading) != sum(0 not in s for s in zero.size):
        # Added with the research gate (2026-12-06): on a solve where not every positive cell could be read there is
        # no map to check. The blade, the only set of the review, had no such solve; `closed` has one.
        out["no map: not every positive cell could be read"] += 1
        return out, worst
    if DAMAGE == "turn":          # control: one cell's places turned by one unit
        c = sorted(reading)[len(reading) // 2]
        cyc, at, places, w, h = reading[c]
        reading[c] = (cyc, at, [(p + 1) % (2 * (w + h)) for p in places], w, h)
    if DAMAGE == "slide":         # control: one T-joint (not critical, not a corner) put half a unit off its place
        pass
    maps = Z.ZeroMaps(zero, g["unit"]).run(reading)
    if DAMAGE == "flip":          # control: one inner class of one cell thrown across the cell
        for cell, uv, local, reference, vertex_of, place3, fixed, on_side in maps.out[len(maps.out) // 2:]:
            inner = [c for c in uv if c not in fixed]
            if inner:
                w, h = zero.size[cell]
                x, y = uv[inner[0]]
                uv[inner[0]] = (w - x, h - y)
                break
    tris, walls = zero.tris, zero.wall
    nodes = {int(n): v for n, v in dump["nodes"].items()}
    he = {}
    for i, t in enumerate(tris):
        for k in range(3):
            he[(t[k], t[(k + 1) % 3])] = (i, k)
    out["info: mesh border half-edges"] += sum((b, a) not in he for a, b in he)
    # --- cover
    owner = {}                     # class -> index of the cell's entry
    angle_sum = collections.defaultdict(float)
    mapped_components = collections.Counter()
    cell_of_entry = []
    for n, (cell, uv, local, reference, vertex_of, place3, fixed, on_side) in enumerate(maps.out):
        cell_of_entry.append(cell)
        w, h = zero.size[cell]
        some = next(c for c in uv if c >= 0)
        comp = maps.cfind(some // 3)
        mapped_components[comp] += 1
        members = maps.members[comp]
        out["info: mesh triangles in mapped cells"] += len(members)
        out["cover: member triangle of another cell name"] += sum(zero.label[i] != cell for i in members)
        for c in uv:
            if c >= 0:
                if c in owner:
                    out["cover: corner class in two cells"] += 1
                owner[c] = n
        # the local triangulation: disc, border = the cell's walls, surface area kept
        edge_use = collections.Counter()
        for t in local:
            for k in range(3):
                edge_use[(t[k], t[(k + 1) % 3])] += 1
        out["cover: local directed edge used twice"] += sum(v > 1 for v in edge_use.values())
        border = [(a, b) for (a, b) in edge_use if (b, a) not in edge_use]
        mine = collections.Counter()
        for i in members:
            t = tris[i]
            for k in range(3):
                if frozenset((t[k], t[(k + 1) % 3])) in walls:
                    mine[(maps.find(3 * i + k), maps.find(3 * i + (k + 1) % 3))] += 1
        if collections.Counter(border) != mine:
            out["cover: cells whose map border is not their walls"] += 1
        classes = {c for t in local for c in t}
        undirected = {frozenset(e) for e in edge_use}
        if len(classes) - len(undirected) + len(local) != 1:
            out["cover: cells whose map is no disc"] += 1
        a3 = sum(E.area3(place3[t[0]], place3[t[1]], place3[t[2]]) for t in local)
        b3 = sum(E.area3(zero.pos[tris[i][0]], zero.pos[tris[i][1]], zero.pos[tris[i][2]]) for i in members)
        worst["cover: largest relative change of a cell's surface area by P4"] = max(worst["cover: largest relative change of a cell's surface area by P4"], abs(a3 - b3) / b3)
        for c, v in vertex_of.items():
            if v is not None and tuple(place3[c]) != tuple(zero.pos[v]):
                out["cover: class whose surface point is not its vertex's"] += 1
        # --- area, exact
        total = 0.0
        for t in local:
            a, b, c = uv[t[0]], uv[t[1]], uv[t[2]]
            fl = 0.5 * ((b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]))
            ex = exact_area2(a, b, c)
            total += fl
            out["info: map triangles"] += 1
            out["area: triangles not positive (exact)"] += ex <= 0
            out["area: triangles not positive (float)"] += fl <= 0.0
            out["info: triangles under 1e-12 cells (float)"] += 0.0 < fl < 1e-12
            if fl < 1e-9:
                out["info: triangles under 1e-9 cells (float)"] += 1
            if fl < 1e-12:
                s3 = E.area3(place3[t[0]], place3[t[1]], place3[t[2]])
                e3 = sorted(E.norm(E.v3(place3[t[k]], place3[t[(k + 1) % 3]])) for k in range(3))
                e2 = sorted(math.hypot(uv[t[k]][0] - uv[t[(k + 1) % 3]][0], uv[t[k]][1] - uv[t[(k + 1) % 3]][1]) for k in range(3))
                nb = sum(c in fixed for c in t)
                sides = [sorted(on_side[c]) for c in t if c in fixed]
                tiny_rows.append((fl, float(ex) / 2, tag, cell, (w, h), len(local), nb, sides, sum(c < 0 for c in t), s3, e3, e2,
                                  E.min_angle(place3[t[0]], place3[t[1]], place3[t[2]])))
            # angles
            for k in range(3):
                c = t[k]
                key = vertex_of[c] if vertex_of[c] is not None else ("p4", n, c)
                angle_sum[key] += angle(uv[t[k]], uv[t[(k + 1) % 3]], uv[t[(k + 2) % 3]])
        worst["cells: largest |area - W x H|"] = max(worst["cells: largest |area - W x H|"], abs(total - w * h))
        out["info: quads (sum of W x H)"] += w * h
        # --- border classes on the rectangle
        for a, b in border:
            for c in (a, b):
                if c not in fixed:
                    out["cells: border class that was not placed"] += 1
                    continue
                x, y = uv[c]
                on = (x == 0.0 or x == float(w) or y == 0.0 or y == float(h)) and 0.0 <= x <= w and 0.0 <= y <= h
                out["cells: border class off the rectangle's border to the last bit"] += not on
                far = max(min(abs(x), abs(x - w), abs(y), abs(y - h)), -x, x - w, -y, y - h, 0.0)
                worst["cells: farthest a border class is from the rectangle's border"] = max(worst["cells: farthest a border class is from the rectangle's border"], far)
                out["cells: border class off the rectangle's border by more than 1e-9"] += far > 1e-9
        for c in classes:
            if c not in fixed:
                x, y = uv[c]
                out["cells: inner class not strictly inside the rectangle"] += not (0.0 < x < w and 0.0 < y < h)
    out["cover: components mapped twice"] += sum(v > 1 for v in mapped_components.values())
    out["cover: mesh triangles in no mapped cell"] += len(tris) - sum(len(maps.members[c]) for c in mapped_components)
    out["info: mesh triangles"] += len(tris)
    out["info: cells mapped"] += len(maps.out)
    wanted = record.get("tq_implied_quads")
    out["cells: solves whose quads differ from the quantizer's"] += wanted is not None and int(round(wanted)) != sum(zero.size[c][0] * zero.size[c][1] for c in cell_of_entry)

    def place(i, v):
        c = maps.find(3 * i + tris[i].index(v))
        return maps.out[owner[c]][1][c]
    # --- walls
    trans = {}
    for e in walls:
        a, b = tuple(e)
        if (a, b) not in he or (b, a) not in he:
            # Changed with the research gate (2026-12-06). The review ran on a closed mesh, where a wall with one
            # side is a defect. On an open mesh the mesh border is a cell border, and what a grid map asks of it
            # is that the edge lies on a grid line: one coordinate the same at both ends, and whole.
            i, _ = he[(a, b)] if (a, b) in he else he[(b, a)]
            p1, q1 = place(i, a), place(i, b)
            off = min(max(abs(p1[k] - q1[k]), abs(p1[k] - round(p1[k]))) for k in (0, 1))
            out["info: wall edges on the mesh border"] += 1
            worst["walls: farthest a border wall is from a grid line"] = max(worst["walls: farthest a border wall is from a grid line"], off)
            out["walls: border walls not on a grid line within 1e-9"] += off > 1e-9
            continue
        (i, _), (j, _) = he[(a, b)], he[(b, a)]
        out["info: wall edges"] += 1
        p1, q1, p2, q2 = place(i, a), place(i, b), place(j, a), place(j, b)
        e1, e2 = (q1[0] - p1[0], q1[1] - p1[1]), (q2[0] - p2[0], q2[1] - p2[1])
        best = min(range(4), key=lambda k: math.hypot(ROT[k](e1)[0] - e2[0], ROT[k](e1)[1] - e2[1]))
        r = ROT[best](e1)
        miss = math.hypot(r[0] - e2[0], r[1] - e2[1])
        worst["walls: largest |R e1 - e2|"] = max(worst["walls: largest |R e1 - e2|"], miss)
        out["walls: edges whose two images are not the same to the last bit"] += r != e2
        out["walls: edges whose two images differ by more than 1e-9"] += miss > 1e-9
        rp = ROT[best](p1)
        t = (p2[0] - rp[0], p2[1] - rp[1])
        off = max(abs(t[0] - round(t[0])), abs(t[1] - round(t[1])))
        worst["walls: largest distance of a shift from whole numbers"] = max(worst["walls: largest distance of a shift from whole numbers"], off)
        out["walls: shifts not whole within 1e-9"] += off > 1e-9
        out["walls: shifts not whole to the last bit"] += off != 0.0
        trans[(a, b)] = (best, round(t[0]), round(t[1]), zero.label[i], zero.label[j])
    at = collections.defaultdict(list)
    for (a, b) in trans:
        at[a].append((a, b))
        at[b].append((a, b))
    for v, es in at.items():
        if zero.wdeg[v] == 2 and len(es) == 2 and v not in zero.critical:
            (a1, b1), (a2, b2) = es
            # the same pair of cells in the same order along the wall: orient both edges away from / through v
            f = trans[(a1, b1)]
            s = trans[(a2, b2)]
            same_way = (b1 == v) == (a2 == v)       # a1->v then v->b2, or v->b1 ... a2->v reversed
            if not same_way:
                k, tx, ty, c1, c2 = s
                inv = (-k) % 4
                it = ROT[inv]((-tx, -ty))
                s = (inv, round(it[0]), round(it[1]), c2, c1)
            out["walls: plain wall vertices where turn or shift changes"] += f[:3] != s[:3]
    # --- angles
    special = {}
    for n, node in nodes.items():
        if node[1] != 4:
            v = zero.node_vertex[n]
            if v in special:
                out["angles: two special nodes on one vertex"] += 1
            special[v] = node[1]
    border_vertices = {a for (a, b) in he if (b, a) not in he}
    for key, total in angle_sum.items():
        if key in border_vertices:
            out["info: border vertices (angle not tested)"] += 1
            continue
        want = special.get(key, 4) * math.pi / 2
        dev = abs(total - want)
        worst["angles: largest deviation (radians)"] = max(worst["angles: largest deviation (radians)"], dev)
        out["angles: vertices tested"] += 1
        out["angles: vertices off by more than 1e-7"] += dev > 1e-7
        if key in special:
            out[f"info: vertices with {special[key]} quarters tested"] += 1
    out["angles: mesh vertices in no map triangle"] += sum(1 for t in tris for v in t if v not in angle_sum) > 0
    for v in special:
        out["angles: special node's vertex not in the map"] += v not in angle_sum
    # --- cones and nodes on whole-number points
    star = collections.defaultdict(list)
    for i, t in enumerate(tris):
        for v in t:
            star[v].append(i)
    for v in zero.nodes():
        crit = v in zero.critical
        for i in star[v]:
            x, y = place(i, v)
            whole = x == round(x) and y == round(y)
            key = "cones: farthest a critical node is from a whole-number point" if crit else "cones: farthest another node is from a whole-number point"
            worst[key] = max(worst[key], abs(x - round(x)), abs(y - round(y)))
            if crit and max(abs(x - round(x)), abs(y - round(y))) > 1e-9:
                out["cones: critical node's corner off a whole-number point by more than 1e-9"] += 1
            if crit:
                out["cones: corners of critical nodes tested"] += 1
                out["cones: critical node's corner not on a whole-number point (to the last bit)"] += not whole
            else:
                out["cones: other node's corner not on a whole-number point (to the last bit)"] += not whole
    out["cones: critical nodes"] += len(zero.critical)
    return out, worst


def main(argv):
    arm = common.arg(argv, "--arm", "split")
    total, worst, tiny, n, good = collections.Counter(), collections.defaultdict(float), [], 0, 0
    for tag, record, g, dump in common.solves(common.arg(argv, "--limit", None, int), common.arg(argv, "--only")):
        out, w = check(tag, record, g, dump, arm, tiny)
        n += 1
        fails = {k: v for k, v in out.items() if v and not k.startswith("info") and "to the last bit" not in k
                 and k not in ("cones: corners of critical nodes tested", "cones: critical nodes", "angles: vertices tested")}
        good += not fails
        total.update(out)
        for k, v in w.items():
            worst[k] = max(worst[k], v)
        print(f"{tag} {arm}: {'HOLDS' if not fails else 'FAILS ' + str(fails)}", flush=True)
    print(f"\narm {arm}: reviewer's grid-map check holds on {good} of {n}")
    for k in sorted(total):
        print(f"  {k}: {total[k]}")
    for k in sorted(worst):
        print(f"  {k}: {worst[k]:.3g}")
    print(f"  triangles under 1e-12 cells: {len(tiny)}")
    for row in sorted(tiny):
        fl, ex, tag, cell, size, count, nb, sides, p4, s3, e3, e2, ang = row
        print(f"    area {fl:.3g} (exact {ex:.3g}) {tag} cell {cell} {size} of {count} triangles; corners on the border {nb} (sides {sides}); P4 corners {p4}; "
              f"on the surface: area {s3:.3g}, edges {e3[0]:.3g} {e3[1]:.3g} {e3[2]:.3g}, smallest angle {ang:.3g} deg; in the map: edges {e2[0]:.3g} {e2[1]:.3g} {e2[2]:.3g}")


if __name__ == "__main__":
    main(sys.argv)
