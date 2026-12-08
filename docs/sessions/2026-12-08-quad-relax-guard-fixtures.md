# 2026-12-08 · track quad-relax-guard · squaring the quads after X, guarded, on the twelve fixtures

- Branch `exp/quad-relax-guard` from `exp/guide-ring-cycles` at `2f38d46`. Plan, lines and arms committed before
  the code: `docs/research/tracks/quad-relax-guard.md` (`ce1ec91`). Code: `tools/bench/tmesh_relax.py` (new;
  `tmesh_slice.py` untouched). No metriko code read or copied; the squares paper (Shape-Up) is not held and was
  not opened; the step is written from CODE.md row 7b's one line and my own derivation. Nothing from Directional.
- Run: `qex_map` built per `bench/qex_map.cpp` against a Release build of `libautoremesher_qex.a`; fixtures
  unpacked by `research_gate.unpack_fixtures`; for each set and arm
  `PYTHONHASHSEED=<1|2> python3 tools/bench/tmesh_relax.py run FIXTURES SET OUT.jsonl --qex qex_map --arm ARM --keep DIR`,
  then `summary`. The slice's own numbers on the fixtures reproduce first: X2 30 on 4 `closed`, 9 on 4
  `primitives`, one `closed` X1 failure (torus_0.03 u5) [M].
- Fixtures only: 11 solves relaxed (1 not: X1). **Development numbers, not a test**; the sets are the coordinator's.

## Measured [M] (`summary`, seed 1)
| | quads | folded before | folded after, guarded | folded after, unguarded | line 1 guarded | line 1 unguarded |
|---|---:|---:|---:|---:|---|---|
| primitives (6) | 5,936 | 9 (4 solves) | **0** | 3 (2 solves) | holds 6/6 | fails 2/6 (3 new folded) |
| closed (5 relaxed) | 1,372 | 30 (4 solves) | **4** (3 solves) | 19 (4 solves) | holds 5/5 | fails 3/5 (13 new folded) |

Per solve, guarded (folded; facing against the surface by the second code; smallest corner's scaled Jacobian,
median and 5th percentile; shortest/longest edge median):
| solve | quads | folded | facing | SJ median | SJ p5 | edge ratio | moves refused |
|---|---:|---|---|---|---|---|---:|
| prim_cone | 935 | 3 -> 0 | 0 -> 0 | 0.964 -> 0.994 | 0.729 -> 0.956 | 0.680 -> 0.826 | 22 |
| prim_cone_open | 1008 | 1 -> 0 | 0 -> 0 | 0.963 -> 0.997 | 0.737 -> 0.949 | 0.573 -> 0.582 | 170 |
| prim_cube | 1014 | 0 -> 0 | 0 -> 0 | 0.994 -> 1.000 | 0.967 -> 1.000 | 0.896 -> 0.991 | 0 |
| prim_cylinder_open | 1020 | 0 -> 0 | 0 -> 0 | 0.994 -> 1.000 | 0.955 -> 0.998 | 0.433 -> 0.441 | 3 |
| prim_icosphere | 927 | 2 -> 0 | 0 -> 0 | 0.959 -> 0.993 | 0.763 -> 0.966 | 0.771 -> 0.880 | 5 |
| prim_uvsphere | 1032 | 3 -> 0 | 0 -> 0 | 0.984 -> 0.997 | 0.868 -> 0.977 | 0.651 -> 0.744 | 109 |
| ellipsoid_0.15_0.003 t150 u1 | 185 | 11 -> 2 | 4 -> 0 | 0.831 -> 0.943 | -0.115 -> 0.032 | 0.432 -> 0.447 | 444 |
| ellipsoid_0.15_0.003 t150 u2 | 238 | 7 -> 1 | 8 -> 3 | 0.872 -> 0.906 | 0.189 -> 0.366 | 0.348 -> 0.446 | 325 |
| ellipsoid_0.15_0.003 t500 u2 | 547 | 7 -> 1 | 1 -> 0 | 0.959 -> 0.990 | 0.370 -> 0.795 | 0.634 -> 0.796 | 54 |
| ellipsoid_0.15_0.03 t150 u0 | 217 | 5 -> 0 | 3 -> 2 | 0.891 -> 0.913 | 0.217 -> 0.398 | 0.397 -> 0.451 | 362 |
| torus_0.03 fast t150 u0 | 185 | 0 -> 0 | **6 -> 8** | 0.685 -> 0.708 | 0.222 -> 0.250 | 0.394 -> 0.423 | 193 |
Every solve stopped at the 50-sweep cap (none reached the stillness test). Time 44 s (primitives), 12 s (closed).

## Lines
- Line 1 (no new folds, by `metrics.folded_mask`): **holds** 11/11 guarded [M]; the unguarded control fails it
  on 5/11 [M], so the guard is what holds it [C: intervention].
- Line 2: held vertices moved 0 on 11/11 [M]. Its *cover* part **fails** on 8 of 9 solves with held lines, before
  and after alike: the line was defective (chords of a curved line; track file, "After the first run").
- Line 2b (added after results): holds on the 4 `primitives` solves with held lines; **fails on all 5 `closed`**
  (ratios 0.903, 0.974, and `inf` on 3: a quad edge joins held vertices on pieces of H that do not meet),
  identical before and after [M]. So on `closed` the extractor's quads do not follow the held lines end to end
  *already before* this step; the step does not change it. Cause **not established**: held walls of length zero
  are 1.1 to 9.7 % of held length on these solves [M], but they do not match the missing shares solve by solve,
  so that is not the explanation as it stands.
- Line 3 (on the surface, by `igl`): holds 11/11 both arms [M].
- Line 4 (deterministic): 22 of 22 OBJs byte-identical between `PYTHONHASHSEED` 1 and 2 [M].
- Line 5: above. **Facing against the surface rises on torus_0.03 (6 -> 8)** in the guarded arm, although the
  guard refuses any move that turns a quad against its own host normals. The two codes differ (guard: host
  triangles of the quad's free vertices; report: nearest input triangle to the quad's centroid); on a tube of
  radius 0.03 with 185 quads the centroid can be nearer the far wall [I, not checked]. Also: 22 `closed` quads
  face against the surface before the step while X2 counts 30 folded; how many of the 22 X2 misses is not checked.

## What would falsify this
- The coordinator's whole sets giving any guarded solve with a new folded quad (line 1) or a moved held vertex.
- A facing count by a third code (per corner, against the host triangle normal) that rises in the guarded arm:
  then the guard's facing test is wrong, not the report's.
- Line 2b failing on `closed` for a reason in my 2b code (component handling) rather than in the slice.

## What I did not re-check
- Fixtures only; no replicates; no blade. Folded after = 4 is one replicate per solve: unconfirmed.
- The facing rise on the torus and the overlap of facing with X2.
- Why line 2b fails on `closed`; whether the slice's X follows held lines (the slice note says it was not measured).
- Sweep cap: all solves hit 50; more sweeps might lower folds further or not.
