#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Quadami contributors
"""Rule P6 of part D measured (research, TODO 5.7): the three keep-valid step rules of the repair class
on the per-cell starts of tmesh_cellmap.py, both embeddings.

    untangle_steps.py RUN_DIR SET DRIVER SCRATCH_DIR [--only SUBSTRING] [--out FILE]

DRIVER is tools/bench/bench/untangle_steps.cpp compiled as its header says. One line of JSON per
solve, embedding and rule goes to FILE (default: stdout); a table of sums at the end.
"""
import collections
import json
import os
import subprocess
import sys

import tmesh_cellmap as C
import tmesh_embed as E


def main(argv):
    run_dir, set_name, driver, scratch = argv[1:5]
    only = argv[argv.index("--only") + 1] if "--only" in argv else ""
    out = open(argv[argv.index("--out") + 1], "a") if "--out" in argv else sys.stdout
    stop = [argv[argv.index("--stop") + 1]] if "--stop" in argv else []  # the driver's stop tolerance, a diagnostic
    total = collections.defaultdict(collections.Counter)
    shape = collections.defaultdict(collections.Counter)
    for name, index, record in E.records(run_dir, set_name):
        if not record.get("tq_dump") or only not in name:
            continue
        g, dump = E.parse(record["tgeom"]), json.loads(record["tq_dump"])
        mesh = E.Split(g).build()
        tris, parent, arc_of, node_vertex, left, refusals, largest = E.snap(mesh)
        arms = [("split", C.CellMaps(g, mesh.pos, mesh.tris, mesh.tuv, mesh.arc_of, mesh.node_vertex, dump, 5).run()),
                ("snap", C.CellMaps(g, mesh.pos, tris, E.snap.tuv, arc_of, node_vertex, dump, 5).run())]
        if "--mixed" in argv:  # addendum 5: collapses only within a share of the host edge
            arms = [arms[0]]
            for label, reach in (("mix-10", 0.10), ("mix-25", 0.25), ("snap", None)):
                tris, parent, arc_of, node_vertex, left, refusals, largest = E.snap(mesh, reach)
                bad, numbers = E.check(g, mesh.pos, tris, arc_of, node_vertex)
                maps = C.CellMaps(g, mesh.pos, tris, E.snap.tuv, arc_of, node_vertex, dump, 5).run()
                shape[label].update({"solves": 1, "E1 failures": len(bad), "triangles": numbers["triangles"], "under 1 degree": numbers["under_1_degree"],
                                     "T1 not positive": maps.count["triangles not positive"], "cells not mapped": len(g["cells"]) - maps.count["cells mapped"]})
                arms.append((label, maps))
            bad, numbers = E.check(g, mesh.pos, mesh.tris, mesh.arc_of, mesh.node_vertex)
            shape["split"].update({"solves": 1, "E1 failures": len(bad), "triangles": numbers["triangles"], "under 1 degree": numbers["under_1_degree"],
                                   "T1 not positive": arms[0][1].count["triangles not positive"], "cells not mapped": len(g["cells"]) - arms[0][1].count["cells mapped"]})
        for arm, maps in arms:
            path = os.path.join(scratch, "problem.txt")
            C.write_problem(maps, path)
            for rule in ((3,) if "--mixed" in argv else (1, 2, 3)):
                done = subprocess.run([driver, path, str(rule)] + stop, capture_output=True, text=True)
                if done.returncode != 0:
                    total[(arm, rule)]["driver failed"] += 1
                    continue
                stats = json.loads(done.stdout)
                stats.update({"solve": f"{name}#{index}", "arm": arm})
                out.write(json.dumps(stats) + "\n")
                out.flush()
                t = total[(arm, rule)]
                t["solves"] += 1
                for key in ("rounds", "small_steps", "cut_by_validity", "inverted_after", "converged"):
                    t[key] += stats[key]
                t["energy_start"] += stats["energy_start"]
                t["energy_end"] += stats["energy_end"]
                t["seconds"] += stats["seconds"]
                t["ended_higher"] += stats["energy_end"] > stats["energy_start"]
            os.remove(path)
    for arm, numbers in shape.items():
        print(f"{arm:7} {dict(numbers)}", file=sys.stderr)
    names = {1: "H0 halve, valid only", 2: "H1 halve, valid + Armijo", 3: "R first-inversion bound"}
    for (arm, rule), t in sorted(total.items()):
        print(f"{arm:5} {names[rule]:26} solves {t['solves']:3} rounds {t['rounds']:6} under 0.01: {t['small_steps']:5} cut by validity: {t['cut_by_validity']:5} "
              f"energy {t['energy_start']:.6g} -> {t['energy_end']:.6g} ended higher: {t['ended_higher']} flipped at end: {t['inverted_after']} "
              f"stopped by its own rule: {t['converged']} time {t['seconds']:.0f} s", file=sys.stderr)


if __name__ == "__main__":
    main(sys.argv)
