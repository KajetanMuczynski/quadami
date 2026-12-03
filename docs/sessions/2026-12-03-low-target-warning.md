# 2026-12-03 · cloud · Warn when Target Quads is too low for handles
- Repos/commits: master 10596a4, branch feat/low-target-warning
- Did: panel warning under Target Quads when an island's area share of it is below 10 quads per |χ|
  (capped boundaries; `addon/quadami/handles.py`, unit tests, headless panel check in `blender_smoke.py`);
  USER-GUIDE §6 row; `handles` bench set + `handles_targets.json` (T x |χ| of the main island).
- Found: the core's own bound (#177) is 3|χ| (straight to the envelope). Below 10|χ| every tested mesh with
  |χ| >= 8 lost handles in >= 2 of 6 runs; above it the need is set by hole size, not |χ| (TODO 2.34).
- Measured: 9 meshes x 8 multiples (3–40|χ|) x 6 replicates, plus boot, violin, plate5_d06 at 60–250|χ|;
  table in TODO 2.34.
- Next: a precise raise needs the quads around each hole (shortest handle loop, TODO 2.34 next step).
