# 2026-12-08 · cloud thread "Make quantized numbers a valid mesh" · numbers-are-a-mesh, points 1 to 3
- Repos/commits: branch `exp/numbers-are-a-mesh`, cut from `exp/guide-ring-cycles` at `da45b7b4`. Lane P: every
  number here is from the 12 fixtures only and is unconfirmed until the whole sets are run.
- Did: points 1 to 3 of `docs/research/briefs/numbers-are-a-mesh.md`. New tools: `tools/bench/numbers_mesh.py`
  (second route for the probe), `tools/bench/numbers_consumers.py` (what Blender holds),
  `tools/bench/bench/om_faces.cpp` (what OpenMesh holds). Plan file `docs/research/tracks/numbers-are-a-mesh.md`
  (definition numbers-are-a-mesh-1 only; no design yet). Research gate GREEN at this commit (38 members).

## Point 1: the probe checked by a second route
`numbers_mesh.py` does not join points. It glues unit segments: every unit quad side lies on one unit of one
T-mesh edge, and the two quad sides on a unit are twins. A zero cell lays the units of its two long sides onto each
other, with the orientation tracked. Vertices are corner orbits across the twins, so zero edges need no rule. Same
four counts as the probe, plus checks of the map itself.

| fixture | quads | probe (complex.py) | numbers_mesh.py | V-E+F = input | valence-2 vertices |
|---|---|---|---|---|---|
| closed ellipsoid_0.15_0.003/quality-t150/u1 | 185 | a mesh | a mesh | 2 = 2 | 1 |
| closed ellipsoid_0.15_0.003/quality-t150/u2 | 238 | a mesh | a mesh | 2 = 2 | 7 |
| closed ellipsoid_0.15_0.003/quality-t500/u2 | 547 | a mesh | a mesh | 2 = 2 | 4 |
| closed ellipsoid_0.15_0.03/quality-t150/u0 | 217 | a mesh | a mesh | 2 = 2 | 4 |
| closed torus_0.03/fast-t150/u0 | 185 | a mesh | a mesh | 0 = 0 | 0 |
| closed torus_0.03/quality-t150/u5 | 291 | corner twice 2, self-edge 1 | corner twice 2, self-edge 1 | 0 = 0 | 0 |
| primitives (6 fixtures) | 935 to 1020 | a mesh | a mesh | equal on all 6 | 1 (cone), 1 (open cone) |

[M] The four counts agree on all 12 fixtures, and so do the quad counts (equal to `tq_implied_quads`). No unit is
on more than two quad sides, none is glued the same way round, no T-mesh node is split over two vertices, and no
pinch is found. Pairs of quads on the same four corners and pairs of points joined by two edges are 0 on every
fixture, so on the fixtures those two counts are compared only at zero. The pinch check (nodes joined by zero edges
that fall into different vertices) never fires on the fixtures, so it is untested.
[M] The 16 valence-2 vertices of the closed fixtures match the field's two-quarter cones one for one (nodes with
`quarters` 2: 1, 7, 4 and 4). They come from the field, not from the rounding.

## Point 3: what `tq_loops_under_three` counts, and why it misses u5
`countLoops` (`src/AutoRemesher/tmeshquantizer.cpp`, lines 612 to 646) walks `m_straight`, which exists only at
nodes that are not cyclic or have 4 quarters (line 233). It counts closed runs of T-mesh edges that go straight
through every node. [M] On u5, the edge from a point to itself is T-mesh edge 78 (x = 1, nodes 100 to 64). Its ends
are joined by zero edges 77 (100 to 141) and 67 (141 to 64), where node 141 is a cone with 7 quarters. That closed
path passes through a cone, where `m_straight` is not defined, and it turns a quarter at node 64 (a T-junction:
edges 78 and 67 have ordinals 1 and 2). The counter can see neither, so it reads 0. [M] The loop does not cut the
torus in two (`numbers_mesh.py --detail`), so it goes round the tube once. The tube is one grid edge round.
[I] Any closed grid path of length 1 or 2 that turns, passes through a cone, or crosses a cell's interior is missed
by the counter. Only an all-straight run along T-mesh edges through 4-quarter nodes is counted.

## Point 2: the exact condition
### What the consumers hold [M] (`numbers_consumers.py`, Blender 5.3.0 as the `bpy` module; `om_faces` against vendored OpenMesh)
"Add-on path" is what `addon/quadami/__init__.py` does: `from_pydata` then `validate()`.

| case | complex V E F | add-on path, after validate | Blender OBJ import | OpenMesh `add_face` |
|---|---|---|---|---|
| torus 1 x 4 (self-edges, corners twice) | 4 8 4 | changed: 4 4 0, every face dropped | 4 0 0 | heap corruption, process aborts |
| torus 2 x 4 (points joined by two edges) | 8 16 8 | changed: 8 12 4, half the faces dropped | 8 12 4 | 4 of 8 faces refused ("complex edge") |
| torus 3 x 4 | 12 24 12 | unchanged | unchanged | all held |
| cube with a valence-2 vertex | 9 14 7 | unchanged | unchanged | all held |
| pillow (two quads on all four sides) | 4 4 2 | changed: one face dropped | 4 4 1 | both held |
| fixture u5 (1 self-edge, 2 corners twice) | 291 582 291 | changed: 291 581 289, 6 non-manifold edges, 1 non-manifold vertex | 291 581 291 | heap corruption, process aborts |
| the other 11 fixtures | as built | unchanged | unchanged | all held |

