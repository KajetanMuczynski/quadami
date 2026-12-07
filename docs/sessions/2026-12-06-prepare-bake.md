# 2026-12-06 · cloud thread · Prepare Bake (gap G-d, step 1)
- Repos/commits: quadami master 8af4e21, branch feat/prepare-bake
- Did: `addon/quadami/bake.py`, a *Prepare Bake* button below *Show Original*: fresh `Quadami Bake` UV map
  (Smart UV 66°), one new material with empty colour and normal images, original shown and selected, Cycles
  bake settings (Diffuse colour only, Selected to Active, extrusion one mean result edge, margin 8 px Extend).
  `textures.py` gained `unbakeable_materials` and `needs_paint_material`; a painted original gets a
  `Quadami Paint` material. `addon/tests/blender_bake.py` (from `blender_smoke.py`) presses Blender's Bake
  after it and checks the painted colours and a flat normal map.
- Found: `bpy.ops.object.bake()` called without arguments does not read the scene's bake settings (black
  colour bake); the UI button invokes it with the type set, so the test uses `INVOKE_DEFAULT`, which bakes
  synchronously in the background. Blender 5.2 bakes only into an image node that is active and selected.
  pip bpy 4.2 segfaults at exit after `blender_smoke.py` on master too (not this change).
- Measured: test passes on pip bpy 4.2.23, 4.5.17 and 5.2.5 (about 1.7 s); removing the paint material
  makes it fail. Colour bake at the default 4096 samples, 1024²: 8.5 s on the test spheres. Prepare Bake on
  an 82k-face result: 0.2 s.
- Next: step 2, a one-click bake on top (both maps, temporary samples, pack images, restore the original),
  after this PR merges.
