# 2026-11-30 · Claude (cloud thread) · Marked lines that turn: a public reproduction, and "turns" alone was wrong
- Repos/commits: exp/guide-ring-cycles (this commit adds `tools/bench/make_marked_turns.py`); baseline master
  76a81ac; switch arm 257344a `--experiment=mark_turns=1.0`. Follows `2026-11-29-marked-line-turns.md`.
- Why: yesterday's cause ("marked lines are dropped at their sharp turns") rested on one private model. Its own
  falsifier was "other models with turning lines keep them as often as lines without turns". Tested here on
  procedural meshes, and the switch checked for harm on the sets that work today.
- Runs: `ab.py run`, plain + 5 one-ulp replicates, `--no-metrics` (coverage: a second pass with metrics).
  Predictions were written before each of the three tests; two of the three were refuted.

## Measured [M]
A. Harm check of `mark_turns=1.0` against master:

| Set | master | mark_turns=1.0 |
|---|---|---|
| `guides` (1,000/3,000), loops closing (`loop_gate.py`) | 66 of 84 | 66 of 84 (0 edges released) |
| private `primloops`, loops closing | 186 of 240 | 187 of 240 |
| `marked`, marked-line coverage per mesh | | same on 10 of 12 meshes |
| `marked_cube_loop` coverage | 1.000 | 0.988 (12 edges released per run) |
| `marked_suzanne` lines dropped / folded faces (12 runs) | 21 of 114 / 25 | 8 of 114 / 34 |

B. Flat face (`turns_*`, 20 x 20 x 1 slab, 2,000 and 8,000 quads), runs of 12 with every marked line kept:

| Mesh | master | mark_turns=1.0 |
|---|---|---|
| straight, straight x4 | 12, 12 | 12, 12 |
| zigzag with 10 turns of 45 / 60 / 120 / 135 degrees | 12 each | 12 each |
| zigzag 90 | 11 | 11 |
| four zigzags of 60 / 90 | 12 / 10 | 12 / 11 |
| closed: rectangle, octagon, hexagon | 11 each | 11 each |

C. The same outlines on creases (`turns_band*`: a band raised by 0.45 with upright walls; `top` marks its upper
outline, `both` the upper and the lower one), runs of 12 with every marked line kept:

| Mesh | turns | master | mark_turns=1.0 |
|---|---|---|---|
| band0_both (straight band) | 8 of 90 | 11 | 12 |
| band60_top / both | 24 / 48 of 60 | 2 / 1 | 9 / 8 |
| band90_top / both | 24 / 48 of 90 | 4 / 2 | 6 / 4 |
| band135_top / both | 24 / 48 of 135 | 7 / 2 | 7 / 5 |

Folded faces in the 12 outputs, master: band0 3; band60 17 / 17; band90 22 / 28; band135 72 / 75.

## What it shows
- [M] Yesterday's cause was incomplete. Turns of a marked line within a flat face are harmless: a line with 10
  turns is kept as often as a straight one. The failure needs the line to lie on a crease that turns.
- [M] That case now has a public, procedural reproduction (band60/90/135): master keeps the lines in 1-7 of 12
  runs against 11 for the straight band. The private model is no longer needed to work on it.
- [M] `mark_turns=1.0` does no measurable harm on `guides`, `primloops` and `marked`, helps the 60 degree bands
  (2 -> 9, 1 -> 8) and little at 90 and 135. It is not a fix.
- [I] The outputs of the turning bands carry folded faces on master as well (up to 75 in 12 runs), where the
  marks were mostly dropped. So the weak spot may be the crease that turns, with or without marks. Not tested:
  the same bands without marks.
- [I] Why the switch releases nothing on the flat face (0 edges at 45/60/90): T's chain there has no vertex
  turn over 45 degrees. Not checked in T.

## What would falsify this
- The unmarked bands fold as little as the straight band: then the marks, not the creases, are the weak spot.
- Real hard-surface models with marked creases that turn keep their lines on master.
- A band with slanted walls (a 49 degree crease, as on the model's rim) behaves like the flat face.

## What I did not re-check
- No fresh worker on these tables; fold counts are the report's own, one route.
- Only upright walls of one height, one piece length (6 edges = 2.3 and 4.5 quad edges), two targets.
- cpu cost of the switch; the switch together with the guide stack.
- The sets `turns` and `turnbands` live in the private corpus file; the generator prints the entries (`--set`).
- Next: the bands without marks and with `--sharp-edge 180`; then where the folds sit on band60 (at the turn
  vertices or along the walls) before any further fix attempt.
