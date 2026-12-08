# Research gate (experiment branch `exp/guide-ring-cycles`)

One command that runs every line and every reviewer's checker of parts C and D, and compares what they print with
a committed list of expected results:

    python3 tools/bench/research_gate.py                 # fast: the 12 fixtures here, 4 to 6 minutes
    python3 tools/bench/research_gate.py --update        # write the expected results after a change that is meant
    python3 tools/bench/research_gate.py --run RUN_DIR SET --manifest FILE [--update]    # a whole run folder

It is red when a result line differs from the manifest in either direction (a failure that appears, and a known
failure that goes away), when a member ends with an error, when a member's hard rule is broken, or when a paper
cited in this branch's docs has no row in `docs/READING-REGISTER.md`. A change that is meant is committed together
with the changed `expected-fast.json`, so it is visible as a diff of result lines.

## What is compared
Each member's output with run paths, timings and floating-point values removed. Verdict words and whole-number
counters stay. Floating-point values are left out because they may differ in the last digits between machines; a
verdict that depends on one (T1's "no triangle area at or below zero") is in the line as a word or a count.

## Members
| Member | Script | Line or claim |
|---|---|---|
| E1 embedding | `tmesh_embed.py` | E1, arms split and snap |
| step Z and map, per arm | `tmesh_zero.py --map` | Z1, Z2, T1 on the final numbers |
| Z3 paths, per arm | `tmesh_zero_paths.py` | Z3 |
| replay of the quantizer | `review/2026-12-02-part-c/port_quantizer.py` | the Python transcription gives the binary's numbers and counters |
| certificate of the numbers | `review/2026-12-02-part-c/quadcert.py` | first reviewer's own gluing of the layout |
| signed graph | `tmesh_signed.py` | structure of the quantizer's system (facts, no verdict) |
| own reader and own layout | `review/2026-12-03-step-z-review/a_check.py` | step Z reviewer's claim A, independent of `tmesh_zero.read` |
| grid map check | `review/2026-12-03-step-z-review/b_check.py` | step Z reviewer's claim B |
| control: damages | `review/2026-12-03-step-z/damage.py` | each damage must be reported as caught |
| control: the reviewer's mutations | `review/2026-12-03-step-z-review/a_mutate.py` | wrong changes are caught by the author's lines and by the reviewer's reader, valid ones pass both |
| control: stage I numbers | `tmesh_zero_paths.py --stage1` | Z3 must fail on the wrong numbers |
| reading register | in `research_gate.py` | rule 1 of the register |

Hard rules, which hold whatever the manifest says: no triangle that is not positive in a map, no solve whose quads
differ from the quantizer's, no `DIFFERS` in the replay, no member ending with an error, no citation without a
register row.

## Fixtures (public, made by the repo's own generators)
`fixtures/<set>/<mesh>/<run>/<u>/stages.jsonl.gz` holds the one traced record of that run (the other lines of
`stages.jsonl` are kept as empty lines, so record numbers match the full runs). Six from `primitives` (target
1,000): cube, open cylinder, open cone, UV sphere, icosphere, cone. Six from `closed`: a torus that passes, a torus
that is stuck (one layout point at two heights), an ellipsoid stuck on a strip side that touches itself, one stuck
on held walls on both sides, one whose reading fails Z1, and one that loses a held wall. The known failures are in
the manifest as failures, so that the gate also turns red when one of them stops failing.

Nothing private is here. The blade is run with `--run` and a manifest kept outside the repo.

## Whole sets
`expected-primitives.json` (204 solves) and `expected-closed.json` (422 solves) are the manifests of the two public
sets, written on 2026-12-06 with `--run`; a whole set takes one to two hours. The blade's manifest is kept outside
the repo. While a whole set runs with `--update`, what is done so far is kept in `<manifest>.partial`.

While the rules of addendum 10 go in one per run, only `expected-fast.json` follows the code. The two whole-set
manifests are those of commit `80acd186` (before rule R2) and are written again after the last rule.

## Found on the first runs (2026-12-06) and settled the same day
Details and numbers: `docs/sessions/2026-12-06-recheck-ledger.md`.
- The step Z reviewer's reader took the first turn of a layout that fits; a layout with a symmetry fits in several.
  It now tries every fitting turn. Its grid map check counted a wall on the mesh border as a failure; it now tests
  that such a wall lies on a grid line. Both were limits of the checkers on open meshes, not defects of step Z.
- The damage control and the reviewer's mutation control counted a damage that could not be applied as "passes".
  They now name those cases. Every damage that is applied is caught.
- The reviewer's reader checks structure, not lengths: on a layout whose structure is the same under other
  numbers (the cube) it accepts those numbers. Lengths are checked by Z2, by the grid map check and by T1.

## Not in the gate yet
The GitHub workflow (waits for the decision on a public or private home for this branch); line F and steps S, O, X
(not built); the results of the notes before part B (they need the binary on the corpus, through `ab.py`).
