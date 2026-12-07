#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Quadami contributors
"""Are the critical nodes of a quantized layout separated, as Campen 2015 requires of a valid quantization? (research, TODO 5.7)

    separated.py RUN_DIR SET [NAMES] [--runs]

Campen 2015 (section 5) calls a quantization valid only if no two singularities have parametric distance zero
(and, with features, no point of a feature edge has distance zero from a singularity). Myles 2014 (proposition
4) needs every vertex to keep extended valence 3 or more. For every quantized solve the script counts, in the
layout the numbers define, the layout points that hold two or more critical nodes, and the critical nodes
that have two walls or fewer before step Z (a cone of valence 2 or 1, outside Myles 2014's proposition), with
the sizes of the cells round them.
"""
import collections
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", ".."))
import tmesh_embed as E   # noqa: E402
import tmesh_zero as Z    # noqa: E402


def main(argv):
    run_dir, set_name = argv[1], argv[2]
    wanted = argv[3].split(",") if len(argv) > 3 and not argv[3].startswith("--") else [""]
    total = collections.Counter()
    for name, index, record in E.records(run_dir, set_name):
        if not any(x in name for x in wanted) or not record.get("tq_dump"):
            continue
        g, dump = E.parse(record["tgeom"]), json.loads(record["tq_dump"])
        zero = Z.Zero(g, *Z.embeddings(g, "split"), dump)
        classes = collections.defaultdict(set)
        for n, v in zero.node_vertex.items():
            if v in zero.critical:
                classes[zero.find(("n", n))].add(v)
        shared = [sorted(v) for v in classes.values() if len(v) > 1]
        total["solves"] += 1
        total["solves with zero cells"] += any(0 in s for s in zero.size)
        total["solves with two or more critical nodes at one layout point"] += bool(shared)
        total["layout points that hold two or more critical nodes"] += len(shared)
        low = [v for v in zero.critical if zero.wdeg[v] <= 2 and not any(
            zero.directed.get((p, q)) is None for e in zero.wall if v in e for p, q in (tuple(e), tuple(e)[::-1]))]
        total["critical nodes"] += len(zero.critical)
        total["critical nodes with two walls or fewer (not on the mesh border)"] += len(low)
        total["solves with such a node"] += bool(low)
        for v in low:
            round_it = sorted({zero.size[zero.label[i]] for i, t in enumerate(zero.tris) if v in t and zero.label[i] is not None})
            zeros = [s for s in round_it if 0 in s]
            total["  such nodes with a zero cell beside them"] += bool(zeros)
            total["  such nodes with only zero cells round them"] += bool(zeros) and len(zeros) == len(round_it)
            if "--runs" in argv or wanted != [""]:
                print(f"{name}#{index}: critical node at vertex {v}, walls {zero.wdeg[v]}, sizes of the cells round it {round_it}")
        if shared and ("--runs" in argv or wanted != [""]):
            print(f"{name}#{index}: critical nodes {len(zero.critical)}; at one layout point: {shared}")
    print(f"{set_name}:")
    for k, v in total.items():
        print(f"  {k}: {v}")


if __name__ == "__main__":
    main(sys.argv)
