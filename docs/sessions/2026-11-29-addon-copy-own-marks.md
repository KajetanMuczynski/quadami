# 2026-11-29 · Claude (cloud thread) · Add-on: the mark copy took Smooth by Angle's sharp edges
- Repos/commits: fix/copy-own-marks from master 76a81ac. Touches `addon/quadami/__init__.py`
  (conflict-prone), `addon/quadami/transfer.py`, `addon/tests/blender_smoke.py`.
- Did: `transfer.own_marks_mesh(obj, evaluated_mesh)` is now the one rule for which mesh carries the user's
  marks and guides (the base mesh where the modifiers keep its edges, else the evaluated mesh).
  `_mesh_arrays` used that rule inline for the marks sent to the remesher; `_copy_edge_marks` (Keep from
  Original) read the evaluated mesh and now uses it too. `_edge_vertices` moved to `transfer.edge_vertices`.
- Found: reported by Kajetan on a hard-surface model in 0.3 ("hundreds of extra sharp edges"). Its mesh has 284
  edges marked Sharp and a Smooth by Angle modifier, which marks 1,219 of 5,320 edges Sharp on the evaluated
  mesh without changing the edges. The copy took those.
- Measured (0.3 build, add-on defaults, 5,000 quads, the add-on's export rule and `transfer.py` run under
  bpy 5.3; the model is private): Sharp edges on the result 1,770 before, 417 after; seams 1,125 both. A UV
  sphere with the equator marked and a modifier that marks one more ring: 96 result edges without the
  modifier, 192 with it before, 96 after.
- Test: `blender_smoke.py` adds such a modifier (a small Geometry Nodes tree, no asset library) and checks
  that the marks sent stay 128 and the copied marks stay what they were without it. It fails on 76a81ac's
  `transfer.py` (192 against 96, checked outside Blender's test run) and passes with the fix.
- Not covered: a modifier that changes the edges and also marks them (Subdivision under Smooth by Angle): the
  evaluated mesh's marks are still used there, for the remesher and the copy alike, as before.
- Not fixed here: the copied marks step along the quads where the remesher dropped the marked lines (the
  same model's blade: all 4 lines dropped at every target from 2,500 to 40,000). That is the remesher, not
  the copy; it is being traced on the research branch.
- Next: CI on the PR (the smoke test runs in Blender 4.2, 4.5 and 5.2 there; I ran it only as pieces under
  the bpy 5.3 module).
