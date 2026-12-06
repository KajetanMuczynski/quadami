#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Quadami contributors
"""The Graver basis of the quantizer's system on small solves, and what it says about stage II (research, TODO 5.7).

    tmesh_graver.py RUN_DIR SET [--columns N] [--cap N] [--runs]

For every quantized solve with at most N columns (default 64) the Graver basis of A (A x = 0: opposite
sides of every cell equal; tmesh_signed.py) is computed by Pottier's completion: start from a basis of
the integer kernel and its negatives, add the reduced sum of every pair that is not sign-compatible
until nothing new appears, keep the elements that no other element fits inside. A solve whose set grows
past --cap elements (default 6000) is given up and counted.

Then, per solve:
  the reading of theorem 3.1 of Huh, Kim, Park (arXiv 1810.02082): entries in {0, +-1, +-2}; every
  element's multigraph (a column as many times as its entry, a border column as a loop at its one row)
  connected, every row in it of degree 2 or 4, as many independent cycles as rows of degree 4 plus one;
  how many elements are strips (all entries >= 0, or all <= 0) and how many are mixed;
  at the quantizer's final numbers x: which elements g give x + g >= 0 with a lower energy, by kind,
  and which of those the validity test accepts (the reviewer's transcription of Quantizer::valid(),
  review/2026-12-02-part-c/port_valid.py: a transcription, not the binary).
One step x + g is enough: the energy is convex, so if any multiple of g improves, g does.
"""
import collections
import json
import os
import sys

import numpy

import tmesh_embed as E

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "review", "2026-12-02-part-c"))
import port_valid  # noqa: E402


def system(dump):
    """The matrix as rows of {column: entry}, and for every column its (row, sign) entries."""
    ends = collections.defaultdict(list)
    for c, cell in enumerate(dump["cells"]):
        for side in range(4):
            for e in cell[side][0]:
                ends[e].append((2 * c + side % 2, 1 if side < 2 else -1))
    return ends


def kernel(ends, rows, columns):
    """A basis of the integer kernel by unimodular column operations."""
    a = [[0] * columns for _ in range(rows)]
    for e, where in ends.items():
        for r, s in where:
            a[r][e] += s
    u = [[int(i == j) for j in range(columns)] for i in range(columns)]
    free = 0                                     # columns free..columns-1 are still to be reduced
    for r in range(rows):
        while True:
            live = [j for j in range(free, columns) if a[r][j] != 0]
            if len(live) <= 1:
                break
            p = min(live, key=lambda j: abs(a[r][j]))
            for j in live:
                if j != p:
                    q = a[r][j] // a[r][p]
                    for row in a:
                        row[j] -= q * row[p]
                    for row in u:
                        row[j] -= q * row[p]
        live = [j for j in range(free, columns) if a[r][j] != 0]
        if live:
            p = live[0]
            for row in a:
                row[free], row[p] = row[p], row[free]
            for row in u:
                row[free], row[p] = row[p], row[free]
            free += 1
    return [[u[i][j] for i in range(columns)] for j in range(free, columns)]


def graver(basis, cap):
    """Pottier's completion. Returns the Graver basis as an array, or None past the cap."""
    n = len(basis[0])
    g = numpy.zeros((max(64, 4 * len(basis)), n), dtype=numpy.int64)
    size, seen = 0, set()

    def add(v):
        nonlocal g, size
        for w in (v, -v):
            key = w.tobytes()
            if key in seen:
                continue
            seen.add(key)
            if size == len(g):
                g = numpy.concatenate([g, numpy.zeros_like(g)])
            g[size] = w
            size += 1

    def reduce(s):
        while s.any():
            fit = ((g[:size] * s) >= 0).all(1) & (numpy.abs(g[:size]) <= numpy.abs(s)).all(1)
            hit = numpy.flatnonzero(fit)
            if not len(hit):
                return s
            s = s - g[hit[0]]
        return s

    for b in basis:
        v = reduce(numpy.array(b, dtype=numpy.int64))
        if v.any():
            add(v)
    k = 1
    while k < size:
        clash = ((g[:k] * g[k]) < 0).any(1)
        for j in numpy.flatnonzero(clash):
            s = reduce(g[j] + g[k])
            if s.any():
                add(s)
                if size > cap:
                    return None
        k += 1
    out = []
    for i in range(size):
        fit = ((g[:size] * g[i]) >= 0).all(1) & (numpy.abs(g[:size]) <= numpy.abs(g[i])).all(1)
        fit[i] = False
        if not fit.any():
            out.append(g[i])
    return numpy.array(out)


