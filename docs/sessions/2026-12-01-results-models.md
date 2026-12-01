# 2026-12-01 · Claude (cloud thread) · RESULTS: what breaks the three models before rounding, and what that does not explain
- Repos/commits: exp/guide-ring-cycles 419a0036. Plan with two addenda: `2026-12-01-plan-acute-wedges.md`, each part
  committed before its runs. Set `blend` (Dragon_Flail, pCylinder1, sword_piece_2; 5,000 and 20,000; marked lines,
  fold fallback off), plain + 5 replicates, `continuous_repair=1` in every arm. Sums over the 12 runs of a model.
- Arms: reference `2fdc91bbf1ee+47064230`, `release_wedges=45` `ec98d1a959d2+0853bdc8`, its control
  `b9c75eb17953+ea13e59a`, `acute_borders=1` `39b73d38b69f+e87566b6`.
- A fresh worker recounted everything with its own code, with the task of disproving it. Its findings are below and
  changed the conclusion. Dumps and pictures of the models stay in the workspace (private).

## Where the bad map faces arise (plain inputs, one run each) [M]
| model, target | before rounding | after rounding | after the untangler | folded faces in the output |
|---|---|---|---|---|
| Dragon_Flail 5,000 | 658 | 1,182 | 655 | 130 |
| Dragon_Flail 20,000 | 3,291 | 3,843 | 2,369 | 64 |
| pCylinder1 5,000 | 669 | 759 | 461 | 53 |
| pCylinder1 20,000 | 1,747 | 1,833 | 1,451 | 156 |
| sword_piece_2 5,000 | 80 | 257 | 118 | 7 |
| sword_piece_2 20,000 | 94 | 233 | 92 | 16 |
| blade 5,541 (for comparison) | 52 | 2,693 | 2,652 | 61 |
On Dragon_Flail and pCylinder1 most of the damage is there before any rounding; on the sword and the blade the
rounding makes it.

## The four arms
| model | measure | reference | wedge release | control | acute borders |
|---|---|---|---|---|---|
| Dragon_Flail | bad faces before rounding | 23,768 | 3,264 | 18,476 | 4,335 |
| | bad faces after the whole-island repair | 10,716 | 0 | 4,066 | 0 |
| | folded faces in the output | 1,151 | 826 | 869 | 1,158 |
| | islands collapsed in the output | 6 | 24 | 24 | 6 |
| pCylinder1 | bad faces before rounding | 14,522 | 4,162 | 8,052 | 4,504 |
| | island-runs with a collapsed map (rescale over 10) | 140 | 0 | 56 | 0 |
| | bad faces after the whole-island repair | 10,210 | 19 | 2,314 | 27 |
| | folded faces / non-quads in the output | 1,370 / 413 | 793 / 79 | 737 / 81 | 606 / 127 |
| | islands without output / collapsed | 20 / 44 | 48 / 74 | 30 / 53 | 48 / 39 |
| sword_piece_2 | bad faces before rounding | 1,829 | 1,779 | 1,709 | 1,826 |
| | folded faces in the output | 162 | 116 | 150 | 151 |
Border edges let go by `acute_borders`, per run: 178 (Dragon_Flail), 239 (pCylinder1), 15 (sword_piece_2).

## Against the plan
- Wedge release: passed its line (-86 %, -71 %, sword -3 %). The control then took most of the meaning out of it:
  -22 % on Dragon_Flail but -45 % on pCylinder1, and the output's folded faces improve as much with the control.
- The reviewer: every count reproduced; the wedge release let go 58 to 100 % of the held coordinates on the islands
  it fixed; it is specific to wedges only on Dragon_Flail's repeated parts (9,888 -> 192 against 10,848 with the
  control); only 11 % of the bad triangles are near a tip, 78 % hug a held line; the 346 dumps are 27 to 37 distinct
  shapes; and the existing rule `acuteSectorCorners` (TODO 2.5) already handles sectors under 45 degrees between hard
  edges and skips every sector touching a border. All 146 wedges left in the dumps involve a border edge. [C, code read]
  My claim "wedges under 45 degrees break the two models" is WITHDRAWN as worded.
- `acute_borders` (that rule, with border edges counted; at most 2 quad edges from the tip): PASS. Collapsed maps
  on pCylinder1 140 -> 0 (line: 14 or fewer), bad faces before rounding -69 % (line: 60 %). Dragon_Flail, where I
  expected little: -82 %, and 0 bad faces after the repair. The sword does not move.

## What is established and what is not
- [M] On pCylinder1 the bulk is 140 island-runs of small open pieces (3.3 % of the triangles, 71 % of the bad faces)
  whose map is folded flat: about half the faces mirrored, scale off by 100 to 1e18 times. Their border is held all
  the way round and meets itself in corners under 45 degrees.
- [M, intervention + control on Dragon_Flail] Letting border edges go at corners under 45 degrees, within 2 quad
  edges, removes the collapse on both models. [I] Mechanism, from the existing rule's own comment: two edges closer
  than 45 degrees get the same isoline family, so the sector between them is pinched.
- [M] It does NOT fix the output. Dragon_Flail's folded faces do not move (1,151 -> 1,158). pCylinder1's fall
  (-56 %) comes with more small pieces without any output (20 -> 48), so part of it is missing pieces, not better
  ones: after the release the greedy rounding pinches the border of pieces 3 to 4 cells wide (one checked island:
  border width 0.05 after rounding, 3 faces out of 20).
- [M] Letting held edges go anywhere (the control) lowers Dragon_Flail's output folds as much as the wedge release
  (869 against 826): those folds follow the amount of held edge, in stages after the map. Not looked at.
- Not explained: pCylinder1's two large pieces with six corners each (2,069 -> 1,947 with the wedge release), 29 %
  of pCylinder1's bad faces, the scattered 2 to 8 face clusters along creases on its main body.

## What would falsify this
- A control for `acute_borders` matched in count on pCylinder1's small pieces that un-collapses them as well.
- `acute_borders` raising folds or changing topology on the blade, `closed`, `cad` or `primitives` (not run).

## What I did not re-check
- The reviewer's island-level figures (I verified the code claim and the model sums only).
- Line length followed on the models: `line_coverage.py` handles one mesh per set and gave no usable number here.
- Where Dragon_Flail's output folds come from; anything after the map stage.
- My interim message to Kajetan ("one thing explains most of it") was sent before the control and the reviewer and
  overstated it.
