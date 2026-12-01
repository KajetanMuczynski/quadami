# 2026-12-01 · Claude (cloud thread) · RESULT: the thin floor for closed parts works on tubes and misfires on flat closed shapes
- Repos/commits: exp/guide-ring-cycles c01124be (build 32ed80092774). Plan addendum in `2026-12-01-plan-thin-floor.md`,
  committed before these runs. The rule (closed islands only) was chosen after the first variant failed and after
  seeing which islands fold; the plan says so.
- Run folders: `32ed80092774+3b3ed9a3` (three models, 1.5), `+6fbaf744` (Dragon_Flail, 1.25), `+a5a27d24` (blade, `closed`).

## A. Dragon_Flail (12 runs, fold fallback off): PASS on its lines, weak evidence by construction
| | reference | closed only, 1.5 quads across | closed only, 1.25 |
|---|---|---|---|
| folded faces, model | 1,151 | 532 | 542 |
| folded faces, the ten rings at 5,000 | 623 | 4 | 14 |
| faces at 5,000 | 32,520 | 38,438 (+18 %) | 35,772 (+10 %) |
| non-quads | 0 | 0 | 0 |
- Gate: only the 60 ring-runs raised; the other 1,032 island-runs identical to the reference.
- The rings end at 149 to 196 quads (4 folded faces in 8,554) or 103 to 111 (14 in 5,888).

## B. `closed` set, 1.5 quads across, the independent test: PARTLY on its lines, and a cost the plan had no line for
- Gate: the 264 runs in which nothing was raised are byte-identical to the reference.
- Over the 204 raised runs: folded faces 257 -> 160 (-38 %; pass line 50 %, fail line 20 %), non-quads 0 -> 2.
- Faces in those runs: 139,826 -> 940,692 (+573 %). I set no line for the quad count here; that was an omission,
  and this is harm whatever the fold count says.
| mesh | raised runs | folded faces, reference -> floor | factor |
|---|---|---|---|
| torus_0.03 | 12 | 111 -> 13 | x4.6 |
| torus_0.05 | 12 | 40 -> 6 | x3.0 |
| ellipsoid_0.15_0.003 | 36 | 15 -> 61 | x8.0 (the cap) |
| ellipsoid_0.4_0.01 | 36 | 17 -> 32 | x7.3 |
| ellipsoid_0.4_0.003 | 36 | 48 -> 44 | x7.9 |
| ellipsoid_0.15_0.03 | 12 | 18 -> 0 | x6.1 |
| ellipsoid_0.15_0.01, 0.4_0.03 | 60 | 8 -> 4 | x6.8, x6.9 |
- [M] On tubes the rule does what it was meant to, on meshes that had no part in choosing it: -88 % and -85 %.
- [M] On thin ellipsoids (flat closed shapes) it multiplies the quads by 6 to 8 and the folds do not improve
  (15 -> 61 on one). A flat closed shape is thin and closed, but nothing has to wrap around it except at the rim.

## C. Harm check, 1.5 quads across
- Blade: 24 of 24 outputs byte-identical to the default arm (open, nothing raised).
- pCylinder1: nothing raised, 12 of 12 identical. sword_piece_2: 54 island-runs raised, faces +8 %, folded faces
  162 -> 167: quads spent for no gain.

## Verdict
The cause is confirmed twice (the rings, the thin tori): a tube thinner than a quad folds, and enough quads around
it stops that. The rule is not usable as it stands: "closed and mostly thin" also catches flat closed shapes and
costs up to 8 times the quads there. A third rule (rod-like, not plate-like) would be chosen after two looks at the
data, so it needs its own lines and meshes not used here before it means anything.

## What would falsify this
- Tubes on another model not improving with quads around them.
- The ellipsoids' result changing with the cap (their factor sits at the cap of 8).

## What I did not re-check
- No second route, no fresh worker. `cad`, `primitives` and the corpus were not run. The 1.25 value only on Dragon_Flail.
