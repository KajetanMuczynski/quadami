# 2026-11-27 · Claude (cloud thread) · Keep parts retry (G18, main-island parts)
- Repos/commits: core 76a81ac (master) -> `feat/keep-parts-retry` b867458 (#204); probes on
  `exp/keep-parts-retry` fc9e18f (not for merge). Builds on the 0.3 regression analysis of the same day.
- Did: researched the "lost ear" of the leeperrysmith head, then built the fix as a core pass. An island
  that lost one quad or more of its input (farther than a quad width from its own output, not covered by
  another island) is parameterized again on the same isotropic mesh with no cone pair cancelled within
  3 quad widths of the loss (`SingularitySimplifier::setProtectedPoints`). The retry replaces the first
  result only if it loses at most 3/4 as much, is as faithful and adds no more bad faces than it recovers
  quads of the request. `RemeshParameters::keepParts` (interface 1.17, on by default), CLI
  `--keep-parts on|off`, report and per-island diagnostics, test `keep_parts`. The envelope check and
  the retry share one area sampler.
- Found:
  - The loss at 2000 quads is mostly the left eye socket, a pocket behind the eyelid (7 of 7.9 lost
    quads); the ear is what goes at 3000-4500 [C, disprover with its own code].
  - Not a 0.3 regression: over 7 rigid rotations x 19 targets v0.2.1 loses 207 quads and 0.3 loses 179;
    the unrotated head at 2000 is one bad roll [M]. One-ulp replicates barely move the head (7.8-8.0
    lost quads) while rotations span 0-8, so rotations are the replicate to use for it.
  - Cause: cone pair cancellation. With the simplifier off, runs losing half a quad or more fall
    44 % -> 3 %, at +51 % irregular vertices, and sockets still go on rotated copies; no global
    cancellation rule helps the `external` set (all within 4 %) [M]. Hence a local retry.
  - A budget of bad faces per run was too loose: tiny islands at the quad floor were retried and kept
    with two more folds each for no visible gain (`sculpt_parts`, folds 1-2 -> 5). Weighing the
    recovered area in quads of the request removes that and keeps the plant's gains.
  - A retry that is not kept leaves the output byte for byte: 2,442 of 2,665 outputs are identical to
    master's and the 223 that moved are exactly the kept retries [M].
- Measured (`ab.py`, master 76a81ac vs b867458, every public set, 6 replicates, 2,665 runs per side;
  cases = mesh x target x resolution):

  | set | uncovered area, geo-mean | cases better / worse | folded faces | irregular per 1k | retried / kept of runs |
  |---|---|---|---|---|---|
  | external | x0.80 | 14 / 0 | 712 -> 703 | x1.011 | 128 / 64 of 240 |
  | corpus | x0.71 | 14 / 0 | 47.7 -> 48.7 | x1.025 | 80 / 40 of 432 |
  | usage | x0.85 | 7 / 0 | 228 -> 220 | x1.005 | 81 / 21 of 228 |
  | closed | x0.73 | 15 / 0 | 53.3 -> 52.8 | x1.002 | 120 / 19 of 468 |
  | cad | x0.21 | 3 / 0 | 8.5 -> 6.5 | x1.002 | 10 / 8 of 144 |
  | plates | x0.70 | 2 / 0 | 31.7 -> 30.2 | x0.996 | 6 / 2 of 108 |
  | brush | x0.94 | 1 / 0 | 34.8 -> 34.7 | x1.001 | 7 / 2 of 144 |
  | sculpt | x1.00 | 1 / 0 | 26.7 -> 25.7 | x1.000 | 21 / 12 of 252 |
  | marked, guides, primitives, suzanne | identical output | 0 / 0 | same | same | 1 / 0 of 462 |
  | head, 9 targets (not in the repo's sets) | x0.18 | 5 / 0 | 46.5 -> 44.2 | x1.091 | 32 / 25 of 54 |
  | head, 7 rotations x 19 targets, 1 run each | x0.68 | 30 / 0 | 635 -> 591 | x1.043 | 44 / 30 of 133 |

  Lost quads on the rotated heads 179 -> 63. Topology: none fixed, none broken by `compare`; the
  counters differ in single replicates only (demosthenes fast 10000: one of six loses one more handle;
  violin 10000: three of six keep one or two more, 3000: one loses one more; plant 10000: one island
  fewer dropped in five of six). Time, from each run's own stage record: the pass is 9.5 % of the summed
  run time, 3.1 % in runs without a retry; alternating master and head on an idle machine, runs without
  a retry x1.00-1.01, the head at 2000 x1.63, at 10000 x1.19 (medians of 5). `ab.py`'s time row is not
  used: the two sides ran hours apart under different load (sets with identical output read x1.26).
- Next: thin parts (plant, mosquito, tree: most of `external`'s loss) are untouched, they need G18's
  island raise. 120 retries on `closed` keep 19: a test that tells a thin loss before the retry would
  save that time. Rotations as a replicate kind in `ab.py`. Coverage counts hidden pockets like visible
  surface.
