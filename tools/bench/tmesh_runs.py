#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Quadami contributors
"""Step Z, the map and the floor for every solve of a set, one JSON line per solve, resumable (research, TODO 5.7).

    tmesh_runs.py run RUN_DIR SET OUT.jsonl [--reembed] [--floor X] [--no-repair]
    tmesh_runs.py summary NOW.jsonl [BEFORE.jsonl | BEFORE_runs.log]

`run` makes the same calls as tmesh_zero.py --map --runs and tmesh_floor.py --runs (split arm) and appends one
line per solve; a solve already in OUT is skipped, so a run can be started again after the machine restarts.
`summary` prints the counts of the lines (stuck, Z1, Z2, Z4, T1, T1f, T1s), the solves where not all hold, and,
given an older file or an older --runs log of tmesh_zero.py, line G (no solve that held a line before fails it now).
"""
import collections
import json
import os
import re
import sys

import tmesh_embed as E
import tmesh_floor as F
import tmesh_zero as Z


def run(argv):
    run_dir, set_name, out_path = argv[1], argv[2], argv[3]
    done = set()
    if os.path.exists(out_path):
        for line in open(out_path):
            try:
                done.add(json.loads(line)["solve"])
            except ValueError:
                pass
    with open(out_path, "a") as out:
        for name, index, record in E.records(run_dir, set_name):
            if not record.get("tq_dump") or f"{name}#{index}" in done:
                continue
            g, dump = E.parse(record["tgeom"]), json.loads(record["tq_dump"])
            zero = Z.Zero(g, *Z.embeddings(g, "split"), dump)
            Z.options(zero, argv)
            before = len(zero.tris)
            row = {"solve": f"{name}#{index}", "with_zero": any(0 in s for s in zero.size)}
            reason = zero.run()
            zero.count["triangles added"] += len(zero.tris) - before
            row["stuck"] = reason
            row["orders_stuck"] = list(zero.stuck_in)
            row["hairpins"] = zero.count["hairpin strips (H1)"]
            if not reason:
                reading, bad1 = zero.read()
                whole = len(reading) == sum(0 not in s for s in zero.size)
                bad2 = Z.z2(zero, dump, reading) if whole else collections.Counter()
                row.update(z1=dict(bad1), whole=whole, z2=dict(bad2), z4=zero.count["walls of length zero left that are not held (Z4)"])
                if whole:
                    maps = Z.options(Z.ZeroMaps(zero, g["unit"]), argv)
                    maps.run(reading)
                    row.update(t2=Z.t2(maps), repaired=[list(r) for r in maps.repaired])
                    wanted = record.get("tq_implied_quads")
                    same = wanted is None or int(round(wanted)) == maps.count["quads"]
                    good = maps.count["triangles not positive"] == 0 and maps.count["cells mapped"] == len(reading) and same \
                        and not maps.count["cells where P4 did not end"] and not maps.count["border vertices placed twice differently"] \
                        and not maps.count["border chains with a step of length 0"]
                    floor, tight, worst = F.measure(zero, reading, maps)
                    row.update(t1=bool(good), maps=dict(maps.count), smallest=maps.smallest, floor=dict(floor), worst=worst)
            row["count"] = dict(zero.count)
            out.write(json.dumps(row) + "\n")
            out.flush()


def load(path):
    out = {}
    if path.endswith(".jsonl"):
        for line in open(path):
            r = json.loads(line)
            held = {"Z1": not r["stuck"] and not r["z1"], "Z2": not r["stuck"] and r.get("whole") and not r["z2"],
                    "T1": bool(r.get("t1")), "T1f": "floor" in r and not r["floor"].get("T1f fails"),
                    "T1s": "floor" in r and not r["floor"].get("T1s fails")}
            out[r["solve"]] = (held, r)
    else:
        for x in open(path):
            m = re.match(r"\s*(\S+#\d+) split: (.*)", x)
            if m:
                out[m.group(1)] = ({l: (l + " holds") in m.group(2) for l in ("Z1", "Z2", "T1")}, None)
    return out


