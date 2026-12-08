# Brief: when do the whole numbers describe a mesh at all?

Track `numbers-are-a-mesh`. Branch `exp/numbers-are-a-mesh`. Python on the quantizer's dump only; the C++
quantizer (`src/AutoRemesher/quadparameterizer.cpp`) is read, not changed, until the design is agreed.

## The finding (2026-12-08, slice)
Fixture `closed` `torus_0.03/quality-t150/u5`: steps Z and T pass every line, the reviewer's grid map check
holds, and the extractor aborts ("vertex rotation does not close after face generation"). From the numbers
alone (`tools/bench/review/2026-12-08-slice/complex.py`) its quad complex has an edge from a point to itself
and two quads with a corner twice: the tube is one grid edge round at one place. No mesh stored by vertex
indices can hold that, whatever the map. On the other eleven fixtures and on the blade's 20 solves the probe
finds nothing and the extractor returns the quantizer's quad count exactly. On the whole sets
(`2026-12-08-results-addendum-16-slice.md`): the extractor fails or gives a mesh that is not manifold on 10 of
422 `closed` solves and on none of `primitives` (204) or the blade (20); the probe flags those same 10 and no
other of the 646 (14 pairs of quads on the same four corners, 14 pairs of points joined by more than one edge,
4 quads with a corner twice, 2 edges from a point to itself).
So "singularities kept apart" (Campen 2015's validity, which holds on all 646 solves) is not enough.
The quantizer has a counter `tq_loops_under_three`; it is 0 on this solve.

## What is asked
1. Check the probe with code of your own (it is one author's code): build the complex another way and compare
   the four counts on every fixture.
2. State the condition exactly: which closed grid paths must have length 3 or more (or 2, with what else) for
   the complex to be a mesh that OBJ, OpenMesh and Blender can hold; whether two quads may share two edges
   (a vertex of valence 2); what Blender itself accepts. Say what the held papers say on it and how you
   searched (Campen 2015 sections 5 and 7; Lyon 2021's validity; Bommes 2013's constraints; Myles 2014's
   supplement, section 1, on tori).
3. Read what `tq_loops_under_three` counts and why it misses this solve.
4. Design, before code: the least change of the numbers that removes each case (a whole number can only
   change together with the others of its strip or loop, so that opposite sides of every cell stay equal),
   and where it belongs (a constraint in the quantizer's second stage, or a step after it).
5. A Python prototype on the dump that applies it, with the lines: the complex is a mesh; every cell's
   opposite sides stay equal; the quad count changes by what the design says and no more.
Lane P for 1 to 3, a plan file `docs/research/tracks/numbers-are-a-mesh.md` before 5.
