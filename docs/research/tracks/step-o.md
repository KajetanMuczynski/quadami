# Track step-o: plan of version 1 (written before code, 2026-12-08)

Brief: `docs/research/briefs/step-o.md`. Branch `exp/step-o`, cut from `exp/guide-ring-cycles` at `da45b7b4`.
Lane R. This file is the rule; nothing in it changes after the first result on the fixtures. Code goes into a new
`tools/bench/tmesh_optimise.py` and a switch `--optimise` in `tools/bench/tmesh_slice.py`. Not touched:
`tmesh_zero.py`, `tmesh_cellmap.py`, `tmesh_repair.py` (only imported).

## Prior art (register rule 2), and what was opened today
All PDFs from the project files, as text with `pdftotext -layout`; no figure viewed.

| Source | Opened | Taken for version 1 |
|---|---|---|
| Garanzha et al. 2021 (`papers/Garanzha2021-FoldoverFree50Lines.pdf`, the arXiv text 2102.03069) | Sections 1, 2.1 to 2.3 and 3.3 read; section 4.1 and the appendices by keyword search only ("definite", "Newton", "L-BFGS") | Ideas only: (a) a Newton method needs a positive definite stand-in for the Hessian, built per triangle (they drop terms; we clamp eigenvalues); (b) their regularised energy (chi with epsilon) lets a run start from a folded map. Version 1 starts from a map with no fold, so (b) is not needed; it is what a later version that starts from `reference` would need. Their energy is not used: Kajetan fixed symmetric Dirichlet. Its code (ssloy/invertible-maps) is AGPL: not opened. |
| Shen et al. 2019, section 3.2 "Local smoothing" | Re-read as text | One vertex at a time is "more robust to low quality elements" than a global method. Recorded as the risk of the arm below, see "What would falsify this". |
| Lyon et al. 2019, section 6.2 and section 7 "Runtimes" | Read as text | After the per-cell Tutte map they run a Newton solver that keeps local injectivity, seamlessness and the integers, minimising the difference to the input map. That is our version 2 and later (`reference`), not version 1. Rabinovich 2017 and Shtengel 2017 are named there; neither is held, neither is used. |
| Bommes et al. 2013 (IGM), section 3.1 | Keyword search ("orient", "flip", "constraint") and the hits read | Their consistent-orientation constraints are a convex inner set per triangle, for a mixed-integer solve. Not used: version 1 keeps orientation with the exact check on every step instead. |
| metriko `include/metriko/tutte/tutte_slim.h` (github.com/komietty/metriko at `7932da98`, MPL-2.0; cloned to `/tmp/ext`, outside the repo) | Whole file read | Ideas only, no code copied: (a) the energy per triangle as reference area times abs(J)^2 (1 + 1/det(J)^2), the area-weighted form used below; (b) a step length first bounded by the largest step that flips no triangle, then shortened (libigl's `flip_avoiding_line_search`, after Smith and Schaefer 2015, which is not held: the bound below is derived here, see "Step"); (c) stop after two short steps in a row, since one short step is the barrier, not convergence; (d) for version 2: the copies of a wall vertex move together under the quarter turn and whole shift between the two cells, exactly the "one unknown shared by two cells" of the brief. Not taken: SLIM's local-global proxy (Rabinovich 2017 not held), its proximal term, its free nodes (ours stay on whole numbers). |
| Our own `src/AutoRemesher/untangler.cpp` (master, TODO 3.8: Garanzha 2021 in C++) | Head of the file and the projection read | The same idea as (a) above, done in closed form there (Smith et al. 2019, analytic eigensystems). Version 1 is Python and uses a numeric 4 x 4 eigen-decomposition per triangle instead. |

## Version 1, the rule
1. **Unknowns.** Per cell of `maps.out`, the classes not in `fixed`. Every class in `fixed` (nodes, wall vertices,
   P4 midpoints on a side) keeps its stored doubles. Cells are independent.
2. **Reference.** For each map triangle t of a cell, its surface triangle laid flat, `flat(*(place3[x] for x in t))`
   from `tmesh_floor.py`, times one scale per cell (Kajetan, 2026-12-08, after the count below and before any code):
   sqrt(the cell's map area / the cell's surface area), both summed over the cell's triangles of `maps.out` after
   step T, the surface area over the triangles in the energy (rule 3). Every cell then has q = 1: its reference area
   equals its map area. Line T1f keeps the one scale per solve of `tmesh_floor.py`; that is a measurement and is
   not changed. Why: a cell's map area is fixed by its border, so with one scale per solve a cell drawn q times too
   big keeps q whatever O does; the |J^-1|^2 half of the energy (against squashing) then weighs about 1/q^2 of the
   |J|^2 half, and the energy's values mostly measure q. On the twelve fixtures (`tools/bench/tmesh_cellscale.py`,
   commit `1a7ffb0`, [M]): in `closed` 42 % of cells are more than 2x from their solve's ratio and 23 % more than 4x
   (largest 75x); in `primitives` 16 % and 3 %.
