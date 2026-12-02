#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (c) 2026 Kajetan Muczynski and the Quadami contributors
"""Check what `--experiment tmesh_quantize=1` produced (TODO 5.7, research, part C).

    tmesh_check.py RUN_DIR SET [--runs] [--identical OTHER_RUN_DIR]

Lines of docs/sessions/2026-12-02-plan-part-c-quantization.md, recomputed here from the dump each
solve leaves in its stages.jsonl, with code that shares nothing with the quantizer:

  C1  every cell's opposite sides sum to the same number
  C2  every number is whole and >= 0
  C3  valid: walking the T-mesh's edges from every critical point along paths that are weakly
      monotone in one coordinate and keep it at zero (Campen et al. 2015, 5.2: along that coordinate
      only zero edges, never against the direction first taken), no other critical point is met at (0,0) and
      no edge of a marked line the start is not on passes through (0,0); and no straight run of
      zero edges leads from a critical point to a critical point, itself included (rule M1)
  C4  after stage I every edge is 1 or more
  C5  stage II ended by itself (failure code 4 is the cap)
  C6  with --identical: every out.obj byte-identical to OTHER_RUN_DIR's
  C7  printed, to compare by hand: paths and cells of the traced solves

The walk in C3 is bounded: a distance beyond twice the longest cell side is not followed.

History, kept because line C3 failed on its first run with the first version of this walk
(2 December, three `closed` solves and one on the models): that version had neither the monotony
nor the paper's rule about not moving further away. Without the second, a walk can leave the cells
that touch the start, pass a cone through nodes that lie on it, and return to (0,0) on another
sheet of that cone, which is no collision. Both rules are in the paper's text; see the results log.
"""
import argparse
import collections
import json
import pathlib

DIRECTIONS = ((1, 0), (0, 1), (-1, 0), (0, -1))
FAILURES = {0: "quantized", 1: "T-mesh has a cell that is no rectangle (M3)", 2: "merge failed",
            3: "stage I stuck (C4)", 4: "stage II capped (C5)"}


