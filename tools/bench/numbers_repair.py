#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Quadami contributors
"""Rule numbers-are-a-mesh-2: repair the quantizer's final numbers so that the quad complex is a mesh
(docs/research/tracks/numbers-are-a-mesh.md; track numbers-are-a-mesh, point 5).

    numbers_repair.py RUN_DIR SET [--only NAME] [--runs] [--write OUT.jsonl]
    numbers_repair.py RUN_DIR SET --rewrite OUT_RUN_DIR      # the run folder with repaired numbers, for tmesh_slice.py

Per solve: R1 find short cycles on the map (numbers_mesh.build); R2 candidates = the T-mesh edges its units
lie on, or the first edge of the cell side parallel to an inner unit; R3 the quantizer's own cheapest adding
strip (the Python transcription in review/2026-12-02-part-c/port_quantizer.py) through the first candidate
that has one; R4 repeat, cap 3 strips per first-found short cycle. Then lines NM2-L1 to NM2-L5. L6 (extractor)
needs the slice with these numbers: --write puts the repaired numbers per solve in a JSONL for that.
"""
import collections
import copy
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "review", "2026-12-02-part-c"))
sys.path.insert(0, os.path.join(HERE, "review", "2026-12-08-slice"))
import numbers_mesh as N  # noqa: E402
import port_quantizer  # noqa: E402
import tmesh_embed as E  # noqa: E402
import complex as probe  # noqa: E402


def with_numbers(dump, x):
    d = copy.deepcopy(dump)
    for e, edge in enumerate(d["edges"]):
        edge[6] = x[e]
    return d


def cell_sums(dump, x):
    """Per cell (w0, h1, w2, h3): the side sums, straight from the numbers (no map)."""
    return [tuple(sum(x[e] for e in cell[s][0]) for s in range(4)) for cell in dump["cells"]]


def quads_from_cells(dump, x):
    return sum(w * h for w, h, w2, h3 in cell_sums(dump, x))


def short_cycles(detail):
    """Short cycles in a fixed order: (smallest vertex id of the pair, then the pair), each with its half-edges."""
    found = []
    for pair, sides in detail["edge_sides"].items():
        if len(pair) == 1 or len(sides) > 1:
            found.append((tuple(sorted(pair)), sides))
    found.sort(key=lambda item: item[0])
    return found


def candidates(dump, detail, sides):
    """R2: per unit of the cycle the edge whose strip lengthens it; ordered by T-mesh edge id, no repeats."""
    quads, half_unit = detail["quads"], detail["half_unit"]
    out = set()
    for h, t in sides:
        for half in (h, t):
            if half in half_unit:
                out.add(half_unit[half][0])
            else:
                q, k = half
                c = quads[q][0]
                side = 0 if k in (0, 2) else 1      # a unit along u lies parallel to sides 0 and 2
                out.add(dump["cells"][c][side][0][0])
    return sorted(out)


def repair(dump):
    x0 = [e[6] for e in dump["edges"]]
    solver = port_quantizer.Solver(dump)
    solver.x = list(x0)
    out, _, _, detail = N.build(dump, detail=True)
    first = short_cycles(detail)
    log = {"short cycles": len(first), "strips": 0, "predicted quad change": 0, "failed": None}
    cap = 3 * len(first)
    while True:
        d = with_numbers(dump, solver.x)
        out, _, _, detail = N.build(d, detail=True)
        cycles = short_cycles(detail)
        if not cycles:
            break
        if log["strips"] >= cap:
            log["failed"] = "cap reached"
            break
        applied = False
        for e in candidates(dump, detail, cycles[0][1]):
            strip = solver.usable_strip(e, True)
            if strip:
                before = quads_from_cells(dump, solver.x)
                solver.apply(strip, 1)
                log["predicted quad change"] += quads_from_cells(dump, solver.x) - before
                log["strips"] += 1
                applied = True
                break
        if not applied:
            log["failed"] = "no strip through any unit of a short cycle"
            break
    return x0, list(solver.x), log


