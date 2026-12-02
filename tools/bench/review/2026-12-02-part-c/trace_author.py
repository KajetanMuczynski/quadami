# SPDX-License-Identifier: GPL-3.0-or-later
import sys, json, collections
sys.path.insert(0, "/tmp/disprove_c")
import mycheck
DIRECTIONS = ((1, 0), (0, 1), (-1, 0), (0, -1))
def trace(dump):
    """The author's C3 walk, copied only to print the path it objects to."""
    nodes = {int(k): v for k, v in dump["nodes"].items()}
    edges = dump["edges"]; cells = dump["cells"]
    x = [e[6] for e in edges]
    longest = 1
    for cell in cells:
        sums = [sum(x[e] for e in side[0]) for side in cell]
        longest = max(longest, *sums)
    cap = 2 * longest
    on_line = collections.defaultdict(set)
    for edge in edges:
        if edge[3]: on_line[edge[4]].update(edge[:2])
    place = {}
    for n, node in nodes.items():
        for e, end, o in node[3]:
            place[(e, end)] = (n, o)
    regular = {n: (not node[2]) or node[1] == 4 for n, node in nodes.items()}
    out = []
    for start, node in nodes.items():
        if not node[0]: continue
        for e0, end0, _ in node[3]:
            far, ordinal = place[(e0, 1 - end0)]
            first = (far, (ordinal + 2) % 4, x[e0], 0)
            prev = {first: None}
            via = {first: e0}
            queue = [first]
            while queue:
                n, turn, du, dv = queue.pop()
                if nodes[n][0] or not regular[n]: continue
                for e, end, o in nodes[n][3]:
                    heading = (o - turn) % 4
                    dx, dy = DIRECTIONS[heading]
                    nu, nv = du + dx * x[e], dv + dy * x[e]
                    if (nu != 0 and nv != 0) or abs(nu) > cap or abs(nv) > cap: continue
                    through = (dv == 0 and min(du, nu) <= 0 <= max(du, nu)) if dx else (du == 0 and min(dv, nv) <= 0 <= max(dv, nv))
                    m, arrival = place[(e, 1 - end)]
                    state = (m, (arrival + 2 - heading) % 4, nu, nv)
                    hit = None
                    if through and edges[e][3] and start not in on_line[edges[e][4]]: hit = "line"
                    if (nu, nv) == (0, 0) and nodes[m][0] and m != start: hit = "node"
                    if state not in prev:
                        prev[state] = (n, turn, du, dv); via[state] = e
                        queue.append(state)
                    if hit:
                        path = []; s = state
                        if prev.get(s) != (n, turn, du, dv):
                            path.append((s, e)); s = (n, turn, du, dv)
                        while s is not None:
                            path.append((s, via[s])); s = prev[s]
                        out.append((start, hit, m, path[::-1]))
                        queue = []
                        break
    return out
if __name__ == "__main__":
    run, set_name, want = sys.argv[1:4]
    for name, record, dump in mycheck.dumps(run, set_name):
        if dump is None or not name.startswith(want): continue
        nodes = {int(k): v for k, v in dump["nodes"].items()}
        edges = dump["edges"]
        print(name, "nodes", len(nodes), "edges", len(edges), "cells", len(dump["cells"]), "cones", record["tmesh_cones"], "crit", record["tq_critical_nodes"])
        for start, hit, m, path in trace(dump):
            print(" start", start, nodes[start][:3], "hit", hit, "at", m, nodes[m][:3])
            for (n, turn, du, dv), e in path:
                print("    edge %d x=%d ideal=%.3f crit=%d -> node %d %s (du,dv)=(%d,%d)" % (e, edges[e][6], edges[e][2], edges[e][3], n, nodes[n][:3], du, dv))
