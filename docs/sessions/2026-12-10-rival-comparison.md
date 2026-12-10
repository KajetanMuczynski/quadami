# 2026-12-10 · cloud · Comparison page vs QRemeshify and QuadriFlow
- Repos/commits: core v0.5.0 (5b9a5b6); QRemeshify e5e5679, quadwild-bimdf b2f985b (rebuilt; outputs byte-identical to 2026-12-02)
- Did: re-ran Quadami 0.5.0 on the public sets (6 runs per case, 1,728 runs), reused the 2026-12-02 rival outputs, fresh
  QRemeshify runs on guides and cad, fresh speed run, fresh disprover with its own metric code; added docs/COMPARISON.md
  (website page Compare) with three renders.
- Found: wins hold with narrower wording (folds about 3x, about 5x severe, external only; count 80 % vs 57 % of all runs);
  losses: CAD/clean layout, thin parts, tiny loose parts.
- Measured: see docs/COMPARISON.md; research note rival-recheck-2026-12-10 (outside the repo).
- Next: selling-points lines in the quick start once the user-manual PR is in.
