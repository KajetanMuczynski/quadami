#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Quadami contributors
# Written by the fresh reviewer of docs/research/tracks/order-free-z.md (2026-12-08), copied unchanged but for
# this header and the import paths. Research probe, not part of the pipeline.
"""run_counts.py RUN_DIR SET [--sample N SEED] [--compare]
My counts per solve; with --compare, classes.py's study() is called on the same dump and every shared count compared,
and the partition is compared with tmesh_zero.Zero.layout (called on a stub) and with the probe's linking rule."""
import sys, json, collections, random, types
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[3]))
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[1]))
import tmesh_embed as E
import rev

def zero_layout(dump):
    import tmesh_zero as Z
    stub = types.SimpleNamespace(x=[e[6] for e in dump["edges"]], edges=dump["edges"], cells=dump["cells"], count=collections.Counter())
    Z.Zero.layout(stub)
    return stub

MAP = {  # mine -> classes.py's key
 "zero strips": "zero strips", "zero unit quads": "zero unit quads", "cells of size zero both ways": "cells of size zero both ways",
 "fibres": "fibres", "A2: closed chains of zero unit quads": "closed chains of zero unit quads (A2)",
 "A4: fibres with no end on a cell of non-zero size": "fibres with no end on a cell of non-zero size (A4)",
 "fibres with one end on the mesh border": "fibres with one end on the mesh border",
 "folds: fibres that cross one strip twice": "fibres that cross one strip twice (a fold)", "deepest fibre": "deepest fibre",
 "zero strips whose own line meets a class twice": "zero strips whose own line meets a class twice",
 "classes of more than one lattice point": "classes of more than one lattice point",
 "classes with two or more nodes": "classes with two or more nodes",
 "classes with two or more critical nodes (A3)": "classes with two or more critical nodes (A3)",
 "A1: classes with first homology (GF2)": "classes that are not trees (A1)",
 "fibres that cross 1 zero strips": "fibres that cross 1 zero strips", "fibres that cross 2 zero strips": "fibres that cross 2 zero strips",
 "fibres that cross 3 zero strips": "fibres that cross 3 zero strips", "fibres that cross 4+ zero strips": "fibres that cross 4+ zero strips",
}

def main(argv):
    run_dir, set_name = argv[1], argv[2]
    recs = [(n, i, r) for n, i, r in E.records(run_dir, set_name) if r.get("tq_dump")]
    if "--sample" in argv:
        k = argv.index("--sample"); n, seed = int(argv[k+1]), int(argv[k+2])
        recs = random.Random(seed).sample(recs, min(n, len(recs)))
    compare = "--compare" in argv
    if compare:
        import classes
    total, diff = collections.Counter(), collections.Counter()
    for name, index, rec in recs:
        dump = json.loads(rec["tq_dump"])
        m = rev.Model(dump)
        out = collections.Counter()
        out.update(m.classes()); out.update(m.fibres()); out.update(m.layout()); out.update(m.bad)
        for rule in ("C", "low", "first", "last", "mid", "random"):
            bad, _, _ = m.regions(rule, seed=1)
            out[f"Z'3 regions that are no disc, kept wall '{rule}'"] = len(bad)
            out[f"solves with a Z'3 region that is no disc, kept wall '{rule}'"] = bool(bad)
            if bad and "--runs" in argv:
                print(f"   {name}#{index} rule {rule}: non-disc D_P {bad}")
        out["solves"] = 1
        out["solves with border"] = bool(out["layout: unit edges with one side (border)"])
        out["solves where layout chi != T-mesh chi"] = out["layout chi"] != out["T-mesh chi"]
        out["solves where complex chi != T-mesh chi (my model wrong)"] = out["complex chi"] != out["T-mesh chi"]
        out["solves with a fold"] = out["folds: fibres that cross one strip twice"] > 0
        out["classes that touch the mesh border at 2+ lattice points"] = sum(len(v) > 1 for v in m.border_classes.values())
        out["solves where A0, A1, A2, A4 hold"] = not (out["A0: cells whose opposite sides differ"] or out["A1: classes with first homology (GF2)"] or out["A2: closed chains of zero unit quads"] or out["A4: fibres with no end on a cell of non-zero size"])
        if compare:
            theirs = classes.study(dump)
            for mine, th in MAP.items():
                if out[mine] != theirs[th]:
                    diff[mine] += 1
                    print(f"DIFF {name}#{index}: {mine}: mine {out[mine]} probe {theirs[th]}")
            diff["solves compared"] += 1
            z = zero_layout(dump)
            pu = rev.probe_style_partition(dump)
            out["solves where my classes != step Z's layout partition"] = not rev.same_partition(m.points, m.uf.find, z.find)
            out["solves where the probe's linking rule != step Z's layout partition"] = not rev.same_partition(m.points, pu.find, z.find)
            sizes_same = all(tuple(m.size[c]) == tuple(z.size[c]) for c in range(len(m.size)))
            out["solves where cell sizes differ from step Z's"] = not sizes_same
        if "--runs" in argv:
            print(name, index, {k: v for k, v in out.items() if v and ("A" in k[:2] or "fold" in k or "no disc" in k)})
        for k, v in out.items():
            total[k] = max(total[k], v) if k == "deepest fibre" else total[k] + v
    for k in sorted(total):
        if k not in ("layout chi", "T-mesh chi", "complex chi"):
            print(f"  {k}: {total[k]}")
    if compare:
        print("  count differences from classes.py:", {k: v for k, v in diff.items()} )

if __name__ == "__main__":
    main(sys.argv)
