# SPDX-License-Identifier: GPL-3.0-or-later
import sys, collections, importlib.util
sys.path.insert(0, "/tmp/disprove_c")
import mycheck, quadcert
def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); return m
new = load("/tmp/disprove_c/author_new/tmesh_check_new.py", "tmesh_check_new")
DIRECTIONS = new.DIRECTIONS
def trace(dump):
    """The revised walk (9f155566), copied only to print the path it objects to."""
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
        for e, end, o in node[3]: place[(e, end)] = (n, o)
    regular = {n: (not node[2]) or node[1] == 4 for n, node in nodes.items()}
    out = []
    for start, node in nodes.items():
        if not node[0]: continue
        for e0, end0, _ in node[3]:
            far, ordinal = place[(e0, 1 - end0)]
            if x[e0] == 0 and nodes[far][0] and far != start:
                out.append((start, "direct zero edge", far, [((far, 0, 0, 0), e0)]))
            for pinned in (0, 1):
                if pinned == 0 and x[e0] != 0: continue
                first = (far, (ordinal + 2) % 4, x[e0] if pinned == 1 else 0, 0, 1 if pinned == 0 else 0, (e0, 1 - end0))
                prev = {first: None}; via = {first: e0}
                queue = [first]; stop = False
                while queue and not stop:
                    cur = queue.pop()
                    n, turn, du, dv, sign, came = cur
                    if nodes[n][0] or not regular[n]: continue
                    moves = []
                    for e, end, o in nodes[n][3]:
                        heading = (o - turn) % 4
                        dx, dy = DIRECTIONS[heading]
                        along_pinned = (dx != 0) == (pinned == 0)
                        step = dx + dy
                        if along_pinned and (x[e] != 0 or (sign != 0 and step != sign)): continue
                        nu, nv = du + dx * x[e], dv + dy * x[e]
                        if abs(nu) > cap or abs(nv) > cap: continue
                        away = abs(nu) + abs(nv) > abs(du) + abs(dv) and (du, dv) != (0, 0)
                        moves.append((away, e, end, heading, dx, dy, along_pinned, step, nu, nv))
                    if any(not move[0] and (move[1], move[2]) != came for move in moves):
                        moves = [move for move in moves if not move[0]]
                    for away, e, end, heading, dx, dy, along_pinned, step, nu, nv in moves:
                        through = (dv == 0 and min(du, nu) <= 0 <= max(du, nu)) if dx else (du == 0 and min(dv, nv) <= 0 <= max(dv, nv))
                        hit = None
                        if through and edges[e][3] and start not in on_line[edges[e][4]]: hit = "line"
                        m, arrival = place[(e, 1 - end)]
                        if (nu, nv) == (0, 0) and nodes[m][0] and m != start: hit = "node"
                        state = (m, (arrival + 2 - heading) % 4, nu, nv, step if along_pinned else sign, (e, 1 - end))
                        if state not in prev:
                            prev[state] = cur; via[state] = e; queue.append(state)
                        if hit:
                            path = [(state, e)]; s = cur
                            while s is not None:
                                path.append((s, via[s])); s = prev[s]
                            out.append((start, hit + " pinned=%d" % pinned, m, path[::-1]))
                            stop = True; break
    return out
if __name__ == "__main__":
    run = "/home/claude/ar-work/runs/f1aa5d60e318+1695cfb9"
    for name, record, dump in mycheck.dumps(run, sys.argv[1]):
        if dump is None: continue
        r = new.check(dump)
        if not r["c3"]: continue
        nodes = {int(k): v for k, v in dump["nodes"].items()}
        edges = dump["edges"]
        uf = mycheck.UF()
        for e in edges:
            if e[6] == 0: uf.union(e[0], e[1])
        crit_at = collections.defaultdict(list)
        for n, v in nodes.items():
            if v[0]: crit_at[uf.find(n)].append((n, v[1]))
        res, _ = mycheck.analyze(dump)
        cert = quadcert.certificate(dump)
        print(name, "revised author's c3 =", r["c3"], "| mine V1/V2/V3/T:", res["V1_critical_nodes_together"], res["V2_critical_node_on_foreign_line"], res["V3_zero_run_to_critical"], res["T_fibres_not_contractible"], "| quad mesh defects:", quadcert.is_bad(cert), "faces", cert["faces"], "euler", cert["euler_quad"], cert["euler_tmesh"], "cones", record["tmesh_cones"], "critical", record["tq_critical_nodes"])
        for start, hit, m, path in trace(dump):
            print("   start %d %s hit %s at %d %s" % (start, nodes[start][:3], hit, m, nodes[m][:3]))
            for s, e in path:
                n = s[0]
                print("      edge %d x=%d crit=%d -> node %d %s (du,dv)=(%d,%d)  critical nodes at this node's place (zero edges): %s" % (e, edges[e][6], edges[e][3], n, nodes[n][:3], s[2], s[3], crit_at[uf.find(n)]))
