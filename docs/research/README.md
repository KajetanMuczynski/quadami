# Research on the guarantee path (part D): start here

Branch `exp/guide-ring-cycles` of KajetanMuczynski/quadami. No PR, never merged to `master` as it is. This page
is the handover for every session that works on it (written 2026-12-08 by the session that built steps E, Z, T
and the slice). Read it, then your brief in `docs/research/briefs/`.

## What this is
Goal (Kajetan): lines marked or drawn on the model come out as quad edge loops, with no folded faces, with a
guarantee and not only on our test sets. The path, after the product's own cross field, T-mesh and whole numbers:

| Step | What it does | Code (all Python, `tools/bench/`) |
|---|---|---|
| E | T-mesh lines onto mesh edges, by splitting | `tmesh_embed.py` |
| Z | cells of length zero removed | `tmesh_zero.py` |
| T | one map per cell: Tutte, then Shen 2019's repair where doubles cannot hold it | `tmesh_cellmap.py`, `tmesh_repair.py` |
| S | the cells' maps as one mesh with a place per triangle corner (thin) | `tmesh_slice.py` |
| O | optimisation that keeps every triangle the right way round | not built: brief `step-o.md` |
| X | Ebke 2013's extractor (vendored libQEx) | `tmesh_slice.py`, `bench/qex_map.cpp` |

The plan with every rule and line is one long file, `docs/sessions/2026-12-02-plan-part-d-realization.md`
(addenda 1 to 16). Results are one note per round in `docs/sessions/` (newest: the files of 2026-12-07 and
2026-12-08). What was read of which paper: `docs/READING-REGISTER.md`. Papers and links: `PAPERS.md` here.

## State on 2026-12-08 (commit `b4ae2db3` and later)
Three test sets: the blade (20 solves, private), `primitives` (204), `closed` (422).
- Z and T: no solve stuck in index order; Z1 fails on 1 `closed` solve (a marked piece lost, kept by decision),
  Z4 on 1 blade solve; T1, T1s (floor at 1e20), T2 hold on 646 of 646.
- Step Z depends on the order of its strips: the one solve that was stuck is stuck in 76 of 200 shuffled
  orders. V2 (another order when stuck) is a net, not a proof. Brief `order-free-step-z.md`.
- Slice (S, no O, X; tested once at `b4ae2db3`): the written mesh is sound on 646 of 646; the extractor returns
  a quad mesh with exactly the quantizer's quad count on 636 (1,066,547 quads). The 10 it fails on are all in
  `closed`, and a probe from the numbers alone flags exactly those 10 and no other solve.
- Quads with a corner turned against the face, with no optimisation: blade 266 (0.49 %), `primitives` 1,693
  (0.28 %), `closed` 3,904 (0.97 %). The product's best arm has 42 on the blade. Brief `step-o.md`.
- The numbers can describe a quad complex that no vertex-indexed mesh can hold (an edge from a point to
  itself). Brief `numbers-are-a-mesh.md`.
- Not built: O; S with solver unknowns; the product (C++) side of any of this; line F end to end.

## Rules
1. Lanes (addendum 15). P, probe: no pipeline change, no addendum, result labelled unconfirmed. D, defect or
   tool: no addendum, fast gate plus the blade. R, rule: plan text before code, fixtures, frozen commit, the
   three sets once. M, milestone: everything, with a fresh disprover.
2. For a rule: write it, with its lines, sets and arms, before the code. Never change a line, set or arm after
   results. At most two named fix rounds, for code defects only. A method that fails is reported as failed.
   No tolerance, switch or exemption added after results ("ratchet is strictly forbidden").
3. Develop on the twelve fixtures (`tools/bench/gate/fixtures`, in the repo). The three whole sets are the test.
4. Every number in a note comes from a script in the repo. Label claims [M] measured, [C] checked by a second
   route, [I] inferred. End every note with "what would falsify this" and "what I did not re-check".
5. A big effect, a named cause, or "this fixes it" needs a second independent route before it is reported.
   Five wrong diagnoses in the first week all came from skipping this.
6. Papers: every cited paper has a row in `docs/READING-REGISTER.md` (the gate checks). Say what was opened and
   how (PDF text, pages viewed, keyword search, a fetch tool's summary). Before calling a rule "ours", search
   the held papers for it and say how.
7. Licences (repo policy): no GPL-3.0-only code (CoMISo, quadwild-bimdf), no code from a repo without a
   LICENSE; re-implement from the paper. New files carry the GPL-3.0-or-later header.
8. Private: the blade's dumps and anything from `private-sculpts` never go into the repo, an artifact or a
   picture that is published. The blade is run from a folder outside the repo (`--run`, manifest outside).
9. Git: workers cut `exp/<track>` from `exp/guide-ring-cycles` and push only there. Only the coordinator
   merges into `exp/guide-ring-cycles`. Nobody pushes to `master` or `upstream`, and nobody opens a PR from
   these branches. Commit trailer: `Co-Authored-By: Claude <noreply@anthropic.com>`.
10. One plan file per track: `docs/research/tracks/<track>.md` (rules and lines of that track, numbered
    `<track>-1`, `<track>-2`, ...). The long plan file of part D is changed by the coordinator only. Session
    notes are new files in `docs/sessions/`. Shared files that every branch edits make every merge conflict.
11. `tools/bench/tmesh_zero.py` is changed by one track at a time (now: order-free step Z).

## How to run
    python3 tools/bench/research_gate.py                       # fast gate: 12 fixtures, about 4 minutes
    python3 tools/bench/tmesh_runs.py run RUN_DIR SET OUT.jsonl      # every solve of a set, resumable
    python3 tools/bench/tmesh_runs.py summary OUT.jsonl [BEFORE.jsonl]   # counts, and line G against before
    python3 tools/bench/tmesh_slice.py run RUN_DIR SET OUT.jsonl --qex PATH/qex_map   # the slice
    python3 tools/bench/review/2026-12-08-slice/complex.py RUN_DIR SET            # is the quad complex a mesh?
The fixtures unpack with `research_gate.unpack_fixtures(target)` (the gate does it itself). Python needs numpy,
scipy and, for `metrics.py`, libigl. `qex_map` is built by the command in the head of `bench/qex_map.cpp`
against `libautoremesher_qex.a` of any CMake build of this repo.
The whole sets are not in the repo. A run folder holds `source.json` with the commit and the CLI flags it was
made with (`primitives`: commit `21dfb4a4`, flags `--experiment=continuous_retarget=1 --experiment=tmesh=1
--experiment=tmesh_quantize=1 --experiment=tmesh_geometry=1`; `closed`: the same flags at `ee2726bf`), made by
`tools/bench/ab.py run` with 5 replicates (tools/bench/README, "A/B a change"). Not re-made since; whoever
re-makes them first checks a few rows against the fixtures.

## Open decisions (Kajetan's)
- Whether this branch moves to a private repository, and where the list of what may be new should live (not in
  this public repo until he says).
- Where the blade is tested: its dumps exist in one workspace and as a file he holds.
