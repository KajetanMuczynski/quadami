# 2026-12-08 · coordinator test · quad-relax-guard on the whole sets, and numbers_mesh.py against complex.py

- Asked by the coordinator: test track `exp/quad-relax-guard` (head `e4ff8ea4`) on `closed`, `primitives` and the
  blade, with the track's lines and metrics unchanged. Added later, each in its own section below, on the same run
  folders: `numbers_mesh.py` against `complex.py` (`072a2f84`) and S3 against Z1 (`c92d1e78`); step O version 1
  (`exp/step-o` `0fd9c57`); lines-followed route P (`f2a51df8`); numbers_repair (`f5314cdd`); separation_check
  (`b65a70d4`); critical_ends (`8ba3575f`); the acute filter on the blade (`c72358c7`); a first pass of numbers_resolve.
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

## numbers_repair.py (`exp/numbers-are-a-mesh` at `f5314cdd`) [M]
`numbers_repair.py RUN SET --runs --write OUT.jsonl` and `--rewrite OUT_RUN`, from that commit's tree, unchanged; then
this branch's `tmesh_slice.py run OUT_RUN SET` (line L6). Before/after per solve from the two slices' `summary` rows.
| set | solves | needed a repair | repaired | strips | L1 to L5 | quantizer's quads before -> after |
|---|---:|---:|---:|---:|---|---|
| closed | 422 | 10 | 10 | 12 | hold on 422 of 422 | 404,403 -> 405,067 |
| primitives | 204 | 0 | 0 | 0 | hold on 204 of 204 | 606,531 -> 606,531 |
| blade | 20 | 0 | 0 | 0 | hold on 20 of 20 | 54,356 -> 54,356 |
- The 10 repaired solves are exactly the slice's 10 X1 failures. **L6: the slice on the repaired `closed` folder
  extracts all 422** (X1 422 of 422, quads = the quantizer's 405,067); **none of the 10 still fails**, so the method
  passes its L6 test. The other 412 solves' numbers and geometry are unchanged (checked record by record), and their
  X2 is unchanged (3,765 -> 3,765). `primitives` and the blade: the rewritten traced records equal the originals
  (dump and geometry, 204 of 204 and 20 of 20), so their slice is the one above; not run again.
- Cost on the 10 repaired solves (quantizer's quads -> repaired, slice's folded quads):
| solve | quads | folded |
|---|---|---|
| ellipsoid_0.15_0.003/fast-t150/u4 | 218 -> 284 | 10 -> 16 |
| ellipsoid_0.15_0.003/quality-t150/u5 | 120 -> 164 | 0 -> 0 |
| ellipsoid_0.4_0.003/fast-t150/u1 | 197 -> 257 | 31 -> 38 |
| ellipsoid_0.4_0.003/fast-t150/u2 | 152 -> 190 | 14 -> 21 |
| ellipsoid_0.4_0.003/fast-t500/u0 | 591 -> 614 | 21 -> 26 |
| ellipsoid_0.4_0.003/fast-t500/u2 | 654 -> 740 | 40 -> 47 |
| ellipsoid_0.4_0.01/fast-t150/u0 | 203 -> 231 | 11 -> 10 |
| ellipsoid_0.4_0.03/fast-t500/u5 | 594 -> 652 | 8 -> 11 |
| torus_0.03/quality-t150/u5 | 291 -> 444 | no extraction -> 14 |
| torus_0.05/quality-t150/u1 | 211 -> 319 | 4 -> 4 |
| sum | 3,231 -> 3,895 (+20.6 %) | 139 on 9 -> 187 on 10 |
  The first 9 X1 failures extracted already (with non-manifold edges); folded on them 139 -> 173.

## separation_check.py (`exp/separation-checks` at `b65a70d4`) [M]
`review/2026-12-08-relax-wholeset/separation_cross.py` imports `separation_check.py` unchanged and crosses its flags
per solve with Z1 (`tmesh_runs.py`), X1 and X2 (the slice), all on the same run folders.
| set | flag | solves flagged | of them: Z1 fails / X1 fails / with folds / folded | not flagged: Z1 fails / X1 fails / with folds / folded |
|---|---|---:|---|---|
| closed (422) | SEP S3x | 5 | 1 / 1 / 2 / 9 | 0 / 9 / 339 / 3,895 |
| primitives (204) | none | 0 | - | 0 / 0 / 150 / 1,671 |
| blade (20) | SEP S3x | 8 | 0 / 0 / 8 / 89 | 0 / 0 / 12 / 177 |
- SEP S1, S2, S3s, border-on-border, COLL, EMPTY and PINCH (PE, PR, PU) flag **no solve** on any set [M].
- The one Z1 failure (`ellipsoid_0.15_0.003/quality-t150/u2#59`) is flagged S3x. Of the 10 X1 failures, 1 is
  flagged (`ellipsoid_0.15_0.003/quality-t150/u5#59`); 9 are not. 3 flagged `closed` solves have neither a Z1 nor an X1
  failure (`ellipsoid_0.4_0.003/quality-t500/u2`, `ellipsoid_0.4_0.01/fast-t150/u2`, `ellipsoid_0.4_0.03/quality-t500/u1`),
  nor do the 8 flagged blade solves. So no flag lines up with the extractor failures; S3x catches the Z1 failure and
  flags 11 more solves where Z1 holds. Folds: flagged solves do not carry more folds per solve than the rest
  (closed 1.8 against 9.3, blade 11.1 against 14.8).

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

## critical_ends (`exp/critical-ends` at `8ba3575f`, `--experiment=critical_ends=1`) [M]
Sets made with `ab.py run 8ba3575f` with and without the switch, the README's flags (`closed`, `primitives`) and the
pack's flags (blade, from the blade input OBJ Kajetan uploaded, its sha256 equal to the pack's input; private corpus file
outside the repo). **Arm A equals the sets above** (`critical_ends.py same`: 422/422, 204/204 and 20/20 traced records
the same; the blade at `21dfb4a4` also reproduces the pack 20/20), so arm A's numbers are the ones above. Arm B:
`tmesh_runs.py`, `tmesh_slice.py`, `tmesh_relax.py` (guarded), the track's copies of `lines_followed.py` and
`numbers_mesh.py`, `complex.py`; lines by `review/2026-12-08-relax-wholeset/ce_compare.py` (solves matched by name).
| | closed A | closed B | primitives A = B | blade A | blade B |
|---|---:|---:|---:|---:|---:|
| solves with coned line ends / coned ends | 120 / 356 | | 0 / 0 | 20 / 479 | |
| line 1: ends not whole at a node (not critical + critical) | 340 | **0** | 0 | 462 | **0** |
| ends not whole at no node (Z loss) | 1 | 0 | 0 | 0 | 0 |
| line 2: a mesh by both numbers_mesh.py and complex.py | 412 | 412 | 204 | 20 | 20 |
| line 3: X1 holds | 412 | 412 | 204 | 20 | 20 |
| line 4: stuck / Z1 / Z2 / Z4 / T1 / T1s / T2 hold | 0 / 421 / 422 / 422 / 422 / 422 / 422 | 0 / 422 / 422 / 422 / 422 / 422 / 422 | 0 / 204 / all | 0 / 20 / 20 / 19 / 20 / 20 / 20 | 0 / 20 / 20 / 20 / 20 / 20 / 20 |
| line 5: tq_failure in B only | | 0 | 0 | | 0 |
| paths, arcs, cells differ between arms | | 0 solves | 0 | | 0 solves |
| critical nodes, summed | 5,716 | 6,072 | 5,384 | 2,190 | 2,669 |
| quantizer energy, summed (solves higher / lower in B) | 65,224,209 | 65,379,313 (21 / 5) | 11,362 | 647,458 | 1,096,997 (14 / 6) |
| quantizer's quads | 404,403 | 405,203 | 606,531 | 54,356 | 56,742 (+4.4 %) |
| refused-invalid moves | 51,363 | 52,100 | 1,321 | 37,839 | 47,074 |
| X2 folded quads (slice) | 3,904 | 4,067 (+4.2 %) | 1,671 | 266 | **352 (+32 %)** |
| folded after the guarded relaxation | 802 | 830 | 85 | 40 | **80** |
| relaxation line 1 broken (solves) | 19 | 19 | 0 | 3 | 1 |
| stub share of held length, summed | 6.21 | 0 | 0 | 0.466 | 0 |
- **Lines 1 to 5 hold on all three sets: by the track's decision rule this is a go** (no solve made unusable, every
  line end on a whole point). Line 6, for Kajetan's judgement: on the blade the switch costs +4.4 % quads, +69 % summed
  quantizer energy and +32 % folded quads in the slice (266 -> 352); after the relaxation 40 -> 80. On `closed` the cost
  is small (+0.2 % quads, folded +4.2 %); `primitives` has no coned end and is unchanged.
