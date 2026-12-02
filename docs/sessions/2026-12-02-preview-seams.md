# 2026-12-02 · cloud thread "Redo Preview Density for 0.4" · seam-snapped preview lines
- Repos/commits: builds on PR #203 (feat/preview-reuse, 7f37988).
- Did: Kajetan's hand check of 7f37988 in Blender 4.5: lines don't align on Spot's rump and the back of
  the head. Cause: the plan's cover has non-integer seam translations (median 0.35 quads). Added
  `addon/quadami/cover_seams.py`: snaps each seam to whole quads at the shown count and spreads the
  change as a smooth offset (numpy CG); the grid shader draws `uv * k + snap`. Unit tests for the snap.
- Found: offsets are linear in the seam targets, so only G(round(k t)) is re-solved, and only when a
  rounding changes; the per-k part is the shader's scale.
- Measured: median seam jump 0.33-0.36 -> 0.005-0.008 quads on Spot at 3k/10k/30k (one run each);
  solve 0.01-0.5 s per rounding change, 0.05-0.9 s once (docs/PREVIEW.md §4.9).
- Next: Kajetan's visual review of the new build; then the ready check on #203.
- Re-sync after #201 (symmetry) merged: master merged into #203; the plan's interface moves to 1.18
  (symmetry keeps 1.17); a symmetric run ignores `planReady` (the halves are not the planned mesh) and the
  CLI refuses `--plan-output` with `--symmetry`; the add-on's Remesh never continues a preview for a
  symmetric run (its run key holds the symmetry parameters) and skips the input cache there as before.