The open fixtures' non-manifold edges in bmesh are their border edges (54 and 170). Those are expected and are not
counted above. On a face with a vertex twice, OpenMesh's `add_face` (release build) prints "complex vertex" and
then corrupts the heap. A writer that hands such a face to OpenMesh crashes and does not get an error back.

### The condition [I], with the checks above
Take the map of `numbers_mesh.py` to be sound: (a) of `numbers-are-a-mesh-1`, connected, oriented, more than two
quads. Then OBJ, OpenMesh and Blender hold the complex exactly as it is if and only if its edge graph is simple.
That means no closed grid path of length 1 (an edge from a point to itself) and none of length 2 made of two
different edges.
- Necessary [M by the table]: a self-edge gives a face with a corner twice. Blender drops it and leaves a hole;
  OpenMesh crashes. Two edges between the same points become one edge with four face sides when the mesh is
  stored by vertex indices. Blender then drops faces and OpenMesh refuses them.
- Sufficient [I, argument]: with a simple graph, every edge is the only one on its two ends. A vertex-index
  reader therefore gets back exactly the map's edges, each with its two faces, and every vertex is one orbit.
  The other two counts follow. A quad with a corner twice has adjacent corners equal (a self-edge) or opposite
  corners equal (two sides between the same two points: two edges, or one edge on both sides of the quad, which
  is a valence-1 vertex and again forces two edges unless the component is one quad). Two quads on the same four
  corners: orientation forces them to share all four sides (checked by listing the three cycles on four points),
  which is the pillow, a component of two quads.
- Length 3 and more is fine (torus 3 x 4, held by all three). Length 2 is never fine, whatever else holds. Two
  quads may share two consecutive edges (a valence-2 vertex, held by all three). Two quads sharing two opposite
  edges always makes a length-2 path, so that is not fine.
- Which closed paths can be that short: on the fixtures only u5's, which does not cut the surface (a tube one
  edge round). Correction after the fresh review (`exp/review-mesh-condition` 58e873dd): in a quad complex a
  closed path that cuts the surface has even length, so a length-1 path never cuts. My earlier claim that one
  needs two quarters of cone inside was wrong, though it changed nothing. [I, Gauss-Bonnet] A length-2 path that
  cuts bounds a disc that needs positive cones inside. Campen 2015's separation does not forbid that. None is on
  the fixtures.
- Borders (input from the order-free-z review, 2026-12-08): Lyon 2019 section 5.2 asks that critical entities be
  separated from the border, that border parts be separated from each other, and that no border loop collapses to
  a point. It gets this in the aligned case because QGP makes every border corner critical. [M] In our dump,
  border edges are critical (4 of 4 on both open fixtures), but border nodes are not all critical (1 of 4 on the
  open cone, 2 of 4 on the open cylinder), so Lyon's argument (non-separated arcs imply a non-separated critical
  node) does not hold for us. [M from reading `tmeshquantizer.cpp`] Nothing tests separation between border arcs.
  A pinch of two border parts at a point shows in `numbers_mesh.py` as "points made of several vertices" if a zero
  edge joins them. A pinch along a zero cell between two border edges is not detected by either builder: its
  units have no quad side, and neither builder counts that. This is a gap to close before the design (point 4).
  Neither case occurs on the fixtures.

### What the held papers say, and how I searched
Texts made with `pdftotext -layout` from the PDFs in the project files. I searched each for: non-contractible,
homotop, loop, genus, torus, self-loop, multi-edge, double or parallel edge, valence 2, simple mesh or graph,
non-manifold, degenerate. I then read the hits and the sections named below.
- Campen 2015: section 3.2 (definition 5: valid = a regular parametrization exists), 3.3, 5.2 (separation test)
  and 7.1 read. Validity there is about the map, not about the stitched mesh. Section 7.1 itself says separation
  "might not be sufficient for validity" in general. Nothing on short closed grid paths or on the mesh being simple.
- Bommes 2013 (IGM): section 3's three conditions (grid-automorphism transitions, cones on integers, positive
  triangles) are called "necessary and sufficient" for the iso-lines to "stitch to a valid quad mesh". [C] u5 is a
  counter-example if "valid quad mesh" means a mesh stored by vertex indices. Steps Z and T give it a map with
  every triangle positive (README state: T1 holds on 646 of 646; the gate is green), yet the complex has a
  self-edge. So Bommes's statement holds for a quad complex, not for a simple mesh.
