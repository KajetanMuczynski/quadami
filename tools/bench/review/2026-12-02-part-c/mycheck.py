#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Reviewer's own check of a tq_dump. Shares no code with tmesh_check.py or the quantizer.

Validity from the definition: the quantized lengths turn every cell into a W x H rectangle
(a segment or a point when W or H is 0). Two points of the surface are "at distance zero"
when a path of zero length joins them: along zero-length edges, across a zero-width cell at
a fixed height, across a zero-height cell at a fixed abscissa, or anywhere inside a 0x0 cell.
The classes of that relation are the fibres of the map surface -> quantized complex.
  V1  two critical nodes in one fibre
  V2  a critical node in a fibre with a point of a critical edge whose line it is not on
  V3  (rule M1) a straight run of zero edges from a critical node to a critical node
  T   (stronger than the claim) a fibre that is not contractible: Euler number != 1
Lengths are doubled first so that half-way points of edges are lattice points too.
"""
import collections, json, pathlib, sys


class UF:
    def __init__(self):
        self.p = {}
    def find(self, a):
        p = self.p
        if a not in p:
            p[a] = a
            return a
        r = a
        while p[r] != r:
            r = p[r]
        while p[a] != r:
            p[a], a = r, p[a]
        return r
    def union(self, a, b):
        a, b = self.find(a), self.find(b)
        if a != b:
            self.p[a] = b


def structure(dump):
    """Sanity of the dump itself. Returns list of problems."""
    nodes = {int(k): v for k, v in dump["nodes"].items()}
    edges, cells = dump["edges"], dump["cells"]
    bad = []
    occ = collections.Counter()
    for c, cell in enumerate(cells):
        if len(cell) != 4:
            bad.append(("cell sides", c))
        prev_end = None
        first_start = None
        for s, (es, js) in enumerate(cell):
            if len(es) != len(js) or not es:
                bad.append(("side lists", c, s))
                continue
            for i, (e, j) in enumerate(zip(es, js)):
                occ[e] += 1
                n0, n1 = edges[e][0], edges[e][1]
                if j not in (n0, n1):
                    bad.append(("junction not on edge", c, s, i))
                    continue
                end = n1 if j == n0 else n0
                if n0 == n1:
                    end = n0
                if prev_end is not None and prev_end != j:
                    bad.append(("side not a chain", c, s, i))
                if first_start is None:
                    first_start = j
                prev_end = end
        if prev_end != first_start:
            bad.append(("cell border not closed", c))
    for e in range(len(edges)):
        if occ[e] not in (1, 2):
            bad.append(("edge on %d cell sides" % occ[e], e))
    seen = collections.Counter()
    for n, node in nodes.items():
        for e, end, o in node[3]:
            seen[(e, end)] += 1
            if edges[e][end] != n:
                bad.append(("node entry mismatch", n, e))
    for e in range(len(edges)):
        for end in (0, 1):
            if seen[(e, end)] != 1:
                bad.append(("edge end listed %d times" % seen[(e, end)], e, end))
    return bad


def analyze(dump, x=None, want_detail=False):
    nodes = {int(k): v for k, v in dump["nodes"].items()}
    edges, cells = dump["edges"], dump["cells"]
    if x is None:
        x = [e[6] for e in edges]
    res = collections.Counter()
    detail = collections.defaultdict(list)
    # C2, C4
    for i, e in enumerate(edges):
        if not (type(x[i]) is int and x[i] >= 0):
            res["c2"] += 1
        if not (type(e[5]) is int and e[5] >= 1):
            res["c4"] += 1
    if res["c2"]:
        return res, detail
    # C1 (and on the stage I numbers)
    dims = []
    implied = 0
    ideal = 0.0
    for c, cell in enumerate(cells):
        s = [sum(x[e] for e in side[0]) for side in cell]
        s1 = [sum(edges[e][5] for e in side[0]) for side in cell]
        si = [sum(edges[e][2] for e in side[0]) for side in cell]
        if s[0] != s[2] or s[1] != s[3]:
            res["c1"] += 1
        if s1[0] != s1[2] or s1[1] != s1[3]:
            res["c1_stage1"] += 1
        dims.append((s[0], s[1]))
        implied += s[0] * s[1]
        ideal += si[0] * si[1]
        res["ideal_side_mismatch"] += abs(si[0] - si[2]) > 1e-6 * max(1, si[0]) or abs(si[1] - si[3]) > 1e-6 * max(1, si[1])
        res["cells_zero_area"] += s[0] * s[1] == 0
        res["cells_0x0"] += s[0] == 0 and s[1] == 0
    res["implied"] = implied
    detail["ideal"] = ideal
    if res["c1"]:
        return res, detail
    X = [2 * v for v in x]
    uf = UF()
    V = set()
    one_cells = []
    for n in nodes:
        V.add(("n", n))
    for e, edge in enumerate(edges):
        for t in range(1, X[e]):
            V.add(("e", e, t))
        if X[e] == 0:
            one_cells.append((("n", edge[0]), ("n", edge[1])))

    def point(cell, side, q):
        es, js = cell[side]
        at = 0
        for e, j in zip(es, js):
            to = at + X[e]
            if q == at:
                return ("n", j)
            if at < q < to:
                forward = edges[e][0] == j
                t = q - at if forward else X[e] - (q - at)
                return ("e", e, t)
            at = to
        # q == total: the node after the last edge
        e, j = es[-1], js[-1]
        end = edges[e][1] if edges[e][0] == j else edges[e][0]
        assert q == at, (q, at)
        return ("n", end)

    two_cells = []
    for c, cell in enumerate(cells):
        W, H = 2 * dims[c][0], 2 * dims[c][1]
        if W == 0 and H == 0:
            two_cells.append(("n", cell[0][1][0]))
        elif W == 0:
            for j in range(1, H):
                one_cells.append((point(cell, 1, j), point(cell, 3, H - j)))
        elif H == 0:
            for j in range(1, W):
                one_cells.append((point(cell, 0, j), point(cell, 2, W - j)))
    for a, b in one_cells:
        assert a in V and b in V, (a, b)
        uf.union(a, b)
    comp = collections.defaultdict(lambda: [0, 0, 0])
    for v in V:
        comp[uf.find(v)][0] += 1
    for a, b in one_cells:
        comp[uf.find(a)][1] += 1
    for a in two_cells:
        comp[uf.find(a)][2] += 1
    for root, (v, e, f) in comp.items():
        if v - e + f != 1:
            res["T_fibres_not_contractible"] += 1
            detail["T"].append((root, v, e, f))
    # V1
    crit_in = collections.defaultdict(list)
    for n, node in nodes.items():
        if node[0]:
            crit_in[uf.find(("n", n))].append(n)
    for root, group in crit_in.items():
        if len(group) > 1:
            res["V1_critical_nodes_together"] += len(group)
            detail["V1"].append(group)
    # V2
    on_line = collections.defaultdict(set)
    for edge in edges:
        if edge[3]:
            on_line[edge[4]].update(edge[:2])
    v2 = set()
    same_line = set()
    for e, edge in enumerate(edges):
        if not edge[3]:
            continue
        pts = [("n", edge[0]), ("n", edge[1])] + [("e", e, t) for t in range(1, X[e])]
        for root in {uf.find(p) for p in pts}:
            for i in crit_in.get(root, ()):
                if i not in on_line[edge[4]]:
                    v2.add((i, e))
                elif i not in edge[:2]:
                    same_line.add((i, e))
    res["V2_critical_node_on_foreign_line"] = len({i for i, _ in v2})
    detail["V2"] = sorted(v2)
    # V3 (M1) and the legitimate same-line coincidences
    place = {}
    for n, node in nodes.items():
        for e, end, o in node[3]:
            place[(e, end)] = (n, o)
    def straight(n, o):
        node = nodes[n]
        if node[2] and node[1] != 4:
            return None
        nxt = [(f, g) for f, g, oo in node[3] if oo >= 0 and o >= 0 and abs(oo - o) == 2]
        return nxt[0] if nxt else None
    v3 = set()
    for n, node in nodes.items():
        if not node[0]:
            continue
        for e, end, o in node[3]:
            for _ in range(len(edges) + 2):
                same_line.discard((n, e))
                if x[e] != 0:
                    break
                far, fo = place[(e, 1 - end)]
                if nodes[far][0]:
                    v3.add(n)
                    break
                nxt = straight(far, fo)
                if nxt is None:
                    break
                e, end = nxt
    res["V3_zero_run_to_critical"] = len(v3)
    res["same_line_return"] = len(same_line)
    detail["same_line"] = sorted(same_line)
    # closed straight loops of total length 0, through any node
    return res, detail


def dumps(run_dir, set_name):
    root = pathlib.Path(run_dir) / set_name
    for path in sorted(root.glob("*/*/u*/stages.jsonl")):
        k = 0
        for line in path.read_text().splitlines():
            if '"tmesh_traced"' not in line:
                continue
            record = json.loads(line)
            if "tq_dump" in record:
                yield str(path.parent.relative_to(root)) + "#%d" % k, record, json.loads(record["tq_dump"])
            else:
                yield str(path.parent.relative_to(root)) + "#%d" % k, record, None
            k += 1


if __name__ == "__main__":
    total = collections.Counter()
    solves = collections.Counter()
    for name, record, dump in dumps(sys.argv[1], sys.argv[2]):
        total["cover_solves"] += 1
        if dump is None:
            total["no_dump"] += 1
            total["traced_no_dump"] += record.get("tmesh_traced") == 1
            continue
        total["dumps"] += 1
        total["failure_%d" % int(record["tq_failure"])] += 1
        bad = structure(dump)
        if bad:
            total["structure_problems"] += len(bad)
            print("STRUCTURE", name, bad[:5])
        res, detail = analyze(dump)
        for key in ("c1", "c2", "c4", "c1_stage1", "V1_critical_nodes_together", "V2_critical_node_on_foreign_line",
                    "V3_zero_run_to_critical", "T_fibres_not_contractible", "same_line_return", "ideal_side_mismatch",
                    "cells_zero_area", "cells_0x0"):
            total[key] += res[key]
            solves[key] += res[key] > 0
        total["cells"] += len(dump["cells"])
        total["edges"] += len(dump["edges"])
        total["zero_edges"] += sum(1 for e in dump["edges"] if e[6] == 0)
        total["critical_nodes"] += sum(1 for n in dump["nodes"].values() if n[0])
        # reported numbers
        if abs(res["implied"] - record["tq_implied_quads"]) > 1e-9:
            total["implied_differs"] += 1
            print("IMPLIED", name, res["implied"], record["tq_implied_quads"])
        if abs(detail["ideal"] - record["tq_ideal_quads"]) > 1e-6 * max(1.0, record["tq_ideal_quads"]):
            total["ideal_differs"] += 1
            print("IDEAL", name, detail["ideal"], record["tq_ideal_quads"])
        if int(record["tq_zero_edges"]) != sum(1 for e in dump["edges"] if e[6] == 0):
            total["zero_edges_differ"] += 1
        for key in ("V1", "V2", "T", "same_line"):
            if detail[key] and len(sys.argv) > 3:
                print(key, name, detail[key][:6])
    print(sys.argv[1], sys.argv[2])
    for key in sorted(total):
        print("  %-36s %8d   solves %d" % (key, total[key], solves.get(key, 0)))
