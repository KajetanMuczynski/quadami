# 2026-12-01 · Claude (cloud thread) · PLAN, committed before its runs: three policies for marked lines
- Repos/commits: exp/guide-ring-cycles, this commit (`marked_allowance=<bad faces>`, default 2 as before).
- Asked (Kajetan): the most realistic assessment of what can be kept, and a few ways for the user to choose.
- The current state of the art relaxes feature constraints when no solution exists and knows no condition that
  guarantees one (Capouellez et al. 2025). So the choice is a trade, and the user should make it.

## The three policies (existing mechanism, different thresholds)
- keep: `marked_fallback=off`. Every marked line stays; folded faces are what they are.
- balanced: today's rule (a marked run may cost 2 bad faces, per island and near each line).
- clean: `marked_allowance=0`. A line goes as soon as it costs one bad face.

## Runs (plain + 5 replicates): blade (24), whole axe (12), `blend` (36), each on the even lattice (master's)
and with `cover_lattice=cones`. Already there: balanced on both lattices; keep on the blade for both.

## What is measured
Per model and target: marked lines kept (share), runs keeping every line, folded faces, non-quads.

## Pass and fail (is a policy worth offering?)
- A policy is worth a place in the interface if it differs from its neighbour by 10 points of lines kept or by
  30 % of folded faces on at least two of the four models (blade, whole axe, Dragon_Flail, sword; pCylinder1 is
  reported, it has not responded to anything).
- Expected order: lines kept keep >= balanced >= clean, folded faces the reverse. A model where the order is
  broken by more than 5 points is named.
- Fail: clean is not cleaner than balanced, or keep folds no more than balanced: then two policies are enough.

## Collisions
Same sets, inputs and counters as today's T3 and T4. `blend` percentages rest on the islands that count chains at
all (most marked islands of those models are "too dense" and count none): the shares are of counted lines.
