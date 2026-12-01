# 2026-12-01 · Claude (cloud thread) · PLAN 2, committed before its runs: the same lattice with the cones as the rounded integers
- Repos/commits: exp/guide-ring-cycles, this commit (`cover_lattice=cones`, `setVariableKept`; off by default).
  Follows `2026-12-01-plan-cover-lattice.md`, whose T2, T3 and T4 FAILED for `cover_lattice=points` (results file of today).
- Why a second variant at all, written after seeing those failures: the `points` arm did not solve the same relaxed
  problem as the baseline. Before any rounding its solve had a ridge 700 times larger (2.3e-7 against 3.4e-10 on blade
  5,541 u2: the ridge is 1e-10 of the normal matrix's mean diagonal), twice the elimination fill, and a continuous
  energy off by up to 17 % (median 5e-5). The elimination kept translations and expressed the cones through them, so
  the integers the rounding steps on were no longer local. A finer lattice contains every point of the coarser one,
  so ending 3 times higher in energy (median, 17 of 24 runs) says the rounding failed, not what the lattice allows.
- This is one more variant after a failure, which is how a ratchet starts. So: thresholds are T2's, unchanged; there
  is a gate that can void the test; and whatever comes out, there is no third variant in this round.

## Switch
`cover_lattice=cones`: the lattice of `points` (translations in Z, one corner of every cone in Z^2), and the two
coordinates of that corner are kept as kernel variables, the way a bounded variable is kept.

## G gate: is it the same relaxed problem? (blade, 24 runs, fallback off)
Pass: continuous energy within 1 % of the no-switch arm in all 24 runs, and the first solve's ridge within 10 times
the no-switch arm's in all 24. Fail: the test is VOID (reported as void, not as a result about the lattice); stop.

## T1' validity
As T1: traced runs <= 3, non-quads <= 66, no failed run; one rounded dump with every cone corner integer and
quarter-turn cones of both parities. Fail: stop.

## T2' effect (blade, fallback off): `cones`, and `cones` + `round_batches=40`
Pass: `cones` <= 139 folded and `cones` + 40 batches <= 65. Partial: 66-104. Fail: >= 105.

## Only if T2' passes or is partial
T3, T4, T5 of the first plan with `cones` in place of `points`, same thresholds.

## If T2' fails
The finer lattice does not help with this rounding in either basis. The hypothesis "the even lattice is the floor"
is rejected as far as greedy rounding can test it; what stays open is a better rounding (the letters' question).