def summary(argv):
    now = load(argv[1])
    rows = [r for _, r in now.values()]
    n = len(rows)
    stuck = collections.Counter(r["stuck"] for r in rows if r["stuck"])
    mapped = [r for r in rows if "floor" in r]
    print(f"{n} solves; stuck {sum(stuck.values())} {dict(stuck)}")
    for line in ("Z1", "Z2", "T1", "T1f", "T1s"):
        print(f"  {line} holds on {sum(h[line] for h, _ in now.values())} of {n}" + (f" (mapped {len(mapped)})" if line.startswith("T1") else ""))
    print(f"  Z4 holds on {sum(1 for r in rows if not r['stuck'] and r['z4'] == 0)} of {n}; walls left {sum(r.get('z4', 0) for r in rows)}")
    z1 = collections.Counter(k for r in rows if not r["stuck"] for k in r["z1"])
    print("  Z1 failures by clause", dict(z1))
    tot, fl, mp = collections.Counter(), collections.Counter(), collections.Counter()
    for r in rows:
        tot.update(r["count"])
        fl.update(r.get("floor", {}))
        mp.update(r.get("maps", {}))
    if any("t2" in r for r in mapped):
        print(f"  T2 holds on {sum(1 for r in mapped if not r.get('t2'))} of {n} (mapped {len(mapped)})", dict(sum((collections.Counter(r.get("t2", {})) for r in mapped), collections.Counter())))
    hair = [r for r in rows if r.get("hairpins")]
    print(f"  H1: hairpin strips {sum(r['hairpins'] for r in hair)} in {len(hair)} solves")
    again = [r for r in rows if r.get("orders_stuck")]
    print(f"  V2: solves that needed another order {len(again)}; orders stuck before the result {sum(len(r['orders_stuck']) for r in again)}; stuck after V2 {sum(1 for r in again if r['stuck'])}")
    for r in mapped:
        for cell, own, kept, after in r.get("repaired", []):
            print(f"  W4: {r['solve']} cell {cell}: own floor {own:.3g}, limit kept {kept:g}, highest after {after:.3g}")
    print("  highest energy (T1f)", max((r["worst"] for r in mapped), default=0))
    for k in ("triangles", "triangles not positive", "edges split by P4", "quads", "cells mapped"):
        print(f"  map: {k}: {mp[k]}")
    for k in sorted(mp):
        if any(w in k for w in ("W1", "W2", "W3", "W4", "repaired", "Tutte", "T2")):
            print(f"  map: {k}: {mp[k]}")
    for k in sorted(fl):
        if "fail" in k or "above 1e+20" in k or "above 1e+15" in k or "under" in k or "exactly" in k:
            print(f"  floor: {k}: {fl[k]}")
    for k in sorted(tot):
        if any(w in k for w in ("N2", "N3", "N5", "Q6", "added", "contracted", "carried", "switch", "held", "handed", "Z4", "free end", "V1", "V2", "W4", "H1", "R2-1", "R2-2")):
            print(f"  count: {k}: {round(tot[k], 4) if isinstance(tot[k], float) else tot[k]}")
    for s, (h, r) in sorted(now.items()):
        if r["stuck"] or not all(h[l] for l in ("Z1", "Z2", "T1", "T1f", "T1s")) or r.get("z4") or r.get("t2"):
            print("  not all hold:", s, r["stuck"] or {l: v for l, v in h.items() if not v}, "Z4 walls", r.get("z4"), "Z1", r.get("z1"))
    if len(argv) > 2:
        before = load(argv[2])
        table = collections.Counter()
        for s, (hb, _) in before.items():
            if s not in now:
                table["missing now"] += 1
                continue
            for line, held in hb.items():
                table[f"{line}: {'held' if held else 'not'} before, {'holds' if now[s][0][line] else 'not'} now"] += 1
                if held and not now[s][0][line]:
                    print("  G FAILS:", s, line)
        print("line G against", argv[2])
        for k in sorted(table):
            print("   ", k, table[k])


if __name__ == "__main__":
    {"run": run, "summary": summary}[sys.argv[1]](sys.argv[1:])
