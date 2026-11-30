# 2026-11-30 · Claude (cloud thread) · Real models: the folds are starved small parts; the dropped lines are a second problem
- Repos/commits: exp/guide-ring-cycles 3dbc6c4 (no code change here; experiment build without switches = master
  76a81ac for the baseline arms). Follows `2026-11-30-rounding-extremes-and-real-models.md`.
- Asked (Kajetan): test the part-size question thoroughly; state the reasoning for each test; say whether the
  testing is going in circles.
- Inputs (private, never in the repo): Dragon_Flail, pCylinder1, sword_piece_2 from his `MODELE_TEST.blend`, split
  into their 137 face-connected parts; 115 carry marked edges, 109 are open. `ab.py run --replicates 2` (plain + 2
  one-ulp replicates; aggregates over 137 parts), `--target-map` for per-part quad counts.

## Why these tests
The whole-model runs of the previous note mixed two things: parts and marked lines. Each test below changes one.
1. Each part alone at its share of 5,000 quads: where do the folded faces come from? (No intervention; checks
   that parts run alone reproduce the whole-model numbers.)
2. The same parts at 1,000 quads each: is the quad count per part the cause? (Intervention on the one suspect.)
3. Small parts at 30-500 quads: where does it stop? (Dose-response; gives the size of a remedy.)
4. The earlier switches on the parts at 1,000 quads: do they help where starvation is out of the way?
5. Test 4 again at 500 and 2,000 quads: is a gain tied to one count? (Second route for a large effect.)

## Measured [M]
Before any run: a part's share of 5,000 quads has a median of 13 / 20 / 46 (flail / pCylinder1 / sword); 103 of
137 parts get under 50 quads, 69 under 20.

1 and 2. Each part alone (3 runs each):

| share of 5,000 | parts | at its share: folded per 1,000 quads | at 1,000 quads: folded per 1,000 |
|---|---|---|---|
| under 20 | 69 | 30.6 | 1.3 |
| 20-50 | 34 | 95.3 | 0.9 |
| 50-300 | 23 | 0.3 | 0.3 |
| 300 or more | 11 | 2.1 | 2.0 |

At share targets the parts under 50 quads carry 87 % of the folded faces with 15 % of the quads; the ten worst
are ten copies of one closed 114-triangle piece of the flail at about 42 quads (7-17 folded faces per run each,
0-1 at 1,000 quads). Check: the parts add up to 121 / 36 / 13 folded per run against 116 / 42 / 6 in the
whole-model runs.

3. The 103 small parts, folded per 1,000 quads at 30 / 60 / 120 / 250 / 500 / 1,000 quads asked:
57.6 / 32.0 / 10.5 / 2.7 / 1.3 / 1.2.

4 and 5. Marked lines dropped by the fold fallback, all 137 parts:

| quads per part | master | `mark_turns=1.0` + `round_batches=40` |
|---|---|---|
| 500 | 92 of 612 (15 %) | 79 of 609 (13 %) |
| 1,000 | 307 of 687 (45 %) | 102 of 687 (15 %) |
| 2,000 | 236 of 738 (32 %) | 203 of 738 (28 %) |

At 1,000 quads alone: `mark_turns=1.0` 25 %, `round_batches=40` 37 %, size fix (`size_creases=ignore` +
`cell_ratio_max=16`) 26 % with folded faces 420 -> 635. Below about 250 quads a part's marks are mostly not
tracked as lines at all (24 lines on the 103 small parts at their share, 468 at 1,000 quads).

## What it shows
- [M] On these models the folded faces are a budget problem: parts that get under 50 quads fold 15-50 times
  more per quad than the same parts at 250 quads or more. Splitting 5,000 quads by area over 18-92 parts starves
  most of them; the present floor (output median 28-29 quads) is far below the knee near 250.
- [M] The dropped lines are a second problem that more quads do not cure: 15-45 % on master at 500-2,000 quads
  per part, and not monotonic in the count.
- [M] The two switches from the axe cut the dropped lines to a third at 1,000 quads per part and do almost
  nothing at 500 and 2,000. Yesterday's "nothing generalises" and a claim of "both generalise" would both be
  wrong: the effect depends on the count. Not understood why.
- [I] The mixed whole-model results of the previous note were dominated by the starved parts, which none of the
  switches touch.

## Predictions (written before each test)
Held: folds concentrated in parts under 50 quads; folds cured by quads; large parts still drop 37 % of their
lines; sweep under 5 per 1,000 from 250 quads; the three bounds at 1,000 quads. Failed: lines of small parts
under 15 % at 1,000 quads (35 % and 31 %); size fix within 5 points of master (26 %, folds +51 %); "both" at
most half of master at 500 and 2,000 quads.

## What would falsify this
- Whole-model runs with every part raised to 250 quads still fold as before.
- Other multi-part models whose small parts fold no more than their large ones.
- The line counts differ when a fresh worker counts dropped lines from the outputs instead of the records.

## What I did not re-check
- Three models from one file; whether their marks are hand-made is unknown.
- "Lines dropped" comes from the run records only; no second route, no fresh worker.
- Plain + 2 replicates, not 5: fine for the aggregates, too thin for claims about single parts.
- Why master's rate peaks at 1,000 quads, and why the switches work only there.
