# 2026-12-06: addendum 10, the two measurements and the first run of the kept-side rule

Experiment branch `exp/guide-ring-cycles`, no PR. Asked (Kajetan): test the kept-side rule "before anything
happens"; test the border places and the floor beforehand. Plan: addendum 10 and its one change in
`2026-12-02-plan-part-d-realization.md`. Labels: [M] measured, [C] second route, [I] inferred.

## Measurement (a), for rule R7: places on a wall against the grid [M]
`tools/bench/tmesh_floor.py`, split arm, the 498 solves that have a map, no rule of the addendum coded.
| Set | Stretches between two nodes | Tightest stretch, cells per mesh edge | Room against a grid of 2^-20 | Stretches R7 would be stuck on |
|---|---|---|---|---|
| Blade | 20,562 | 0.037 | 38,800 times | 0 |
| `primitives` | 58,830 | 0.040 | 41,900 times | 0 |
| `closed` | 45,568 | 0.030 | 31,800 times | 0 |
R7's stuck reason does not occur and is four orders of magnitude away on these sets.

## Measurement (b), for line T1f: the floor on the present maps [M]
The same script. A triangle fails if its map area is zero or less or its symmetric Dirichlet energy is above
1e20 (Shen 2019's value). Surface lengths are brought to cells by one factor per solve (square root of map area
over surface area); the addendum left that factor open and the script fixed it before these runs.
| Set | T1f holds | Triangles above 1e20 | of | Highest energy |
|---|---|---|---|---|
| Blade | 19 of 20 | 12 | 435,578 | 4.6e23 |
| `primitives` | 190 of 204 | 26 | 4,448,994 | 8.9e21 |
| `closed` | 270 of 274 | 48 | 1,977,058 | 4.1e29 |
So the floor fails today on 19 of 498 solves, 86 triangles of 6.9 million. The blade's 12 are the 12 the review
found by area. On the public sets the energy test finds more than the area count did (48 on `closed` against 3
under 1e-12 cells). Rule R8 is needed; whether it is enough is not known.

## First run of rule R2 with R5 (the kept side by half units; losses counted) [M]
Code: `0c17d792`. This is the rule's first run and is reported as it came out; no fix round was used.
| Set, arms | Before | After |
|---|---|---|
| Blade, three arms | stuck 0; held walls removed 17; Z1 9 of 20 | stuck 0; held walls removed 1; Z1 19 of 20 |
| Blade: Z2, T1, Z3, replay, reviewer's reader, grid map check, both controls | hold on 20 of 20 | unchanged |
| `closed`, split arm, step Z only | stuck 147 (143, 3, 1 "critical on both sides"); held walls removed 9; Z1 270 of 422; Z2 274 of 274 | stuck 147 (143, 3, 1 "no room for a switch"); held walls removed 2; Z1 273 of 422; Z2 274 of 274 |
| Fixtures (12 solves, three arms) | as the manifest | the fixture that lost a wall holds Z1; the "held on both sides" fixture is stuck one step later; no other verdict changes |
On the blade (split arm): 449 half units claimed by an end piece, 94 end pieces whose half unit was taken, 41
switches inside one unit, switches of the kept side 24 to 135.

### The one wall still lost on the blade [M], and why no kept-side rule can keep it [I]
`axe_blade/quality-t2770/u4`, T-mesh edge 778, the same piece the review's trial could not keep with its first
variant. The strip is one unit high and has no held unit. Its upper end is two held walls of length zero that
meet at one critical vertex: one has its plain end at the end of the one long side, the other at the end of the
other. Each needs its own side kept in the upper half unit. R2 gives the half unit to the first side, as written.
[I] No rule that keeps one side at each height can keep both: for either piece to stay a wall the strip's
triangles next to it must go across the far side, and the two handovers would cross. Giving those triangles to
the cell beyond the end instead would put a tongue of zero width into that cell's border, which is not a
rectangle's border. This is the case addendum 10 named under "what would falsify the assumptions": a cost of
allowing zero on marked pieces that step Z cannot remove. The published way out is one condition in the
quantizer (Campen 2015, section 10: no step that takes that edge below 1).
Size on the blade: 1 mesh edge of 22,919 held ones, length 0.163 of 4,913.3.

### What the rule did not do
- The `closed` solve with held walls on both sides in one unit is not stuck there any more, and is stuck at the
  next strip rule ("no room for a switch: held on both sides, no node between"). That rule is addendum 9's and
  was not changed. Stuck count on `closed` unchanged at 147.
- 2 held walls are still lost on `closed` (one solve); not looked at.

## What would falsify this
- A kept-side rule, with one side kept at each height, that keeps both end pieces of that blade strip and still
  passes Z2 and the reviewer's reader.
- The whole public sets, when run again after the last rule, showing a solve that held a line before R2 and
  fails it now (line G).

## What I did not re-check
- R2 on `primitives` in full and on `closed` with maps and the other two arms (the whole-set manifests are still
  those before the rule; the fixtures of both sets are green against the new fast manifest).
- The inference about the last lost wall by any second route.
- T1f after R2.
