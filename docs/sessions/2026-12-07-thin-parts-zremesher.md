# 2026-12-07 · cloud thread · How ZRemesher keeps thin parts; Keep Ridges by default
- Repos/commits: core master bb902db (study), 1542571 (PR base); probe branch exp/thin-smooth-probe (not for merge)
- Did: measured Kajetan's hand-run ZRemesher outputs per part against Quadami (6 replicates); located Quadami's loss in the
  extractor's Laplacian smoothing (arms: tangential, no smoothing, tangential + fold guard); public A/B of tangential ×6;
  made tangential (panel: Keep Ridges) the default (TODO 2.8).
- Found: inside a thin part ZRemesher's quads are the same size as ours (ratio 0.94-1.04); it keeps parts by not shrinking
  them. ZRemesher allots across islands by curvature/part size, which is its count floor. The ZBrush comparison's Quadami
  side was built from 11e19b8 (before island raise #224); with #224 vaseflowers keeps all 72 islands.
- Measured: lost area (> 0.5 h0) sword 99 -> 24 h0², boot 30 -> 6.3, leeperrysmith 9.2 -> 3.0 with tangential (ZRemesher one
  run: 45, 6.3, 1.2); public area_uncovered ×0.23-0.33; twisted quads ×1.12-1.20.
- Next: guard against the extra twisted quads (after the smoothing step); ZRemesher replicates on sword/boot/leeperrysmith.
