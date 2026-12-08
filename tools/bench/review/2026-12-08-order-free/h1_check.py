#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Quadami contributors
"""Lines H-2 and H-3 of rule H1 (docs/research/tracks/order-free-z.md, 0c) (research, TODO 5.7).

    h1_check.py solve RUN_DIR SET NAME FIRST LAST       H-2: first orders FIRST..LAST, one order each
    h1_check.py draws RUN_DIR SET ROWS.jsonl            H-3: the stored draws, as the gate runs step Z

Both with the pipeline's own class (tmesh_zero.Zero), rule H1 off and on. Ended runs are judged by lines Z1,
Z2 and Z4 with the calls of tmesh_runs.py."""
import sys, json, collections, pathlib
HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
import tmesh_embed as E
import tmesh_zero as Z


def run(g, dump, rule, first=None):
    zero = Z.Zero(g, *Z.embeddings(g, "split"), dump)
    zero.hairpin_first = rule
    if first is not None:
        zero.first_order, zero.orders = first, 1
    reason = zero.run()
    if reason:
        return reason, zero
    reading, bad1 = zero.read()
    whole = len(reading) == sum(0 not in s for s in zero.size)
    bad2 = Z.z2(zero, dump, reading) if whole else collections.Counter()
    z4 = zero.count["walls of length zero left that are not held (Z4)"]
    ok = whole and not bad1 and not bad2 and not z4
    return ("ends, Z1 Z2 Z4 hold" if ok else "ends, a line fails: " + str(sorted(set(bad1) | set(bad2)) + (["Z4"] if z4 else []) + ([] if whole else ["not whole"]))), zero


def main(argv):
    mode, run_dir, set_name = argv[1], argv[2], argv[3]
    tally = collections.Counter()
    recs = {(name, index): rec for name, index, rec in E.records(run_dir, set_name) if rec.get("tq_dump")}
    if mode == "solve":
        only, lo, hi = argv[4], int(argv[5]), int(argv[6])
        for (name, index), rec in recs.items():
            if only not in name:
                continue
            g, dump = E.parse(rec["tgeom"]), json.loads(rec["tq_dump"])
            for first in range(lo, hi + 1):
                for rule in (False, True):
                    verdict, zero = run(g, dump, rule, first)
                    tally[("H1 on " if rule else "H1 off", verdict[:60])] += 1
                    if rule:
                        tally[("H1 on ", "hairpin strips: %d" % zero.count["hairpin strips (H1)"])] += 1
    else:
        rows = [r for r in map(json.loads, open(argv[4])) if "x" in r]
        worse = 0
        for r in rows:
            rec = recs[(r["name"], r["index"])]
            dump = json.loads(rec["tq_dump"])
            dump["edges"] = [e[:6] + [r["x"][i]] for i, e in enumerate(dump["edges"])]
            g = E.parse(rec["tgeom"])
            off, _ = run(g, dump, False)
            on, zero = run(g, dump, True)
            tally[("H1 off", off[:60])] += 1
            tally[("H1 on ", on[:60])] += 1
            tally[("H1 on ", "draws with a hairpin strip")] += bool(zero.count["hairpin strips (H1)"])
            tally[("pairs ", "off: " + off[:44] + " | on: " + on[:44])] += 1
            worse += off.startswith("ends, Z1") and not on.startswith("ends, Z1")
        print(len(rows), "draws; draws that end and hold the lines with H1 off but not with it on:", worse)
    for k, v in sorted(tally.items()):
        print(f"  {v:5d}  {k[0]} {k[1]}")


if __name__ == "__main__":
    main(sys.argv)
