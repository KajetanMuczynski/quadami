# SPDX-License-Identifier: GPL-3.0-or-later
"""Claim A, reviewer's route: step Z is run (author's Zero.run), the result is read and compared
with the layout by the reviewer's own code (own_reader.py, own_layout.py).

    a_check.py [--arm split|snap] [--limit N] [--only NAME] [--compare]

--compare also runs the author's Zero.read and z2 and compares their places with the reviewer's.
"""
import collections
import sys

import common
from common import E, Z
import own_layout
import own_reader


def after_match(zero, dump, mesh, layout, turns):
    """Critical nodes at their vertex and layout point; corners; lengths."""
    bad = collections.Counter()
    start_point = {}        # mesh vertex -> set of layout point classes it is given
    for c, rows in mesh.stretches.items():
        k = len(rows)
        for i, row in enumerate(rows):
            p, n = layout.stretches[c][(i + turns[c]) % k]
            start_point.setdefault(row[0][0], set()).add(layout.cell_points[c][p])
    bad["mesh nodes given several layout points"] += sum(len(s) > 1 for s in start_point.values())
    by_point = collections.defaultdict(set)
    for v, s in start_point.items():
        for k in s:
            by_point[k].add(v)
    bad["layout points given to several mesh vertices"] += sum(len(s) > 1 for s in by_point.values())
    for n in layout.critical:
        v = zero.node_vertex[n]
        if v not in start_point:
            bad["critical node whose vertex is no node of a cell"] += 1
        elif start_point[v] != {layout.node_point[n]}:
            bad["critical node not at its layout point"] += 1
    return +bad


def check(tag, g, dump, arm, compare=False, prepare=None):
    embedding = Z.embeddings(g, arm)
    pos0 = [tuple(p) for p in embedding[0]]
    zero = Z.Zero(g, *embedding, dump)
    held0 = {e for e, w in zero.wall.items() if w[1]}
    if prepare:
        prepare(zero)
    reason = zero.run()
    out = collections.Counter()
    if reason:
        out["stuck: " + reason] += 1
        return out, zero, None, None, None
    layout = own_layout.Layout(dump)
    for k, v in layout.bad.items():
        out["layout: " + k] += v
    out["layout: corners that are no node"] += layout.corners_not_nodes
    out["layout: points whose fans are several (pinched or at the border)"] += layout.points_with_several_fans
    critical_vertices = {zero.node_vertex[n] for n in layout.critical}
    mesh = own_reader.Mesh(zero.tris, zero.label, set(zero.wall), critical_vertices)
    for k, v in mesh.bad.items():
        out["mesh: " + k] += v
    zero_cells = {c for c, (w, h) in enumerate(layout.size) if w == 0 or h == 0}
    out["mesh: triangles named after a zero cell"] += sum(x in zero_cells for x in zero.label)
    out["info: zero strips by the numbers"] += sum((w == 0) != (h == 0) for w, h in layout.size)
    out["info: cells zero both ways"] += sum(w == 0 and h == 0 for w, h in layout.size)
    out["info: positive cells"] += len(layout.stretches)
    out["info: quads by the layout"] += sum(w * h for w, h in layout.size)
    out["info: triangles"] += len(zero.tris)
    # geometry the author's Z1 does not look at: old vertices where they were, old critical vertices
    out["mesh: old vertex moved"] += sum(tuple(zero.pos[i]) != pos0[i] for i in range(len(pos0)))
    out["mesh: critical node on another vertex than step E's"] += sum(zero.node_vertex[n] != embedding[4][n] for n in layout.critical)
    # held edges still walls (Z1's clause; reported apart, claim D)
    lost = 0
    for e in held0:
        if e in zero.wall:
            continue
        a, b = tuple(e)
        m = zero.halved.get((a, b))
        if m is not None and frozenset((a, m)) in zero.wall and frozenset((m, b)) in zero.wall:
            continue
        lost += 1
    out["heldinfo: held edges that are no walls now"] += lost
    bad, turns, ways = own_reader.match(mesh, layout)
    for k, v in bad.items():
        out["match: " + k] += v
    if turns is not None:
        out["info: solves where several turns of the first cell fit"] += ways > 1
        # Changed with the research gate (2026-12-06): every fitting turn is tried, see own_reader.all_turns.
        tried = [(sum(after_match(zero, dump, mesh, layout, t).values()), n, t) for n, t in enumerate(own_reader.all_turns())]
        failures, n, turns = min(tried, key=lambda row: row[:2])
        out["info: solves matched by another turn than the first that fits"] += n > 0
        out["info: solves with more fitting turns than were tried"] += ways > len(tried)
        for k, v in after_match(zero, dump, mesh, layout, turns).items():
            out["match: " + k] += v
    if compare and turns is not None:
        reading, bad1 = zero.read()
        bad2 = Z.z2(zero, dump, reading)
        out["author: Z1 clauses failing other than held"] += sum(v for k, v in bad1.items() if "held" not in k)
        out["author: Z2 failures"] += sum(bad2.values())
        for c, (cyc, at, places, w, h) in reading.items():
            rows = mesh.stretches.get(c)
            if rows is None:
                out["compare: cell read by the author only"] += 1
                continue
            mine = {}
            for i, row in enumerate(rows):
                p, n = layout.stretches[c][(i + turns[c]) % len(rows)]
                mine[row[0]] = p
            theirs = {cyc[n]: p for n, p in zip(at, places)}
            out["compare: cells where the author's places are the reviewer's"] += mine == theirs
            out["compare: cells where they differ"] += mine != theirs
    return out, zero, mesh, layout, turns


def main(argv):
    arm = common.arg(argv, "--arm", "split")
    total, good, n = collections.Counter(), 0, 0
    for tag, record, g, dump in common.solves(common.arg(argv, "--limit", None, int), common.arg(argv, "--only")):
        out, zero, mesh, layout, turns = check(tag, g, dump, arm, "--compare" in argv)
        n += 1
        fails = {k: v for k, v in out.items() if v and k.split(":")[0] in ("stuck", "layout", "mesh", "match", "author") and "points whose fans" not in k}
        wanted = record.get("tq_implied_quads")
        if wanted is not None and int(round(wanted)) != out["info: quads by the layout"]:
            fails["quads differ from the quantizer's"] = 1
        good += not fails
        total.update(out)
        print(f"{tag} {arm}: {'HOLDS' if not fails else 'FAILS ' + str(fails)} held-lost {out['heldinfo: held edges that are no walls now']}", flush=True)
    print(f"\narm {arm}: reviewer's reading is the reviewer's layout on {good} of {n}")
    for k in sorted(total):
        print(f"  {k}: {total[k]}")


if __name__ == "__main__":
    main(sys.argv)
