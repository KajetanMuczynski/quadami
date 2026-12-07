# 2026-12-06 · Claude (cloud thread) · Keep face sets on the remesh result
- Repos/commits: master 8af4e21; branch feat/keep-face-sets
- Did: `transfer.py` copies Sculpt Mode face sets (`.sculpt_face_set`) onto the result by the
  nearest source face, sharing one nearest-face lookup with the material indices; the report counts
  them ("2 face sets"); `blender_smoke.py` checks values on a two-set sphere; USER-GUIDE and TODO G9.
- Measured: bpy 4.2.23, UV sphere (2 sets, 2 materials) onto an ico sphere: 0 of 1280 faces wrong
  away from the borders; Sculpt Mode keeps the copied sets; no attribute written when the source
  has none. Nothing compiled changed (lane none).
- Next: shape keys (G14 (b)).
