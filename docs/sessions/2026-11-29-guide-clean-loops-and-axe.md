# 2026-11-29 · Claude (cloud thread) · Guide loops: never-closing inputs, real edge loops, and Kajetan's axe
- Repos/commits: exp/guide-ring-cycles (experiment, no PR); no remesher code changed. New:
  `tools/bench/make_primitive_loops.py`. Kajetan: do we know why some inputs never close; the generated test
  rings worry him most; don't Blender's default models have correct edge loops; an axe (private `.blend`, kept in
  the workspace, nothing of it committed) where 0.3 "created hundreds of extra sharp edges" and zigzags.
- Inputs that never close (stack arm, 11 of 151 cases; from the gate's files and logs) [M, not checked]:
  - Spot, 3 cases: its six replicates are one solution; with the jittered retry all three close 6 of 6.
  - Dense inputs at their lowest target, 7 cases (head at 3k, knight at 750, phenebub at 1,500): 28 of 42 runs
    have no closed smooth guide loop in T; T keeps 1 to 43 stub edges on the chain (552 of 723 of them share a
    triangle with another guide edge, which the stub collapse leaves alone) and 1 to 13 kinks as corners;
    8 to 18 field disagreements against 0 on always-closing cases. The same rings close at a higher target
    (head ring zp26: 0 of 6 at 3k, 5 of 6 at 10k).
  - One loop of spot's two-loop input at 3,000: dropped by the fold fallback in every run.
  - Not known: why those ears form, and whether removing them closes the rings (no intervention).
- Real edge loops as guides (`primloops`, private corpus entry, meshes regenerable from the script): UV sphere,
  torus, Suzanne at subdivision 2 and 4, a cube at subdivision 5, a tube; 20 loops, targets 1,000 and 4,000,
  plain + 5 one-ulp replicates, 240 runs per arm. Prediction before the runs (`/tmp/prim/prediction.md`): if
  the generated rings are the main trouble, the stack reaches 90 % or more.

  | | 0.3 (76a81ac) | stack | stack + 3 tries |
  |---|---|---|---|
  | loops closed of 240 | 186 (78 %) | 225 (94 %) | 230 (96 %) |
  | at 1,000 quads, of 120 | 77 | 105 | 110 |
  | at 4,000 quads, of 120 | 109 | 120 | 120 |
  | Suzanne, subdivision 2 / 4, of 48 each | 30 / 24 | 42 / 39 | 42 / 44 |
  | cases closing 6 of 6, of 40 | 29 | 36 | 37 |

  Second route: 192, 225, 230. Closed loops lie on the line (d95 0.03 edge). Sphere, torus, tube and
  subdivided cube are 100 % with the stack; one Suzanne loop at 1,000 quads never closes. [M, not checked by a
  fresh worker.] So the prediction holds: the generated rings were far harder than a loop along real edges
  (generated rings: 0.3 a few percent, stack 68 %). Limits: these models are all-quad and smooth, their loops
  already follow the surface's flow; a guide drawn across a sculpt is in between and is still untested.
- The axe (2,753 vertices, 18 parts, Smooth by Angle modifier, 284 edges marked Sharp on the mesh in 7 lines of
  72, 71, 44, 43, 18, 18, 18 edges; 0.3 build, add-on defaults, 5,000 quads; export and mark copy reproduced
  with the add-on's own `transfer.py` under bpy 5.3) [M]:
  - **Add-on bug, mark copy:** `transfer._copy_edge_marks` reads the marks of the *evaluated* mesh, where
    Smooth by Angle marks 1,219 of 5,320 edges Sharp. The result gets 1,770 Sharp edges (4,193 at 20,000
    quads). With the model's own 284 marks it gets 417. `_mesh_arrays` already takes the base mesh's marks
    for the remesher when the modifiers keep the edges; the copy does not.
  - **Zigzags:** on the blade (836 triangles, 230 marked edges in 4 lines) the fold fallback drops all 4 lines
    at 2,500, 5,000, 20,000 and 40,000 quads (3 of 4 at 10,000): the run that follows them is unfaithful
    (0.3: 3 bad faces against 0) or, with the stack, has 118 bad faces against 0. The quads then do not follow
    the lines and the copied marks step along them: 111 of 388 marked vertices turn a quad corner. With the
    fallback off the lines are followed (6 folded, 9 twisted faces) and 83 still step. The 3 marked rings on
    the small part are kept.
  - Geometry of those lines at 5,000 quads: the two long ones run 0.9 to 1.2 quad edges apart for 140 quad
    edges; the two shorter ones lie 0.3 and 0.6 quad edges from unmarked creases of 90 degrees or more. A
    higher target does not save them, so spacing alone is not the cause; not root-caused.
  - Same machinery as the guides (marks are hard lines, the fold fallback drops them), a different trigger: no
    decimation, no generated ring, not chance (dropped at every target).
  - Retry 3 and the stack change nothing here (the chains are open lines; the retry acts on closed chains).
- Not done: a fix for the mark copy (add-on code on master, small, wants a test with a Smooth by Angle
  modifier); the root cause on the blade; a fresh worker on the primloops numbers; a hand-drawn guide.
- What would falsify this: loops along real edges of a sculpt-like or hard-surface quad model closing no more
  often than the generated rings; the mark copy giving hundreds of extra marks without a Smooth by Angle
  modifier.
- What I did not re-check: the add-on itself inside Blender (I ran its transfer module and its export rule
  under the bpy module, not the installed extension); Kajetan's exact settings; which of the 7 marked lines he
  made by hand.
