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

## Later the same day: the two open points, and for each failure whether it is in the papers and whether it can be fixed
Asked (Kajetan, 16:48): establish the two things left open; "prove to me, why the current failures are not
fixable / not fixed / were not in the papers". Paper statements are from the texts read today (Lyon 2019 section
6.1 and A.3, Campen 2015 sections 9 and 10) unless a line says otherwise. A trial below is a change put on one
object in memory (`trial_fixes.py`), not a rule, and nothing in `tmesh_zero.py` was changed.

### Open point 1: why the stuck strip's end is in two pieces [M]
`ellipsoid_0.4_0.003/fast-t150/u4`, strip of cell 54 (0 x 4). Before it is handled, two other zero strips hand
their triangles to it (cells 34 and 35; cell 54 is the cell across their side that is not kept). Cell 35 has
cell 54's end edge (T-mesh edge 99) on its own long side. After the two handovers five walls have cell 54 on both
sides: edges 52, 98 (twice) and 99 with number 0, and edge 96 with number 1. Edge 99 has one mesh edge; the
strip's border walk passes it twice, so it lies in two runs, and the rule asks for one. The region is still a disc
(Euler characteristic 1, one border loop).

### Open point 2: the 9 held walls `closed` lost before rule R2 [M]
They were in 4 solves (1, 2, 3, 3). With the present kept-side rule none of the 4 loses a wall; the only solve that
loses any now is the regression. So for all 9 the kept side was the cause. Not done: forcing each of them both
ways, as was done for the two present cases.

### Per failure
| Failure | In the papers? | Fixable? | Why not fixed |
|---|---|---|---|
| Held walls of number 0 lost (blade 1, `closed` 2) | No. [R] Lyon 2019, operator 1, embeds a zero arc "onto a single point": a marked piece of number 0 is given up there. Campen 2015, 9.1, only keeps a cone off a marked edge. That such a piece's mesh edges stay on a cell border is our own demand (Z1's held clause) | Yes, for every case seen. [M] Forced runs keep both present ones; the present rule keeps the 9 earlier ones | The rule that decides the side tests the wrong thing; the restated one is not written or run |
| Map triangles of area zero or less in one cell | Yes, as a known limit. Shen 2019 (read 2026-12-03, not re-read today): a Tutte map in doubles has flipped triangles on 80 of 2,718 models, and its repair has no guarantee in floating point. Lyon 2019's guarantee is the exact-arithmetic one | In exact arithmetic it is already right ([M] 0 bad triangles). In doubles no published method guarantees it; it can be made rarer | R8 (no chains of thin triangles) and R9 (floor, repair) are the next rules and are not built |
| Z2 fails on the torus | Not applicable: the check is ours | Yes. [M] 2 of 4 combinations of turns pass | The check tests the first reading only, though its definition asks for one that exists; not changed yet |
| Stuck: no room for a switch | Yes. [R] Lyon 2019, operator 2: where no node is at the matching place, one is made by splitting the arc. Requiring a pinned vertex on both sides was addendum 9's own restriction | Yes. [M] Trial `switch`: with one pin made there the solve is not stuck; Z2 holds, 0 triangles not positive, 238 quads as the quantizer's, the reviewer's reader HOLDS. One held wall is lost (both sides held in one unit) | Addendum 9's rule was never restated |
| Stuck: end in two pieces | The state does not occur there. [R] Lyon 2019 collapses a zero cell only after its zero arcs, and moves arcs, not triangles; a zero cell never takes another zero cell's triangles. Our order (zero cells first, handed into each other, addendum 7) makes it | Not shown. [M] Trial `inner` (remove a wall that has one cell on both sides) took away the end wall of another strip, which is then stuck earlier: a strip that closes on itself has itself on both sides of its end by right | No rule is known yet. [I] Lyon's order would avoid the state; not tested |

## What I did not re-check (added)
- Lyon 2019 section 6.2 (how the per-cell map is solved there) was not re-read today.
- Whether Lyon's order of operations removes the last failure.
