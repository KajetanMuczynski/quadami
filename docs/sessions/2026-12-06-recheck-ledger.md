# 2026-12-06: re-check of the logged findings of parts B, C and D, and what was wrong

Experiment branch `exp/guide-ring-cycles`, no PR. Asked (Kajetan): take the two open findings of the gate's first
run; "we have to re-run all of our findings yet and re-check"; then an assessment of what was done incorrectly
against what held up, and why it held up. Builds on `2026-12-06-research-gate-and-register-rebuilt.md`.
Labels: [M] measured today, [C] checked by a second route, [I] inferred.

## Reading taken
"All findings" is taken as: every number in the result notes of parts B, C and D and of the own checks, on the
blade, `primitives` and `closed`. The result notes before part B (about twenty, 28 November to 1 December) are
not re-run; they need the binary on the corpus through `ab.py`, hours each. They are listed at the end.

Two kinds of re-check, kept apart below:
- **re-computed**: the scripts run again on the stored output of the binary (the run folders of 2 December);
- **binary re-run**: the C++ binary run again and its output compared with the stored output.

## The two findings of the first run
1. Reviewers' checkers on open meshes [M]: limits of the checkers.
   - The reader took the first turn of the layout that fits. With every fitting turn tried the open cylinder holds.
     On `primitives` in full, 12 solves fit in several turns and 6 are matched by another turn than the first.
   - The grid map check now tests a wall on the mesh border (the edge lies on a grid line within 1e-9) instead of
     counting it as a failure. `primitives`: 6,204 border walls, 0 off a grid line. Control: with the grid shifted
     by a quarter, 130 of 130 on the open cylinder fail.
   - The checkers were written by a fresh reviewer and are now edited by the author of step Z. On the blade the
     edits change no verdict (two added lines, both 0). A fresh reviewer has not confirmed them.
2. Damages "not caught" on the primitive fixtures [M]: never applied (no third strip piece, no wall that is not
   held, a layout of one cell). The control now names those cases. Applied damages on the 12 fixtures: every one
   caught, except "one cut sent one unit too high, node or not", which was already recorded as no damage [I].
3. New limit [M]: the reviewer's reader checks structure, not lengths. On the cube it accepts the layout of the
   stage I numbers (all 12 numbers differ, the structure is the same). Lengths are checked by Z2 (stage I numbers
   caught on every solve tried), by the grid map check and by T1's count of quads.

## Re-check, logged against fresh
| Finding (note) | Logged | Fresh, 2026-12-06 | Kind |
|---|---|---|---|
| The binary gives the stored records (none; new) | not checked before | 12 of 12 fixture meshes: traced record identical in every field but the input path and three timings | binary re-run |
| Part B: traced solves, paths, cells (`2026-12-02-results-part-b-line-ends.md`) | blade 20, 6,152, 5,226; `primitives` 204, 18,912, 14,450; `closed` 422, 17,874, 14,152; B1 to B4 zero | the same | re-computed |
| Part C: edges, zero edges, stage I steps, kept, refused (`2026-12-02-results-part-c-quantization.md`) | blade 14,007, 2,374, 2,000, 1,333, 37,839; `primitives` 38,374, 6,153, 5,844, 12,243, 1,321; `closed` 37,575, 7,749, 7,309, 22,444, 51,363; C3 one flag on `closed` | the same, the flag included | re-computed |
| Replay of the quantizer against the binary (`2026-12-06-results-own-checks-signed-graph.md`) | blade 20 of 20 | blade 20 of 20, `primitives` 204 of 204, `closed` 422 of 422: both stages and four counters identical | re-computed; the two public sets are new |
| Certificate of the numbers, first reviewer's own gluing | 0 defects | 0 defects on 646 solves | re-computed |
| E1, both arms (`2026-12-02-results-part-d-first-tests.md`) | holds on 20, 204, 422; split triangles 385,906, 3,841,458, 2,342,488 | the same | re-computed |
| Step Z, blade (`2026-12-03-results-part-d-step-z.md`) | stuck 0; Z1 9 of 20 (17 held walls removed); Z2, T1, Z3 20 of 20; three arms | the same | re-computed |
| Step Z, `primitives` | all lines 204 of 204, split arm | the same; snap and mix10 also 204 of 204 (new) | re-computed |
| Step Z, `closed` | 147 of 422 stuck (143, 3, 1); one more fails Z1's reading; Z2, T1, Z3 on 274 of 274, split arm | the same; snap and mix10 give the same counts (new); Z1 also fails on 4 solves that lose 9 held walls | re-computed |
| Reviewer's reader and grid map check | blade 20 of 20 each | blade 20 of 20; `primitives` 204 of 204; `closed` 274 of 274 solves that have a map | re-computed; the two public sets are new |
| Stage I numbers must fail Z3 | blade 0 of 20 hold | 0 of 20, 0 of 204, 0 of 274 | re-computed |
| Check a: balanced or not | blade 0 of 20; `primitives` 24 of 204; `closed` 156 of 422 | the same | re-computed |
| Check b: full basis on small solves | 171 solves, 1,662 elements, 1,404 strips, 258 mixed, 432 with a border column, 6 improvable | the same | re-computed |
| Check c: improving steps on the blade | 20 lines in the first log | 20 of 20 lines identical | re-computed |

Nothing logged for parts B, C, D and the own checks came out different.