def check(dump):
    nodes = {int(key): value for key, value in dump["nodes"].items()}
    edges = dump["edges"]
    cells = dump["cells"]
    x = [edge[6] for edge in edges]
    result = collections.Counter()
    for edge in edges:
        result["c2"] += not (isinstance(edge[6], int) and edge[6] >= 0)
        result["c4"] += edge[5] < 1
    longest = 1
    for cell in cells:
        sums = [sum(x[e] for e in side[0]) for side in cell]
        result["c1"] += sums[0] != sums[2] or sums[1] != sums[3]
        longest = max(longest, *sums)
    cap = 2 * longest
    on_line = collections.defaultdict(set)
    for edge in edges:
        if edge[3]:
            on_line[edge[4]].update(edge[:2])
    place = {}
    for n, node in nodes.items():
        for e, end, ordinal in node[3]:
            place[(e, end)] = (n, ordinal)
    regular = {n: (not node[2]) or node[1] == 4 for n, node in nodes.items()}
    for start, node in nodes.items():
        if not node[0]:
            continue
        violation = False
        # M1: straight on through zero edges.
        for e, end, _ in node[3]:
            for _ in range(len(edges) + 1):
                if x[e] != 0:
                    break
                far, ordinal = place[(e, 1 - end)]
                if nodes[far][0]:
                    violation = True
                    break
                onward = [(f, g) for f, g, o in nodes[far][3] if regular[far] and abs(o - ordinal) == 2]
                if not onward:
                    break
                e, end = onward[0]
        # 5.2: paths that are weakly monotone in one coordinate and keep it at zero: along that
        # coordinate only edges of length zero, and all in the same direction; the other is free.
        for e0, end0, _ in node[3]:
            far, ordinal = place[(e0, 1 - end0)]
            if x[e0] == 0 and nodes[far][0] and far != start:
                violation = True
            for pinned in (0, 1):  # 0: u stays zero, 1: v stays zero; the first edge runs along +u
                if pinned == 0 and x[e0] != 0:
                    continue
                first = (far, (ordinal + 2) % 4, x[e0] if pinned == 1 else 0, 0, 1 if pinned == 0 else 0, (e0, 1 - end0))
                seen = {first}
                queue = [first]
                while queue and not violation:
                    n, turn, du, dv, sign, came = queue.pop()
                    if nodes[n][0] or not regular[n]:
                        continue
                    moves = []
                    for e, end, o in nodes[n][3]:
                        heading = (o - turn) % 4
                        dx, dy = DIRECTIONS[heading]
                        along_pinned = (dx != 0) == (pinned == 0)
                        step = dx + dy
                        if along_pinned and (x[e] != 0 or (sign != 0 and step != sign)):
                            continue
                        nu, nv = du + dx * x[e], dv + dy * x[e]
                        if abs(nu) > cap or abs(nv) > cap:
                            continue
                        away = abs(nu) + abs(nv) > abs(du) + abs(dv) and (du, dv) != (0, 0)
                        moves.append((away, e, end, heading, dx, dy, along_pinned, step, nu, nv))
                    # "If one of the coordinates is non-zero at a node, it is not necessary to move
                    # along edges which bring it even further away from zero, unless there is no
                    # other edge to choose": this keeps the walk in the cells that touch the start.
                    if any(not move[0] and (move[1], move[2]) != came for move in moves):
                        moves = [move for move in moves if not move[0]]
                    for away, e, end, heading, dx, dy, along_pinned, step, nu, nv in moves:
                        through = (dv == 0 and min(du, nu) <= 0 <= max(du, nu)) if dx else (du == 0 and min(dv, nv) <= 0 <= max(dv, nv))
                        if through and edges[e][3] and start not in on_line[edges[e][4]]:
                            violation = True
                        m, arrival = place[(e, 1 - end)]
                        if (nu, nv) == (0, 0) and nodes[m][0] and m != start:
                            violation = True
                        state = (m, (arrival + 2 - heading) % 4, nu, nv, step if along_pinned else sign, (e, 1 - end))
                        if state not in seen:
                            seen.add(state)
                            queue.append(state)
        result["c3"] += violation
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("run_dir", type=pathlib.Path)
    parser.add_argument("set")
    parser.add_argument("--runs", action="store_true", help="one line per run")
    parser.add_argument("--identical", type=pathlib.Path, help="run folder of the same arm without the switches")
    args = parser.parse_args()
    root = args.run_dir / args.set
    total = collections.Counter()
    failures = collections.Counter()
    ratios = collections.defaultdict(list)
    different = []
    runs = 0
    for path in sorted(root.glob("*/*/u*/stages.jsonl")):
        runs += 1
        row = collections.Counter()
        target = path.parent.parent.name
        for line in path.read_text().splitlines():
            record = json.loads(line)
            if "tmesh_traced" not in record:
                continue
            row["solves"] += 1
            if record["tmesh_traced"] != 1:
                row["not_traced"] += 1
                continue
            row["paths"] += int(record["tmesh_traces"])
            row["tmesh_cells"] += int(record["tmesh_cells"])
            if "tq_failure" not in record:
                row["no_record"] += 1
                continue
            failure = int(record["tq_failure"])
            failures[FAILURES.get(failure, "?")] += 1
            row["c5"] += failure == 4
            if failure in (1, 2):
                row["not_quantized"] += 1
                continue
            row["quantized"] += 1
            found = check(json.loads(record["tq_dump"]))
            for key in ("c1", "c2", "c3", "c4"):
                row[key] += found[key]
                row[key + "_solves"] += found[key] > 0
            for key in ("tq_edges", "tq_kept", "tq_refused_invalid", "tq_zero_edges", "tq_twice_refused",
                        "tq_twice_recovered", "tq_loops", "tq_loops_under_three", "tq_stage_one_steps"):
                row[key] += int(record[key])
            for key in ("tq_energy_one", "tq_energy_two", "tq_ideal_quads", "tq_implied_quads", "tq_implied_quads_one",
                        "tq_seconds"):
                row[key] += record[key]
            row["slowest"] = max(row["slowest"], record["tq_seconds"])
            ratios[target].append(record["tq_implied_quads"] / record["tq_ideal_quads"])
        if args.identical:
            other = args.identical / path.relative_to(args.run_dir).parent / "out.obj"
            mine = path.parent / "out.obj"
            same = mine.exists() == other.exists() and (not mine.exists() or mine.read_bytes() == other.read_bytes())
            row["c6"] = 0 if same else 1
            if not same:
                different.append(str(path.parent.relative_to(root)))
        if args.runs:
            print(f"{str(path.parent.relative_to(root)):44s} quantized {row['quantized']:2d} of {row['solves']:2d}  "
                  f"C1 {row['c1']} C2 {row['c2']} C3 {row['c3']} C4 {row['c4']} C5 {row['c5']}  "
                  f"quads {row['tq_implied_quads']:.0f} of {row['tq_ideal_quads']:.0f}  {row['tq_seconds']:.2f} s")
        slowest = max(total["slowest"], row["slowest"])
        total.update(row)
        total["slowest"] = slowest
    print(f"\n{root}: {runs} runs, {total['solves']} cover solves, {total['solves'] - total['not_traced']} traced, "
          f"{total['quantized']} quantized, {total['not_quantized']} not quantized, {total['no_record']} without a record")
    for name, count in sorted(failures.items(), key=lambda item: -item[1]):
        print(f"    {count:5d}  {name}")
    print(f"  C1 cells with unequal opposite sides: {total['c1']} (solves {total['c1_solves']})")
    print(f"  C2 numbers that are not whole and >= 0: {total['c2']} (solves {total['c2_solves']})")
    print(f"  C3 critical points not kept apart: {total['c3']} (solves {total['c3_solves']})")
    print(f"  C4 edges below 1 after stage I: {total['c4']} (solves {total['c4_solves']})")
    print(f"  C5 solves where stage II hit the cap: {total['c5']}")
    if args.identical:
        print(f"  C6 outputs that differ from {args.identical}: {total['c6']} {different[:8]}")
    print(f"  C7 traced solves: {total['paths']} paths, {total['tmesh_cells']} cells")
    if total["quantized"]:
        print(f"  reported: {total['tq_edges']} edges; stage I {total['tq_stage_one_steps']} steps, stage II "
              f"{total['tq_kept']} kept and {total['tq_refused_invalid']} refused as invalid; "
              f"{total['tq_seconds']:.1f} s in all, slowest solve {total['slowest']:.2f} s")
        print(f"  reported: sum of (x/ideal - 1)^2 after stage I {total['tq_energy_one']:.4g}, after stage II "
              f"{total['tq_energy_two']:.4g}; edges at 0: {total['tq_zero_edges']} of {total['tq_edges']}")
        print(f"  reported: quads implied {total['tq_implied_quads']:.0f} against {total['tq_ideal_quads']:.0f} in the map "
              f"(after stage I {total['tq_implied_quads_one']:.0f}); per target, implied / map, lowest median highest:")
        for target in sorted(ratios, key=lambda name: int(name.split("t")[-1])):
            values = sorted(ratios[target])
            print(f"      {target:16s} {values[0]:.2f} {values[len(values) // 2]:.2f} {values[-1]:.2f}  ({len(values)} solves)")
        print(f"  reported: first strip refused for going below 0 (M2): {total['tq_twice_refused']}, another strip then "
              f"found: {total['tq_twice_recovered']}; closed straight loops {total['tq_loops']}, shorter than 3: "
              f"{total['tq_loops_under_three']}")
    failed = sum(total[key] for key in ("c1", "c2", "c3", "c4", "c5")) + (total["c6"] if args.identical else 0)
    print("  VERDICT (C1-C5" + (", C6" if args.identical else "; C6 not checked") + "):",
          "FAIL" if failed else ("PASS" if total["quantized"] else "nothing quantized"))


if __name__ == "__main__":
    main()
