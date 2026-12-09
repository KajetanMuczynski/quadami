# 2026-12-09 · Claude (cloud) · Remove the unused preview API
- Repos/commits: quadami master 57b8b76
- Did: deleted `RemeshPreview` / `remeshWithPreview()` (`include/AutoRemesher/RemeshPreview`,
  `src/AutoRemesher/remeshpreview.h`), left without a host by the Qt GUI removal (#238).
  `remeshSymmetric()` now runs its halves through the internal `remeshWhole()` (`symmetry.h`).
  The engine's intermediate-mesh getters and `setKeepPreviewData()` stay: `ar_bench` and
  `decimation_topology_test` read them; `remesh()` keeps them off, as before.
- Measured: core tests 42/42 pass (Linux, GCC 13.3, oneTBB 2021.11); autoremesher-cli output
  byte-identical to master on the output gate's six meshes; `ci/lint.sh` clean.
- Next: the TODO rows about Qt app packages, vendored TBB 2017 and the headless-worker claim are
  unnumbered, so the TODO rule leaves them to the coordinator's sync PR.
