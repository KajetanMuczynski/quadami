# 2026-12-01 · Claude (cloud thread) · DESIGN: replace greedy rounding with T-mesh quantization
- Repos/commits: exp/guide-ring-cycles 9a3d5726. No code, no runs.
- Asked (Kajetan): write the design for the replacement; the marked-line policy option goes to another thread.
- Design document (outside the repo): https://claude.ai/artifact/ELFn3xfrM3H9N2hYEJ9Fqa
  Parts: A whole-map fold repair of the continuous map, B T-mesh tracing, C greedy quantization (2015 paper),
  D one linear solve with the cone-to-cone offsets fixed. Five milestones, each with pass and fail lines; milestone 1
  (part A) is the go or no-go. Last section: handoff brief for the policy option.

## Checked while writing it
- [C] `QuadExtractor::traceMesh` (quadextractor.cpp:535) intersects whole-number grid lines triangle by triangle; it is
  not a path walker. My earlier "trace the T-mesh with the tracer we have" was wrong: the walker is new code.
- [C] `coneSeparations` (quadparameterizer.cpp) already builds the rows part D needs (path over faces, quarter
  turns, seam translations); they become equalities.
- [C] master 76a81ac5 has neither `AUTOREMESHER_MARKED_FALLBACK` nor `AUTOREMESHER_MARKED_ALLOWANCE`; its report
  already has `marked_edges_dropped`, `marked_chains`, `marked_chains_dropped`.
- [C] PR #205 still open, not draft, not merged, head c8c7289b.

## What I did not re-check
- The 2015 and 2021 quantization papers were read from fetched pages on 2026-12-01 and no copy is in the workspace;
  part C is from those notes. To re-read from the PDF before any quantization code.
- libSatsuma's licence (Bi-MDF solver, a later option for part C).
- All likelihoods in the risk table are judgement, not measurement.
