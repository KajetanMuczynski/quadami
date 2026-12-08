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
- Quads with a corner turned against the face, with no optimisation: blade 266 (0.49 %), `primitives` 1,671
  (0.28 %), `closed` 3,904 (0.97 %). The product's best arm has 42 on the blade. Brief `step-o.md`.
- `primitives` was re-made on 2026-12-08 with the UV sphere's triangles in a fixed order (Kajetan's decision,
  after results; recorded as a finding): its slice now gives 606,531 quads (was 608,079) and 1,671 folded (was
  1,693); its 12 UV sphere solves are new, the other 192 and all 422 `closed` solves are unchanged.
  `docs/sessions/2026-12-08-regenerated-test-sets.md`. `gate/expected-primitives.json` still holds the old UV
  sphere's lines until the whole sets are run again.
- The numbers can describe a quad complex that no vertex-indexed mesh can hold (an edge from a point to
  itself). Brief `numbers-are-a-mesh.md`.
- Not built: O; S with solver unknowns; the product (C++) side of any of this; line F end to end.
- Open items of the ledger (`docs/sessions/2026-12-06-recheck-ledger.md`, assessment 1), besides those above:
  - 13: part C's checker flags a valid solve (line C3), and the validity rule has a hole on a torus without
    cones. Stage 0 of the plan (rule V) was never built; the question is now taken by the track
    `numbers-are-a-mesh` (brief `numbers-are-a-mesh.md`).
  - 15: Z3 does not notice a winding round a marked point that is no cone (0 of 8 emulated). Open, no track.
- Track `field-curvature-diffuse` (`--experiment field_diffuse=T`, `src/AutoRemesher/framefield.cpp`): failed on
  the development set, 2026-12-08 (lines 1 and 4: cones +16 %, solve sets differ). Switch off: output
  byte-identical. `docs/research/tracks/field-curvature-diffuse.md`, `docs/sessions/2026-12-08-field-curvature-diffuse.md`.
  Round 2 failed too (cones −4.7 %, line needed −10 %; poles after pairing rose 955 → 981); last round
  (`docs/sessions/2026-12-08-field-curvature-diffuse-round2.md`).
- Track `injective-rounding` (`--experiment injective_rounding=one|batch`, adapted from Directional and SaddlePoint,
  MPL-2.0 files `src/AutoRemesher/injectiverounding.*`): failed on the development set, 2026-12-08; off the
  guarantee path (the T-mesh is traced before rounding). Switch off: output byte-identical.
  `docs/research/tracks/injective-rounding.md`, `docs/sessions/2026-12-08-results-injective-rounding.md`.
- Marked lines (track `lines-followed`, `f2a51df8`, `docs/sessions/2026-12-08-lines-followed.md`): on the fixtures
  every grid unit of a held line gives a quad edge (check in the parameter map; unconfirmed, fresh disprover
  pending); 14 of 15 line ends off the grid are reduced ends (Campen 2015 section 9.1, as found on 2026-12-02);
  the critical-ends track is testing.
- Stop line (plan file, "To weigh" 2, and line F): the approach is dropped if part D does not bring the blade
  clearly under 72 folded faces. Line F, folded faces summed over the blade's 20 traced solves, passes at 20 or
  fewer and fails at 42 or more (best product arm: 42). The slice's 266 is not F: it has no O and no cleanup.
- Track `order-free-z` (brief `order-free-step-z.md`) is Kajetan's own, worked in his chat outside this project.
  No thread here touches it or `tools/bench/tmesh_zero.py` unless he says so. State (2026-12-08, `43f76bd5`):
  design written, proof broken in review, no code (`docs/research/tracks/order-free-z.md`, section 0; lemma L3
  false on the public sets, and the theorem false on a mesh with a border without one more assumption). Open
  decision with Kajetan: repair the proof and review it again, or first a lane P probe of whether today's stuck
  states are where `tmesh_zero.py` departs from Lyon 2019's operators.
- Step Z's "fold" (2026-12-08, renamed "double crossing"): a line of the layout that crosses the same zero strip
  twice. It is fixed by the T-mesh and the whole numbers before step Z starts, so step O, which only moves
  vertices, cannot remove it; only the numbers can, at the source. Not a folded triangle.
- The reviewer's "stuck in every order on valid numbers" is withdrawn as worded (author's check, `cec3dcbc`,
  `tracks/order-free-z.md` section 0a, `review/2026-12-08-order-free/confirm_stuck.py`): of 53 fresh draws, 10
  are stuck so, also in step Z as the gate runs it, and in all 10 a zero edge joins a cone to a point on a marked
  line, which Campen's and Lyon's published test rejects. The gap is in the assumption lists (cone to cone only).
  Still open: of 28 synthetic draws with a double crossing, step Z with its 8 orders is stuck on 5 (not checked
  against the full published test). The broken lemma L3 is confirmed by hand on the gate fixture; the 91 to 140
  solves rest on the reviewer's script alone.
