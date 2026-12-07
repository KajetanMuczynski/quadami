# 2026-12-07: results of addendum 14 (the repair chooses its limit, nodes on whole numbers, another order when stuck)

Experiment branch `exp/guide-ring-cycles`, no PR. Asked (Kajetan, 18:32): "Do those first 2. Also, we are really
not that far ahead, we is it taking so long?" Read as: this bundle, then the order-free step Z (not started;
it gets its own addendum). Plan: addendum 14 (`0e7bf705`, before any code). Code frozen at `3aceaa1a`; the
test was run once; no fix round was used. Labels: [M] measured, [C] checked by a second route, [I] inferred.

## State (commit `3aceaa1a`, every solve, split arm, index order first) [M]
| Line | Blade (20) | `primitives` (204) | `closed` (422) |
|---|---|---|---|
| Stuck (V2s) | 0 | 0 | 0 |
| Z1 | 20 | 204 | 421 |
| Z2 | 20 | 204 | 422 |
| Z4 | 19 | 204 | 422 |
| T1 | 20 | 204 | 422 |
| T1s (floor, the line at 1e20) | 20 | 204 | 422 |
| T2 (nodes at whole numbers, places go forward), new | 20 | 204 | 422 |
| Highest energy, T1f (what the summary prints) | 5.8e11 | 4.7e10 | 6.7e12 (was 5.0e18) |
Line G against `023f87bf`: no line lost on any of the 646 solves. Left as before: Z1 on one `closed` solve
(rule R5), Z4 on one blade solve.

## W4: the repair chooses its limit [M], second route [C]
| Cell | Tutte | Own floor | Limit kept | Highest after | At `023f87bf` |
|---|---|---|---|---|---|
| `closed` `quality-t2000/u4`, cell 36 | 1.6e24 | 4.62e4 | 1e6 | 4.93e4 | 2.4e19 |
| `closed` `quality-t2000/u5`, cell 42 | 6.4e24 | 9.99e3 | 1e4 | 9.99e3 | 5.6e17 |
- Second route (`repaired_check.py`, singular values and fractions): 4.93e4 and 9.99e3; no border vertex
  moved; every other cell of the two solves identical with the repair on and off. The reviewer's grid map
  check holds on `u4`. [C]
- Risk (d) of the addendum is real: 41 and 40 inner vertices moved, against 9 each at 1e20. [M]
- Stress arm, the limit at 1e10: 39 cells fail after Tutte's map (2, 21, 16); 12 repaired, 27 not, every
  one of the 27 because the border alone puts a triangle above 1e10 (as at `023f87bf`). Of the 12 repaired,
  10 end within 7 % of their own floor; 2 end above it (1.31e4 against 597, and 1.4e4 against 3.22e3, both
  in `closed` `quality-t150/u4`): the repair did not end at 1e4 there, and the step of 100 leaves that
  much room. T1 and T2 hold on every solve of this arm. [M]

## R7a and line T2 [M], second route [C]
- Control (the counter can fail): without R7a T2 holds on 0 of 6 and 2 of 6 fixture solves, and on 0 of 20
  blade solves (2,972 nodes off their place). With R7a: 646 of 646.
- Second route, the reviewer's grid map check of 3 Dec (its own code, exact): on the blade, cells with a
  border class off the rectangle's border to the last bit 1,296 -> 0; critical nodes off a whole-number
  point 1,494 -> 0; other nodes 1,259 -> 0. Same on the twelve fixtures (30, 23, 27 -> 0 on `primitives`).
  These counts had been in the gate's manifests since 3 Dec: the noise was measured all along and parked
  as R7. [C]
- Not changed, as declared: wall edges whose two images differ in the last bit (blade 58,808 -> 58,442).
  That part is left to Ebke 2013's truncation at step X.

## V2: another order when stuck [M]
- In index order no solve is stuck, so V2 never runs in the main arm (as said in the addendum).
- Stress arm, another order tried first: `closed` with first order 1 (reversed), 2 and 3 (shuffled), the
  blade with first order 2: four runs, 1,286 solves. V2 runs once: `closed` `ellipsoid_0.4_0.003/fast-t150/u4`
  is stuck in order 2 ("a strip whose ends are not two points") and ends in order 3. Stuck after V2: 0.
  Z1, Z2, T1, T1s, T2 hold on exactly the solves they hold on in index order; quads are the quantizer's
  on every solve.
- Risk (b) is real: between index order and first order 2 on `closed`, 32 solves have other floor numbers
  and 6 another count of map triangles. Same layout, another embedding.
- Control (fast gate and blade): a first order broken half way from outside, then the same order again,
  gives a state equal to a fresh run to the last bit on 6 + 5 fixture solves and 20 blade solves.

## The blade under the whole gate [M]
19 members; 12 the same; 6 changed, 0 red. Changed, all as declared: the three map members (each solve's
line now carries "T2 holds"; nothing else in them changed), the grid map check (the counts above), and the
two new controls (new members). The damage controls, limited to one order, are the same.

## Not done
- No fresh disprover on this addendum (the evidence rule asks for one on headline claims). The second routes
  above are the reviewer's check of 3 Dec and `repaired_check.py`.
- `primitives` was not run with another first order (declared). `primitives` and `closed` were not run on the
  snap and mix10 arms or under the whole gate; their whole-set manifests are still those of `80acd186`.
- The order-free step Z. V2 does not replace it: it is a net over a step that can still be stuck.

## What would falsify this
- A solve stuck in all eight orders.
- A solve that ends in two orders with different quads, or that holds a line in one order and not in another.
- A node off its whole-number place with R7a on, by the reviewer's check.
- A repaired cell with a border vertex moved, or with a triangle above the limit it was kept at.

## What I did not re-check
- The 10 other cells repaired in the stress arm by the second route (only the two cells above were).
- Whether an embedding that depends on the order matters to steps S, O and X, which are not built.
- T1s maxima per set: the runner still prints T1f's.
