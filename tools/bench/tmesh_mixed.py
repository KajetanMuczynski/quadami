#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Quadami contributors
"""Can a step that stage II does not have improve the quantizer's final numbers? (research, TODO 5.7)

    tmesh_mixed.py RUN_DIR SET [--steps K] [--limit N] [--skip N] [--runs]

Stage II adds or removes one strip. The Graver basis of the system also holds mixed elements: closed
walks through the cells that turn back inside a cell (enter and leave through the same side) and change
sign there (tmesh_graver.py; Huh, Kim, Park, arXiv 1810.02082, theorem 3.1). This is a SEARCH for such
steps at the final numbers, not a proof that none exists:
  a state is (edge, sign of its change, the end the walk arrives at, has it turned back yet);
  from an edge the walk goes on to another edge of the row it arrives in: the same sign if that edge
  is on the opposite side of the cell, the other sign (a turn back) if it is on the same side;
  the cost of a state is the change of the energy if that one edge changes by one (a decrease below
  zero is forbidden);
  for every start state the cheapest closed walk of at most K steps (default 24) back to it is found by
  dynamic programming, once with a turn back (a mixed step) and once without (a strip).
Every walk found is turned into its vector g; kept if x + g >= 0 and the true energy is lower; then the
validity test is asked (the reviewer's transcription of Quantizer::valid(), port_valid.py). Border
columns and columns whose two entries are in one row are not walked through.
"""
import collections
import json
import os
import sys

import numpy

import tmesh_embed as E
from tmesh_graver import system

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "review", "2026-12-02-part-c"))
import port_valid  # noqa: E402
import quadcert  # noqa: E402


def search(dump, steps, chunk=48):
    edges = dump["edges"]
    n = len(edges)
    ends = system(dump)
    x = numpy.array([e[6] for e in edges], dtype=numpy.int64)
    ideal = numpy.array([e[2] for e in edges], dtype=float)
    energy = lambda v: float((((v / ideal) - 1.0) ** 2).sum())
    plus = ((x + 1) / ideal - 1.0) ** 2 - (x / ideal - 1.0) ** 2
    minus = numpy.where(x > 0, ((x - 1) / ideal - 1.0) ** 2 - (x / ideal - 1.0) ** 2, numpy.inf)
    walk = [e for e in range(n) if len(ends.get(e, [])) == 2 and ends[e][0][0] != ends[e][1][0]]
    rows = collections.defaultdict(list)
    for e in walk:
        for j, (r, tau) in enumerate(ends[e]):
            rows[r].append((e, j, tau))
    sid = lambda e, s, i, t: ((e * 2 + (s < 0)) * 2 + i) * 2 + t
    states = 8 * n
    into = [[] for _ in range(states)]
    for e in walk:
        for s in (1, -1):
            for i in (0, 1):
                r, tau = ends[e][i]
                for f, j, tau_f in rows[r]:
                    if f == e:
                        continue
                    turned = tau_f == tau
                    for t in (0, 1):
                        into[sid(f, -s if turned else s, 1 - j, 1 if (t or turned) else 0)].append(sid(e, s, i, t))
    width = max(len(a) for a in into) or 1
    table = numpy.full((states, width), states, dtype=numpy.int64)        # 'states' = a padding column of infinity
    for d, a in enumerate(into):
        table[d, :len(a)] = a
    weight = numpy.empty(states)
    for e in range(n):
        for s in (1, -1):
            for i in (0, 1):
                for t in (0, 1):
                    weight[sid(e, s, i, t)] = plus[e] if s > 0 else minus[e]
    roots = [sid(e, s, i, 0) for e in walk for s in (1, -1) for i in (0, 1) if numpy.isfinite(weight[sid(e, s, i, 0)])]
    here = energy(x)
    found = {0: {}, 1: {}}                                                # turned? -> vector bytes -> gain
    for at in range(0, len(roots), chunk):
        part = numpy.array(roots[at:at + chunk])
        c = len(part)
        dist = numpy.full((c, states + 1), numpy.inf)
        dist[numpy.arange(c), part] = 0.0
        back = numpy.zeros((steps, c, states), dtype=numpy.int32)
        best = {0: (numpy.full(c, numpy.inf), numpy.zeros(c, dtype=int)), 1: (numpy.full(c, numpy.inf), numpy.zeros(c, dtype=int))}
        for k in range(steps):
            gathered = dist[:, table]                                     # c x states x width
            arg = gathered.argmin(2)
            new = numpy.take_along_axis(gathered, arg[:, :, None], 2)[:, :, 0] + weight
            back[k] = table[numpy.arange(states)[None, :], arg]
            dist = numpy.concatenate([new, numpy.full((c, 1), numpy.inf)], 1)
            for t in (0, 1):
                value = new[numpy.arange(c), part + t]
                better = value < best[t][0] - 1e-12
                best[t][0][better] = value[better]
                best[t][1][better] = k
        for t in (0, 1):
            for q in range(c):
                if not best[t][0][q] < -1e-12:
                    continue
                g = numpy.zeros(n, dtype=numpy.int64)
                state = int(part[q]) + t
                for k in range(int(best[t][1][q]), -1, -1):
                    e, s = state // 8, (-1 if (state // 4) % 2 else 1)
                    g[e] += s
                    state = int(back[k][q][state])
                if not g.any() or ((x + g) < 0).any():
                    continue
                mixed = bool((g > 0).any() and (g < 0).any())
                gain = here - energy(x + g)
                if gain > 1e-12 * here:
                    found[1 if mixed else 0][g.tobytes()] = gain
    return x, here, found


