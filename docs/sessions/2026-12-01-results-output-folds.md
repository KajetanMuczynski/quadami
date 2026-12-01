# 2026-12-01 · Claude (cloud thread) · RESULTS: where Dragon_Flail's folded faces come from
- Repos/commits: exp/guide-ring-cycles 5fe8896f (+ addendum 3). Plan and three addenda:
  `2026-12-01-plan-output-folds.md`, each part committed before its runs. Dragon_Flail only (`--only`), 5,000 and
  20,000, plain + 5 replicates, fold fallback off, `fold_ledger=1`. Arms and folders: `/tmp/ledger/arms.txt` at the
  time; builds e6c8517491ef (seven arms) and 2e79d173e7af (three).
- Read with `tools/bench/fold_ledger.py` and throwaway scripts in the workspace. Sums over the 12 runs unless said.

## Gate
The ledger does not change the run: 36 of 36 outputs of the three models byte-identical to the reference arm; the
islands' final folded faces add up to the report's count in every arm read (1,151 in the reference).

## Step 1: the ledger of the reference [M]
raw extraction 2,603 -> holes fixed 2,815 -> repaired 2,769 -> smoothed 1,501 -> cleaned 1,584 -> projected onto
the input 1,362 -> relaxed 1,340 -> final 1,151.
Over the whole model the folded faces are there from the raw extraction and every later stage lowers them on
balance. H1 by the plan's rule. My written guess (projection, relax, crease snap) was wrong: those lower the count.

## Step 2: predictions
- P1 (raw folded faces lie at bad map triangles): 40 % within a quad edge at 20,000 (all faces 15 %), 62 % at 5,000
  (36 %). Neither the pass line (70 %) nor a clear fail. 86 to 91 % of them lie on a crease of 45 degrees or more,
  and only 6 to 19 % on a crease the map holds. One plain run per target, from dumps.
- P2 (the raw count orders the arms as the final count does): FAIL. Raw 2,603 / 2,787 / 2,623 / 2,878 against final
  1,151 / 1,158 / 869 / 827.

## By island: three different things [M]
| group | folded faces, reference | what moves it |
|---|---|---|
| 5,000: the 79 islands under 100 target quads | 671 | leaving one clean-up pass out: 217 |
| 5,000: other islands (island 0: 112) | 130 | better rounding (`cones` + stiffening): 21 |
| 20,000: island 0 | 115 | better rounding: 24; unchanged by every release (115, 115, 115) |
| 20,000: island 34 (the big spike part) | 183 | everything on the map side together: 54 |
| 20,000: the rest | 52 | |
- The small islands: on the worst ones (closed rings of 112 input triangles, 42 to 66 target quads, 89 to 95 % of
  their area thinner than a quad, all marked edges already dropped) a third of the faces end up folded. Over all 79,
  the ledger is raw 649 -> smoothed 407 -> before `mergeDoubleSharedEdgeQuads` 423 -> after it 796 -> cleaned 877 ->
  final 671: that one pass adds 373.
- Arms, final folded faces (5,000 / 20,000): reference 801 / 350; `acute_borders` 830 / 328; control 643 / 226;
  wedge release 553 / 274; a) better rounding 632 / 272; b) whole-island untangler after rounding 565 / 370;
  c) a + b + `acute_borders` 749 / 172; `skip_pass=doubles` 381 / 390; `island_floor=250` 611 / 805;
  c + `skip_pass=doubles` 460 + 72 / 210 (742 in all).

## Against the plan's lines
- Interventions on the map after rounding: a) -21 %, b) -19 %, c) -20 % in all (c: -51 % at 20,000, none on the
  small islands). By the written rule (30 % or more) the folds are NOT decided by the map after rounding as a whole;
  island by island they are for islands 0 and 34.
- `skip_pass=doubles`: PASS on its own lines (small islands -68 %, the 5,000 total -52 %). No-harm line missed by a
  little (20,000: 390 against 350, +11 %; the pass helps island 34: 183 -> 222 without it).
  BUT it is not a fix: the output then has 809 (5,000) and 959 (20,000) interior valence-2 vertices, pairs of quads
  sharing two edges, against 18 and 0. The pass exists to remove exactly those. The folded-face count alone would
  have called this a 52 % improvement.
- `island_floor=250`: FAIL on the count line (671 -> 497), on ten times the faces (12,136 -> 119,157): the rate
  falls from 5.5 % to 0.4 % of the faces.
- Addendum 3 (the pieces add up to 575 or fewer): FAIL, 742. The map-side switches make the small islands worse
  before the merging pass (652 against 423), so the remedies do not stack.

## What happens, as far as it is measured
- [M] On parts thinner than a quad the raw extraction already has pairs of quads sharing two edges: 145 in 2,606
  faces on the small islands of one run, against 47 in 5,191 on the large ones. The clean-up merges each pair into
  one quad; on a thin ring that quad wraps the tube and counts as folded. Leaving the pairs is no better.
- [I] So the root on these parts is the layout the map gives a tube that is one or two quads around, not the
  clean-up. More quads there lowers the rate thirteen times and costs quads nobody asked for.
