# SPDX-License-Identifier: GPL-3.0-or-later
import sys, collections
sys.path.insert(0, "/tmp/disprove_c")
import mycheck
for name, record, dump in mycheck.dumps(sys.argv[1], sys.argv[2]):
    if dump is None or not name.startswith(sys.argv[3]): continue
    nodes = {int(k): v for k, v in dump["nodes"].items()}
    edges = dump["edges"]
    occ = collections.Counter(e for cell in dump["cells"] for side in cell for e in side[0])
    c = collections.Counter()
    for n, v in nodes.items():
        if not v[2]:
            arms = [(e, o, edges[e][6], edges[e][3], occ[e]) for e, end, o in v[3]]
            c[(v[0], v[1], len(v[3]))] += 1
            if v[0] or v[1] != 2: print(n, v[:3], arms)
    print(name, "open nodes (critical, quarters, arms):", dict(c), "start points", record["tmesh_start_points"], "cones", record["tmesh_cones"])
    break
