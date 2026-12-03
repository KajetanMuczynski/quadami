# 2026-12-03 · Claude (cloud thread) · Warn when original has image textures (G9)
- Repos/commits: branch feat/uv-texture-warning from master 10596a4 (add-on only, no core change)
- Did: new `addon/quadami/textures.py` (no bpy): does a material read an image texture through UV
  coordinates (unlinked vector, UV Map node, Texture Coordinate UV, through Mapping/Reroute; node groups
  searched). The panel shows a warning with the UV Maps tick inline, below Keep from Original, when
  Materials is on, UV Maps off, the source has a UV map and its materials read image textures; hidden on
  a result that already has a UV map. Unit tests on stand-in node trees, a bpy check in blender_smoke.py,
  USER-GUIDE §10 line.
- Found: auto-enabling UV Maps was rejected: it overrides a setting the user sees, UV copy distorts faces
  that cross seams (up to 6 %), and bake users want a fresh unwrap.
- Measured: nothing measured (panel only; remesh and copy unchanged). Checked in bpy 4.5.17: plain image
  texture warns, Object coordinates through Mapping do not, UV through Mapping and a node group do.
- Next: texture-bake gaps G-b (normal map), G-c (Show Original), G-d (bake helper) stay open.
