# 2026-12-02 · Claude (cloud thread) · Use Modifiers (G14 a)
- Repos/commits: branch feat/use-modifiers from master (add-on only, no core change)
- Did: TODO G14 (a). Panel lists the object's viewport modifiers under a new **Use Modifiers** toggle
  (default on = unchanged behaviour). Off: the remesh, the density preview and the copy onto the result
  read a temporary copy of the object without modifiers (same mesh, vertex groups, material slots),
  removed right after. The result's report names the modifiers applied or left out. Guide warning
  points at the toggle. User guide, READMEs updated; headless smoke test covers both settings.
- Found: per-modifier choice already exists in Blender (the modifier's viewport toggle), so one switch
  is enough. Keeping a live Mirror/Subdivision on the result (G14 b) stays unbuilt: Symmetry (G12,
  #201) gives the Mirror outcome; a kept Subdivision needs a fitted cage.
- Measured: nothing measured (add-on input selection only; with the default the output is unchanged).
- Next: after #201 merges, its symmetry check should read through the same toggle (`_read_from`).
