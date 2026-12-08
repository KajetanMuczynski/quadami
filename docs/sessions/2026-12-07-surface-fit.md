# 2026-12-07 · Claude (cloud thread "Reduce distance to input vs ZRemesher") · Opt-in surface fit
- Repos/commits: core master 1542571 -> branch feat/surface-fit (PR #233)
- Did: measured why ZBrush ZRemesher's output lies nearer the input (p99) than ours; built an opt-in surface fit
  (`--surface-fit on`, add-on Advanced > Fit Surface, interface 1.23): normal-only least-squares offsets after every
  island result is chosen, with a thickness cap, fold/twist and crossing guards and pins (boundary, creases, guides,
  marks). Faces are unchanged.
- Found: our p99 tail is chordal (flat quads over 20-60 degree creases, vertices on the input); ZRemesher's vertices
  sit off the input. Sharp Edge 60 does not help; tangential smoothing helps less and folds more. Notes in the
  research folder, distance-fit-2026-12-07/PLAN.md.
- Measured: lane light (default byte-identical, 1006/1006). Option off vs on, ab.py, 6 replicates on corpus, closed,
  sculpt, external, cad, primitives, symmetry (also mirror on), private kit; 2 on the rest: in->out p99 x0.48-0.76 per
  set, Hausdorff x0.61-0.89, folds fewer on most sets, quads bent across a crease x1.07-1.39; the fit itself costs a
  median 7-19 % of the rest of the run.
  The first A/B ran out of memory (11.6 GB) on five multi-part external meshes: an island whose output is far smaller
  than its input asked for area / edge^2 samples; samples are now bounded per output face (watch 3k: 156 MB).
  Disprover with its own distance code: p99 gain, identical faces and pinned boundaries hold; flat CAD faces bulge
  up to 7 % of an edge next to sharp edges.
- Next: CAD layout (bracket) is a layout problem, see the CAD layout plan thread; fit inside the island choices only
  if a later change needs it (it changed faces when tried there).
