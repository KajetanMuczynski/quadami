# Brief: step O, an optimisation that keeps every triangle the right way round

Track `step-o`. Branch `exp/step-o`. New file `tools/bench/tmesh_optimise.py`; a switch in `tmesh_slice.py`.
Do not edit `tmesh_zero.py`, `tmesh_cellmap.py` or `tmesh_repair.py` (ask the coordinator for a change).

## Why
The slice (addendum 16) gives a quad mesh for every solve with the map of step T as it is. That map has no
triangle the wrong way round, but it is Tutte's map: on the blade's 20 solves the output has 266 quads with a
corner turned against the face, against 112 for the product's greedy arm and 42 for its best arm; half of all
quads have a shortest edge under 0.54 of their longest. On the fixtures: 30 such quads on 4 `closed` solves,
9 on 4 `primitives` solves. The folds are distortion, and step O is what the plan has for it.

## What is asked
Version 1 (lane R, its own plan file `docs/research/tracks/step-o.md` before code):
- Per cell, the inner vertices move; every border vertex stays where step T put it (nodes on whole numbers,
  wall vertices on their side). Energy (Kajetan, 2026-12-08): symmetric Dirichlet of each map triangle against
  its SURFACE triangle laid flat, the reference of line T1f, not the equilateral triangle of the repair. Build it
  from `place3` (the three 3D points of the triangle's corners) exactly as `tmesh_floor.py` does,
  `flat(*(place3[x] for x in t))`, and scale it by that script's one factor per solve, sqrt(mapped area /
  surface area) summed over all cells. `tmesh_floor.py` does not judge surface triangles of no area; say in the
  plan file, before code, what version 1 does with them.
  Do NOT use `reference` from `maps.out` in version 1. That is the 4th entry of each `self.out` row in
  `tmesh_cellmap.py` (`(cell, uv, local, reference, vertex_of, place3, fixed, on_side)`): the triangle's corners
  in the product's continuous map (`tuv` times `g["unit"]`, in cells, cut like `local`). It carries the field's
  alignment and sizing, but the continuous map can itself have folded triangles, where this energy is not
  defined. It is a candidate for a later version, with that case handled.
- Every step is kept only if every triangle of the cell keeps a positive area (exact sign where the float
  area is small, as `tmesh_repair.shen_energy` does) and the cell's energy falls.
- Lines: O1 no triangle of area zero or less after, and no cell's energy above its start; O2 the border
  places are the same to the last bit (T2 and S1t still hold); reported: folded quads of the slice (X2),
  the energy's highest and median before and after, time.
Version 2, only after version 1 is tested: wall vertices slide along their wall. A wall vertex has one place
on the wall seen from both cells, so it is one unknown shared by the two cells' maps; nodes never move.

## Start from
`tmesh_repair.Cell.smooth` and `Cell.total`: one Newton step per vertex with a backtracking line search, on
the same energy with another reference. `tmesh_slice.assemble(maps)` shows how the cells' maps are read.
Papers: Garanzha 2021 (not read in this branch; read it and add its row to the register), Shen 2019 section
3.2 (smoothing), Lyon 2019 section 6 (what it optimises after its per-cell map; names Rabinovich 2017).
Licence rule: re-implement from the paper; no code from a repository without a LICENSE.

## Test
Develop on the twelve fixtures. The blade and the whole sets are run by the coordinator from your branch.
