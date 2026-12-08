# 2026-12-07 · cloud thread "Plan CAD and clean-surface layout" · Shape > Hard Surface
- Repos/commits: master 1542571 (A/B master side bb902db for cad/marked/primitives/plates, same core outside
  `symmetry.cpp`), branch `feat/hard-surface-shape`.
- Did: add-on setting **Shape** (Organic / Hard Surface); Hard Surface sends Adaptivity 0 and greys the slider out;
  in the run's settings, the preview's plan key and the smoke test; USER-GUIDE §4 row. No core change.
- Found: curvature sizing reads a crease as strong curvature and packs thin quads along it; even size removes them.
  At low counts small holes lose all creases at Adaptivity 0, because the core's no-crease fallback (crease run
  unfaithful → rerun at Sharp Edge 180°, keep it) fires more often (plates 16/108 runs vs 8/108); a cylinder's rims at
  1,000 quads are kept on master only by the final crease snap (the crease set barely reaches the solve mesh in
  either arm). Anisotropy 0 on top squares quads further but moves the surface up to 10-15x on some parts: left out.
- Measured (ab.py, 6 replicates): crease primitives aspect p95 4.0-12.1 -> 1.3-4.0, SJ p1 up on 14/16; cad/marked
  aspect p95 7-11 -> 1.4-2.5, coverage equal or up except bracket 4k 0.73 -> 0.59, cad_cylinder 1k 0.87 -> 0.03,
  plate1 1k/2.5k 0.96 -> 0.05 (5/6), cone_v64 1k 1.0 -> 0.80; sculpts (sculpt set, private head and sword, suzanne)
  Hausdorff and in->out p99 2-20x worse; closed set topology unchanged.
- Next: clean-shape sizing (even size with a floor of quads around small closed crease loops) and a fallback that
  drops only the failing crease loop; research/cad-layout-plan-2026-12-07.md.
