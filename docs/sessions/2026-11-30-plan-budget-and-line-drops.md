# 2026-11-30 · Claude (cloud thread) · Plan, fixed before any run: the quad budget of small parts, and the shape of the line drops
- Written and committed before the first run of this round, at Kajetan's request: pass and fail states, how the
  tests go, and where they can collide with earlier results. Nothing below is changed after the runs start; a
  test that fails is reported as failed.
- Inputs, builds and measures are the ones of `2026-11-30-real-models-part-size.md`: the 137 parts of three private
  models, experiment build without switches as master, folded faces from the report, dropped lines from the
  run records. The unit of analysis is the part; intervals are bootstraps over parts (2,000 resamples, 90 %).
- One new experiment switch, for measuring only: `island_floor=<quads>` (the least quads a part is given). No
  other switch is added or tuned in this round, and no fix is attempted for the line drops.

## Step 1: the budget of small parts
Claim under test: on these models the folded faces come from parts that get too few quads.

| test | how | pass | fail |
|---|---|---|---|
| 1.1 floor of 250, whole models, real runs | the three whole models at 5,000 quads, plain + 5 replicates, master against `island_floor=250` | folded faces per run fall by at least 70 % on Dragon_Flail and on pCylinder1 | they fall by less than 50 % on either |
| 1.2 cost curve | the same with floors of 60 and 120 | none: reports output quads against the 5,000 asked, and folded faces | |
| 1.3 leave small parts alone (computed, no new runs) | a part whose share of the target is below its own face count is kept as it is; the rest are taken from the existing per-part runs at their share | folded faces per run at least 70 % below master on both models, and total faces within 0.6-1.5 times the target | either condition missed |

Between 50 % and 70 % in 1.1 counts as "partly". sword_piece_2 (6 folded faces per run) is reported without a
criterion. 1.3 also reports the non-quad faces carried over from the kept parts, and their own folded faces by
the same measure. Which remedy to build is Kajetan's decision; this step only gives the numbers.

## Step 2: the shape of the line drops
Question: is the drop rate really worst at 1,000 quads per part, and what makes the fallback drop the lines?

| test | how | reading fixed now |
|---|---|---|
| 2.1 shape | all 137 parts at 500, 700, 1,000, 1,400, 2,000 and 4,000 quads, master, plain + 5 replicates; statistic: share of part-runs with marks in which at least one line is dropped | "peak at 1,000" only if the rate at 1,000 exceeds the rate at 700 and at 1,400 with both 90 % intervals of the difference above zero; otherwise "no peak" |
| 2.2 reason | from the same runs, each island with a dropped line is put in one class: (a) the marked run was unfaithful, (b) faithful with more bad faces than the plain run allows, (c) dropped by the per-line test only | none: shares per count. If (a) is over half, the next look is the extraction of the marked run; if (b), the folds at the lines |

## Where this can collide with earlier results
- The 3-run numbers at 500 / 1,000 / 2,000 quads (15 / 45 / 32 % of lines) are re-measured with 6 inputs and by
  part instead of by line. If they differ, the 6-input, by-part numbers stand and the difference is stated.
- "The knee is near 250 quads" came from parts run alone. Test 1.1 can contradict it on whole models; if it
  fails, the per-part result stands only for parts run alone and the claim about whole models is withdrawn.
- A floor changes the quads per part, and the line drops depend on that count in a way not yet understood. 1.1
  and 1.2 therefore also report dropped lines, as a side effect, without a criterion.
- Ten identical pieces of Dragon_Flail carry about a third of its lines and drop them all or none. Counting by
  part and resampling parts is what keeps them from deciding a result alone; counts by line are given only as
  secondary numbers.
- Not touched: `mark_turns`, `round_batches`, the size switches. Their earlier numbers are neither re-run nor
  re-interpreted here.
