# SPDX-License-Identifier: GPL-3.0-or-later
import sys, collections
sys.path.insert(0, "/tmp/disprove_c"); sys.path.insert(0, "/home/claude/quadami/tools/bench")
import mycheck, trace_author, quadcert
run = "/home/claude/ar-work/runs/f1aa5d60e318+1695cfb9"
for want in ("ellipsoid_0.4_0.003/fast-t150/u4", "ellipsoid_0.4_0.01/quality-t150/u2", "ellipsoid_0.4_0.1/quality-t150/u3"):
    for name, record, dump in mycheck.dumps(run, "closed"):
        if dump is None or not name.startswith(want): continue
        nodes = {int(k): v for k, v in dump["nodes"].items()}
        edges = dump["edges"]
        # fibres by plain zero-length edges are enough to show the point
        uf = mycheck.UF()
        for e in edges:
            if e[6] == 0: uf.union(e[0], e[1])
        cone_at = collections.defaultdict(list)
        for n, v in nodes.items():
            if v[0]: cone_at[uf.find(n)].append((n, v[1]))
        res, detail = mycheck.analyze(dump)
        cert = quadcert.certificate(dump)
        print(name, "| my fibre check V1/V2/V3/T:", res["V1_critical_nodes_together"], res["V2_critical_node_on_foreign_line"], res["V3_zero_run_to_critical"], res["T_fibres_not_contractible"],
              "| quad mesh defects:", quadcert.is_bad(cert), "faces", cert["faces"], "euler", cert["euler_quad"], cert["euler_tmesh"],
              "| kept", record["tq_kept"], "refused invalid", record["tq_refused_invalid"])
        for start, hit, m, path in trace_author.trace(dump):
            inter = [s[0] for s, e in path[:-1]]
            through = [(n, cone_at[uf.find(n)]) for n in inter if cone_at[uf.find(n)]]
            us = [abs(s[2]) + abs(s[3]) for s, e in path]
            mono = all(b >= a for a, b in zip(us, us[1:]))
            print("   author: start %d (quarters %d) meets %s %d (quarters %d); path of %d edges, distance along it %s, monotone %s" % (
                start, nodes[start][1], hit, m, nodes[m][1], len(path), us, mono))
            print("      regular nodes on the path that sit on a critical node (zero edge between them):", through)
