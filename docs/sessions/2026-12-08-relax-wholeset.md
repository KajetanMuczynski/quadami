# 2026-12-08 · coordinator test · quad-relax-guard on the whole sets, and numbers_mesh.py against complex.py

- Asked by the coordinator: test track `exp/quad-relax-guard` (head `e4ff8ea4`) on `closed`, `primitives` and the
  blade, with the track's lines and metrics unchanged; and, as a separate job, run `numbers_mesh.py`
  (`exp/numbers-are-a-mesh` at `072a2f84`) against `complex.py` on the same sets.
- Code under test: a local merge of `origin/exp/guide-ring-cycles` (`7304756`) into `e4ff8ea4`: **no conflicts**.
  This branch (`exp/relax-wholeset`) is that merge plus this note and the scripts in
  `tools/bench/review/2026-12-08-relax-wholeset/` (new; no existing file changed). Nothing pushed to the track or
  to `exp/guide-ring-cycles`.
- Sets re-made as README "Re-making the whole sets" says, in a 4-core cloud container (`apt-get update` was needed
  before `libtbb-dev` installed). Run folders `c8f36b10f274+e4f180e8` (`closed`, 422 solves with a dump) and
  `7d1b6062a7c5+e4f180e8` (`primitives`, 204): the expected names. `check_fixtures.py`: all 12 fixtures' records are
  the same as the run folders' (only `input` and `*_seconds` ignored) [M]. Blade: the pack in the project files
  (sha256 `154f7526...`), unpacked outside the repo; nothing of it is in this commit.