3. **Triangles out of the energy** (the brief's question). A triangle whose surface area (of its flat triangle,
   before scaling) is under 1e-12 of the solve's mean surface triangle area, or for which `flat` returns None,
   takes no part in the energy; it is still checked for orientation like every other triangle. This is the
   written rule P6 of the plan file (`2026-12-02-plan-part-d-realization.md`), kept as it was. It includes every
   triangle `tmesh_floor.py` calls "of no area". Counted and reported.
4. **Energy of a cell.** E_cell = sum over its triangles in the energy of A_t * D_t, with A_t the area of the
   scaled reference and D_t = abs(J)^2 + abs(J^-1)^2 = abs(J)^2 (1 + 1/det(J)^2) the symmetric Dirichlet energy of
   the map from the reference to the map triangle (`tmesh_repair.energy`). Area weighting is the integral of the
   energy over the surface (as in metriko and Garanzha 2021); without it the many tiny triangles near a thin
   repair would weigh as much as the large ones.
5. **Step.** One round per cell: gradient and Hessian of E_cell in the inner places; each triangle's 4 x 4 Hessian
   in J is made positive semi-definite by clamping its negative eigenvalues to zero, then mapped to the places;
   1e-8 times the largest diagonal entry is added to the diagonal (a place can lie only in triangles out of the
   energy); the sparse system gives a direction d. Step length: each triangle's area along x + s d is a quadratic
   in s; s_max is the smallest positive root over the cell's triangles (infinite if none). Start at
   s = min(1, 0.9 s_max), halve up to 20 times (P6) until the step is kept.
6. **Kept only if** (the brief): every triangle of the cell has a positive area, taken exactly from the stored
   doubles with `fractions.Fraction` where the float area is under 1e-9 cells (`tmesh_repair.SMALL`, the same test
   as `tmesh_repair.shen_energy`), and E_cell is below its value before the step. If no length is kept, the cell
   stops.
7. **Stop.** A cell stops after 300 rounds (P6), when no step length is kept, or after two rounds in a row whose
   relative fall of E_cell is under 1e-6. A cell whose E_cell at start is not finite (a triangle positive exactly but
   not in doubles) is left as step T placed it, and counted.
8. **Order and determinism.** Cells in the order of `maps.out`, classes sorted, no set or dict iteration in a result
   path that is not sorted, so that a run gives the same bits twice.

The written plan's P6 named Garanzha 2021's energy against the field's frame. Kajetan's answer of 2026-12-08 (in the
brief) replaced the energy before any result; the rest of P6 (positivity by the exact predicate, halving up to 20
times, 300 rounds, the 1e-12 rule) is kept as written.

