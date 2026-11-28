#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Quadami contributors
"""How far T's guide chain sits from the drawn line, two arms paired (research, TODO 5.7).

    chain_offset.py RUN_A RUN_B --set SET[:TARGET] [--set ...]

RUN_A and RUN_B are ab.py run folders made with `--cli-arg=--experiment=guide_rings_debug=1` (and the
other dumps ring_events.py needs to pick the kept solve). Only inputs with one guide loop are read,
and only runs where both arms kept one chain in T. Per run, in output edges near the line (h_loc of
loop_gate.py): the chain's vertex count, its kinks over 45 degrees, the 95th percentile of the chain's
vertices and of the chain off the drawn line, of the drawn line off the chain, and the chain's length
over the drawn length; then B against A on the same input and replicate. With the output's loop the
distance splits in two: drawn line to T's chain (here) and T's chain to the output loop (`--output`
adds that, for loops that close in both arms).
"""
import argparse
import glob
import os
import re
import sys

import numpy as np
from scipy.stats import spearmanr

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import guides_report as gr  # noqa: E402
import loop_gate  # noqa: E402
import ring_events  # noqa: E402

STEP = 0.05   # of h_loc
STUBS = re.compile(r"guide stubs: collapsed (\d+);")


def two_way(p, q, step):
    forward = loop_gate.segment_distance(gr.sample(p, step, True), q, np.roll(q, -1, axis=0))
    back = loop_gate.segment_distance(gr.sample(q, step, True), p, np.roll(p, -1, axis=0))
    return max(np.percentile(forward, 95), np.percentile(back, 95))


def chain_of(run_dir):
    """(the kept solve's chain if it is the only one, stub collapses reported) of a run."""
    chains = [np.array(c, float) for c in ring_events.parse(run_dir)[0].values() if len(c) >= 3]
    collapsed = 0
    with open(os.path.join(run_dir, "log.txt"), errors="replace") as f:
        for line in f:
            m = STUBS.match(line)
            if m:
                collapsed = int(m.group(1))
    return (chains[0] if 1 == len(chains) else None), collapsed


def chain_stats(chain, raw, line, h_loc):
    edges = np.linalg.norm(np.roll(chain, -1, axis=0) - chain, axis=1)
    a, b = raw, np.roll(raw, -1, axis=0)
    return {
        "vertices": len(chain),
        "kinks": int((ring_events.turns(chain) > ring_events.KINK).sum()),
        "vertices_off": float(np.percentile(loop_gate.segment_distance(chain, a, b), 95)) / h_loc,
        "chain_off": float(np.percentile(loop_gate.segment_distance(
            gr.sample(chain, STEP * h_loc, True), a, b), 95)) / h_loc,
        "line_off": float(np.percentile(loop_gate.segment_distance(
            line, chain, np.roll(chain, -1, axis=0)), 95)) / h_loc,
        "length": float(edges.sum()),
    }


def output_loop(run_dir, source, row):
    """The closed output loop loop_gate.py scored best, as positions."""
    positions_in, _, lines = gr.load_obj(source)
    positions, faces, _ = gr.load_obj(os.path.join(run_dir, "out.obj"))
    loops, _ = gr.guide_loops(lines)
    path = gr.smoothed(positions_in[loops[0]], row["h"])
    best = None
    for closed, loop in gr.output_loops(faces):
        if not closed:
            continue
        d = two_way(positions[loop], path, loop_gate.SAMPLE * row["h_loc"])
        if best is None or d < best[0]:
            best = (d, positions[loop])
    return None if best is None else best[1]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("run_a")
    ap.add_argument("run_b")
    ap.add_argument("--set", action="append", required=True, help="SET or SET:TARGET, repeatable")
    ap.add_argument("--output", action="store_true", help="also T's chain to the output loop")
    ap.add_argument("--work", default=os.environ.get("AR_WORK"))
    a = ap.parse_args()
    work = a.work or os.path.dirname(os.path.dirname(os.path.abspath(a.run_a)))
    sources = gr.corpus_sources(work)
    rows = []
    for spec in a.set:
        name, _, target = spec.partition(":")
        pattern = os.path.join(a.run_a, name, "*", "quality-t" + (target or "*"), "u*")
        for run_a in sorted(glob.glob(pattern)):
            run_b = os.path.join(a.run_b, os.path.relpath(run_a, a.run_a))
            if not all(os.path.exists(os.path.join(r, "out.obj")) for r in (run_a, run_b)):
                continue
            source = gr.input_of(run_a, work, sources)
            if source is None:
                continue
            positions_in, _, lines = gr.load_obj(source)
            loops, _ = gr.guide_loops(lines)
            if 1 != len(loops):
                continue
            (chain_a, _), (chain_b, collapsed) = chain_of(run_a), chain_of(run_b)
            if chain_a is None or chain_b is None:
                continue
            gate_a = loop_gate.cached(run_a, source)[0]
            gate_b = loop_gate.cached(run_b, gr.input_of(run_b, work, sources))[0]
            h_loc = gate_a["h_loc"]
            raw = positions_in[loops[0]]
            line = gr.sample(raw, STEP * h_loc, True)
            drawn = float(np.linalg.norm(np.roll(raw, -1, axis=0) - raw, axis=1).sum())
            row = {"a": chain_stats(chain_a, raw, line, h_loc), "b": chain_stats(chain_b, raw, line, h_loc),
                   "collapsed": collapsed, "drawn": drawn}
            for side in ("a", "b"):
                row[side]["length"] /= drawn
            if a.output and gate_a["closes"] and gate_b["closes"]:
                for side, run_dir, chain, gate in (("a", run_a, chain_a, gate_a), ("b", run_b, chain_b, gate_b)):
                    loop = output_loop(run_dir, gr.input_of(run_dir, work, sources), gate)
                    if loop is not None:
                        row[side]["output_off"] = float(two_way(loop, chain, loop_gate.SAMPLE * h_loc)) / h_loc
                        row[side]["d95"] = gate["d95"]
            rows.append(row)
    print("runs with one chain in T on both sides: %d" % len(rows))
    print("| per run | A, median | B, median | B minus A, median | up | down | runs |")
    print("|---|---|---|---|---|---|---|")
    names = [("vertices", "chain vertices"), ("kinks", "kinks over 45 degrees"),
             ("vertices_off", "chain vertices off the drawn line, p95"),
             ("chain_off", "chain off the drawn line, p95"), ("line_off", "drawn line off the chain, p95"),
             ("length", "chain length / drawn length")]
    if a.output:
        names += [("d95", "output loop off the drawn line (gate d95)"),
                  ("output_off", "output loop off T's chain, p95")]
    for key, title in names:
        both = [r for r in rows if key in r["a"] and key in r["b"]]
        if not both:
            continue
        x = np.array([r["a"][key] for r in both], float)
        y = np.array([r["b"][key] for r in both], float)
        print("| %s | %.3f | %.3f | %+.3f | %d | %d | %d |" % (title, np.median(x), np.median(y),
              np.median(y - x), int((y > x).sum()), int((y < x).sum()), len(both)))
    if rows and any(r["collapsed"] for r in rows):
        rise = [r["b"]["line_off"] - r["a"]["line_off"] for r in rows]
        rho, p = spearmanr(rise, [r["collapsed"] for r in rows])
        print("\nrise of \"drawn line off the chain\" against B's stub collapses: Spearman %.2f, p %.2g" % (rho, p))


if __name__ == "__main__":
    main()
