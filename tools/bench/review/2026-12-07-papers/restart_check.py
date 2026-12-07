#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Quadami contributors
"""Control for addendum 14, V2: a restart of step Z starts from a clean state (research, TODO 5.7).

    restart_check.py RUN_DIR SET

For every solve with a zero strip: step Z is run once as usual. Then again on a new object, with the first
order made to be stuck after half of its strips were handled (an exception raised from outside), and with
the second order made the same as the first. If the restart leaves anything of the broken first run behind,
the two results differ. Compared: vertices, triangles, their cells, walls, pins and places, to the last bit.
"""
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
import tmesh_embed as E  # noqa: E402
import tmesh_zero as Z  # noqa: E402


def state(zero):
    return (zero.pos, zero.tris, zero.tuv, zero.label, sorted(zero.wall.items(), key=repr), sorted(zero.lat.items(), key=repr),
            sorted(zero.off.items(), key=repr), sorted(zero.count.items()))


class Broken(Z.Zero):
    """The first order is stuck half way; every order is the order by index."""

    def strip_order(self):
        strips = [c for c in range(len(self.cells)) if 0 in self.size[c] and self.size[c] != (0, 0)]
        self.break_at = len(strips) // 2 if not self.stuck_in else None
        self.calls = 0
        return strips

    def handle(self, c, waiting=()):
        if not waiting:
            if self.calls == self.break_at:
                raise Z.Stuck("broken from outside")
            self.calls += 1
        return super().handle(c, waiting)


def main(argv):
    run_dir, set_name = argv[1], argv[2]
    tested = same = restarted = 0
    for name, index, record in E.records(run_dir, set_name):
        if not record.get("tq_dump"):
            continue
        g, dump = E.parse(record["tgeom"]), json.loads(record["tq_dump"])
        plain = Z.Zero(g, *Z.embeddings(g, "split"), dump)
        if not any(0 in s and s != (0, 0) for s in plain.size):
            continue
        reason = plain.run()
        broken = Broken(g, *Z.embeddings(g, "split"), dump)
        again = broken.run()
        tested += 1
        restarted += broken.stuck_in == ["broken from outside"]
        wanted = state(plain)
        got = state(broken)
        got = got[:-1] + (sorted((k, v) for k, v in got[-1] if "(V2)" not in k),)
        equal = reason == again and got == wanted
        same += equal
        if not equal:
            print(f"{name}#{index}: the restarted run differs from a fresh one")
    print(f"restart of step Z: {tested} solves with a zero strip, {restarted} restarted after a first order broken half way, "
          f"{same} equal to a fresh run to the last bit")


if __name__ == "__main__":
    main(sys.argv)