- Commands (from the repo root, `$P` the venv's python, `PYTHONHASHSEED=1`):
  `tmesh_slice.py run RUN SET slice.jsonl --qex qex_map`, then
  `tmesh_relax.py run RUN SET relax.jsonl --qex qex_map --keep DIR` (guarded arm only; split over 2 to 3 processes
  with `--only` mesh prefixes, each to its own file, then concatenated; every solve once, checked by `tables.py`),
  then `review/2026-12-08-relax-wholeset/tables.py SET relax*.jsonl --slice slice.jsonl`.
  Output files: `/mnt/project-files/quad-relax-guard/wholeset/` (public sets) and
  `/mnt/project-files/private/relax-wholeset/` (blade).

## The slice first (reproduces README) [M]
| set | solves | X1 holds | quads | X2 folded |
|---|---:|---:|---:|---:|
| closed | 422 | 412 | 404,112 | 3,904 |
| primitives | 204 | 204 | 606,531 | 1,671 |
| blade | 20 | 20 | 54,356 | 266 |

## quad-relax-guard, guarded arm [M] (`tables.py`; `tmesh_relax.py summary` gives the same totals)
| set | solves relaxed | quads | folded before -> after (X2) | **line 1: new folded or degenerate** | facing against the surface before -> after | held vertices moved | off surface (line 3) | relax time (step only, summed) |
|---|---:|---:|---|---|---|---:|---:|---:|
| closed | 421 of 422 | 404,112 | 3,904 -> 802 | **51 quads on 19 solves: fails** | 3,426 -> 2,426 | 0 | 0 | 1,946 s |
| closed, X1 holds only | 412 | 401,172 | 3,765 -> 763 | 48 on 17 solves: fails | 3,312 -> 2,345 | 0 | 0 | 1,932 s |
| primitives | 204 of 204 | 606,531 | 1,671 -> 85 | **0: holds 204/204** | 71 -> 78 | 0 | 0 | 2,925 s |
| blade | 20 of 20 | 54,356 | 266 -> 40 | **3 quads on 3 solves: fails** | 95 -> 132 | 0 | 0 | 181 s |

- **Line 1 (hard, no new folds) fails** on `closed` (19 of 421 solves) and on the blade (3 of 20); it holds on
  `primitives`. "More folded after than before" never happens (0 solves on every set) [M]. The method is
  reported as failed on line 1; nothing adjusted.
- Line 2 (held vertices): 0 moved on every solve of every set [M]. Line 2's cover part is the defective line the
  track already reports; line 2b fails before and after alike on `closed` 168, `primitives` 14, blade 20 solves,
  and the step changes the 2b ratio on **0** solves [M]: the step does not cause any line miss; the slice's quads
  already miss held lines on those solves.
- Line 3 (on the surface, by `igl`): holds on all 645 relaxed solves [M].
- Line 4 (deterministic): blade run again with `PYTHONHASHSEED=2`: 20 of 20 OBJs byte-identical [M]. Not repeated
  on the public sets.
- Facing against the surface (the report's second code, nearest input triangle to the centroid) **rises** on
  `primitives` (71 -> 78) and on the blade (95 -> 132), falls on `closed` [M].
- Sweep cap: 643 of 645 solves stop at 50 sweeps [M] (closed 419 of 421).
- Not relaxed: `torus_0.03/quality-t150/u5#64` (the extractor aborts; X1). The track file says solves where X fails
  (X1) are not relaxed, but `tmesh_relax.py` relaxes 9 `closed` solves whose X1 fails on non-manifold edges or
  Euler (it skips only an extractor error or non-quad faces). Both rows are given above; line 1 fails either way.
- Times: the slice took 8.4 min (`closed`), 17.6 min (`primitives`), 2.1 min (blade) wall, one process each, beside
  other jobs. Relax wall with the splits: about 25 min (`closed`), 42 min (`primitives`), 5.6 min (blade).

### Why line 1 breaks: every new folded quad was already bad for the guard [C]
`new_fold_probe.py` re-runs the step unchanged on the 22 solves that break line 1 and looks at each quad line 1
counts, at the start (with the start hosts) and after:
| set | quads breaking line 1 | bad for the guard at the start: facing against host normals | repeated vertex (degenerate before and after) |
|---|---:|---:|---:|
| closed | 51 | 49 | 2 (`torus_0.05/quality-t150/u1#61`, an X1 failure) |
| blade | 3 | 3 | 0 |
- Route 1, code reading [I]: the guard (track step 5) refuses a move only if a quad *not bad* becomes bad; *bad*
  includes "facing against the surface". A quad that faces against its host normals but has every corner positive
  is bad for the guard and not folded for `metrics.folded_mask`, so the guard lets it fold.
- Route 2, the probe [M]: 49 of 49 newly folded quads were bad only by facing at the start, with no folded corner;
  after, each has a folded corner. The 2 others are quads with a repeated vertex, which `metrics.folded_mask`
  counts as not folded (degenerate) before and line 1 counts as degenerate after: line 1's wording counts a quad
  degenerate both before and after; it is not something the step did.
- So the guard as written does not imply line 1; the gap is in the rule, not a code defect [C, two routes above].
  No fix is proposed or tried here (the track has no fix round left; a change of the guard is a new rule).

## numbers_mesh.py against complex.py [M] (`compare_complex.py`, both scripts imported unchanged)
Falsifier (coordinator): the two agree on which solves are not a mesh, they agree with the extractor's failures,
and every short cycle (length 1 or 2) lines up with an extractor failure.
| set | solves | both say a mesh, no short cycle, extractor ok | both say not a mesh, short cycle, extractor fails | breaking the falsifier |
|---|---:|---:|---:|---:|
| closed | 422 | 412 | 10 | **0** |
| primitives | 204 | 204 | 0 | **0** |
| blade | 20 | 20 | 0 | **0** |
- The scripts' own totals agree too: `closed` 412 of 422 a mesh in both, with the same four counts (14 pairs of quads
  with the same corners, 14 pairs of points joined twice, 4 quads with a corner twice, 2 edges from a point to
  itself); none of numbers_mesh.py's map checks fires on any set [M]. Valence-2 vertices (reported, not a verdict):
  560, 48, 137.
- The extractor's 10 failures (X1, from the slice) are exactly the 10 solves both scripts flag; 16 short cycles in
  `closed`, all on those 10 [M].

## Step O version 1 (`exp/step-o` at `0fd9c57`) on the three sets [M]
The one whole-set run the track's plan calls for: `tmesh_slice.py run RUN SET OUT.jsonl --qex qex_map --optimise newton`
from that commit's tree, unchanged; `summary` from the same tree. Arm `none` is the slice run above (this branch's
`tmesh_slice.py`, reproducing README); per-solve comparison by `review/2026-12-08-relax-wholeset/o_compare.py`.
| | closed | primitives | blade |
|---|---|---|---|
| O1 (no map triangle area <= 0, no cell's energy up) | **fails on 1 of 422** (`ellipsoid_0.15_0.003/quality-t2000/u5#61`, 1 cell whose energy rose) | holds 204/204 | holds 20/20 |
| O2 (fixed places bit-identical; S1t kept) | holds 422/422 | holds 204/204 | holds 20/20 |
| S1t | 422/422 | 204/204 | 20/20 |
| X1 | 412/422 (same 10 as without O; X1 differs on 0 solves) | 204/204 | 20/20 |
| X2 folded quads, none -> newton | 3,904 -> 3,737 | **1,671 -> 1,748** | 266 -> 231 |
| solves with X2 down / same / up | 153 / 232 / 36 (of 421 with quads) | 35 / 117 / 52 | 10 / 6 / 4 |
| energy D per triangle, highest, before -> after | 6.40e12 -> 8.17e8 | 6.55e10 -> 4.76e5 | 1.77e11 -> 5.71e7 |
| energy D, median of the solves' medians, before -> after | 7.29 -> 5.50 | 4.91 -> 4.36 | 6.37 -> 5.18 |
| cells stopped: two short rounds / no step kept / nothing to move / 300 rounds | 9,584 / 42 / 1,176 / 4 | 11,863 / 11 / 10 / 0 | 3,894 / 0 / 321 / 0 |
| triangles out of the energy (P6) | 0 | 0 | 0 |
| time of O (CPU, summed per solve) | 311 s | 416 s | 45 s |
- Quads are the same in both arms on every solve (404,112; 606,531; 54,356).
- **O1 fails on one `closed` solve**, so version 1 fails a must-hold line on the sets. X2 falls on `closed` (-4.3 %) and the
  blade (-13 %) and **rises on `primitives` (+4.6 %)**; the energy falls by orders of magnitude at the top everywhere.
  The plan's falsifier ("if X2 does not fall ... reported as failed") was already met on the fixtures; the sets do not
  change that: no clear fall of X2. Wall time, beside other jobs: 18 min (`closed`), 31 min (`primitives`), 3.3 min (blade).

## numbers_mesh.py S3 against step Z's Z1 (`exp/numbers-are-a-mesh` at `c92d1e78`) [M]
`review/2026-12-08-relax-wholeset/s3_vs_z1.py` imports `numbers_mesh.py` of `c92d1e78` unchanged and reads Z1 per
solve from `tmesh_runs.py run` on the same run folders (this branch's `tmesh_runs.py`; its summaries reproduce the
README: Z1 fails on 1 `closed` solve, Z4 on 1 blade solve, nothing stuck). Claim (coordinator): S3 > 0 exactly on
the solves that fail Z1.
| set | solves | S3 > 0 and Z1 fails | S3 > 0, Z1 holds | S3 = 0, Z1 fails | S3 = 0, Z1 holds | S1 / S2 vertices |
|---|---:|---:|---:|---:|---:|---|
| closed | 422 | 1 | **10** | 0 | 411 | 0 / 0 |
| primitives | 204 | 0 | 0 | 0 | 204 | 0 / 0 |
| blade | 20 | 0 | **8** | 0 | 12 | 0 / 0 |
- **The claim breaks** on 18 solves (10 `closed`, 8 blade): S3 fires and Z1 holds. One direction holds on these sets:
  the one Z1 failure (`ellipsoid_0.15_0.003/quality-t150/u2#59`, "held walls removed" 1) has S3. So S3 is not
  sufficient for a Z1 failure here; whether it is necessary rests on that one solve.
- `closed` solves with S3 and Z1 holding: `ellipsoid_0.15_0.003/quality-t150/u5#59`, `ellipsoid_0.15_0.003/quality-t2000/u0..u5`
  (all six replicates), `ellipsoid_0.4_0.003/quality-t500/u2#57`, `ellipsoid_0.4_0.01/fast-t150/u2#57`,
  `ellipsoid_0.4_0.03/quality-t500/u1#60`; 12 S3 vertices in all. Blade: 8 of 20 solves, 9 S3 vertices.

## lines-followed route P on the slice outputs (before relaxation) [M]
`exp/lines-followed` at `f2a51df8`, `lines_followed.py run RUN SET OUT.jsonl --qex qex_map` from that commit's tree,
unchanged (no `--damage`), split with `--only` as above; verdict by `review/2026-12-08-relax-wholeset/lines_claim.py`.
Claim (coordinator): every grid unit along a held line yields one quad edge; the only shortfalls are stubs at reduced
(non-critical) line ends or pieces step Z dropped. A solve breaks it on: missing or gap >= 1; held length in class
N, S, X or gap; a line end not whole at a critical node; a line end not whole at no node on a solve with no Z loss.
| set | solves measured | expected quad edges on H | present | missing / gap | ends not whole: not-critical node / no node / critical node | solves breaking the claim |
|---|---:|---:|---:|---|---|---:|
| closed | 420 of 422 | 8,175 | 8,175 | 0 / 0 | 340 / 1 (on the one solve with Z loss) / 0 | **0** |
| primitives | 204 of 204 | 12,812 | 12,812 | 0 / 0 | 0 / 0 / 0 | **0** |
| blade | 20 of 20 | 11,644 | 11,644 | 0 / 0 | 462 / 0 / 0 | **0** |
- The claim holds on every solve measured, 644 of 644 [M]. Cross edges (two held pieces joined by one quad edge,
  2b's `inf`): closed 2,034, primitives 170, blade 712.
- Not measured: `torus_0.03/quality-t150/u5#64` (X1, extractor aborts; the script skips it) and
  **`torus_0.05/quality-t150/u1#61`: `lines_followed.py` crashes on it** (`route_p`, line 222, `a, b = tuple(e)`:
  a quad edge from a point to itself; this solve has 2 quads with a repeated vertex and fails X1 on 2 non-manifold
  edges). The run was continued on the other solves by naming them with `--only`; the crash is a defect of that
  script on this input, not fixed here.

## What would falsify this
- Another run of these commands on the same run folders giving different counts (the step is deterministic: the
  blade's re-run is byte-identical).
- A newly folded quad that was not bad for the guard at the start: then the cause above is wrong or incomplete.
- A `closed` or `primitives` solve where `compare_complex.py` finds a short cycle without an extractor failure.

## What I did not re-check
- The unguarded arm (not run on the whole sets). Determinism on the public sets. More than 50 sweeps.
- Why facing rises on `primitives` and the blade (the track's own open point on the torus fixture); its overlap with
  X2's folded count.
- The 9 `closed` solves relaxed although X1 fails: whether they should be skipped is the track's call.
- No fresh disprover was run on the cause of the line-1 failures; the probe imports the step's own functions, so a
  defect shared with `tmesh_relax.py` would not show.
