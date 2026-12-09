# 2026-12-08 · Claude (cloud thread "Apply Keep Ridges only where needed") · Keep Thin Parts smoothing
- Repos/commits: core master 03be411 -> branch feat/thin-part-smoothing; probe branch exp/adaptive-smoothing (not for merge)
- Did: asked whether Keep Ridges (tangential extractor smoothing, PR #235) can be used only where it is needed, since
  as the default it raised twisted quads +37 % summed. Probed four local switches inside `smoothAndProject()`; built
  the best trade as `QuadSmoothing::ThinPart` (`--quad-smoothing thin-part`, add-on Quad Smoothing > Keep Thin Parts,
  the new default, interface 1.24): Laplacian, but tangential at vertices where T is thinner than about one quad edge
  (material or a gap: a point half an edge inside or outside is nearest a face of T turned > 120 degrees away) and
  where a Laplacian step lands on a face turned away; each with its ring.
- Found: every switch lies on one curve between lost area and twisted quads; none keeps all of tangential's gain at
  master's twist level. On face sets 90-95 % of the extra twisted quads sit in input thinner than about one quad
  (the price of keeping the part); on external they sit in thick input. Notes in the research folder,
  keep-ridges-local-2026-12-08.md.
- Measured (probe on master 1542571, ab.py, 6 replicates, area_uncovered / twisted geo-mean vs master): external
  0.47 / 1.08 (twisted sum 480 -> 431), corpus 0.60 / 1.07, facesets 0.39 / 1.20, facesets_off 0.20 / 1.17, cad
  0.34 / 1.05, plates 0.56 / 1.20; tangential everywhere 0.13-0.39 / 1.12-1.62. A disprover with its own metric
  (0.5 h0 threshold) finds a smaller gain for the switch (x0.58-0.73). This branch's output is byte-identical to the
  probe on 5 meshes. Full lane on 03be411: see the PR.
- Next: Kajetan's call on #235 (superseded by this as the default).
