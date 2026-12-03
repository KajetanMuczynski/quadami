# SPDX-License-Identifier: GPL-3.0-or-later
"""Claim D, intervention: is losing the held pieces forced by the numbers, or by step Z's choice?

Rule Q1 (addendum 7) keeps a side "wherever it carries something critical (a critical node, a marked
line, a border)", elsewhere "that of the nearest critical thing along the strip". The code counts a
held wall of length zero as a critical thing only strictly inside a side (0 < height < top); one that
sits at the strip's end, next to a side's first or last vertex, is counted for neither side. Here it
is counted for the side whose end vertex is its plain (not critical) end: a critical thing at height
0 or top of that side (entered a hair outside the strip, so that two such pieces at one end do not
count as "critical on both sides"). Nothing else is changed. The result is tested by the author's Z1, Z2 and T1
and by the reviewer's own reading (a_check.py).

    d_intervene.py [--arm split|snap] [--limit N] [--only NAME]
"""
import collections
import sys

import common
from common import E, Z
import a_check

SWAP = "--swap" in sys.argv   # which side wins when both have such a piece at one end


def prepare(zero):
    held_units = zero.held_units
    zero._extra = 0

    def patched(side, top):
        units, nodes = held_units(side, top)
        for end, height, inner in ((side.v[0], 0, side.v[1]), (side.v[-1], top, side.v[-2])):
            if end in zero.critical:
                continue
            for e, w in zero.wall.items():      # slow but plain; strips are few
                if end in e and w[1] and zero.is_zero(e) and inner not in e:
                    # just outside the strip, and not the same number on the two sides, so that the
                    # code's "two critical nodes at one height" (stuck) is not set off by it
                    nodes.add(height + (-1 if height == 0 else 1) * ((0.01 if side.up else 0.02) if not SWAP else (0.02 if side.up else 0.01)))
                    zero._extra += 1
                    break
        return units, nodes
    zero.held_units = patched


def main(argv):
    arm = common.arg(argv, "--arm", "split")
    total, n, good = collections.Counter(), 0, 0
    for tag, record, g, dump in common.solves(common.arg(argv, "--limit", None, int), common.arg(argv, "--only")):
        out, zero, mesh, layout, turns = a_check.check(tag, g, dump, arm, False, prepare)
        n += 1
        line = {k: v for k, v in out.items() if v and k.split(":")[0] in ("stuck", "layout", "mesh", "match")}
        total.update(out)
        total["sides given a critical thing at their end by the intervention"] += zero._extra
        total["author's count: held walls removed"] += zero.count["held walls removed"]
        total["author's count: zero stretches that end in nothing"] += zero.count["zero stretches that end in nothing, removed"]
        total["author's count: switches of the kept side"] += zero.count["switches of the kept side"]
        if turns is not None:
            reading, bad1 = zero.read()
            whole = len(reading) == sum(0 not in s for s in zero.size)
            bad2 = Z.z2(zero, dump, reading) if whole else {"not tested": 1}
            total["author's Z1 holds (all clauses)"] += not bad1
            total["author's Z2 holds"] += not bad2
            for k, v in bad1.items():
                total["author's Z1 clause: " + k] += v
            if whole and not bad2:
                maps = Z.ZeroMaps(zero, g["unit"]).run(reading)
                wanted = record.get("tq_implied_quads")
                t1 = maps.count["triangles not positive"] == 0 and maps.count["cells mapped"] == len(reading) and \
                    (wanted is None or int(round(wanted)) == maps.count["quads"])
                total["author's T1 holds"] += t1
                total["T1 triangles"] += maps.count["triangles"]
                total["T1 triangles not positive"] += maps.count["triangles not positive"]
        good += not line
        print(f"{tag} {arm}: reviewer's reading {'HOLDS' if not line else 'FAILS ' + str(line)}; held walls removed {zero.count['held walls removed']}; held edges no walls at the end {out['heldinfo: held edges that are no walls now']}", flush=True)
    print(f"\narm {arm}, with the intervention: reviewer's reading holds on {good} of {n}")
    for k in sorted(total):
        print(f"  {k}: {total[k]}")


if __name__ == "__main__":
    main(sys.argv)
