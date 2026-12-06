#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Quadami contributors
"""Why a held wall of length zero in a strip's end is lost (addendum 10, after rule R2; research, TODO 5.7).

Written for the code at commit 9dcbcd37 (rule R2, `end_pieces`); rule S3 of addendum 11 replaced that hook, so
this probe runs on that commit only.

    why_held.py RUN_DIR SET NAME

For the solve NAME: the held walls step Z removes; the strip in whose end each lies; the cell behind the wall and
the cells across the strip's two long sides at that end; and then the same solve with the kept side of that
strip's two half units at that end forced to each of the four combinations, with the walls lost in each.
Claim under test: the wall stays exactly when the strip's triangles next to it go to another cell than the one
behind it. Nothing is written; the forcing is done by handing step Z other end claims for that one strip.
"""
import collections
import inspect
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
import tmesh_embed as E   # noqa: E402
import tmesh_zero as Z    # noqa: E402


def run(g, dump, force=None):
    """force: (index of the strip, claims of side a, claims of side d) or None."""
    zero = Z.Zero(g, *Z.embeddings(g, "split"), dump)
    lost, strips, state = [], [], {"n": -1}
    remove, pieces, strip = zero.remove_wall, zero.end_pieces, zero.strip

    def my_remove(e):
        if zero.wall[e][1]:
            lost.append((tuple(sorted(e)), zero.wall[e][0], inspect.stack()[1].function))
        return remove(e)

    def my_strip(c):
        state["n"] += 1
        state["c"], state["calls"] = c, 0
        return strip(c)

    def my_pieces(side, top, held_zero):
        found = pieces(side, top, held_zero)
        state["calls"] += 1
        first = state["calls"] == 1
        if first:
            strips.append({"index": state["n"], "cell": state["c"], "height": top, "vertices": {v for i in zero.members(state["c"]) for v in zero.tris[i]},
                           "held zero": [tuple(sorted(e)) for e in held_zero], "sides": []})

        def across(a, b):
            i, j = zero.directed.get((a, b)), zero.directed.get((b, a))
            cells = {zero.label[k] for k in (i, j) if k is not None} - {state["c"]}
            return sorted(cells)[0] if cells else None

        info = strips[-1]
        info["sides"].append({"claims": sorted(found), "low": across(side.v[0], side.v[1]), "high": across(side.v[-2], side.v[-1]),
                              "ends": (side.v[0], side.v[-1])})
        if first:
            info["behind"] = {e: across(*e) for e in info["held zero"] if set(e) <= info["vertices"]}
        if force and force[0] == state["n"]:
            return set(force[1] if first else force[2])
        return found

    zero.remove_wall, zero.strip, zero.end_pieces = my_remove, my_strip, my_pieces
    reason = zero.run()
    return zero, reason, lost, strips


def main(argv):
    run_dir, set_name, wanted = argv[1], argv[2], argv[3]
    for name, index, record in E.records(run_dir, set_name):
        if wanted not in name or not record.get("tq_dump"):
            continue
        g, dump = E.parse(record["tgeom"]), json.loads(record["tq_dump"])
        zero, reason, lost, strips = run(g, dump)
        print(f"{name}: stuck {reason}; held walls removed as the rule stands: {[(e, k) for e, k, f in lost]}")
        seen = set()
        for e, kind, where in lost:
            if kind in seen:        # one mesh edge of each T-mesh edge is enough
                continue
            seen.add(kind)
            for s in strips:
                if e in s["behind"]:
                    a, d = s["sides"]
                    top = s["height"]
                    print(f"  wall {e} (T-mesh edge {kind}, number {zero.x[kind]}) lies in the end of strip {s['index']} (cell {s['cell']}, height {top})")
                    print(f"    cell behind the wall: {s['behind'][e]}; cell across side a at the lower / upper end: {a['low']} / {a['high']}; across side d: {d['low']} / {d['high']}")
                    print(f"    claims as the rule stands: side a {a['claims']}, side d {d['claims']}")
                    for label, ca, cd in (("side a kept at both ends", [0, top], []), ("side d kept at both ends", [], [0, top]),
                                          ("a below, d above", [0], [top]), ("d below, a above", [top], [0])):
                        _, r2, lost2, _ = run(g, dump, (s["index"], ca, cd))
                        low = (d if 0 in ca else a)["low"]          # the cell that takes the strip's triangles at its lower end
                        high = (d if top in ca else a)["high"]      # and at its upper end
                        gone = sorted({x for x, k, f in lost2})
                        print(f"    forced: {label:26s} -> the strip's triangles go to cell {low} below and {high} above; "
                              f"{'the wall is LOST' if e in gone else 'the wall stays'}; held walls lost in the whole solve: {gone}"
                              f"{'; stuck: ' + r2 if r2 else ''}")
        return


if __name__ == "__main__":
    main(sys.argv)
