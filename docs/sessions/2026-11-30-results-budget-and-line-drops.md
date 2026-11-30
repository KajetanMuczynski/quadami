# 2026-11-30 · Claude (cloud thread) · Results against the fixed plan: the budget remedy fails; the line drops peak at 1,000 quads
- Repos/commits: exp/guide-ring-cycles a110b12 (switch `island_floor`, off by default); plan in
  `2026-11-30-plan-budget-and-line-drops.md` (commit 2277707, 16:18, before the first run at 16:19).
- Nothing in the plan was changed. Deviations: none in the tests; one unplanned descriptive table is marked as such.

## Step 1: the budget of small parts. All three tests fail.
Whole models at 5,000 quads asked, 6 inputs [M]:

| model | master | floor 60 | floor 120 | floor 250 |
|---|---|---|---|---|
| Dragon_Flail: folded per run | 116.5 | 51.5 (-56 %) | 13.7 (-88 %) | 41.3 (-65 %) |
| Dragon_Flail: quads | 5,326 | 7,825 | 12,614 | 24,284 |
| pCylinder1: folded per run | 42.3 | 168.0 (+297 %) | 171.3 (+305 %) | 66.5 (+57 %) |
| pCylinder1: quads | 4,926 | 5,565 | 6,452 | 7,971 |
| sword_piece_2: folded per run | 5.8 | 9.8 | 8.5 | all 6 runs killed for memory |
| lines dropped (flail / pCylinder1 / sword) | 37 / 46 / 40 % | 23 / 46 / 35 % | 19 / 46 / 33 % | 25 / 38 / - % |

- 1.1 (floor 250): fail. The flail falls by 65 % ("partly"), pCylinder1 rises by 57 %, the sword could not be run.
- 1.3 (parts whose share is below their own face count kept as they are; computed): fail. Flail -43 %,
  pCylinder1 -6 % (2 parts qualify), sword +263 %. The measure flags 214 faces of the flail's own mesh and 47
  of the sword's as folded, and kept parts carry those over.
- Withdrawn: "on these models the folds are a budget problem with a knee near 250 quads". True for the flail's
  parts only. The previous note pooled the 103 small parts, 73 of them the flail's. Split by model the same
  per-part sweep shows pCylinder1's 14 small parts (open strips of 6-8 triangles) folding 20 per run at their
  share, 124 at 60 quads, 107 at 120, 30 at 250, 14 at 500 and 69 at 1,000.
- Not known: why those strips fold more with more quads; how much of any output's folded faces mirrors faces
  the measure already flags in the input; why `island_floor=250` exhausts memory on the sword (4.2 GB process).

## Step 2: the shape of the line drops
All 137 parts, master, 6 inputs, 4,932 runs, none failed [M]:

| quads per part | part-runs with a dropped line (90 % interval over parts) | lines dropped | reason: marked run unfaithful / more bad faces than plain + 2 |
|---|---|---|---|
| 500 | 19.9 % (14.2-25.5) | 206 of 1,224 | 63 % / 37 % |
| 700 | 15.2 % (10.2-20.6) | 204 of 1,374 | 25 % / 75 % |
| 1,000 | 40.1 % (32.4-47.7) | 595 of 1,374 | 29 % / 71 % |
| 1,400 | 29.5 % (22.7-36.4) | 294 of 1,398 | 11 % / 89 % |
| 2,000 | 30.7 % (24.1-37.6) | 474 of 1,476 | 11 % / 89 % |
| 4,000 | 43.5 % (36.2-50.7) | 426 of 1,488 | 11 % / 89 % |

- 2.1: by the reading fixed in the plan the peak at 1,000 is real: +24.9 points over 700 (18.4 to 31.8) and
  +10.6 over 1,400 (3.5 to 17.8). It shows on the flail (15 -> 44 -> 32 %) and on the sword (8 -> 26 -> 15 %).
  Not anticipated by the plan: 4,000 quads is as high as 1,000.
- 2.2: from 700 quads up the lines are dropped because the marked run has more bad faces than the plain run
  allows (71-89 % of the islands); at 500 mostly because the marked run is unfaithful (63 %). The per-line test
  alone never drops a line.
- No collision with the earlier numbers: by line, 17 / 43 / 32 % at 500 / 1,000 / 2,000 against 15 / 45 / 32 %
  from 3 inputs.
- Unplanned, descriptive, same runs: the marked run's bad faces per island grow with the count (mean 0.5, 1.7,
  2.8, 2.0, 2.8, 6.3) while the allowance stays at 2 faces. [I] That fits the rise at 4,000; it does not
  explain the bump at 1,000, which stays unexplained.

## What would falsify this
- Other multi-part models where a floor lowers the folds on every model.
- The bump at 1,000 gone at 900 and 1,100 quads, or on other inputs.
- Dropped lines counted from the outputs instead of the records giving another shape.

## What I did not re-check
- Three models from one file; dropped lines from records only; no fresh worker.
- pCylinder1 has 6 marked parts only (36 part-runs per count); its line numbers are weak.
