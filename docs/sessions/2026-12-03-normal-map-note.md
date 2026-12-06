# 2026-12-03 · Claude (cloud thread) · Note that the original's normal map does not fit the result (G9)
- Repos/commits: branch feat/normal-map-warning from master 0bb0121 (add-on only, no core change)
- Did: `textures.py` finds a Normal Map node whose Color is fed by an image texture (through reroutes,
  other nodes and node groups). The panel shows an info note below the UV Maps warning: on the source
  while Materials is on, on a result while one of its slots still holds a source material that has one
  (a fresh baked material ends it). Warning only: the copied slots share the original's materials, so
  unlinking the map on the copy would change the original too. Unit tests, a bpy check in blender_smoke.py,
  USER-GUIDE §10 and addon/README lines.
- Measured: nothing (panel only; remesh and copy unchanged). The reason for the note was measured in the
  texture-bake study (research/texture-bake-2026-11-27.md finding 2: kept normal map ≈ no map).
- Next: G-c (Show Original toggle) in its own PR; G-d (bake helper) open.
