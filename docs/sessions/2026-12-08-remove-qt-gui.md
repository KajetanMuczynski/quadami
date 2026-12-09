# 2026-12-08 · Claude (cloud) · Remove the Qt GUI
- Repos/commits: quadami master 03be411
- Did: removed upstream's Qt desktop app (Kajetan's ask): `src/*.cpp|h` except `tiny_obj_loader.h`,
  `autoremesher.pro`, `resources*`, `shaders/`, icons, and the libraries only it used
  (`thirdparty/QtAwesome`, `thirdparty/QtWaitingSpinner`, `thirdparty/tbb`). CI job `qt-app` became
  `bench (linux)` (ar_bench smoke test, bench and CI script tests, no Qt). Docs, notices, add-on
  worker (no `QT_QPA_PLATFORM`) and `tools/bench/build.sh` (Qt app only for an upstream tree) follow.
- Found: the core's preview API (`RemeshPreview`, `m_keepPreviewData`) now has no host; left in
  place (core files, conflict-prone), a candidate for a later cleanup.
- Measured: autoremesher-cli output byte-identical to master on the output gate's six meshes.
- Next: coordinator's TODO sync can close the unnumbered rows about the Qt app packages, vendored
  TBB 2017 and the headless-mode worker claim.
