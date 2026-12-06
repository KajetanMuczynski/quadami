# 2026-12-06 · Claude (cloud thread) · Preview line with Symmetry on
- Repos/commits: master 64622ba; branch fix/preview-symmetry-line
- Did: the preview's Remesh line says Remesh starts over when Symmetry is on (it said "goes on from
  the preview", but a symmetric run's key never matches the preview's run); user guide §4 Symmetry note.
- Found (Kajetan's 0.4 hand check on Suzanne): the grid looks rough on Suzanne because the plan's cover
  (its isotropic remesh) sits off the 500-face original: centroid distance p95 0.10 quad widths against
  0.04 on Spot; map stretch is the same (p50 1.54 vs 1.49). Lines are depth-tested against the original,
  so they break where the cover dips under its big flat faces.
- Next: optional depth offset for the grid lines on coarse inputs (not done).
