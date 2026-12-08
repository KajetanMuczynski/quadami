#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Quadami contributors
"""Track critical-ends (exp/critical-ends 8ba3575f): arm A (switch off) against arm B (critical_ends=1) on one set,
lines 1 to 4 and 6 of docs/research/tracks/critical-ends.md, from outputs of unchanged scripts.

    ce_compare.py SET --runs A.jsonl B.jsonl --slice A.jsonl B.jsonl --relax A,A2,.. B,B2,.. --lines A,.. B,..
                  --dirs RUN_A RUN_B --numbers NUMBERS_MESH_PY --complex COMPLEX_PY

--runs: tmesh_runs.py run; --slice: tmesh_slice.py run; --relax: tmesh_relax.py run (guarded; comma-separated
shards); --lines: lines_followed.py run (shards). Solves are matched by mesh/target/replicate (the record number
after '#' may differ between arms). Line 5 and the quantizer columns of line 6 come from critical_ends.py table.
"""
import collections
import importlib.util
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))


def arg(argv, name, n=2):
    i = argv.index(name)
    return argv[i + 1:i + 1 + n]


def rows(paths):
    out = {}
    for p in paths.split(","):
        for line in open(p):
            r = json.loads(line)
            out[r["solve"].split("#")[0]] = r
    return out


def load(path, name):
    sys.path.insert(0, os.path.dirname(os.path.abspath(path)))
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


QUANTIZER = ("tmesh_traces", "tmesh_arcs", "tmesh_cells", "tq_critical_nodes", "tq_failure", "tq_energy_two",
             "tq_largest_ratio", "tq_refused_invalid", "tq_implied_quads")


def z_t(r):
    """Lines of critical-ends-4 that hold on a tmesh_runs row, as tmesh_runs.load plus Z4 and T2."""
    if r["stuck"]:
        return {"not stuck": False}
    return {"not stuck": True, "Z1": not r["z1"], "Z2": bool(r.get("whole")) and not r["z2"], "Z4": not r.get("z4"),
            "T1": bool(r.get("t1")), "T1s": "floor" in r and not r["floor"].get("T1s fails"), "T2": not r.get("t2"),
            "no order stuck": not r.get("orders_stuck")}


def main(argv):
    set_name = argv[1]
    ra, rb = (rows(p) for p in arg(argv, "--runs"))
    sa, sb = (rows(p) for p in arg(argv, "--slice"))
    xa, xb = (rows(p) for p in arg(argv, "--relax"))
    la, lb = (rows(p) for p in arg(argv, "--lines"))
    da, db = arg(argv, "--dirs")
    nm = load(arg(argv, "--numbers", 1)[0], "nm_copy")
    cx = load(arg(argv, "--complex", 1)[0], "cx_probe")
    broken = collections.defaultdict(list)
    tot = collections.Counter()
    mesh, rec = {}, {}
    for arm, d in (("A", da), ("B", db)):
        for name, index, record in nm.E.records(d, set_name):
            if not record.get("tq_dump"):
                continue
            dump = json.loads(record["tq_dump"])
            n, _, _ = nm.build(dump)
            c = cx.degeneracies(dump)
            mesh[(arm, name)] = (not any(n.get(k) for k in nm.FOUR), not any(c.get(k) for k in nm.FOUR),
                                 record.get("tmesh_coned_line_ends", 0))
            rec[(arm, name)] = {k: record.get(k) for k in QUANTIZER}
    names = sorted({k[1] for k in mesh})
    for s in names:
        a_mesh, b_mesh = mesh.get(("A", s)), mesh.get(("B", s))
        if a_mesh is None or b_mesh is None:
            broken["solve in one arm only"].append(s)
            continue
        coned = b_mesh[2]
        tot["solves"] += 1
        tot["solves with coned ends"] += coned > 0
        tot["coned ends"] += coned
        # line 2
        tot["mesh by both, A"] += a_mesh[0] and a_mesh[1]
        tot["mesh by both, B"] += b_mesh[0] and b_mesh[1]
        if a_mesh[0] and a_mesh[1] and not (b_mesh[0] and b_mesh[1]):
            broken["2: a mesh in A, not in B"].append(s)
        # line 3
        x1 = lambda r: r is not None and "s1t" in r and not any(r.get("x1", {"no X1": 1}).values())
        tot["X1 holds, A"] += x1(sa.get(s))
        tot["X1 holds, B"] += x1(sb.get(s))
        if x1(sa.get(s)) and not x1(sb.get(s)):
            broken["3: X1 holds in A, not in B"].append(s)
        # line 4
        za, zb = z_t(ra[s]), z_t(rb[s])
        for k in za:
            tot[f"{k} holds, A"] += za[k]
            tot[f"{k} holds, B"] += zb.get(k, False)
            if za[k] and not zb.get(k, False):
                broken[f"4: {k} holds in A, not in B"].append(s)
        # line 1
        for arm, L in (("A", la), ("B", lb)):
            r = L.get(s)
            if r is None or "quads" not in r:
                tot[f"route P not measured, {arm}"] += 1
                continue
            ends = r.get("ends not whole, by T-mesh vertex", {})
            for k, v in ends.items():
                tot[f"ends not whole: {k}, {arm}"] += v
            tot[f"stub share summed, {arm}"] += (r.get("stub_share") or 0)
            if arm == "B" and coned and (ends.get("node, not critical") or ends.get("critical node")):
                broken["1: an end at a node not whole in B"].append(s)
        # line 5 and the quantizer side of line 6 (also in critical_ends.py table)
        qa, qb = rec[("A", s)], rec[("B", s)]
        if qa["tq_failure"] in (0, "0") and qb["tq_failure"] not in (0, "0"):
            broken["5: tq_failure in B only"].append(s)
        for k in ("tmesh_traces", "tmesh_arcs", "tmesh_cells"):
            if qa[k] != qb[k]:
                broken[f"6: {k} differs (defect of the arm)"].append(s)
        for k in ("tq_critical_nodes", "tq_energy_two", "tq_refused_invalid", "tq_implied_quads"):
            for arm, q in (("A", qa), ("B", qb)):
                tot[f"{k} summed, {arm}"] += float(q[k] or 0)
        tot["energy higher in B"] += float(qb["tq_energy_two"] or 0) > float(qa["tq_energy_two"] or 0)
        tot["energy lower in B"] += float(qb["tq_energy_two"] or 0) < float(qa["tq_energy_two"] or 0)
        tot["implied quads higher in B"] += float(qb["tq_implied_quads"] or 0) > float(qa["tq_implied_quads"] or 0)
        # line 6, extractor side and relaxation
        for arm, S, X in (("A", sa, xa), ("B", sb, xb)):
            r, x = S.get(s), X.get(s)
            if r is not None and "quads" in r:
                tot[f"quads (slice), {arm}"] += r["quads"]
                tot[f"X2 folded (slice), {arm}"] += r.get("folded", 0)
            if x is not None and "quads" in x:
                tot[f"relaxed solves, {arm}"] += 1
                tot[f"folded before relax, {arm}"] += x["folded"][0]
                tot[f"folded after relax, {arm}"] += x["folded"][1]
                tot[f"relax line 1 broken solves, {arm}"] += any(x["line1"].values())
    print(f"critical-ends on {set_name}")
    for k in sorted(tot):
        v = tot[k]
        print(f"  {k}: {round(v, 6) if isinstance(v, float) else v}")
    print("  lines broken:", {k: len(v) for k, v in broken.items()} or "none")
    for k, v in broken.items():
        print(f"    {k}: {v[:30]}")


if __name__ == "__main__":
    main(sys.argv)
