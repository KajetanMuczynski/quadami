# SPDX-License-Identifier: GPL-3.0-or-later
"""Claim D, second part: why the wall beside the lost held piece was given up. For every lost
held edge, the strip(s) at whose end it lies: which side ends at its plain end, which side Q1 kept
in the unit next to it, and what made the other side win (a held unit there, or only the rule of
the nearest critical thing / the tie). Reviewer's instrumented run; the author's file is unchanged.

    d_strips.py [--arm split|snap] [--limit N] [--only NAME]
"""
import collections
import math
import sys

import common
from common import E, Z


def keep_rule(top, held_a, nodes_a, held_d, nodes_d):
    """Copy of the choice in Zero.strip (lines 569-579 of tmesh_zero.py), with the reason."""
    things = [(2 * u + 1, "a") for u in held_a] + [(2 * q, "a") for q in nodes_a] + \
             [(2 * u + 1, "d") for u in held_d] + [(2 * q, "d") for q in nodes_d]
    keep = []
    for u in range(top):
        if u in held_a or u in held_d:
            keep.append(("a" if u in held_a else "d", "held unit"))
            continue
        da = min([abs(p - 2 * u - 1) for p, s in things if s == "a"] or [math.inf])
        dd = min([abs(p - 2 * u - 1) for p, s in things if s == "d"] or [math.inf])
        why = "nothing critical on either side (first side)" if da == dd == math.inf else \
              "tie (first side)" if da == dd else f"nearest critical thing (a {da}, d {dd})"
        keep.append(("a" if da <= dd else "d", why))
    return keep


def main(argv):
    arm = common.arg(argv, "--arm", "split")
    total = collections.Counter()
    for tag, record, g, dump in common.solves(common.arg(argv, "--limit", None, int), common.arg(argv, "--only")):
        zero = Z.Zero(g, *Z.embeddings(g, arm), dump)
        x = zero.x
        strips, current = [], {}
        read_strip, held_units, strip = zero.read_strip, zero.held_units, zero.strip

        def rs(c, mine):
            a, d, line = read_strip(c, mine)
            current.clear()
            current.update(c=c, a=list(a.v), d=list(d.v), top=len(line) - 1, units=[], ida=id(a), idd=id(d))
            return a, d, line

        def hu(side, top):
            units, nodes, *rest = held_units(side, top)     # addendum 12 added a third value (N5)
            current["units"].append((set(units), set(nodes)))
            return (units, nodes, *rest)

        def st(c):
            current.clear()
            try:
                return strip(c)
            finally:
                if current.get("units") and len(current["units"]) == 2:
                    strips.append(dict(current))
        zero.read_strip, zero.held_units, zero.strip = rs, hu, st
        lost, remove = [], zero.remove_wall

        def spy(e):
            if zero.wall[e][1]:
                lost.append((e, zero.wall[e][0]))
            remove(e)
        zero.remove_wall = spy
        wall0 = {e: list(w) for e, w in zero.wall.items()}
        at0 = collections.defaultdict(list)
        for e in wall0:
            p, q = tuple(e)
            at0[p].append(q)
            at0[q].append(p)
        zero.run()
        for e, kind in lost:
            total["lost held edges"] += 1
            p, q = tuple(e)
            plain = [v for v in (p, q) if v not in zero.critical]
            found = 0
            for s in strips:
                for name, other in (("a", "d"), ("d", "a")):
                    v = s[name]
                    for end, unit in ((0, 0), (-1, s["top"] - 1)):
                        if v[end] in (p, q):
                            # the side's first wall from that end
                            nxt = v[1] if end == 0 else v[-2]
                            w = wall0.get(frozenset((v[end], nxt)))
                            keep = keep_rule(s["top"], s["units"][0][0], s["units"][0][1], s["units"][1][0], s["units"][1][1])
                            kept, why = keep[unit]
                            mine = s["units"][0 if name == "a" else 1]
                            theirs = s["units"][1 if name == "a" else 0]
                            found += 1
                            total[f"strip side ends at the piece's {'plain' if v[end] in plain else 'critical'} end"] += 1
                            key = (f"  side of the piece kept in the next unit: {kept == name}; decided by: {why if 'nearest' not in why else 'nearest critical thing'}; "
                                   f"other side held in that unit: {unit in theirs[0]}; side's first wall there held: {bool(w and w[1])}, x>0: {bool(w and x[w[0]] > 0)}")
                            total[key] += 1
                            if kept != name and unit not in theirs[0]:
                                print(f"  {tag}: T-edge {kind}: side of the piece NOT kept though the other side has no held wall in that unit; {why}; strip {s['c']} top {s['top']} "
                                      f"held units mine {sorted(mine[0])} nodes {sorted(mine[1])}; other held {sorted(theirs[0])} nodes {sorted(theirs[1])}")
            total[f"lost edges found at the end of {found} strip sides"] += 1
    for k in total:
        print(f"{k}: {total[k]}")


if __name__ == "__main__":
    main(sys.argv)
