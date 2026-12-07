# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Quadami contributors
"""time_check decides on timings: a separated slowdown fails, noise and small cases do not.

    python -m unittest discover -s tools/bench/tests -v
"""
import contextlib
import io
import json
import os
import sys
import tempfile
import unittest

BENCH = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BENCH)
import time_check  # noqa: E402


def runs(seconds, passes=0, out="x", rc=0):
    return [{"seconds": s, "wall": s + 0.05, "rc": rc, "passes": passes, "out": out} for s in seconds]


def case(mesh, base, cand, **kw):
    return {"set": "corpus", "mesh": mesh, "res": "quality", "target": 2000,
            "baseline": runs(base, kw.get("pb", 0)), "candidate": runs(cand, kw.get("pc", 0), kw.get("out", "x"))}


def data(*cases):
    return {"candidate": {"ref": "new"}, "baseline": {"ref": "old"}, "set": "corpus", "repeats": 3,
            "platform": "linux", "cases": list(cases)}


def decide(d, *extra):
    a = time_check.parser().parse_args(["decide", "unused"] + list(extra))
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        rc = time_check.decide(d, a)
    return rc, out.getvalue()


class TimeCheckTest(unittest.TestCase):
    def test_same_times_pass(self):
        rc, text = decide(data(case("a", [10, 10.4, 9.8], [10.1, 9.9, 10.3]),
                               case("b", [5, 5.1, 5.2], [5.2, 5.0, 5.1])))
        self.assertEqual(rc, 0)
        self.assertIn("check passes", text)
        self.assertNotIn("**slower**", text)

    def test_keep_parts_like_slowdown_fails_and_names_passes(self):
        # The 0.4 sword: x1.8 with two extra island passes, the rest unchanged.
        rc, text = decide(data(case("sword", [4.0, 4.1, 3.9], [7.1, 7.3, 7.0], pb=0, pc=2, out="y"),
                               case("spot", [3, 3.1, 3.05], [3.02, 3.1, 3.0])))
        self.assertEqual(rc, 1)
        row = next(line for line in text.splitlines() if line.startswith("| sword"))
        self.assertIn("**slower**", row)
        self.assertIn("0 → 2", row)
        self.assertIn("differs", row)

    def test_overlapping_repeats_are_not_slower(self):
        # Median x1.4, but one baseline repeat is slower than a candidate one: noise, not a finding.
        rc, text = decide(data(case("a", [5, 5.1, 9.0], [7, 7.1, 7.2])), "--max-set", "9")
        self.assertEqual(rc, 0)

    def test_small_cases_need_the_delta(self):
        # x2 on a 0.2 s case: under --min-delta, and out of the geo-mean (--min-seconds).
        rc, text = decide(data(case("tiny", [0.2, 0.21, 0.2], [0.4, 0.41, 0.42]),
                               case("big", [10, 10, 10], [10, 10.1, 10])))
        self.assertEqual(rc, 0)
        self.assertIn("1 cases of ≥ 1.0 s", text)

    def test_broad_small_slowdown_fails_the_set(self):
        # Every case x1.2: no case reaches x1.3, but the set geo-mean does reach x1.15.
        rc, text = decide(data(*[case(f"m{i}", [10, 10.1, 9.9], [12, 12.1, 11.9]) for i in range(4)]))
        self.assertEqual(rc, 1)
        self.assertIn("slower set", text)

    def test_failed_run_gives_no_time(self):
        c = case("a", [5, 5, 5], [5, 5, 5])
        c["candidate"] = runs([5, 5, 5], rc=2)
        rc, text = decide(data(c))
        self.assertEqual(rc, 0)
        self.assertIn("candidate failed", text)

    def test_extra_passes_from_stages(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "stages.jsonl")
            stages = [{"stage": "run"},
                      {"stage": "island", "retry_attempts": 1, "keep_parts": 1, "sharp_edges_dropped": 0},
                      {"stage": "island", "island_raise": 2},
                      {"stage": "island"}]
            with open(p, "w") as fp:
                fp.write("\n".join(json.dumps(s) for s in stages) + "\n")
            self.assertEqual(time_check.extra_passes(p), 3)
            self.assertIsNone(time_check.extra_passes(os.path.join(d, "missing.jsonl")))


if __name__ == "__main__":
    unittest.main()
