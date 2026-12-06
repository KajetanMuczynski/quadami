# 2026-12-06: the research gate, and the reading register rebuilt from the notes

Experiment branch `exp/guide-ring-cycles`, no PR. Asked (Kajetan): "we dont have a workflow that passes
everything, like a CI, except the reviewer, this needs to change"; expected results as a committed list; fixtures in
the repo. Builds on `2026-12-06-reading-three-debts.md`. Labels: [M] measured, [C] checked by a second route,
[I] inferred.

## Did
- `tools/bench/research_gate.py` with `tools/bench/gate/` (README, 12 public fixtures, `expected-fast.json`).
  One command, 29 members over two fixture sets, about 100 s. Members, hard rules and fixtures: the README.
- Two edits to the step Z reviewer's scripts so that they can be members: `common.py` takes the run folder and set
  from the gate; `b_check.py` reports a solve with no map instead of ending with an error.
- `docs/READING-REGISTER.md` rebuilt from the session notes, with rule 4 added.

## Found
1. **The register written this morning was wrong on all eleven rows** [C: against the notes in
   `docs/sessions/`]. It was written from memory after a context reset and said "no record of any reading" or
   "abstract only" for papers whose reading notes were in the repo: the 2015 paper (full text, 1 December), Lyon
   2019 (all sections and the appendix, 2 December), Lyon 2021 and Heistermann 2023 (1 December,
   `2026-12-01-four-papers-read.md`), Eppstein 2008, QEx 2013, and four more read as full text on 1 December.
   Found by the gate's register check on its first run, which listed 14 citations without a row.
2. **So the miss of 3 to 6 December was not "the paper was never read".** The note of 1 December already says that
   the 2015 second stage is a greedy approximation and that the flow method reaches the optimum (theorem 3.8), and
   lists the flow solver as a route for part C. The three checks of 6 December re-found what our own note held.
   The failure is that after a context reset the notes were not opened; the statement to Kajetan that only the
   abstract had been read was false. Rule 4 of the register and the gate's check are the remedy; neither makes
   a note get read, they only make a missing row or an unconsulted row visible.
3. **The reviewers' checkers do not cover meshes with a border** [M]. On the two open fixtures the grid map check
   fails on every wall on the mesh border (130 and 131), and the own reader fails on the open cylinder (two
   critical nodes not at their layout point; several turns of the first cell fit). The review ran on the blade
   only, which is closed. [I] Probably limits of the checkers, not of step Z; not checked. Until it is, claims A
   and B have their second route on closed meshes only.
4. **Some damages are not caught on the primitive fixtures** [M]: a strip piece given to a far cell, 0 of 3; a
   carried wall whose triangles keep their cell and a forgotten wall, 2 of 3 each. On the blade all were caught.
   Not checked whether the damage changes nothing on those solves or the lines miss it.
5. **A public solve shows the blade's loss** [M]: `closed`, `ellipsoid_0.15_0.003/quality-t150/u1` loses one held
   wall in step Z. It is a fixture, so addendum 10's kept-side rule can be tried on it in the open.

## Measured
- Fast gate, twice in a row: 29 members, 0 differences, 0 hard failures (the second run against the manifest the
  first wrote, so the output repeats exactly on this machine).
- Red when it should be [M]: a manifest copy with one verdict changed each way gave RED with the lines named; a
  copy of the code with fix round 1 of step Z switched off gave RED on three `closed` fixtures (they become stuck).
  The same switch changes nothing on the six primitive fixtures: none of them reaches that branch.
- Replay on the fixtures: 12 of 12 solves identical to the binary in both stages and all four counters.
- Blade under the gate (`--run`, manifest kept in the workspace, 15 members, about 14 minutes) [M]: every result
  logged on 3 and 6 December comes out again. Z1 9 of 20 (17 held walls removed), Z2 20 of 20, T1 20 of 20, Z3 20 of
  20, the same on all three arms; own reader 20 of 20; grid map check 20 of 20; certificate 0 defects; replay 20
  of 20; every damage caught on the solves it applies to except the one known not to be a damage; Z3 on stage I
  numbers 0 of 20.

## What would falsify this
- A change to any member script or to step Z that alters a verdict on a fixture while the gate stays green.
- The gate red on an unchanged tree on this machine.

## What I did not re-check
- Findings 3 and 4 beyond recording them.
- The gate on another machine (whole-number counters could differ there if a split decision sits on a rounding
  edge).
- The sets `primitives` and `closed` in full under the gate.

## Next
Findings 3 and 4 before addendum 10 relies on the two
checkers for open meshes; the GitHub workflow after Kajetan decides where the branch lives.