def shape(b, ends):
    """Is the element's multigraph a chain of cycles glued at rows (theorem 3.1 (i))?"""
    degree, edges, up = collections.Counter(), 0, {}

    def find(v):
        while up.setdefault(v, v) != v:
            up[v] = up[up[v]]
            v = up[v]
        return v

    for e in numpy.flatnonzero(b):
        copies, where = abs(int(b[e])), ends.get(int(e), [])
        edges += copies
        if len(where) == 2:
            degree[where[0][0]] += copies
            degree[where[1][0]] += copies
            up[find(where[0][0])] = find(where[1][0])
        elif len(where) == 1:
            degree[where[0][0]] += 2 * copies       # a border column as a loop at its row
            find(where[0][0])
    if not degree:
        return edges == 1                           # a column with no entry left: the element is that column
    joined = len({find(v) for v in degree}) == 1
    four = sum(d == 4 for d in degree.values())
    return joined and all(d in (2, 4) for d in degree.values()) and edges - len(degree) + 1 == four + 1


def main(argv):
    run_dir, set_name = argv[1], argv[2]
    most = int(argv[argv.index("--columns") + 1]) if "--columns" in argv else 64
    cap = int(argv[argv.index("--cap") + 1]) if "--cap" in argv else 6000
    total, solves, gains = collections.Counter(), 0, []
    for name, index, record in E.records(run_dir, set_name):
        if not record.get("tq_dump"):
            continue
        dump = json.loads(record["tq_dump"])
        edges = dump["edges"]
        if len(edges) > most:
            total["solves left out (too many columns)"] += 1
            continue
        ends = system(dump)
        basis = kernel(ends, 2 * len(dump["cells"]), len(edges))
        g = graver(basis, cap) if basis else numpy.zeros((0, len(edges)), dtype=numpy.int64)
        if g is None:
            total["solves given up (past the cap)"] += 1
            continue
        solves += 1
        count = collections.Counter()
        count["columns"], count["kernel dimension"], count["Graver elements"] = len(edges), len(basis), len(g)
        strips = (g >= 0).all(1) | (g <= 0).all(1)
        count["strips, both signs"] = int(strips.sum())
        count["mixed elements"] = int((~strips).sum())
        count["elements with an entry beyond +-2"] = int((numpy.abs(g) > 2).any(1).sum())
        count["elements with an entry +-2"] = int((numpy.abs(g) == 2).any(1).sum())
        border = [e for e in range(len(edges)) if len(ends.get(e, [])) == 1]
        uses = (g[:, border] != 0).any(1) if border else numpy.zeros(len(g), dtype=bool)
        count["elements that use a border column"] = int(uses.sum())
        chains = numpy.array([shape(b, ends) for b in g], dtype=bool) if len(g) else numpy.zeros(0, dtype=bool)
        count["elements without a border column that are no chain of cycles"] = int((~chains & ~uses).sum())
        count["elements with a border column that are no chain of cycles"] = int((~chains & uses).sum())
        for b in g[uses]:
            ends_used = int(numpy.abs(b[border]).sum())
            count[f"  border elements: {ends_used} border entries in all, largest entry {int(numpy.abs(b).max())}"] += 1
        # stage II's end point
        x = numpy.array([e[6] for e in edges], dtype=numpy.int64)
        ideal = numpy.array([e[2] for e in edges], dtype=float)
        energy = lambda v: float((((v / ideal) - 1.0) ** 2).sum())
        here, port = energy(x), port_valid.Port(dump)
        count["final numbers valid by the transcription"] = int(bool(port.valid([int(v) for v in x])))
        best = here
        for b, strip in zip(g, strips):
            y = x + b
            if (y < 0).any() or not energy(y) < here * (1.0 - 1e-12):
                continue
            kind = "strip" if strip else "mixed element"
            count[f"improving at the final numbers: {kind}s"] += 1
            if port.valid([int(v) for v in y]):
                count[f"improving and valid: {kind}s"] += 1
                best = min(best, energy(y))
        gains.append((here - best) / here if here > 0 else 0.0)
        count["solves where a valid step improves the final numbers"] = int(
            count["improving and valid: strips"] + count["improving and valid: mixed elements"] > 0)
        count["solves where only a mixed valid step improves"] = int(
            count["improving and valid: strips"] == 0 and count["improving and valid: mixed elements"] > 0)
        total.update(count)
        if "--runs" in argv:
            print(f"{name}#{index}: {dict(count)}", flush=True)
    print(f"\n{run_dir}/{set_name}: {solves} solves with a full Graver basis (at most {most} columns, cap {cap})")
    won = sorted(v for v in gains if v > 0)
    if won:
        print(f"  best valid step lowers the energy on {len(won)} solves: by {100 * won[0]:.2f} % to {100 * won[-1]:.2f} %, median {100 * won[len(won) // 2]:.2f} %")
    for key, value in total.items():
        print(f"  {value:8d}  {key.strip()}")


if __name__ == "__main__":
    main(sys.argv)
