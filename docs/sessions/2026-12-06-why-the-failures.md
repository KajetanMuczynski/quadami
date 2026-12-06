# 2026-12-06: why each present failure fails, with the test that shows it

Experiment branch `exp/guide-ring-cycles`, no PR. Asked (Kajetan, 16:41), before any rule is restated: "I want to
specifically know why the current things are failing, prove it to me". State of the code: `ab660625` (addendum
10's R1 to R5). Probes: `tools/bench/review/2026-12-06-failures/`. Each cause is shown by switching it: the same
solve run with the suspected cause changed and nothing else. Labels: [M] measured, [I] inferred.

| Failure | Cause | Test | Result |
|---|---|---|---|
| `closed`, `ellipsoid_0.4_0.01/quality-t500/u2`: two held walls lost (held none this morning) | The kept side. The wall (T-mesh edge 91, number 0) lies between two zero strips. It stays exactly when the two strips send the triangles next to it to different cells. R2 gave the first strip a claim at its other end, which turned its kept side along the whole strip | `why_held.py`: each strip's kept side at its two ends forced to all four combinations, eight runs | [M] lost in the 4 runs where both strips send their triangles to cell 12, kept in the 4 others. As the rule stands: side d claims the lower end, side a nothing |
| Blade, `quality-t2770/u4`: the one held wall still lost (T-mesh edge 778) | The same: R2 gives the half unit to side a, and then the triangles next to the wall go to the cell behind it (188) | `why_held.py`, four forced runs | [M] lost when side a is kept at that end, kept when side d is; with side d kept, no held wall is lost in the whole solve |
| `closed`, `ellipsoid_0.4_0.03/quality-t500/u4`: 11 map triangles of area zero or less | Double precision. The system is sound; its solution has triangles too thin for doubles | `why_map.py`: the same cell's system (665 triangles, 294 inner vertices, border places as the exact numbers the doubles are) solved in rational arithmetic | [M] exact: 0 triangles of area zero or less, smallest area 7.9e-21 cells; doubles: 11, smallest -1.4e-18. No two border vertices share a place |
| `closed`, `torus_0.1/quality-t150/u3`: Z2 fails (4 stretches) | The reading's choice of turn, not step Z's result. Both cells are 3 x 27 with four nodes and read the same after a half turn; the reading takes the first turn that fits | `why_z2.py`: Z2 on every combination of turns that keep the corners on nodes; the reviewer's reader and grid map check on the same solve | [M] Z2 holds for 2 of the 4 combinations (one cell turned by half a turn); the reviewer's reader HOLDS; the grid map check HOLDS |
| `closed`, `ellipsoid_0.4_0.003/fast-t150/u4`: stuck, "ends cannot be read" | The walls of the strip's lower end (T-mesh edge 99, number 0) lie in two separate runs of zero walls on its border, and R1's second round asks for one | `why_stuck.py`: the strip's border at the stop | [M] 4 zero runs, edge 99 in two of them, 21 strips handled before it. Why the end is in two pieces: not established |
| `closed`, `ellipsoid_0.15_0.003/quality-t150/u2`: stuck, "no room for a switch" | The kept side must change exactly at height 5 (side a held in units 0 to 4, side d in units 4 to 9), and side d has no vertex pinned at 5; addendum 9's rule for a switch at a whole height needs one on both sides | `why_stuck.py` | [M] pinned heights: side a 0, 2, 4, 5, 10; side d 0, 2, 4, 8, 9, 10 |

## Two things I had told Kajetan that these tests correct
- "No kept-side rule can keep the blade's last wall" (15:40, marked as inferred): **disproved**. Keeping the other
  side keeps it and loses nothing else. My argument took for granted that the second end piece needs its own side;
  it does not, the same cell lies behind both pieces. His choice of option 1 (count it and go on) rested on that
  claim and is not needed for this wall.
- "A wrong result, caught" for the torus (16:35): **wrong**. The result is right for one of the two readings of a
  symmetric cell; addendum 8 defines Z2 as "there must be one assignment", and the code tests only the first.

## What the tests say about the rule
In all twelve forced runs the wall's fate follows one condition: it stays exactly when the cells on its two sides
differ after the handovers. R2's claim (the side at whose end the piece's plain end sits) agrees with that in the
blade's 16 kept cases and contradicts it in the 17th and in the `closed` regression.

## What would falsify this
- A forced run in which the wall is lost although the two receiving cells differ, or kept although they are one.
- The exact solve run on another machine giving a triangle of area zero or less.
- A fourth reading of the torus: a combination of turns under which Z2 holds but the reviewer's reader fails.

## What I did not re-check
- The other 9 held walls that were lost on `closed` before R2, and whether the condition explains each.
- Why the lower end of the stuck strip is in two runs.
- Z3 on the torus solve.
