# SPDX-License-Identifier: GPL-3.0-or-later
import sys, json, collections
sys.dont_write_bytecode = True
sys.path.insert(0, '/home/claude/quadami/tools/bench')
import tmesh_embed as E
run = '/home/claude/ar-work/runs/7d1b6062a7c5+e4f180e8'
C = collections.Counter()
for name in ('prim_cone_open/quality-t1000/u0', 'prim_cylinder_open/quality-t1000/u0', 'prim_cone_open/quality-t5000/u0', 'prim_cylinder_open/quality-t5000/u0'):
    for line in open(f"{run}/primitives/{name}/stages.jsonl"):
        if '"tgeom"' in line:
            r = json.loads(line); break
    g = E.parse(r['tgeom']); d = json.loads(r['tq_dump'])
    for n, v in d['nodes'].items():
        if v[2] == 0:
            ords = [x[2] for x in v[3]]
            C[(f"tracer kind {g['nodes'][int(n)][0]}", f"critical {v[0]}", f"quarters {v[1]}", f"ordinals {sorted(ords)}", f"arcs one-sided {sorted(g['arcs'][x[0]][3] for x in v[3])}")] += 1
for k, v in sorted(C.items()): print(v, k)