## Assessment 1: what was done incorrectly
| # | What | How it showed | State |
|---|---|---|---|
| 1 | The reading register was written from memory; wrong on all eleven rows | the gate's register check, first run | fixed: rebuilt from the notes, rule 4, gate check |
| 2 | Kajetan was told that Heistermann 2023 had been read as an abstract only. The note of 1 December shows it read through theorem 3.8, with "greedy approximation, flow is optimal" written down. The checks of 6 December re-found our own note | the same check | named; the rule and the check make a missing or unconsulted row visible, they cannot make a note be read |
| 3 | "A marked piece with number 0 must leave the cell borders": false (849 of 866 stay). Then "nothing is left to decide": overshot | our own log; Kajetan's objection | fixed in the note (third wording) |
| 4 | The step Z review ran on the blade only; the reviewers' checkers had never seen an open mesh or a public set | the gate's first run | fixed: both run on all three sets, 498 mapped solves |
| 5 | The reviewer's reader took the first fitting turn (false failure on 6 `primitives` solves) | fixtures | fixed by the author; a fresh reviewer has not confirmed |
| 6 | The reviewer's grid map check had no test for a wall on the mesh border | fixtures | fixed by the author, with a control; a fresh reviewer has not confirmed |
| 7 | The damage control and the mutation control counted damages that were never applied as "passes", and ended with an error on a layout of one cell | fixtures | fixed |
| 8 | `b_check.py` ended with an error on a solve with no map | fixtures | fixed |
| 9 | The gate's first manifest held a temporary folder's name and running counts, so it would have turned red by itself | second run | fixed before the first commit that others could run |
| 10 | Kept-side rule of step Z ignores a held zero piece at a strip's end: 17 held edges lost on the blade, 9 on `closed`. My first stated cause was disproved by the reviewer | review of 3 December | open: addendum 10 |
| 11 | Heights read from layout points (my deviation from Lyon 2019): 143 of 422 `closed` solves stuck | runs of 3 December | open: addendum 10 |
| 12 | A critical node at a strip's end left on no wall (1 solve); a strip side that touches itself (3); held walls on both sides (1) | the same | open: addendum 10 |
| 13 | Part C's checker flags a valid solve (line C3); the validity rule has a hole on a torus without cones | part C review | open: stage 0, not built |
| 14 | T1 has no floor in floating point; its verdict leaves out three counters; border places not exact to the last bit | step Z review | open: addendum 10 |
| 15 | Z3 does not notice a winding round a marked point that is no cone (0 of 8 emulated) | step Z review | open |
| 16 | Stage II is not optimal | known from the 2023 paper (and from our note of 1 December) | parked by decision |
| 17 | The doc for the mathematicians still carries questions 1 to 3, which the 2023 paper answers | reading of today | open: revise before it goes to dr Naskręcki |
| 18 | Papers known through a web fetch's summary were logged as "read in full" | 1 December, corrected that evening | fixed then |

## Assessment 2: what held up, and on what it rests
None of this is a mathematical proof that the method always works. It is evidence per result; the column says
which independent routes agree.
| Claim | Scope | Why it is believed |
|---|---|---|
| The stored output is what the binary gives | 12 public meshes | binary run again, records identical |
| The T-mesh is a partition into four-cornered cells with equal opposite sides | 646 solves | B1 to B4 zero re-computed; the cells' areas sum to the map's area within 1e-14; fresh reviewer of part B (1 December) |
| The whole numbers are consistent and are the binary's | 646 solves | C1, C2, C4 zero; the first reviewer's own gluing builds a closed quad complex from them on every solve; an independent Python transcription of the quantizer gives the same numbers and counters on 646 of 646; the validity test uses whole numbers only |
| Step E puts every arc on mesh edges | 646 solves, two arms | E1 zero failures; triangle counts equal the log |
| After step Z the cells are the layout of the numbers | 498 solves that have a map, three arms | author's Z1 and Z2; the reviewer's own reader and own layout, written without the author's code, agree on 498 of 498; applied damages and mutations are caught by both; structure only for the reader, lengths by Z2 and the grid map check |
| The per-cell map is a valid grid map | the same 498 | T1: no triangle of area zero or less, signs in exact arithmetic; the reviewer's grid map check holds on 498 of 498 (within 1e-9; not to the last bit); quads equal the quantizer's count; Floater 2003, theorem 6.1, for exact arithmetic |
| The map's offsets are the numbers' offsets | the same 498 | Z3 holds; with the stage I numbers it fails on 498 of 498 |
| The known failures are stable facts | blade, `closed` | the same counts on re-computation and on all three arms |
| Checks a, b, c | as logged | identical on re-computation; they restate Heistermann 2023 |

What this does not cover: whether step Z always finishes (no proof; 147 `closed` solves show it does not, as built);
meshes with a border beyond the 24 `primitives` solves that have one; the reviewers' checkers after the author's
edits; any fold number of the final mesh (steps S, O, X and line F are not built).

## Not re-run
- Part D first tests beyond E1: the step rules P6, snap against split in distortion, the mixed arms.
- Part C's review fuzz and the hunt for misses.
- The result notes before part B: `2026-11-30-results-budget-and-line-drops.md` and, of 1 December,
  `results-collapsed-cones-field`, `results-continuous-repair`, `results-cover-lattice`, `results-models`,
  `results-output-folds`, `results-repair-leftovers`, `results-retarget`, `results-separation-and-policies`,
  `results-thin-floor-1`, `results-thin-floor-2`, `results-untangle-after-rounding`; and the guide and rounding
  notes of 28 to 30 November. Each is an `ab.py` run of the binary over a set.
- The binary on whole sets (only the 12 fixture meshes were run again).

## What would falsify this
- A whole-set gate run on an unchanged tree that differs from the committed manifests.
- A fresh reviewer finding a wrong layout that the edited reader accepts through "another turn".
- The binary, run again on a whole set, giving a record that differs from the stored one.

## What I did not re-check
- The edits to the reviewers' checkers by anyone but me.
- Whether the mutation and damage controls, limited to the first three solves of a whole set, miss a case that
  only later solves have.
