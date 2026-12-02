#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Second, independent route: build the quad mesh that the numbers imply and test that it is one.

Every cell becomes W x H unit squares; lattice points and unit segments on cell sides are glued
through the T-mesh edges they lie on (a zero-width cell glues its two long sides to each other).
The quantization describes a real integer-grid map exactly when the result is a manifold quad
mesh, with the surface's Euler number, whose vertex valences are the quarters of the cones (4
elsewhere), and with every critical node at a vertex of its own.
"""
import collections, sys
sys.path.insert(0, "/tmp/disprove_c")
import mycheck


def certificate(dump, x=None):
    nodes = {int(k): v for k, v in dump["nodes"].items()}
    edges, cells = dump["edges"], dump["cells"]
    if x is None:
        x = [e[6] for e in edges]
    out = collections.Counter()
    uf = mycheck.UF()
    def ev(e, t):
        if t == 0:
            return ("n", edges[e][0])
        if t == x[e]:
            return ("n", edges[e][1])
        return ("e", e, t)
    for e, edge in enumerate(edges):
        if x[e] == 0:
            uf.union(("n", edge[0]), ("n", edge[1]))
        if edge[0] == edge[1]:
            out["loop_edges"] += 1
    occ_count = collections.Counter()
    faces = []  # (corner keys, segment keys)
    for c, cell in enumerate(cells):
        W = sum(x[e] for e in cell[0][0])
        H = sum(x[e] for e in cell[1][0])
        def pt(side, q):
            if side == 0: return ("c", c, q, 0)
            if side == 1: return ("c", c, W, q)
            if side == 2: return ("c", c, W - q, H)
            return ("c", c, 0, H - q)
        def seg(side, q):
            if side == 0: return ("h", c, q, 0)
            if side == 1: return ("v", c, W, q)
            if side == 2: return ("h", c, W - q - 1, H)
            return ("v", c, 0, H - q - 1)
        for side in range(4):
            at = 0
            for e, j in zip(*cell[side]):
                occ_count[e] += 1
                forward = edges[e][0] == j
                for k in range(x[e] + 1):
                    uf.union(pt(side, at + k), ev(e, k if forward else x[e] - k))
                for k in range(x[e]):
                    uf.union(seg(side, at + k), ("s", e, k if forward else x[e] - k - 1))
                at += x[e]
            if at != (W if side % 2 == 0 else H):
                out["inconsistent_cells"] += 1
                return out
        for i in range(W):
            for j in range(H):
                faces.append(((("c", c, i, j), ("c", c, i + 1, j), ("c", c, i + 1, j + 1), ("c", c, i, j + 1)),
                              (("h", c, i, j), ("v", c, i + 1, j), ("h", c, i, j + 1), ("v", c, i, j))))
    out["faces"] = len(faces)
    border_segments = {uf.find(("s", e, t)) for e in range(len(edges)) if occ_count[e] == 1 for t in range(x[e])}
    seg_use = collections.defaultdict(list)
    corner_vertex = {}
    for f, (corners, segs) in enumerate(faces):
        for k in range(4):
            seg_use[uf.find(segs[k])].append((f, k))
            corner_vertex[(f, k)] = uf.find(corners[k])
    partner = {}
    for s, uses in seg_use.items():
        if len(uses) == 2:
            (f, k), (g, m) = uses
            partner[(f, k)] = (g, m)
            partner[(g, m)] = (f, k)
            a0, a1 = corner_vertex[(f, k)], corner_vertex[(f, (k + 1) % 4)]
            b0, b1 = corner_vertex[(g, m)], corner_vertex[(g, (m + 1) % 4)]
            if not (a0 == b1 and a1 == b0):
                out["segments_not_opposed"] += 1
        elif len(uses) == 1:
            if s in border_segments:
                out["border_segments"] += 1
            else:
                out["segments_used_once_inside"] += 1
        else:
            out["segments_used_%d_times" % len(uses)] += 1
    out["segments"] = len(seg_use)
    # fans
    fans = collections.defaultdict(list)  # vertex -> list of (length, closed)
    done = set()
    for start in corner_vertex:
        if start in done:
            continue
        # go backwards to the beginning of a chain, if open
        v = corner_vertex[start]
        chain = [start]
        done.add(start)
        closed = False
        cur = start
        ok = True
        while True:
            f, k = cur
            nxt = partner.get((f, (k - 1) % 4))
            if nxt is None:
                break
            if nxt == start:
                closed = True
                break
            if nxt in done:
                ok = False
                break
            if corner_vertex[nxt] != v:
                out["fan_changes_vertex"] += 1
                ok = False
                break
            done.add(nxt)
            chain.append(nxt)
            cur = nxt
        if not closed and ok:
            # extend the other way: predecessor p with partner[(pf, (pk-1)%4)] == chain[0]
            cur = start
            while True:
                f, k = cur
                prev = partner.get((f, k))  # the face across my leaving side
                if prev is None:
                    break
                g, m = prev
                p = (g, (m + 1) % 4)
                if p in done or corner_vertex[p] != v:
                    if p not in done:
                        out["fan_changes_vertex"] += 1
                    break
                done.add(p)
                chain.append(p)
                cur = p
        fans[v].append((len(chain), closed))
    out["vertices"] = len(fans)
    # expected valences
    critical_at = collections.defaultdict(list)
    nodes_at = collections.defaultdict(list)
    for n, node in nodes.items():
        v = uf.find(("n", n))
        nodes_at[v].append(n)
        if node[0]:
            critical_at[v].append(n)
        if v not in fans:
            out["nodes_on_no_face"] += 1
    for v, group in critical_at.items():
        if len(group) > 1:
            out["critical_nodes_sharing_a_vertex"] += len(group)
    for v, fl in fans.items():
        if len(fl) != 1:
            out["vertices_with_%d_fans" % len(fl)] += 1
            continue
        valence, closed = fl[0]
        odd = [n for n in nodes_at.get(v, ()) if nodes[n][2] and nodes[n][1] != 4]
        open_nodes = [n for n in nodes_at.get(v, ()) if not nodes[n][2]]
        if closed:
            if open_nodes:
                out["border_node_inside"] += 1
            if len(odd) > 1:
                out["two_cones_one_vertex"] += 1
            want = nodes[odd[0]][1] if odd else 4
            if valence != want:
                out["valence_wrong"] += 1
            out["cone_vertices"] += bool(odd)
        else:
            # quarters of a border node is not its number of sectors in the dump (seen: 3 or 4 on a
            # straight border), so the sectors are taken from the span of the arms' ordinals
            spans = {max(o for _, _, o in nodes[n][3]) - min(o for _, _, o in nodes[n][3]) for n in open_nodes}
            want = 2
            if len(spans) == 1:
                want = spans.pop()
            elif len(spans) > 1:
                out["border_nodes_disagree"] += 1
            if odd:
                out["cone_on_border_vertex"] += 1
            if valence != want:
                out["border_valence_wrong"] += 1
            out["border_vertices"] += 1
    # marked lines: a critical node may share a vertex only with segments/points of lines it is on
    on_line = collections.defaultdict(set)
    for edge in edges:
        if edge[3]:
            on_line[edge[4]].update(edge[:2])
    for e, edge in enumerate(edges):
        if not edge[3]:
            continue
        for t in range(x[e] + 1):
            for n in critical_at.get(uf.find(ev(e, t)), ()):
                if n not in on_line[edge[4]]:
                    out["critical_node_on_foreign_line"] += 1
    n_edges = len(seg_use)
    out["euler_quad"] = len(fans) - n_edges + len(faces)
    out["euler_tmesh"] = len(nodes) - len(edges) + len(cells)
    if out["euler_quad"] != out["euler_tmesh"]:
        out["euler_differs"] = 1
    return out


BAD = ("inconsistent_cells", "segments_not_opposed", "segments_used_once_inside", "fan_changes_vertex", "nodes_on_no_face",
       "critical_nodes_sharing_a_vertex", "border_node_inside", "two_cones_one_vertex", "valence_wrong",
       "cone_on_border_vertex", "border_valence_wrong", "critical_node_on_foreign_line", "euler_differs", "loop_edges")

def is_bad(out):
    return [k for k in out if out[k] and (k in BAD or k.startswith("segments_used_") and k != "segments_used_once_inside" or k.startswith("vertices_with_"))] 

if __name__ == "__main__":
    total = collections.Counter()
    bad_solves = 0
    for name, record, dump in mycheck.dumps(sys.argv[1], sys.argv[2]):
        if dump is None:
            continue
        if len(sys.argv) > 3 and not name.startswith(sys.argv[3]):
            continue
        out = certificate(dump)
        total["solves"] += 1
        for k, v in out.items():
            if k not in ("euler_quad", "euler_tmesh"):
                total[k] += v
        b = is_bad(out)
        if b:
            bad_solves += 1
            print("BAD", name, {k: out[k] for k in b}, "euler", out["euler_quad"], out["euler_tmesh"])
        if abs(out["faces"] - record["tq_implied_quads"]) > 1e-9:
            print("FACES differ from tq_implied_quads", name)
        if len(sys.argv) > 3:
            print(name, dict(out))
    print(sys.argv[1], sys.argv[2], "solves with a defect:", bad_solves)
    for k in sorted(total):
        print("  %-36s %9d" % (k, total[k]))