- Z1 recovers on the one `closed` solve that failed it (as on the fixtures) and Z4 on the one blade solve [M]; why is
  not checked.
- Route P crashed again in arm B on `torus_0.05/quality-t150/u1` (as in arm A); it and the aborted solve are not measured.

## Acute filter on the blade (`exp/acute-filter` at `c72358c7`) [M]
`ab.py run c72358c7` on the blade with the pack's flags: A0 (switch unset; reproduces the pack 20/20), Q
(`acute_filter=quarter`), K (`acute_filter=off`). Sums over the 24 runs by `review/2026-12-08-relax-wholeset/acute_kinds.py`
(imports `acute_filter_runs.records` unchanged); pipeline lines by `tmesh_runs.py`, `tmesh_slice.py`, `numbers_mesh.py`.
| | A0 | Q | K |
|---|---:|---:|---:|
| hard length (mean-edge units, summed) | 25,006 | 25,017 | 24,208 |
| acute-dropped length | 1,466.65 | 175.37 | 0 |
| runs with an acute drop | 21 of 24 | 15 of 24 | 0 |
| **runs with a traced T-mesh** | **20** | **3** | 7 |
| of the traced: stuck / Z1 / T1 / X1 / a mesh | 0 / 20 / 20 / 20 / 20 | 0 / 3 / 3 / 3 / 3 | 0 / 7 / 7 / 7 / 7 |
| X2 folded quads on the traced | 266 on 20 | 33 on 3 | 77 on 7 |
- **Which kind the blade's acute corners are: mostly turnable.** Q sees 207 acute sectors: 187 turned, 5 already a
  quarter, 11 under 15 deg, 4 of one triangle (no inner edge), 0 with no allowed edge. Unlike the fixtures (14 of 24
  single faces, 8 slivers), 90 % here are turnable; turning them cuts acute-dropped length by 88 %, so Q's L1 would pass
  on the blade.