def main(argv):
    run_dir, set_name = argv[1], argv[2]
    steps = int(argv[argv.index("--steps") + 1]) if "--steps" in argv else 24
    limit = int(argv[argv.index("--limit") + 1]) if "--limit" in argv else None
    skip = int(argv[argv.index("--skip") + 1]) if "--skip" in argv else 0       # for a re-run in parts
    total, solves, gains, seen = collections.Counter(), 0, {"strip": [], "mixed": []}, 0
    for name, index, record in E.records(run_dir, set_name):
        if not record.get("tq_dump") or (limit is not None and solves >= limit):
            continue
        seen += 1
        if seen <= skip:
            continue
        dump = json.loads(record["tq_dump"])
        solves += 1
        x, here, found = search(dump, steps)
        port, ends = port_valid.Port(dump), system(dump)
        count = collections.Counter()
        recorded = record.get("tq_energy_two")
        count["solves whose energy here is not the quantizer's"] = int(recorded is not None and abs(recorded - here) > 1e-9 * max(here, 1.0))
        for mixed, kind in ((0, "strip"), (1, "mixed")):
            best = 0.0
            for key, gain in sorted(found[mixed].items(), key=lambda item: -item[1]):
                count[f"improving {kind} steps found"] += 1
                g = numpy.frombuffer(key, dtype=numpy.int64)
                row = collections.Counter()
                degree = collections.Counter()
                for e in numpy.flatnonzero(g):
                    for r, tau in ends[int(e)]:
                        row[r] += tau * int(g[e])
                        degree[r] += abs(int(g[e]))
                count["steps that are not in the kernel"] += any(row.values())
                simple = all(d == 2 for d in degree.values())
                y = [int(v) for v in x + g]
                if port.valid(y):
                    count[f"improving and valid {kind} steps"] += 1
                    count[f"  of them one simple closed walk ({kind})"] += simple
                    if gain > best:
                        best, best_y, best_simple = gain, y, simple
            count[f"solves with an improving valid {kind} step"] = int(best > 0)
            if best > 0:
                gains[kind].append(best / here)
                # second route for the best step: the reviewer's certificate (the layout is a quad mesh)
                count[f"best {kind} step refused by the certificate"] += bool(quadcert.is_bad(quadcert.certificate(dump, best_y)))
                count[f"best {kind} step is one simple closed walk"] += best_simple
        total.update(count)
        if "--runs" in argv:
            print(f"{name}#{index}: energy {here:.4g} {dict(count)}", flush=True)
    print(f"\n{run_dir}/{set_name}: {solves} quantized solves, closed walks of at most {steps} steps")
    for kind, values in gains.items():
        values.sort()
        if values:
            print(f"  best valid {kind} step lowers the energy on {len(values)} solves: by {100 * values[0]:.3f} % to {100 * values[-1]:.3f} %, median {100 * values[len(values) // 2]:.3f} %")
    for key, value in total.items():
        print(f"  {value:8d}  {key}")


if __name__ == "__main__":
    main(sys.argv)