- Lyon 2019 never tests line-against-line separation; it argues it from the corner nodes at the ends of feature
  lines. A marked ring has no corners, so for our inputs the rule must be tested directly; whether our quantizer
  does is not known. Separation rules S1 to S5 for the other tracks: `tracks/order-free-z-for-other-tracks.md`.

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
11. `tools/bench/tmesh_zero.py` is changed by one track at a time (now: order-free step Z, Kajetan's own).

## How to run
    python3 tools/bench/research_gate.py                       # fast gate: 12 fixtures, 4 to 6 minutes
    python3 tools/bench/tmesh_runs.py run RUN_DIR SET OUT.jsonl      # every solve of a set, resumable
    python3 tools/bench/tmesh_runs.py summary OUT.jsonl [BEFORE.jsonl]   # counts, and line G against before
    python3 tools/bench/tmesh_slice.py run RUN_DIR SET OUT.jsonl --qex PATH/qex_map   # the slice
    python3 tools/bench/review/2026-12-08-slice/complex.py RUN_DIR SET            # is the quad complex a mesh?
The fixtures unpack with `research_gate.unpack_fixtures(target)` (the gate does it itself). Python needs numpy,
scipy and, for `metrics.py` (which `tmesh_slice.py` imports for X2), libigl; a bare `python3` has none of them, so
use a venv (`$P` below) or `pip install scipy libigl` (numpy comes with them). `qex_map` is built by the command
in the head of `bench/qex_map.cpp` against `libautoremesher_qex.a` of any CMake build of this repo, e.g. the one
`ab.py` leaves in `$AR_WORK/builds/<key>/build/`.
Gate time, measured on 2026-12-08 in cloud containers: 3 min 55 s and 6 min 7 s wall (6 min 24 s CPU).

### Building in a cloud container
Where `apt` has no `libtbb-dev`, a plain CMake build (for `qex_map`'s library) builds oneTBB from source:

    cmake -S . -B build/cli -DCMAKE_BUILD_TYPE=Release -DAUTOREMESHER_BUNDLED_TBB=ON
    nice -n 10 cmake --build build/cli --parallel 2

Not for `ab.py` re-making the sets: a `--cmake-arg` goes into the build key (`ab.py` `source_key`), so the run
folder would get another name than the ones below. There, install `libtbb-dev`.

### The blade (private)
The blade pack is in the project files, `/mnt/project-files/private/quadami-blade-pack-PRIVATE.tar.xz`. Unpack it
outside the repo and never commit, publish or picture anything from it. With `B` the `blade-pack` folder it unpacks to, the run
folder is `$B/runs/7d1b6062a7c5+e9f4d5ca` and the set is `axe`:

    python3 tools/bench/tmesh_runs.py run $B/runs/7d1b6062a7c5+e9f4d5ca axe out.jsonl
    python3 tools/bench/tmesh_runs.py summary out.jsonl $B/results/axe_a14.jsonl
    python3 tools/bench/tmesh_slice.py run $B/runs/7d1b6062a7c5+e9f4d5ca axe slice.jsonl --qex PATH/qex_map
    python3 tools/bench/research_gate.py --run $B/runs/7d1b6062a7c5+e9f4d5ca axe --manifest $B/results/expected-axe.json

Write `out.jsonl` and `slice.jsonl` outside the repo too.

### Re-making the whole sets
The whole sets are not in the repo. RUN_DIR above is an `ab.py` run folder, `$AR_WORK/runs/<key>+<flags hash>`,
and SET is `closed` or `primitives`. Re-made on 2026-12-08 in a 4-core cloud container (Ubuntu 24.04, Python
3.13, bpy 5.3.0) from the repo root:

    export AR_WORK=~/ar-work; P=$AR_WORK/venv/bin/python     # any folder outside the repo; ~1 GB
    sudo apt-get install libtbb-dev                          # ab.py's CMake build needs TBB's CMake config
    uv venv -p 3.13 $AR_WORK/venv && uv pip install -p $P numpy scipy libigl scikit-image manifold3d bpy
    tools/bench/fetch_meshes.sh $AR_WORK/meshes              # make_synthetic.py reads spot.obj even for `closed`
    $P tools/bench/make_synthetic.py --downloads $AR_WORK/meshes/downloads --out $AR_WORK/meshes/synthetic
    $P tools/bench/make_primitives.py --out $AR_WORK/meshes/primitives
    F="--cli-arg=--experiment=continuous_retarget=1 --cli-arg=--experiment=tmesh=1 --cli-arg=--experiment=tmesh_quantize=1 --cli-arg=--experiment=tmesh_geometry=1"
    nice -n 10 $P tools/bench/ab.py run ee2726bf85ae --set closed --replicates 5 --no-metrics --jobs 2 $F
    nice -n 10 $P tools/bench/ab.py run 21dfb4a447c9 --set primitives --replicates 5 --no-metrics --jobs 2 $F

The run folders must be `c8f36b10f274+e4f180e8` (`closed`, 468 runs, 422 solves with a dump) and
`7d1b6062a7c5+e4f180e8` (`primitives`, 204 runs and solves); another name means another source tree or other
flags. Each holds `source.json` with the commit and flags. Wall times, build of about 1.5 min included: `closed`
3 min, `primitives` 6.5 min (beside other jobs); then `tmesh_runs.py` 5.5 and 11 min, `tmesh_slice.py` 7.5 and
14 min (one core each, run side by side).
Check the traced records against the twelve fixtures (same record number; only `input` and `*_seconds` may differ).
A comparison of whole `stages.jsonl` files from builds before and after `56785454` skips the `frame_field` fields
`align_deg`, `dirichlet`, `field_diffuse`, `diffused_faces` and `solves`: written since then even with the switch off.

The UV sphere was changed on 2026-12-08 (Kajetan's decision, after results): Blender writes its triangles in a new
order on every run and the remesher's output depends on it, so `make_primitives.py` now writes them in a fixed
order (only for the UV sphere; the other 16 files are as before). Its 12 solves and its fixture are new; the
other 192 `primitives` solves and all 422 `closed` solves match the 2026-12-06 sets. Results of the re-made sets:
`docs/sessions/2026-12-08-regenerated-test-sets.md`.

## Open decisions (Kajetan's)
- Whether this branch moves to a private repository, and where the list of what may be new should live (not in
  this public repo until he says).
- Where the blade is tested: its dumps exist in one workspace and as a file he holds.
