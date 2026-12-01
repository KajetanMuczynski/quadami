# 2026-12-01 · Claude (cloud thread) · PLAN, committed before the run: what the field asks at the collapsed cones
- Repos/commits: exp/guide-ring-cycles, this commit (`winding_dump=<prefix>`, off by default: one line per interior
  vertex with the map's and the field's angle sums). Follows `2026-12-01-fold-free-map-reading.md`.
- Asked (Kajetan): "lets do the one run then."
- One run: the blade at 5,541 quads, plain input (u0), no switch, fold fallback off, with `cover_dump` and
  `winding_dump`. It is the input of the saved dump that the reading used.

## Question
Where the continuous map collapses a cone, does the cross field ask for an ordinary cone that the map fails to give,
or does the field itself ask for something no quad vertex has?

## Predictions (from the saved dump, which has no frames)
P1. Every quarter-turn cone with a map angle of 0.5 pi is asked for 2.5 pi by the field, and every one at -0.5 pi
    for 1.5 pi: the map is exactly one turn short of an ordinary cone.
P2. At least 7 of the 9 half-turn cones are asked for 3 pi and mapped to pi.
P3. The solver's wrongly wound cones are these two groups and nothing else.

## Pass and fail
- Pass (the fault is in the map): P1 holds for every collapsed quarter-turn cone. Then the in-place routes
  (stiffening at those cones, untangling before rounding) aim at the right thing.
- Fail (the fault is upstream): 3 or more collapsed cones are asked by the field for an angle other than 1.5 or
  2.5 pi (3 pi at a half turn). Then the field and the singularity simplifier come first.
- 1 or 2 such cones: mixed, reported as such.
Also read from the same files, reported without a threshold: how many collapsed cones are still collapsed after
rounding and after the untangler; the regular vertices wound wrongly and what the field asks there.

## Collisions
Same input and target as the saved dump (12 cones at 0.5 pi, 3 at -0.5 pi, 9 half-turn cones). One model, one
target, one input: whatever comes out is a lead for the blade, not a result about the method.
