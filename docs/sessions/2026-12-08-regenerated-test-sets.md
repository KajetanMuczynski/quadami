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
- Next: Kajetan decides whether `make_primitives.py` sorts the triangles (makes the UV sphere reproducible but
  changes it once more, so its fixture and the `primitives` numbers move) or the re-made folders become the
  reference.

What would falsify this: a second re-make whose `closed` traced records differ from the fixtures; a fixed-order UV
sphere whose solves match the old ones (then the order is not the cause).
What I did not re-check: the whole-set manifests with `research_gate.py --run` (one to two hours per set); the
fast gate (another thread runs it); `complex.py`; the gate's "about 4 minutes" (the gate README says about 100 s).