## Arms and sets
- Arms: `none` (the slice as it is, `b4ae2db3` numbers) and `newton` (this rule). One arm of O only: a per-vertex arm
  (Shen's choice, `Cell.smooth` with this reference) is the named next arm if `newton` stalls, not run now.
- Development: the twelve fixtures. Test: the blade, `primitives`, `closed`, once each, at a frozen commit, run by
  the coordinator (`tmesh_slice.py run ... --optimise newton`).

## Lines
- **O1** (must hold on every solve of every set): after O no map triangle has area zero or less, taken as in line T1
  (exactly where it is under 1e-9 cells), and no cell's E_cell is above its start. Checked by a pass separate from
  the optimiser's own test, recomputing both from `maps.out` after O.
- **O2** (must hold on every solve): every class in `fixed` has the same two doubles after O as before, bit for bit;
  S1t of the slice holds after O on every solve where it held without O.
- **Reported, no pass mark:** X1 as without O; X2, folded quads per set, `none` against `newton`; per-triangle D_t
  over the triangles in the energy, highest and median, before and after; triangles out of the energy; cells
  stopped by each of the three stops; time of O per set (one core).
- The stop line of the project (line F on the blade, pass at 20 or fewer folded faces, fail at 42 or more) needs O
  and the cleanup; version 1's X2 is not line F and is not reported as such.

## Version 2 (only after version 1 is tested)
Wall vertices slide along their wall, one unknown shared by the two cells (metriko's idea (d) above); nodes stay.
Not designed further here.

## What would falsify this plan's premise
- If X2 does not fall on the fixtures' `closed` and `primitives` solves, the folds are not caused by the inner
  places of the cells (inferred cause today: Tutte's distortion), and version 1 is reported as failed.
- If many cells stop by "no step kept" in their first rounds, the global step does not cope with the thin
  triangles of the repair (Shen's warning); the per-vertex arm is then the next arm, by a new plan.

## For Kajetan to weigh (not changed here)
- (Settled 2026-12-08: one scale per cell, rule 2.)
- The border is fixed in version 1, so folds caused by where step T put the wall vertices (P3) cannot move.
- Speed: Python, one sparse solve per cell and round; the time is reported. Kajetan: it will be ported to C++.

## Attribution of the fixtures' folded quads (rule written 2026-12-08 before it is run; a read-only check)
Asked by Kajetan: are the folds made by step O? Script `tools/bench/tmesh_foldcause.py`, on the twelve fixtures,
arms `none` and `newton` from the same maps.
1. **A quad's identity** across the two arms: its cell and the whole-number points of its four corners in that cell's
   map (the cells and points are the same in both arms; only places differ). Corners matched as in
   `tmesh_foldplace.py`.
2. **Folded**, two routes: `metrics.folded_faces`'s mask, and our own test written apart from `metrics.py`: a quad is
   folded if at some corner the cross product of its two edges points against the quad's area vector (sum of the
   corners' cross products), or has length zero. The two routes are reported side by side; a disagreement is listed.
3. **Made by O**: folded with `newton` and not with `none`. **Removed by O**: the other way. **Not O**: folded in both.
4. For each quad folded **without O**, the first of these that holds names the step:
   a. **map (T)**: a map triangle that overlaps the quad's unit square (by bounding box in the cell's map) has area
      zero or less. Expected none (T1 holds).
   b. **surface**: the surface under the quad turns more than a quarter turn: some surface triangle that overlaps the
      square has a normal at more than 90 degrees from the quad's area vector. Then no map can place the four corners
      without a fold, whatever its distortion; the cause is the quad's size against the surface (the numbers), not O.
   c. **placement**: otherwise. The surface under the quad turns less than a quarter turn, yet the corners fold; this
      is what a better map (O or a later version) could change.
   And for every folded quad: does a corner sit at a node, on a wall, or only inside (as `tmesh_foldplace.py`).

## What blocks the 4 folds the guarded relaxation leaves (rule written 2026-12-08 before it is run; read-only)
Script `tools/bench/tmesh_foldblock.py`, fixtures, without O, the relaxation of `exp/quad-relax-guard` at `e4ff8ea4`
imported from a checkout of that branch (`--relax-dir`), on the same V, Q, surface and held set as its `solve_one`.
For each quad folded after the guarded relaxation, four probes, each from the extractor's places:
- **P1 sweeps**: the guarded relaxation with 1000 sweeps instead of 50. Unfolded -> "the sweep cap".
- **P2 held**: the guarded relaxation with the held corners of the folded quads (and only those) set free. This
  breaks marked lines, so it is an upper bound: unfolded -> "a held vertex blocks it" (a line node could at best
  slide; a line corner may not move at all; the probe does not separate them, the node kind is reported).
- **P3 cone**: is a corner of the quad a cone (as `tmesh_foldoptions.py`)? Reported, no probe.
- **P4 size**: the quad after P1 split into 2 x 2 (edge midpoints and the mean of the corners, each put on the surface
  at its nearest point); none of the four parts folded -> "a smaller size here unfolds it" (an emulation, not a
  re-run of the numbers).
A quad's blocker is listed by every probe that unfolds it; none -> "unexplained".
