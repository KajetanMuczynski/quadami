# 2026-12-08 · cloud container · Regenerated the public test sets (lane D)
- Repos/commits: `closed` at `ee2726bf85ae`, `primitives` at `21dfb4a447c9`, scripts of `exp/guide-ring-cycles` at
  `6464e0b`; commands in `docs/research/README.md`, "Re-making the whole sets".
- Did: made both sets' meshes and runs again outside the old workspace, checked run folder names, the twelve
  fixtures and the counts of `tmesh_runs.py` and `tmesh_slice.py` against README and addendum 16.
- Found: `make_primitives.py` writes the UV sphere's triangles in a new order on each run (bpy 5.3.0: 7 of 7
  runs gave 7 different files, same vertex lines, same triangle lines once sorted). The remesher's output depends
  on that order, so `prim_uvsphere` cannot be re-made as it was. `make_synthetic.py` needs `spot.obj` from
  `fetch_meshes.sh`, scikit-image and manifold3d even when only `closed` is wanted. `ab.py` needs TBB's CMake
  config (`libtbb-dev`).
- Measured:

| Check | Expected | Got | |
|---|---|---|---|
| run folder `closed` | `c8f36b10f274+e4f180e8` | same | [M] |
| run folder `primitives` | `7d1b6062a7c5+e4f180e8` | same | [M] |
| fixtures, `closed` | 6 equal | 6 equal (except `input` path and `*_seconds`) | [M] |
| fixtures, `primitives` | 6 equal | 5 equal; `prim_uvsphere/quality-t1000/u0` #58 is another solve | [M] |
| `closed` solves with a dump | 422 | 422 | [M] |
| `closed` Z1 / T1, T1s, T2 | 421 / 422 | 421 / 422 | [M] |
| `closed` slice quads, extractor failures | 404,112, 10 | 404,112, 10 (X1 on 412) | [M] |
| `closed` X2 folded quads | 3,904 | 3,904 | [M] |
| `primitives` solves, every line | 204 | 204, Z1 Z2 Z4 T1 T1f T1s T2 S1T X1 on 204 | [M] |
| `primitives` slice quads | 608,079 | 607,935 (-144) | [M] |
| `primitives` X2 folded quads | 1,693 | 1,705 (+12) | [M] |

  Which solves differ [C]: the T-mesh face count of each solve, against the E1 lines of
  `tools/bench/gate/expected-<set>.json` (the 2026-12-06 runs), differs on exactly the 12 `prim_uvsphere` solves
  and on no other (192 of 204 and 422 of 422 equal, same record numbers). That the -144 quads and +12 folds all sit
  on the UV sphere is inferred from this [I]; the old per-solve quad counts were not available to check it.
- Set change, decided by Kajetan after these results (2026-12-08): `make_primitives.py` writes the UV sphere's
  triangles in a fixed order (each starts at its smallest vertex index, orientation kept, then sorted by those
  indices). Only the UV sphere: a sort of every primitive would change all 16 files (checked), and only the UV
  sphere's order is unstable. Cause of the change: the unstable order above, not any result. Three fresh runs
  of the script give the same `uvsphere.obj` (SHA-256 `da00ecec7b51...`) and leave the other 16 files byte-identical
  to before [M]. Then the 12 `prim_uvsphere` runs were made again (same run folder; 30 s), the fixture
  `primitives/prim_uvsphere/quality-t1000/u0` was replaced by the new run's traced record (still record #58, the
  real record, `input` path included), and `expected-fast.json` was written again with `research_gate.py --update`.
  The fast gate was GREEN before the change (3 min 55 s); after the fixture alone, 13 members differed, all in
  counts of the UV sphere fixture, with 0 hard failures and no verdict word changed; after `--update`, GREEN [M].

| `primitives` | 2026-12-06 sets | re-made, unsorted sphere | re-made, sorted sphere (now) |
|---|---|---|---|
| solves; every line of `tmesh_runs.py`, S1T, X1 | 204 | 204 | 204 [M] |
| slice quads (= the quantizer's) | 608,079 | 607,935 | 606,531 [M] |
| X2 folded quads | 1,693 on ? solves | 1,705 on 156 | 1,671 on 150 [M] |
| of them the 12 UV sphere solves: quads, folded | not available | 36,054, 102 | 34,650, 68 [M] |

  `expected-primitives.json` (whole-set manifest, of commit `80acd186`) still holds the old UV sphere's lines; it
  is rewritten with the whole sets after the last rule, as `tools/bench/gate/README.md` says. The research
  README's state still quotes 1,693 and 608,079 for `primitives`; the new numbers are the ones above.

What would falsify this: a second re-make whose `closed` traced records differ from the fixtures; a second run of the
sorted generator that gives another `uvsphere.obj`; a fixed-order UV sphere whose solves match the old ones (then
the order is not the cause).
What I did not re-check: the whole-set manifests with `research_gate.py --run` (one to two hours per set); the
fast gate (another thread runs it); `complex.py`; the gate's "about 4 minutes" (the gate README says about 100 s).
