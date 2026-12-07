# 2026-12-07 · cloud thread · Bake from Original (gap G-d, step 2)
- Repos/commits: quadami master after #223, branch feat/bake-from-original
- Did: `OBJECT_OT_bake_from_original` in `bake.py`: Prepare Bake, colour then normal bake as Blender bake
  jobs (modal timer on `bpy.app.is_job_running("OBJECT_BAKE")`; in background mode the bake finishes before
  `bpy.ops` returns), 16 samples, images packed, original visibility/selectability/paint-route slots,
  selection, render engine and samples restored. Panel button above Prepare Bake.
- Found: pressing the operator on an old, hidden result after a re-remesh fails poll in a real window; the
  test presses it on the newest result, as a user would.
- Measured: `blender_bake.py` (background path) passes on pip bpy 4.2.23, 4.5.17, 5.2.5; manual CI run
  47706921916 green on all platforms, `blender_operator.py` in Blender 4.5.15 under Xvfb: "as jobs,
  finished in 4.1 s". Packed colour (PNG) and normal (OpenEXR) images survive save and reload (4.5, 5.2).
- Next: Esc mid-bake still packs partial images; no way found to tell a cancelled bake job from a finished one.