def lines(dump, x0, x1, log, port):
    """NM2-L1 to NM2-L5 on one solve; returns {line: failure text} for the lines that fail."""
    bad = {}
    d1 = with_numbers(dump, x1)
    out1, _, _ = N.build(d1)
    out0, _, _ = N.build(dump)
    wrong = {k: out1[k] for k in N.FOUR + N.CHECKS if out1.get(k)}
    p = probe.degeneracies(d1)
    pw = {k: v for k, v in p.items() if k != "quads" and v}
    if wrong or pw or log["failed"]:
        bad["L1"] = f"map {wrong} probe {pw} {log['failed'] or ''}".strip()
    if any(w != w2 or h != h3 for w, h, w2, h3 in cell_sums(dump, x1)):
        bad["L2"] = "a cell's opposite sides differ"
    if log["short cycles"] == 0 and x1 != x0:
        bad["L3"] = "a mesh was changed"
    if any(b < a for a, b in zip(x0, x1)):
        bad["L3"] = "a number went down"
    q0, q1 = quads_from_cells(dump, x0), quads_from_cells(dump, x1)
    if q1 - q0 != log["predicted quad change"] or out1["quads"] != q1 or p["quads"] != q1:
        bad["L4"] = f"quads {q0} -> {q1}, predicted {log['predicted quad change']}, map {out1['quads']}, probe {p['quads']}"
    if port.valid(x0) and not port.valid(x1):
        bad["L5"] = "valid() held before and fails after"
    for k in ("S1 vertices with two critical nodes", "S2 vertices with a critical node and a line it is not on"):
        if out1.get(k, 0) > out0.get(k, 0):
            bad["L5"] = f"{k}: {out0.get(k, 0)} -> {out1[k]}"
    return bad, q0, q1


def rewrite(run_dir, set_name, out_dir):
    """A copy of the run folder's stages.jsonl files with every traced record's numbers repaired (tq_dump's
    edge numbers and tq_implied_quads), for the slice (line NM2-L6). Other lines are copied as they are."""
    import glob
    for path in sorted(glob.glob(f"{run_dir}/{set_name}/*/*/u*/stages.jsonl")):
        rel = os.path.relpath(path, run_dir)
        os.makedirs(os.path.dirname(os.path.join(out_dir, rel)), exist_ok=True)
        with open(os.path.join(out_dir, rel), "w") as out:
            for line in open(path):
                if '"tgeom"' in line:
                    record = json.loads(line)
                    if record.get("tq_dump"):
                        dump = json.loads(record["tq_dump"])
                        x0, x1, log = repair(dump)
                        if x1 != x0:
                            record["tq_dump"] = json.dumps(with_numbers(dump, x1))
                            record["tq_implied_quads"] = quads_from_cells(dump, x1)
                    line = json.dumps(record) + "\n"
                out.write(line)


def main(argv):
    if "--rewrite" in argv:
        rewrite(argv[1], argv[2], argv[argv.index("--rewrite") + 1])
        return
    only = [argv[i + 1] for i, a in enumerate(argv) if a == "--only"]
    write = open(argv[argv.index("--write") + 1], "w") if "--write" in argv else None
    total = collections.Counter()
    for name, index, record in E.records(argv[1], argv[2]):
        if not record.get("tq_dump") or (only and not any(o in name for o in only)):
            continue
        dump = json.loads(record["tq_dump"])
        x0, x1, log = repair(dump)
        bad, q0, q1 = lines(dump, x0, x1, log, port_quantizer.Solver(dump))
        total["solves"] += 1
        total["repaired"] += log["short cycles"] > 0 and not log["failed"]
        total["needed a repair"] += log["short cycles"] > 0
        total["strips"] += log["strips"]
        total["quads before"] += q0
        total["quads after"] += q1
        for line in bad:
            total["fails " + line] += 1
        if write is not None:
            write.write(json.dumps({"name": name, "index": index, "x": x1, "short_cycles": log["short cycles"],
                                    "strips": log["strips"], "failed": log["failed"]}) + "\n")
        if "--runs" in argv or log["short cycles"] or bad:
            print(f"{name}#{index}: short cycles {log['short cycles']}, strips {log['strips']}, quads {q0} -> {q1}"
                  f"{', FAILED: ' + log['failed'] if log['failed'] else ''} | lines {'all hold' if not bad else bad}")
    print(dict(total))


if __name__ == "__main__":
    main(sys.argv)
