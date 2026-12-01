# 2026-12-01 · Claude (cloud thread) · PLAN: part B, the T-mesh (motorcycle graph) of the map before rounding
- Written and committed before any code for it. Source: Quantized Global Parametrization (2015), sections 5.1, 5.3,
  9.1, 9.2 and appendix A, read from the PDF (`2026-12-01-qgp-read-and-noise.md`).
- Asked (Kajetan): develop part B without running in circles; ratcheting is strictly forbidden.

## Checked before planning (existing dumps, no new run) [M]
- The blade is a CLOSED mesh: 0 border edges at 692 and 2,770. I wrote twice today that it is open; that was wrong.
- On the three models the open borders are held on a map line along 98 to 100 % of their length (whole border held
  in 83 of 102, 89 of 99, 22 of 25 and 12 of 14 island solves; lowest island 64 %). So the paper's treatment of
  borders as marked lines applies almost everywhere; the stretches not held are the case the paper leaves open and
  are counted, not hidden (below).

## What is built (measurement only: the run's output must not change)
`--experiment tmesh=1`, per island, on the map before rounding:
1. Contract: no bad face, every cone wound as the field asks. An island that does not meet it is not traced and is
   counted as "contract not met".
2. Marked lines and borders that are held on a map line become edges first; a held line with no cone on it gets a
   start point at each end. An island with no cone and no held line gets one start point.
3. From every start point, one path per map direction it has (a valence-k cone: k), following the map's isolines
   through the triangles and across seams, all advancing together by map distance; a path ends where it meets an
   existing edge or path (a T-junction), a cone, or another start point.
4. Cells are assembled; each T-mesh edge gets its length in the continuous map (the ideal length of part C).
Records per island: nodes, edges, cells, T-junctions, the checks below, time.

## Lines, fixed now
- B1 Every cell has exactly four corners in the map (any number of T-junctions on its sides).
- B2 Nodes - edges + cells equals the island's Euler characteristic.
- B3 In every cell the two pairs of opposite sides have equal summed lengths in the continuous map, to within
  1e-6 of the cell's longest side (the paper's equation 4 holds exactly for the continuous map).
- B4 Every held marked or border edge lies on a T-mesh edge.
- B5 Outputs byte-identical to the same arm without the switch.
- Reported with no line: edges per start point (the paper says the size is linear), islands with the contract not
  met, border length not held, time.

## Sets and arms
- Blade, plain + 5 replicates, fold fallback off, with the part A substitutes that gave 21 of 24 clean maps
  (`cover_lattice=cones`, `continuous_stiffen=10`, `split_bend_faces=1`, `untangle_patience=60`,
  `untangle_iterations=300`) plus `continuous_retarget=1` so the traced map is the repaired one.
- `closed` and `primitives`, default settings plus `continuous_retarget=1`, plain + 5 replicates.
- The three models are NOT in the pass line (their maps mostly do not meet the contract); they are run once at the
  end and reported.

## Verdict
- PASS: B1 to B5 hold for every island that meets the contract, in every run of the three sets.
- FAIL: any island that meets the contract and breaks B1, B2, B3 or B4, or any output that changes.
- No middle verdict.

## Rules against ratcheting, for this part
1. The lines above are not changed after a result is seen. If a line proves ill-posed, that is written down as a
   plan error, the affected runs are void, and a corrected line needs a dated addendum with the reason before any
   new run.
2. A failing line is first checked for a bug, meaning code that does not do what the paper says. At most two
   fix-and-rerun rounds per failing line. A third failure is reported as a wall, with the failing islands listed.
3. No new switch, variant or tolerance is introduced to make a line pass. No mesh is dropped from a set. Islands
   not traced are counted in every table.
4. Every run is reported once, with its verdict, including the failed ones.
5. If more than a quarter of the blade's runs do not meet the contract, part B cannot be judged on the blade; that
   is reported as such and not worked around.

## What part B does not show
That quantization helps. It only makes the structure parts C and D need.
