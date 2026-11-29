# 2026-11-29 · Claude (cloud thread) · Why marked lines get dropped on a hard-surface model: sharp turns
- Repos/commits: exp/guide-ring-cycles 257344a (switch `mark_turns`), master 76a81ac as the baseline. Builds on
  `2026-11-29-guide-clean-loops-and-axe.md`. The add-on half of the same report is PR #205 (`fix/copy-own-marks`).
- Model: Kajetan's private axe (18 parts; not in the repo). Its blade is a closed plate, 836 triangles, with 4
  marked lines, all open: two along the rim (72 and 71 edges, 0.45 units apart, 16 turns over 60 degrees each,
  3 over 120) and two around the raised panels (44 and 43 edges, 6 turns over 60 each). 63 turns over 45 degrees.
- Question: 0.3 drops all 4 lines of the blade (fold fallback), and the marks copied onto the result then step
  along quads that do not follow them. Why are the lines dropped?
- All runs: `tools/bench/ab.py run`, plain input + 5 one-ulp replicates, blade alone at 692/1,385/2,770/5,541
  quads (its share of 2,500-20,000 for the whole model) = 24 runs per arm; whole model at 5,000 and 20,000 = 12.
  Predictions were written before each test (kept in the workspace next to the model).

## Measured [M]
Blade, runs out of 24 in which no marked line (or piece) is dropped:

| Arm | kept |
|---|---|
| master, 4 full lines | 2 |
| `--sharp-edge 180` (no angle-detected sharp edges) | 7 |
| experiment branch, `guide_keep=1` alone | 3 |
| marks removed on the input within 0.5 units of every turn over 45 degrees (103 of 230 edges) | 22 |
| control: the same number of marked edges removed, the ones farthest from any turn | 9 |
| removed only at turns far from both 0 and 90 degrees (111 edges) | 15 |
| removed only at turns within 22.5 degrees of 90 (41 edges) | 17 |
| one rim line only | 17 |
| both rim lines only | 8 |
| both panel lines only | 17 |
| one rim line + both panel lines | 7 |
| `mark_turns=0.5` (new switch) | 6 |
| `mark_turns=1.0` | 19 |

Whole model, runs out of 12 with all 4 blade lines kept: master 2; input cut at the turns 12; `mark_turns=0.5` 2
(one more run kept them at 20,000); `mark_turns=1.0` 8. Folded faces per run, whole model: master 0-4 (mean 0.9),
input cut 0-4 (mean 2.0), `mark_turns=1.0` 0-3 (mean 1.1).

Copied Sharp marks at 5,000 quads (PR #205's copy; share of their length farther than 0.25 quad edges from the
model's own lines, 6 runs each): master 35-41 % in the 5 runs that dropped the lines, 12 % in the one that kept
them; input cut 23-28 %; `mark_turns=1.0` 14-18 % in the 4 runs that kept the lines, 40 % in the 2 that did not.

With the fallback off (one run per target, unconfirmed): every bad face lies within 1.5 quad edges of a marked
line (7-15 bad faces up to 2,770 quads, 77 at 5,541), in one picture all at turns of the lines.

## What it shows
- [M] The lines are dropped because of their sharp turns: removing the marks at the turns keeps the rest in 22 of
  24 runs, removing as many elsewhere in 9.
- [M] Three explanations I predicted are refuted: the angle-detected sharp edges next to the lines (7 of 24
  without them), turns at odd angles only (right-angle turns matter as much), and the close pair of rim lines
  (one rim line with the panel lines fails as often as both rim lines).
- [I] Each turn carries a small risk of a few folded faces and the risks add up: single lines pass in 17 of 24,
  pairs in 7-8, all four in 2. The fallback's rule (more than 2 bad faces over the plain run) then drops lines whole.
- [M] `mark_turns=1.0` (T's marked edges within one quad edge of a turn over 45 degrees stop being hard; 185-187
  of 633 on the blade at 1,385 quads) is a partial fix: 19 of 24 and 8 of 12, not 22 and 12. `0.5` is not enough.
- Not found: why a turn folds. The marks copied near a released turn still step across quads there.

## What would falsify this
- Other models with marked lines that turn sharply keep them on master as often as lines without turns.
- The control arm repeated with other edges removed (random instead of farthest from the turns) reaches 22 of 24.
- A fresh worker's own fold and distance measures disagree with `metrics.folded_mask` and the distance script.

## What I did not re-check
- One model. No public set, no lane, no cpu cost for `mark_turns`; nothing here is a PR candidate yet.
- No fresh worker has tried to disprove the table.
- The copy-distance measure and the "all at turns" picture are my own scripts, single route.
- `mark_turns` with the guide stack, with closed guide rings, and on coarse rings whose own edges turn by more
  than 45 degrees (an octagon ring would be released whole: the test is per vertex in 3D, not along the surface).
- Next: `mark_turns` on the public marked sets and `primloops` for harm; a retry draw after a drop (two
  independent draws at 8 of 12 would give about 11 of 12, inferred); why a turn folds.
