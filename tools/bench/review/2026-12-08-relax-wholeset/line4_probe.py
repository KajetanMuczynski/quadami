#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Quadami contributors
"""Second route for line-audit-4 failures: what the held quad edges with != 2 quads are.

    PYTHONPATH=<line-audit tree>/tools/bench:<line-audit tree>/tools/bench/review/2026-12-08-line-audit \
      line4_probe.py RUN_DIR QEX SOLVE [SOLVE ...]

Re-extracts the quads exactly as line_audit.py audit does (route3d.quads_of of the first traced record) and, for
every quad edge used by a count other than 1 or 2 quads, or by quads with a repeated corner, prints the count, whether
the edge is degenerate (one vertex) and the corner lists of its quads. Independent of the H-on test: lists all such
edges, then says which of them have both ends on H.
"""
import collections
import os
import sys

import numpy as np

import line_audit as LA
import route3d as R


def main(argv):
    run_dir, qex = argv[1], argv[2]
    for solve in argv[3:]:
        folder = os.path.join(run_dir, solve)
        recs = LA.records_of(os.path.join(folder, "stages.jsonl"))
        idx, rec = next((i, r) for i, r in enumerate(recs) if r and "tgeom" in r)
        g, V, Q, why = R.quads_of(rec, qex, argv)
        if why:
            print(solve, "no quads:", why)
            continue
        P = np.array(g["pos"], float)
        diag = float(np.linalg.norm(P.max(0) - P.min(0)))
        Hp = [(P[a], P[b]) for a, b in (tuple(e) for e in R.flagged_edges(g))]
        on = {i for i, p in enumerate(V) if any(LA.seg_dist(p[None, :], A, B)[0] <= LA.ON * diag for A, B in Hp)}
        uses = collections.defaultdict(list)
        for qi, q in enumerate(Q):
            for k in range(4):
                uses[frozenset((q[k], q[(k + 1) % 4]))].append(qi)
        rep = [qi for qi, q in enumerate(Q) if len(set(q)) < 4]
        odd = {e: qs for e, qs in uses.items() if len(qs) > 2 or len(e) == 1}
        print(f"{solve}: {len(Q)} quads, {len(rep)} with a repeated corner, edges used by >2 quads or degenerate: "
              f"{len(odd)}")
        for e, qs in sorted(odd.items(), key=lambda x: sorted(x[0])):
            print(f"  edge {sorted(e)} on H: {e <= on}, degenerate {len(e) == 1}, used {len(qs)}x by quads "
                  f"{[list(Q[q]) for q in qs]}")


if __name__ == "__main__":
    main(sys.argv)
