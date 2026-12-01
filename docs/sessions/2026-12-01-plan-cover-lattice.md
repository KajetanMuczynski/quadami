# 2026-12-01 · Claude (cloud thread) · PLAN, committed before any run: the standard lattice for the cover
- Repos/commits: exp/guide-ring-cycles, this commit (switch `cover_lattice=points`, off by default; `tools/bench/run_summary.py`).
  Follows `2026-11-30-cover-lattice-parity.md`. Baseline master 76a81ac.
- Asked (Kajetan, 2026-12-01): "Do the tests then."
- Question: the cover asks for even seam translations, which puts every quarter-turn cone on a point with u + v even.
  An integer grid map needs only integer translations and cones on integer points. Is the coarser lattice the floor
  under the rounding damage and the dropped marked lines?
- Switch: translations get period 1, and both uv coordinates of one corner of every cone get period 1. Nothing else.

All counts by `tools/bench/run_summary.py` (report.json `folded_faces`, stages.jsonl `extractor`, `cover_result`,
`island`). It reproduces the earlier tables on the old run folders: blade fallback off 278 folded / 14 runs with
5+ / 9 with energy ratio 2.5+; `round_batches=40` 130 / 11 / 4; lines all kept master 2 of 24 (whole axe 2 of 12),
`round_batches=40` + `mark_turns=1.0` 21 (8); `blend` lines dropped 37 / 46 / 40 % at 5,000 and 38 / 39 / 0 % at 20,000.
Every arm: plain + 5 one-ulp replicates (`--replicates 5`).

## T0 build identity (blade `axe`, fallback off, no switch)
Pass: exactly 278 folded, 14 runs with 5+, 3 traced, 66 non-quads. Fail: anything else -> build drift, stop.

## T1 validity (blade, fallback off, `cover_lattice=points`)
Pass: runs extracted by tracing <= 3 and non-quads <= 66 (the baseline's), no failed run, and on one rounded dump
`cone_parity.py` shows every cone corner integer with quarter-turn cones of both parities.
Fail: more traced runs or more non-quads than the baseline, a failed run, or a non-integer cone -> the maps are not
valid as built; stop and report, T2-T5 are not run.

## T2 effect on rounding damage (blade, fallback off): `points`, and `points` + `round_batches=40`
- Pass (the lattice is the floor): `points` <= 139 folded (half of 278) and `points` + 40 batches <= 65 (half of 130).
- Partial: `points` + 40 batches 66-104.
- Fail: `points` + 40 batches >= 105 (within 20 % of 130): the lattice is not the floor.
Reported either way: runs with 5+, largest rounded flip count, runs with energy ratio 2.5+.
Second route for a pass: the map's own counts (rounded flips, energy ratio) must move the same way, and T3/T4.

## T3 lines kept (fallback on; blade 24 runs, whole axe 12): `points`, and `points` + `round_batches=40` + `mark_turns=1.0`
- `points` alone, blade: pass >= 12 of 24 keep all four lines (master 2); fail <= 5; between is partial.
- Combination: pass >= 21 of 24 and >= 8 of 12 (what the two older switches reach without it); reported either way.

## T4 Kajetan's models (`blend`, 3 models x 2 targets x 6 runs, fallback on): same two arms
Every earlier switch made at least one model worse.
- Pass: marked lines dropped fall by 10 points or more on all three models at 5,000 and no model is more than
  5 points worse at 20,000.
- Fail: any model more than 5 points worse at either target.
- Else partial. `blend_plain` folded faces are reported, not judged.

## T5 no harm (public `cad`, `closed`, `primitives`, `corpus`; private `turnbands_plain`): `points` against no switch
- Pass: per set, folded faces and non-quads not more than 10 % above the baseline's (or +5 where the baseline is
  under 50), no failed run, `closed`: no run changes its Euler characteristic that the baseline keeps.
- Fail: otherwise, named per set.
- Prediction for the bands: within 20 % of the baseline (their flips are in the continuous solve, before rounding).

## Collisions with earlier tests
- Same inputs, same counter and same thresholds' reference numbers as the 11-30 extremes; T0 guards the comparison.
- Tests the line marked [I] on 11-30 ("the floor is the period-2 lattice itself; untestable through libQEx").
  `cover_period=1` then gave odd translations without integer cones, so libQEx refused; this switch adds the cones.
- Does not reuse the row-count measure or the part-size analysis, both withdrawn or disputed.
- Thresholds are fixed here; a result between pass and fail is reported as partial, not rounded up.

## Not in this round
Other public sets, cpu time, the add-on. A fresh worker recounts only if T2 or T4 passes (a headline claim).
