# Track quad-relax-guard: squaring the quads on the surface, a move that folds a quad refused

Asked by Kajetan on 2026-12-08 (unparked 12-08: "use everything we know of to help us implement, and focus on
reliability"). Worker branch `exp/quad-relax-guard`, cut from `exp/guide-ring-cycles` at `2f38d46`. Lane: a new
step built on the twelve fixtures (README rule 1: lines set before the code; the coordinator runs the sets).
Independent of step O: it runs after X, on the extractor's quad mesh, whatever map X was given.

Idea, and where it comes from: `docs/research/CODE.md` row 7b (metriko `patching.h`, MPL-2.0, commit `7932da98`):
move each quad towards a square, put the vertices back on the surface, refuse a move that turns a convex quad
non-convex. Its effect there: folded quads 438 -> 151 on 23 `closed` runs (exp/metriko-baseline, lane P,
**unconfirmed**). No metriko code is read for this track or copied; the paper CODE.md names for the squares
(Bouaziz et al., "Shape-Up", SGP 2012) is **not held** in this project and was not opened: what follows is
written from the row's one-line description and my own derivation, not from the paper. Directional (MPL-2.0)
has no step like this that I know of; nothing is taken from it.

## What the step does (version 1)
Input: the slice's triangle mesh (points, triangles, the walls of step Z with their `held` flag) and the
extractor's quad mesh (V, Q). Output: V moved; Q, every index and every face, unchanged.
1. **Held vertices.** The held set H of segments: every held wall of step Z, plus every border edge of the
   triangle mesh. A quad vertex is *held* when its distance to the nearest segment of H is at most
   `1e-9 x` the triangle mesh's bounding-box diagonal. Held vertices never move (to the last bit).
2. **Regions.** Triangles joined across every edge that is not in H. A free quad vertex has a host triangle
   (its nearest triangle at the start); it only ever moves to points of triangles of its host's region, found
   by a walk across edges not in H. So no vertex crosses a marked line or the border.
3. **Squares.** For a quad with corners p0..p3 (in face order): N = its area vector (sum of p_i x p_(i+1)),
   a frame (e1, e2) of the plane normal to N, the corners in that plane as complex numbers z_i about their
   mean, the unit square w = (-1-i, 1-i, 1+i, -1+i)/2 in the same turning sense; c = sum(conj(w_i) z_i) /
   sum|w_i|^2 (best rotation and scale); corner target t_i = mean + Re(c w_i) e1 + Im(c w_i) e2. A quad's
   energy is sum |p_i - t_i|^2.
4. **Sweeps.** Gauss-Seidel in vertex index order, free vertices only. Proposal: the mean of the vertex's
   targets over its quads, minus its place. Candidate: the place plus the proposal times s, for s = 1, 1/2,
   1/4, 1/8 in turn, projected onto the host's region (greedy walk: closest point on the triangle; move to
   the neighbour across a non-H edge while that brings the point closer). The first candidate that passes
   the guard (5) is taken, with its host; if none passes, the vertex stays.
5. **Guard** (own code, not `metrics.py`), on every quad of the vertex. A quad is *bad* if it is degenerate
   (a repeated vertex, or area at most `1e-12 x` its longest squared edge, as `metrics.folded_mask`),
   folded (some corner with (p_next - p) x (p_prev - p) . N <= 0), or facing against the surface (N . n < 0,
   n the sum of the unit normals of the host triangles of its free vertices, of all four if none is free).
   A candidate passes if no quad of the vertex that was not bad becomes bad, and the sum of the energies of
   the vertex's quads does not rise.
6. **Stop.** At most 50 sweeps; earlier after a sweep in which no vertex moved by more than `1e-7 x` the mean
   quad edge length at the start.
Deterministic by construction: one thread, fixed order, no iteration over sets or dicts by hash.

## Arms
- **guarded**: as above. The arm that counts.
- **unguarded** (control, reported only): the same with step 5's guard off (bad quads and a rising energy
  allowed, still s = 1 only and the same projection). It shows what the guard holds back.

## Lines (written before any code)
- **quad-relax-guard-1 (hard): no new folds.** By `metrics.folded_mask` (second code), on the guarded arm:
  no quad that is not folded before is folded or degenerate after; folded quads after <= before. Per solve.
- **quad-relax-guard-2 (hard): lines and border held.** Q identical; every held vertex's place equal to the
  last bit; and the classification is checked by a second route, *cover*: the length of quad edges with both
  ends held and their midpoint within the step-1 distance of H, against the total length of H; they agree
  within `1e-6` relative, before and after. A held wall the extractor did not follow shows here as a miss.
- **quad-relax-guard-3 (hard): on the surface.** Every quad vertex within `1e-9 x` the bounding-box diagonal
  of the triangle mesh, by `igl.point_mesh_squared_distance` (not the step's own projection).
- **quad-relax-guard-4 (hard): deterministic.** Two runs of the fixtures with different `PYTHONHASHSEED`
  write the same OBJ bytes.
- **quad-relax-guard-5 (reported).** Per solve and summed: folded quads before / after (X2, as the slice);
  quads facing against the surface before / after, by a second code (`igl` nearest point, the normal of
  that input triangle); the smallest corner's scaled Jacobian per quad, median and 5th percentile; shortest
  over longest edge per quad, median; sweeps, vertices held, time. Both arms.
- Solves where X fails (X1) are reported as such and not relaxed.

Expected, stated now: folds go down but not to zero (folded quads whose fix needs a held vertex to move stay;
the guard lets a bad quad stay bad); the unguarded arm adds folds on the thin ellipsoids. Version 2, only after
this is tested: held vertices slide along their line (one unknown on the segment), nodes never move.

## How to run
    python3 tools/bench/tmesh_relax.py run RUN_DIR SET OUT.jsonl --qex PATH/qex_map [--arm unguarded] [--keep DIR]
    python3 tools/bench/tmesh_relax.py summary OUT.jsonl

## After the first run (2026-12-08, added after results; lines 1 to 5 above unchanged)
- **Line 2's cover is a defective line, kept as written and reported as failed.** On a curved held line the
  quad edges are chords of the triangle polyline, so their midpoints are off H by the sagitta (prim_cone_open:
  54 of 54 border quad edges have both ends held, 31 midpoints off H, sagitta up to 0.048 of the edge, chords
  0.998 of H's length; `/tmp` probe, numbers from `tmesh_relax.py` functions). It fails on every curved line.
- **quad-relax-guard-2b (added after results, reported, not a pass line).** The same idea measured along H:
  for each quad edge with both ends held, the length along H between its ends (shortest path in H's graph),
  summed, against H's length within 1e-6. `inf` when the two ends are on pieces of H that do not meet.
- Fix rounds used (code defects, both before the run reported in the note): 1, the pure-Python port of the
  squares divided by 1 instead of sum |w|^2 = 2 (found because its quality numbers differed from the first
  numpy version; after the fix they agree, 170 vs 171 moves refused on prim_cone_open); 2, a solve with no
  held line crashed the held test (empty H). No fix round left.
