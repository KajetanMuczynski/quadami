# SPDX-License-Identifier: GPL-3.0-or-later
import sys, json, collections
sys.path.insert(0, "/tmp/disprove_c")
import mycheck
run, set_name, want = sys.argv[1:4]
watch = [int(a) for a in sys.argv[4:]]
for name, record, dump in mycheck.dumps(run, set_name):
    if dump is None or not name.startswith(want): continue
    nodes = {int(k): v for k, v in dump["nodes"].items()}
    edges = dump["edges"]; cells = dump["cells"]
    x = [e[6] for e in edges]
    # zero-edge components of nodes (plain)
    uf = mycheck.UF()
    for e in edges:
        if e[6] == 0: uf.union(e[0], e[1])
    groups = collections.defaultdict(list)
    for n in nodes: groups[uf.find(n)].append(n)
    for n in watch:
        g = groups[uf.find(n)]
        print("node", n, nodes[n], "zero-edge group:", [(m, nodes[m][0], nodes[m][1]) for m in g])
    print("critical nodes:", [(n, v[1], v[2], len(v[3])) for n, v in nodes.items() if v[0]])
    for c, cell in enumerate(cells):
        ns = {j for side in cell for j in side[1]}
        if ns & set(watch):
            print("cell", c, "WxH", sum(x[e] for e in cell[0][0]), sum(x[e] for e in cell[1][0]))
            for s, (es, js) in enumerate(cell):
                print("   side", s, [(j, "e%d" % e, x[e]) for e, j in zip(es, js)])
