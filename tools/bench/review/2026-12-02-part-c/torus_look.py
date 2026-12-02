# SPDX-License-Identifier: GPL-3.0-or-later
import sys, collections
sys.path.insert(0, "/tmp/disprove_c"); sys.path.insert(0, "/home/claude/quadami/tools/bench")
import mycheck, tmesh_check, port_valid, quadcert, fuzz
run = "/home/claude/ar-work/runs/f1aa5d60e318+1695cfb9"
shapes = collections.Counter(); blind = collections.Counter()
shown = 0
for name, record, dump in mycheck.dumps(run, "closed"):
    if dump is None or not name.startswith("torus"): continue
    nodes = {int(k): v for k, v in dump["nodes"].items()}
    edges = dump["edges"]
    crit = [n for n, v in nodes.items() if v[0]]
    key = (len(nodes), len(edges), len(dump["cells"]), len(crit))
    shapes[(name.split("/")[0],) + key] += 1
    zero = [0] * len(edges)
    a = tmesh_check.check(fuzz.with_x(dump, zero))
    p = port_valid.Port(dump).valid(zero)
    blind[(name.split("/")[0], "author passes all-zero" if a["c3"] == 0 else "author flags all-zero", "valid() passes all-zero" if p else "valid() refuses all-zero")] += 1
    if a["c3"] == 0 and shown < 2:
        shown += 1
        print(name, {k: record[k] for k in ("tmesh_cones", "tmesh_start_points", "tq_loops", "tq_loops_under_three", "tq_kept", "tq_refused_invalid", "tq_ideal_quads", "tq_implied_quads")})
        for n, v in nodes.items(): print("  node", n, v)
        for i, e in enumerate(edges): print("  edge", i, e)
        for c, cell in enumerate(dump["cells"]): print("  cell", c, cell)
for k in sorted(shapes): print(k, shapes[k])
for k in sorted(blind): print(k, blind[k])
