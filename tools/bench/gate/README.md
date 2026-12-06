# Research gate (experiment branch `exp/guide-ring-cycles`)

One command that runs every line and every reviewer's checker of parts C and D, and compares what they print with
a committed list of expected results:

    python3 tools/bench/research_gate.py                 # fast: the 12 fixtures here, about 100 s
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

## Known on the first run (2026-12-06), recorded in the manifest as they are
- The step Z reviewer's two checkers were written on the blade, a closed mesh. On the two open fixtures the grid
  map check reports every wall on the mesh border as a failure, and the own reader fails on the open cylinder
  (two critical nodes not at their layout point, where several turns of the first cell fit). Whether these are
  limits of the checkers or defects of step Z on meshes with a border is not checked.
- Some damages are reported as not caught on the primitive fixtures (a strip piece given to a far cell: 0 of 3).
  Whether the damage changes nothing there or is a blind spot is not checked.
- `b_check.py` ended with an error on a solve where not every positive cell could be read; it now reports that
  solve as "no map".

## Not in the gate yet
The GitHub workflow (waits for the decision on a public or private home for this branch); the sets `primitives`
and `closed` in full (run with `--run`; about 650 solves); line F and steps S, O, X (not built).