- **But Q loses the T-mesh on 17 of the 20 solves A0 traces** (reason 7, the winding contract), and traces one A0 did
  not (`quality-t2770/u3`). That is an L2 failure on the blade (17 solves pass in A0 and fail in Q). On the 2 solves
  traced in both, folded 19 -> 24. K (filter off) keeps the T-mesh on 7 runs only: the filter is needed on the blade, as on the
  fixtures, and the quarter turn breaks the winding more often still.
- Not done: why reason 7 fires in Q (which sector's turn breaks the winding). Blade outputs stay outside the repo.

## numbers_resolve.py (private repo `quadami-research`, `exp/numbers-resolve` at `e9fa132`), first pass only [M]
Run before the job moved to another runner; no slice (L7) here. `numbers_resolve.py RUN SET --write OUT.jsonl`:
`closed` 10 of 422 need it, 10 end, 128 MILP solves, lines hold on all; added quads 350 (strip repair: 664); its summary prints `'L4 holds': 1`. `primitives` 0 of 204 and the blade 0 of 20 need it. Wall under 1 min per set.

## Line audit (private repo `quadami-research`, `exp/line-audit` at `eb8f8e92`) on the three sets [M]
Command of its note: CLI built at `eb8f8e92`; every solve of the three run folders run again with
`AUTOREMESHER_CREASE_DUMP` by `line_audit_sets.py` (same input, target, resolution and `cli_args` as `ab.py` used;
the blade with the pack's flags, `marked_fallback=off` among them); then `line_audit.py audit RUN OUT --qex QEX`
(blade with `--inputs`), split by `--only` mesh prefixes; `line_audit_sum.py` sums the rows per set (shards may
overlap, the first row of a solve counts). Traced solves equal the sets' own: 422 of 468, 204 of 204, 20 of 24 (the
blade's 4 untraced are the pack's 4). Lengths in T mean edges, summed over solves. Tables (`line_audit.py table`):
project files `quad-relax-guard/wholeset/line-audit/`; the blade's under `private/relax-wholeset/line-audit/` only.

| place | closed | primitives | blade |
|---|---:|---:|---:|
| hard length, traced solves | 18,476.0 | 15,674.3 | 20,847.8 |
| held | 15,273.5 | 15,664.4 | 19,725.8 |
| 1. acute filter | 2,721.4 (14.7 %) | 9.9 | 1,105.3 (5.3 %) |
| of it bound / collateral reach | 955.6 / 1,765.8 (65 % collateral) | 9.9 / 0 | 241.0 / 864.3 (78 % collateral) |
| of it apex on one line (deg 2) / junction | 1,857.5 / 863.9 | 9.9 / 0 | 41.1 / 1,064.2 |
| acute sectors: count, one face | 689, 615 | 6, 6 | 131, 9 |
| sector origin: input-acute / made, input not acute / made, no feature near or none in input | 0 / 2 / 687 | 0 / 0 / 6 | 102 / 16 / 13 |
| misaligned | 481.1 | 0 | 16.7 |
| 2. T-mesh not built: runs (reason) | 46 (2: 20, 7: 26) | 0 | 4 (7: 4) |
| their hard / acute length (first cover call) | 5,671.7 / 1,090.4 | 0 | 4,158.4 / 361.4 |
| 3. product rules before T: marked lost (route 1) | no marks | no marks | 133.0 of 15,864.6 marked; 130.6 within 0.5, 2.4 within 1, 0 beyond 1 mean edge of T's guide |
| 4. reduced ends (end stub, share x held) | 370.9 on 120 runs | 0 | 413.2 on 20 runs |
| 5. inside held lines (uncovered inside) | 0 | 0 | 0 |
| held quad edges, bad (line-audit-4) | 10,346, 6 on 3 runs | 8,520, 0 | 12,356, 0 |
| lines 1 / 2 / 3 hold | 422 / 422 / 422 | 204 / 204 / 204 | 20 / 20 / 20 |
| line 4: holds / fails / no H or X fails | 207 / **3** / 212 | 120 / 0 / 84 | 20 / 0 / 0 |

- **Line 4 fails on 3 `closed` solves** (`ellipsoid_0.15_0.003` fast-t150 u4 and quality-t150 u5,
  `ellipsoid_0.4_0.01` fast-t150 u0). Second route [C], `line4_probe.py` (lists every quad edge used by more than
  two quads without the on-H test): on each, the extractor's quads contain back-to-back duplicates (the same four
  corners in opposite winding), so their edges are used by 4 quads; 6 of the 9 such edges
  lie on H (the 6 bad edges B counts). Nothing is lost from the line there; the output is non-manifold at those quads. Damage controls caught on
  all 210 `closed` solves with B edges.