- Ebke 2013 (QEx): section 2.1, input requirements = the same three conditions. Nothing on the output being simple.
  [I] libQEx builds its output in OpenMesh, which cannot hold a self-edge, so it aborts ("vertex rotation does not
  close", `thirdparty/libQEx/src/Guards.hh`).
- Lyon 2021: section 4.1 takes consistency and validity from Campen 2015 and section 4.2 is lemma 1 (separation).
  Nothing more on this.
- Myles 2014 supplement, section 1: on tori, it is about existence (holonomy; a regular quadrangulation of a torus
  is a fundamental parallelogram with integer corners, cited from another paper). It does not say whether a
  parallelogram one unit wide counts, so it says nothing on simplicity. Myles 2014 itself (section 7.2): a zero
  path is not collapsed if the collapse "results in an extended valence 2 vertex" or "a zero loop is present".
  That is a rule on the partition's zero edges, not on the grid's short cycles.
- Eppstein 2008 (missed by my search, found by the review; section 2 read afterwards in the PDF text): a quad
  mesh is defined with a simple graph, and two quads may share at most one edge or one vertex. **The condition
  is known.**
- Heistermann 2023: the only hits ("self-loops", "multiple distinct edges") are about its flow network, not the mesh.
- Lyon 2019: section 5.2 read for the border condition above.
[I, corrected] Eppstein 2008 section 2 states it (see above); my claim that no held paper does was wrong. Coudert-Osmont 2024 is not held and was not read.

## What would falsify this
- A solve where the two builders disagree on any of the four counts. Run both on the whole sets:
  `numbers_mesh.py RUN_DIR closed` and `review/2026-12-08-slice/complex.py RUN_DIR closed` (the 10 known solves
  should come out the same in both).
- A complex with a simple edge graph that Blender's `validate()` changes or OpenMesh refuses. Every extractor
  success on the whole sets with a short cycle, or failure without one, also counts.
- A consumer that holds a self-edge or a double edge unchanged.

## What I did not re-check
- The whole sets (`closed`, `primitives`, the blade): not available in this container. Every number is fixtures only.
- Blender versions other than 5.3.0 (the add-on supports 4.2 LTS and up). OpenMesh in a debug build (it asserts there).
- The sufficiency argument is mine, not from a paper, and has not been given to a reviewer.
- That "pairs of points joined by more than one edge" and "same four corners" agree between the builders at
  non-zero values: they are zero on every fixture.
- The pinch check: it has never fired, and there is no damage test.

## Later the same day: S1 to S5 of the order-free-z track against this condition (lane P, fixtures only)
Asked by the coordinator after `docs/research/tracks/order-free-z-for-other-tracks.md` (on `exp/order-free-z`).
- [M from reading `tmeshquantizer.cpp` `valid()`, lines 528 to 605] The quantizer's check starts its search
  only from critical nodes (`m_critical`). It tests S1 (another critical node at zero distance) and S2 (a point
  of a critical edge whose line does not pass through the start). It never starts from a line, so **S3 (line
  against line) is not tested**. Our "lines" are runs of critical edges joined straight through 4-armed nodes
  (lines 222 to 250). A marked ring with no critical node on it is therefore searched by nothing. S5 is not
  tested either. For S4, border edges are critical (4 of 4 on both open fixtures) but border nodes are not all
  critical, as noted above.
- `numbers_mesh.py` now also counts S1 to S3 on its map (a vertex is a class). [M] S1 and S2 are 0 on all 12
  fixtures. S3 fires on exactly one: `closed` ellipsoid_0.15_0.003/quality-t150/u2, on 2 vertices where lines
  114 and 121 touch with no shared node. At one, node 57 (an end of line 121) lies at an inner point of edge 117
  (line 114). At the other, node 81 (line 121) and node 44 (an end of line 114) fall together. This is the
  fixture that loses a held wall: the gate's Z1 shows "held walls removed: 1" and "held-lost 1" on it and on no
  other fixture. That is two routes (my map, step Z's own reading) on one solve. That S3 is the cause of the lost
  wall is [I] until the whole sets show the two always agree.
- The two conditions are independent [M on the fixtures]. u5 passes S1 to S3 (21 critical lines, no touch) but
  its edge graph is not simple. u2 has a simple edge graph but fails S3. Numbers that give a mesh with every
  marked line kept need both. S1 to S5 say the map exists and keeps the lines apart. The simple-graph condition
  says a vertex-index mesh can hold the result. Neither implies the other.
- Not checked: S5, the whole sets, and whether all 1-of-422 Z1 failures in `closed` are S3 failures. That needs
  `numbers_mesh.py` on the whole set, compared against the gate's Z1 lines.

## Whole-set result (coordinator's run, 2026-12-08)
[M, coordinator] S3 fires on 11 of the 422 `closed` solves, but Z1 fails on only 1 of them. On the blade, S3 fires
on 8 solves and Z1 fails on none. So S3 does not always agree with Z1, and S3 is not shown to be the cause of the
lost held wall: the co-occurrence on the u2 fixture is a coincidence or only part of the story. Open: what the
other 18 S3 touches do to the output's marked lines. They may be touches step Z repairs, or touches that
`numbers_mesh.py` counts wrongly (for example, two pieces of one marked curve that share no node in the dump).
