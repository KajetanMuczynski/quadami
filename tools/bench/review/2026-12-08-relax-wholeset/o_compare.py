#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Quadami contributors
"""Step O version 1 (exp/step-o 0fd9c57) against the slice without O, per solve, from two `tmesh_slice.py run` files.

    o_compare.py SET NONE.jsonl NEWTON.jsonl

Prints per set: O1 / O2 / S1t / X1 failures with the solves, X1 changes between arms, X2 (folded quads) none and
newton summed, and how many solves have X2 up, down or the same. No number is changed.
"""
import collections
import json
import sys


def main(argv):
    none = {json.loads(l)["solve"]: json.loads(l) for l in open(argv[2])}
    newton = {json.loads(l)["solve"]: json.loads(l) for l in open(argv[3])}
    assert set(none) == set(newton), "the two files hold different solves"
    bad = lambda r, k: k not in r or any(r[k].values())
    print(f"{argv[1]}: {len(newton)} solves")
    for k in ("o1", "o2", "s1t", "x1"):
        fails = [s for s, r in newton.items() if "s1t" in r and bad(r, k)]
        print(f"  {k.upper()} fails on {len(fails)}", [(s, {a: b for a, b in newton[s].get(k, {}).items() if b}) for s in fails][:12])
    x1_change = [s for s in newton if bad(none[s], "x1") != bad(newton[s], "x1")]
    print(f"  X1 differs between arms on {len(x1_change)}: {x1_change}")
    both = [s for s in newton if "quads" in none[s] and "quads" in newton[s]]
    a = sum(none[s].get("folded", 0) for s in both)
    b = sum(newton[s].get("folded", 0) for s in both)
    move = collections.Counter("up" if newton[s].get("folded", 0) > none[s].get("folded", 0) else
                               "down" if newton[s].get("folded", 0) < none[s].get("folded", 0) else "same" for s in both)
    ok = [s for s in both if not bad(none[s], "x1") and not bad(newton[s], "x1")]
    print(f"  X2 folded quads on {len(both)} solves with quads in both: none {a}, newton {b}; solves {dict(move)}")
    print(f"  X2 on the {len(ok)} solves where X1 holds in both: none {sum(none[s].get('folded', 0) for s in ok)}, "
          f"newton {sum(newton[s].get('folded', 0) for s in ok)}")
    quads = (sum(none[s]["quads"] for s in both), sum(newton[s]["quads"] for s in both))
    print(f"  quads none {quads[0]}, newton {quads[1]}")


if __name__ == "__main__":
    main(sys.argv)
