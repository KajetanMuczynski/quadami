#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Quadami contributors
"""Trial, not a rule: does the floor (T1f) hold when a free piece of a zero cell goes to the other neighbour?

    trial_side.py RUN_DIR SET NAMES [--flip CELL] [--long]

Step Z hands every half unit of a zero strip to the cell behind the side that is not kept. Where no held wall
claims the half unit, the kept side is the side of the nearest claim or critical node (R2). Two trials in memory:

  --flip CELL   the free half units of zero cell CELL keep the other side (an intervention on one cell);
  --long        every free half unit keeps the side that is shorter on the surface inside that half unit, so
                its piece joins the neighbour it touches along the longer side (ties: as R2).

Each solve named in NAMES (comma separated) is run as coded and under the trial, and judged by the author's
Z1, Z2, T1 and T1f and by the reviewer's own reader.
"""
import collections
import json
import os
import sys
import types

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", ".."))
sys.path.insert(0, os.path.join(HERE, "..", "2026-12-03-step-z-review"))
import tmesh_embed as E   # noqa: E402
import tmesh_floor as F   # noqa: E402
import tmesh_zero as Z    # noqa: E402
import a_check            # noqa: E402


def heights(zero, side):
    """The height of every vertex of a strip's side: the places of its T-mesh edges (R1), and between two
    places in proportion to the distance along the surface."""
    v, n = side.v, len(side.v)
    known, i = {0: 0.0}, 0
    while i < n - 1:
        k = zero.wall[frozenset((v[i], v[i + 1]))][0]
        if k < 0 or zero.x[k] == 0:
            known[i + 1] = known[i]
            i += 1
            continue
        j = i
        while j < n - 1 and zero.wall[frozenset((v[j], v[j + 1]))][0] == k:
            j += 1
        base = zero.off[(v[i], k)]
        for m in range(i + 1, j + 1):
            o = zero.off.get((v[m], k))
            if o is not None:
                known[m] = known[i] + abs(o - base)
        i = j
    marks = sorted(known)
    out = [0.0] * n
    for lo, hi in zip(marks[:-1], marks[1:]):
        steps = [zero.length(v[m], v[m + 1]) for m in range(lo, hi)]
        whole, done = sum(steps), 0.0
        for m in range(lo, hi):
            out[m] = known[lo] + (known[hi] - known[lo]) * (done / whole if whole > 0 else 0.0)
            done += steps[m - lo]
    out[marks[-1]] = known[marks[-1]]
    return out


def surface_in(zero, side, low, high):
    hs, total = heights(zero, side), 0.0
    for m in range(len(side.v) - 1):
        h0, h1 = sorted((hs[m], hs[m + 1]))
        length = zero.length(side.v[m], side.v[m + 1])
        if h1 == h0:
            total += length if low <= h0 < high else 0.0
        else:
            total += length * max(0.0, min(h1, high) - max(h0, low)) / (h1 - h0)
    return total


def trial(mode, cell):
    def prepare(zero):
        def free_side(self, c, h, nearest, a, d):
            if mode == "flip":
                if c != cell:
                    return nearest
                self.count["trial: free half units flipped"] += 1
                return d if nearest is a else a
            la, ld = surface_in(self, a, h / 2, (h + 1) / 2), surface_in(self, d, h / 2, (h + 1) / 2)
            pick = a if la < ld else d if ld < la else nearest
            self.count["trial: free half units"] += 1
            self.count["trial: free half units where the shorter side is not the nearest's"] += pick is not nearest
            return pick
        zero.free_side = types.MethodType(free_side, zero)
    return prepare


def judge(name, index, g, dump, prepare):
    zero = Z.Zero(g, *Z.embeddings(g, "split"), dump)
    if prepare:
        prepare(zero)
    reason = zero.run()
    if reason:
        return "stuck: " + reason, zero, None
    reading, bad1 = zero.read()
    whole = len(reading) == sum(0 not in s for s in zero.size)
    bad2 = Z.z2(zero, dump, reading) if whole else {"not every cell read": 1}
    maps = Z.ZeroMaps(zero, g["unit"])
    floor = None
    if whole:
        maps.run(reading)
        floor, _, worst = F.measure(zero, reading, maps)
    out = a_check.check(f"{name}#{index}", g, dump, "split", False, prepare)
    out = out[0] if isinstance(out, tuple) else out
    reviewer = {k: v for k, v in out.items() if v and not k.startswith(("info", "heldinfo"))}
    lost = sum(v for k, v in zero.count.items() if k.startswith("held walls removed") or k.startswith("held end walls with"))
    verdict = (f"Z1 {'holds' if not bad1 else dict(bad1)}, Z2 {'holds' if not bad2 else dict(bad2)}, "
               f"T1 {'holds' if whole and maps.count['triangles not positive'] == 0 else 'FAILS'}, "
               f"T1f {'holds' if floor and not floor['T1f fails'] else 'FAILS'} "
               f"({floor['energy above 1e+20'] if floor else '-'} above 1e20, highest {worst if floor else 0:.3g}), "
               f"reviewer {'passes' if not reviewer else reviewer}, held walls counted lost {lost}")
    return verdict, zero, floor


def main(argv):
    run_dir, set_name, wanted = argv[1], argv[2], argv[3].split(",")
    mode = "flip" if "--flip" in argv else "long"
    cell = int(argv[argv.index("--flip") + 1]) if "--flip" in argv else None
    table = collections.Counter()
    for name, index, record in E.records(run_dir, set_name):
        if not any(x in name for x in wanted) or not record.get("tq_dump"):
            continue
        g, dump = E.parse(record["tgeom"]), json.loads(record["tq_dump"])
        print(f"{name}#{index}", flush=True)
        for label, prepare in (("as coded", None), ("trial " + mode, trial(mode, cell))):
            verdict, zero, floor = judge(name, index, g, dump, prepare)
            extra = {k: v for k, v in zero.count.items() if k.startswith("trial")}
            print(f"  {label}: {verdict} {extra or ''}", flush=True)
            for line in ("Z1 holds", "Z2 holds", "T1 holds", "T1f holds", "reviewer passes", "stuck"):
                table[(label, line)] += line in verdict
            table[(label, "solves")] += 1
    for (label, line), n in sorted(table.items()):
        print(f"{label}: {line}: {n}")


if __name__ == "__main__":
    main(sys.argv)
