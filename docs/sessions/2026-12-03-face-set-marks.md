# 2026-12-03 · cloud · Face Set borders in Follow Marks (issue #206)
- Repos/commits: master 0bb0121, branch feat/face-set-marks
- Did: Follow Marks > Face Sets (off by default): the edges whose faces carry different
  `.sculpt_face_set` values go to the CLI as marks (`transfer.face_set_borders`, `_followable`), with
  the flood guard (own hint: Initialize Face Sets > By Loose Parts) and the panel count; not copied
  onto the result as marks (face sets on the result are G9). `blender_smoke.py` checks the mask, a
  corner of three sets, Subdivision, Use Modifiers off and the flood. `make_facesets.py` builds the
  `facesets`/`facesets_off` A/B sets and reports both arms; `ab.py` gained `{input_stem}`.
- Found: face sets survive Subdivision, Mirror, Triangulate, Solidify, Decimate, Bevel, Multires and
  Geometry Nodes on the evaluated mesh, not a Remesh modifier (Blender 4.2.0 and 5.2.5, bpy).
  metrics.py's `marked_cov` scores a followed staircase border near 0 (each step 30-60 degrees off the
  border), so the A/B uses the core's guide report and a smoothed-border coverage instead.
- Measured: TODO 5.4 note (unbroken loops along borders about 5x, fold fallback in 25-31 % of runs,
  more folds where it does not fire); 672 runs.
- Next: why the fold fallback fires on face-set borders (5.2 sector rule, 3-set corners); G9.
