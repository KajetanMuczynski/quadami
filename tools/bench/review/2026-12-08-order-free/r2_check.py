#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Quadami contributors
"""Lines R2-D, R2-F and R2-C of rule R2 (docs/research/tracks/order-free-z.md, 0e) (research, TODO 5.7).

    r2_check.py RUN_DIR SET SEPARATION_CHECK.py ROWS.jsonl [ROWS.jsonl ...] [--switch NAME]

Every stored draw (rows of confirm_stuck.py with "x") is run by the pipeline's own class as the gate runs it,
with the rule's switch off and on (--switch: pair_ends by default, the attribute of tmesh_zero.Zero). Ended
runs are judged by Z1, Z2, Z4 with the calls of tmesh_runs.py. A draw is valid if SEP and SEP2 of the
separation-checks track's script (its path is the third argument) flag nothing."""
import sys, json, collections, importlib.util, pathlib
HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
import tmesh_embed as E
import tmesh_zero as Z


def run(g, dump, switch, on):
    zero = Z.Zero(g, *Z.embeddings(g, "split"), dump)
    setattr(zero, switch, on)
    reason = zero.run()
    if reason:
        return reason
    reading, bad1 = zero.read()
    whole = len(reading) == sum(0 not in s for s in zero.size)
    bad2 = Z.z2(zero, dump, reading) if whole else collections.Counter()
    z4 = zero.count["walls of length zero left that are not held (Z4)"]
    if whole and not bad1 and not bad2 and not z4:
        return "ends, Z1 Z2 Z4 hold"
    return "ends, A LINE FAILS: " + str(sorted(set(bad1) | set(bad2)) + (["Z4"] if z4 else []) + ([] if whole else ["not whole"]))


def main(argv):
    switch = argv[argv.index("--switch") + 1] if "--switch" in argv else "pair_ends"
    args = [a for i, a in enumerate(argv) if not a.startswith("--") and argv[i - 1] != "--switch"]
    run_dir, set_name, sep_path, files = args[1], args[2], args[3], args[4:]
    spec = importlib.util.spec_from_file_location("separation_check", sep_path)
    S = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(S)
    recs = {(name, index): rec for name, index, rec in E.records(run_dir, set_name) if rec.get("tq_dump")}
    table, worse, new_reason, line_fails, rows_out = collections.Counter(), [], [], [], []
    for path in files:
        for r in map(json.loads, open(path)):
            if "x" not in r:
                continue
            rec = recs[(r["name"], r["index"])]
            dump = json.loads(rec["tq_dump"])
            dump["edges"] = [e[:6] + [r["x"][i]] for i, e in enumerate(dump["edges"])]
            valid = not S.flags(S.study(dump)[0]) and not S.flags(S.study(dump, 2)[0])
            g = E.parse(rec["tgeom"])
            off, on = run(g, dump, switch, False), run(g, dump, switch, True)
            who = f"{pathlib.Path(path).stem} {r['name']} draw {r['draw']}"
            table[("valid" if valid else "not valid", "off: " + off[:52], "on: " + on[:52])] += 1
            if off.startswith("ends, Z1") and not on.startswith("ends, Z1"):
                worse.append(who)
            if "A LINE FAILS" in on:
                line_fails.append(who + ": " + on)
            if not on.startswith("ends") and on != off and on != "a strip whose ends can be read in more than one way":
                new_reason.append(who + ": " + off + " -> " + on)
            if valid and not on.startswith("ends"):
                rows_out.append(who + ": " + on)
    for k, v in sorted(table.items()):
        print(f"  {v:4d}  {k[0]:9s} | {k[1]:58s} | {k[2]}")
    print("hard: draws that end with the switch off and not with it on:", len(worse), worse)
    print("hard: ended runs with the switch on that fail a line:", len(line_fails), line_fails)
    print("hard: draws with a stuck reason they did not have with the switch off:", len(new_reason), new_reason)
    print("valid draws still stuck with the switch on:", len(rows_out))
    for row in rows_out:
        print("   ", row)


if __name__ == "__main__":
    main(sys.argv)
