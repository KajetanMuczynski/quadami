# 2026-12-06 · Claude (cloud) · Island raise for small parts
- Repos/commits: core on master 8af4e21, branch `feat/island-raise`.
- Did: TODO 2.29 check first (probe `exp/global-curvature`, not for merge: one curvature reference
  over all islands instead of each island's own mean). Then the island raise of G18: after keep
  parts, a separate island of at most 25 % of the area that lost input (a quad of the request, or
  half of a smaller island) is run again from its input at 1.25^k times its quads, up to 8 times; a
  result is kept on keep parts' rule. Caps: added quads at most 25 % of Target Quads (least
  efficient raises go back first), attempted quads at most 2 times the request (shared by island
  quads). Larger islands that lose a quad or more are counted in the report (`lost_large`), not
  raised. `RemeshParameters::raiseIslands` (on), CLI `--raise-islands`, interface 1.21, test
  `island_raise`.
- Found: 2.29 does not move lost parts: per-island area renormalisation cancels a uniform scale, so
  only the contrast inside an island changes [M: ext_plant, ext_mosquito, ext_tree at 3000/10000,
  6 replicates, uncovered ×1.001, tree byte-identical as one island]. Thin leaves (ext_plant) stay a
  2-quad pillow up to about 4–6 times their quads and then come out whole, so the ladder must not
  stop on attempts without gain [M, single runs, *unconfirmed*]. Losses measured at an island's own
  (floor-raised) quad width triggered on dents that the report's uncovered share does not count;
  the pass measures at the request's quad width.
- Measured: see the PR (ab.py, 6 replicates).
- Next: PR review; the thin-loss test (G18a) can skip hopeless raises once it lands.
