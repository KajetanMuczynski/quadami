# SPDX-License-Identifier: GPL-3.0-or-later
"""Claim B: where the triangles under 1e-12 cells are and why (split arm, one cell of one solve).
Prints counts, distances in the map and graph depths; no coordinates of the model."""
import collections
import sys
import common
from common import E, Z

for tag, record, g, dump in common.solves(None, "t692/u5"):
    zero = Z.Zero(g, *Z.embeddings(g, "split"), dump)
    zero.run()
    reading, _ = zero.read()
    maps = Z.ZeroMaps(zero, g["unit"]).run(reading)
    for cell, uv, local, reference, vertex_of, place3, fixed, on_side in maps.out:
        small = []
        for t in local:
            a, b, c = uv[t[0]], uv[t[1]], uv[t[2]]
            fl = 0.5 * ((b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]))
            if fl < 1e-12:
                small.append((fl, t))
        if not small:
            continue
        w, h = zero.size[cell]
        cyc, at, places, _, _ = reading[cell]
        print(tag, "cell", cell, (w, h), "triangles", len(local), "classes", len(uv), "border classes", len(fixed),
              "P4 classes", sum(c < 0 for c in uv), "nodes", len(at), "border edges", len(cyc))
        print("  border classes per side:", {s: sum(s in v for v in on_side.values()) for s in range(4)})
        # depth: graph distance of every inner class from a class that is not on side 3
        nb = collections.defaultdict(set)
        for t in local:
            for k in range(3):
                nb[t[k]].update((t[(k + 1) % 3], t[(k + 2) % 3]))
        side = collections.Counter(s for t in small for c in t[1] if c in fixed for s in on_side[c]).most_common(1)[0][0]
        print("  the side the small triangles lean on:", side)
        seeds = [c for c in uv if (c in fixed and side not in on_side[c])]
        depth = {c: 0 for c in seeds}
        queue = collections.deque(seeds)
        while queue:
            c = queue.popleft()
            for o in nb[c]:
                if o not in depth and o not in fixed:
                    depth[o] = depth[c] + 1
                    queue.append(o)
        dist = lambda c: [uv[c][1], w - uv[c][0], h - uv[c][1], uv[c][0]][side]
        inner = sorted((depth.get(c, -1), dist(c), c < 0) for c in uv if c not in fixed)
        print("  inner classes: (graph depth from a border class not on that side, distance from that side in the map, added by P4)")
        for row in inner:
            print("    depth %d distance %.3g P4 %s" % row)
        for fl, t in sorted(small):
            print("  area %.3g: corners %s" % (fl, [("border" if c in fixed else "P4" if c < 0 else "inner") + (" depth %d dist %.3g" % (depth.get(c, -1), dist(c)) if c not in fixed else "") for c in t]))
        # original (not P4) inner classes of the cell, and triangles of the mesh with all corners on that side
        members = maps.members[maps.cfind(next(c for c in uv if c >= 0) // 3)]
        allside = sum(all(maps.find(3 * i + k) in fixed and side in on_side[maps.find(3 * i + k)] for k in range(3)) for i in members)
        print("  mesh triangles of the cell:", len(members), "; with all three corners on that side:", allside,
              "; inner classes that are mesh vertices:", sum(1 for c in uv if c not in fixed and c >= 0))
