# 2026-12-07 · Claude (cloud thread) · Same output bytes on all platforms (TODO 2.9, 2.9a, 2.9b)
- Repos/commits: master 1542571; branch feat/same-bits-platforms (PR #231)
- Did: musl 1.2.4 math functions as `thirdparty/samemath` (`qm_*`, FMA paths off) at every call in the core,
  isotropicremesher, libQEx, OpenMesh and the OBJ reader; libQEx transition functions from atan2 and exact
  quarter turns; `-ffp-contract=off` / `/fp:precise`; scalar Eigen without FMA; simplifier sort tie-broken;
  ordered containers in extraction, smoothing and the symmetry seam; the trace extractor's cross points
  added in a fixed order; `same bits` CI job, `ci/check_samemath.py`, `samemath_test`; crease test on the
  median of 5 replicates.
- Found: after the libraries agreed, 4 trace-extractor runs still differed between GCC and Clang: the two
  `addCrossPoint` calls inside one `addConnection(...)` call run in a compiler-chosen order.
  On spot_noisy the re-rolled output starts at the singularity simplifier (one fewer cancelled pair).
- Measured: CI same bits 11/11 on Linux, Windows, macOS; GCC/libstdc++ vs Clang/libc++ (randomized ties)
  850/850 identical on 13 public sets; full lane against 1542571: no topology fixed or broken, set
  geo-means within about ±10 %, 34 of 465 runs separated on Hausdorff (21 up, 13 down; 21-replicate
  re-checks keep 3 up ×1.25-1.46 and 3 down ×0.64-0.81); time_check: human_neutral q10k ×1.6-1.8 on the plain
  input from a bistable extra pass (replicate means equal), other cases ×0.90-1.17.
- Next: once merged, re-baseline (every output moved once); a release check on the three runners
  should now agree run for run.