- The blade's acute sectors are mostly real acute input corners (102 of 131), only 9 of one face, and 96 % of the acute length has its apex at a
  junction; yet
  78 % of the acute length is collateral reach. So the note's falsifier ("real acute input corners with no
  collateral") does not fire: the reach finding is not a `closed` artefact [M]. The "one-triangle rim spike"
  mechanism is `closed`-only (615 of 689 one-face sectors there, 9 of 131 on the blade).
- Product rules: route 1's 133 mean edges on the blade lie within 1 mean edge of T's guide, all of it: displacement
  by the remesh, as on the `guides` meshes, not a loss (the second route of the line-audit note, same code). [I] The
  density rule cleared no run's marks here (route 1's loss is 0.8 % of the marked length).

## What would falsify this
- Another run of these commands on the same run folders giving different counts (the step is deterministic: the
  blade's re-run is byte-identical).
- A newly folded quad that was not bad for the guard at the start: then the cause above is wrong or incomplete.
- A `closed` or `primitives` solve where `compare_complex.py` finds a short cycle without an extractor failure.
- critical_ends: arm B made again giving another blade fold count (one replicate per solve, 20 solves; the +32 % is a
  sum over 20 solves of 4 targets x 5 replicates, not re-checked by a second route).
- Acute filter: a Q run on the blade that keeps the T-mesh where A0 does (the 17 losses are one run each).

- Line audit: another `line_audit.py audit` on these dump runs giving other sums; a held quad edge without two
  quads on a solve where `line4_probe.py` finds no duplicate quads.

## What I did not re-check
- Line audit: one dump run per solve (the `ab.py` replicates are the inputs, not a re-run); no fresh disprover; why
  the extractor emits duplicate quads on 3 `closed` solves, and whether X1 should catch them.
- critical_ends, acute filter, numbers_repair, step O: no second route, no fresh disprover; one run per solve.
  Why Q's winding breaks, and why critical_ends doubles the blade's folds after relaxation, are not looked at.
- The unguarded arm (not run on the whole sets). Determinism on the public sets. More than 50 sweeps.
- Why facing rises on `primitives` and the blade (the track's own open point on the torus fixture); its overlap with
  X2's folded count.
- The 9 `closed` solves relaxed although X1 fails: whether they should be skipped is the track's call.
- No fresh disprover was run on the cause of the line-1 failures; the probe imports the step's own functions, so a
  defect shared with `tmesh_relax.py` would not show.
