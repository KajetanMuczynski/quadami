# 2026-12-03 · Claude (cloud thread) · Show Original button (G9, texture-bake gap G-c)
- Repos/commits: branch feat/show-original from master 0bb0121 (add-on only, no core change)
- Did: operator `quadami_toggle_original` and a **Show Original** / **Hide Original** button below Source on
  a result. Showing clears the original's `hide_set` and "disabled in viewports"; hiding uses `hide_set`
  only; `hide_render` stays on, so F12 still renders the result alone. Poll: the source is in the view layer.
  blender_smoke.py checks both directions; USER-GUIDE §4/§9/§10 point to the button.
- Measured: nothing (panel only; remesh and copy unchanged). Checked in bpy 4.5: toggles, poll off on a
  non-result, panel text follows the state.
- Next: G-d (Bake from Original helper) open.