- [M] Island 0 is a rounding problem at both targets; island 34 a map problem (border corners, rounding, repair).
- [M] The earlier reading "the output's folds follow the amount of held line" is withdrawn: the arms that let lines
  go reshuffled the small islands (one of them: 18, 18, 83, 48, 85, 39 across six arms).

## What would falsify this
- The same ledger on another model with thin parts showing the jump at another pass or none.
- A recount of the small islands' chains with the finish chosen differently removing the jump.

## What I did not re-check
- pCylinder1 and sword_piece_2 beyond their reference ledger (pCylinder1: raw 1,194, up to 1,882 inside the
  clean-up, final 1,373; sword: raw 562, final 162).
- Effective sample: one model, two targets, replicates nearly identical; the rings are twelve copies of two shapes.
- Two cover dumps were corrupted by two islands writing one file (a counter that is not thread-safe); those files
  were skipped.

## The same ledger on the other two models (reference arm, small against large islands) [M]
| model, target | islands under 100 target quads: folded / faces | 100 and more: folded / faces | steps that add most on the small ones |
|---|---|---|---|
| Dragon_Flail 5,000 | 671 / 12,136 (5.5 %) | 130 / 20,384 (0.6 %) | the merging pass (+373) |
| Dragon_Flail 20,000 | 42 / 10,030 (0.4 %) | 308 / 107,714 (0.3 %) | |
| pCylinder1 5,000 | 112 / 1,744 (6.4 %) | 265 / 27,695 (1.0 %) | hole fixing (+53) |
| pCylinder1 20,000 | 699 / 4,211 (16.6 %) | 297 / 113,159 (0.3 %) | smoothing (+194), triangle clean-up (+297), edge switching (+287) |
| sword_piece_2 5,000 | 13 / 3,366 (0.4 %) | 43 / 25,594 (0.2 %) | |
| sword_piece_2 20,000 | 0 / 1,230 | 106 / 117,505 (0.1 %) | |
Small parts carry most of the folded faces on two of the three models, through different steps: the merging pass on
Dragon_Flail's thin rings, the triangle clean-up and edge switching on pCylinder1's lens pieces (whose map is
collapsed to begin with). On large islands the rate is 0.1 to 1 % everywhere and the finish lowers it.

## After the outside recount (fresh worker, own code): what it overturned, and what I then checked
Every number above reproduced. Four readings did not hold, and the first of them is the answer for most of the
model's folds.
- "Small islands" was the wrong unit. The ten closed rings (chain links: 112 input triangles, no border, Euler
  characteristic 0) hold 623 of the 671; the merging pass adds 423 on them and removes 55 on the other 69 small
  islands. [C, reviewer; ring total recounted by me: 623]
- "No pattern across arms" was WRONG. The rings are the only islands that are retried, and a retry gives them more
  quads in steps. Their folded faces follow the number of quads they end up with. Recounted by me, pooled over the
  seven arms that keep the pass and the default floor (480 ring-runs):
  | quads the ring got | ring-runs | folded / faces |
  |---|---|---|
  | 42 | 137 | 1,394 / 5,196 (27 %) |
  | 53 | 166 | 1,709 / 7,364 (23 %) |
  | 66 | 105 | 505 / 5,752 (9 %) |
  | 104 | 12 | 30 / 1,044 (3 %) |
  | 250 (`island_floor=250`, one arm) | 60 | 0 / 15,120 |
  The arms that looked better had more rings on the higher steps: the wedge release 54 of 60 at 66 quads (371
  folded), the reference 10 of 60 (623). [M, link; that the quad count is the cause is supported by the floor arm]
- "Present from the raw extraction" holds only as a net sum over the model. In the rings the raw extraction has 129
  folded faces and the final mesh 623. [C, reviewer]
- `island_floor=250` clears the rings (623 -> 0) and breaks the other small islands (48 -> 497, 144 more non-quads
  per target, 350 -> 805 at 20,000). A blanket floor is not the remedy; a floor for parts thinner than a quad may be.
- Leaving the merging pass out: the trade against valence-2 vertices holds only in the rings (460 fewer folds for
  227 valence-2 vertices); the other 582 valence-2 vertices at 5,000 and all 959 at 20,000 come with more folds.
- Better rounding has a cost outside island 0: 112 non-quads at 20,000. [C, reviewer]
- The script took the wrong one of two finishes for 11 island-runs (the last `extractor` record instead of the
  first). Fixed in `fold_ledger.py`; the reference row becomes smoothed 1,489, cleaned 1,561, the rest unchanged.
- Six replicates are closer to one or two samples.

## So, for Dragon_Flail (1,151 folded faces over 12 runs)
1. 623 (54 %): ten chain links that get 42 to 66 quads each at the 5,000 target. Too few quads for a ring whose
   tube is thinner than a quad; the folds go with the quad count and are gone at 250.
2. 227 (20 %): island 0, greedy rounding (42 with the finer lattice and stiffening, at a cost in non-quads elsewhere).
3. 183 (16 %): island 34 at 20,000, the map (54 with border corners, better rounding and the stronger repair).
4. 118 (10 %): the rest.
