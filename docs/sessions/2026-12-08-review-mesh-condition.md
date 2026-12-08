# 2026-12-08 · cloud thread "Try to break the mesh condition" · review of numbers-are-a-mesh points 1 to 3
- Repos/commits: branch `exp/review-mesh-condition`, cut from `exp/numbers-are-a-mesh` at `072a2f84`. Reviewer
  only: no pipeline change, no edit to the track's files. Scripts and their output:
  `tools/bench/review/2026-12-08-mesh-condition/` (`enumerate_maps.py` -> `enum_output.txt`, `discs_output.txt`;
  `synthetic_tmesh.py` -> `synthetic_output.txt`, run on the 12 fixtures unpacked by `research_gate.unpack_fixtures`).
- Claim reviewed (coordinator's wording): quantized T-mesh numbers give a valid quad mesh, stored by vertex
  indices, exactly when the quad complex's edge graph is simple (no closed grid path of length 1 or 2); length 3
  and valence-2 vertices are fine. Sources: the session note `2026-12-08-numbers-are-a-mesh-points-1-3.md` and
  definition numbers-are-a-mesh-1 in `docs/research/tracks/numbers-are-a-mesh.md`.

## Verdict
| part | verdict |
|---|---|
| Non-simple -> not held by a vertex-indexed reader | **not broken** [C]: every non-simple map up to 4 quads (closed) and 3 quads (open) fails the storage model; necessity is close to a tautology (a double edge always loses an edge, a self-edge always gives a face with a corner twice) |
| Simple -> held, with "connected, oriented, more than two quads" (session note) | **not broken** [C]: 0 counter-examples in every orientable map up to 4 quads closed, 3 open |
| Definition numbers-are-a-mesh-1 as written ((a) and (b) and (c)) | **broken** [M]: the one-quad sphere passes (a), (b), (c) and has a face with a corner twice. (c) excludes only the pillow; "more than two quads" from the note is not in the definition |
| "Exactly when the graph is simple" (coordinator's wording, no size or orientation premise) | **broken** [C]: one-quad sphere (simple, fails); pillow (simple, fails); 128 non-orientable 3-quad maps (simple, fail) |
| "Length-1 path that cuts the surface needs >= 2 quarters of cone inside" (note, Gauss-Bonnet bullet) | **wrong, harmless** [C]: such a path cannot exist at all (parity below). A self-edge never cuts the surface |
| Novelty | **not new as a condition** [M, PDF text]: Eppstein et al. 2008, section 2, already defines a quad mesh with "(V, E) forms a simple connected undirected graph", and asks for more than the track does |

## 1. Exhaustive small maps (`enumerate_maps.py`, independent of `numbers_mesh.py`)
Every gluing of the sides of F quads (an involution; fixed points are border sides; for non-orientable maps
each pair also glued with or without a twist), vertices as corner orbits, connected maps only. C = (b) and (c)
of the definition. H = a storage model written here: 4 different corners per quad, no directed side twice, the
same edge count after reading faces by vertex indices, no two quads on one vertex set (what Blender's
`validate()` merges), every vertex link one piece. [M] numbers from `enum_output.txt`:

| maps | C and H agree | C holds, H fails | C fails, H holds |
|---|---|---|---|
| closed orientable, F = 1 | 1 | **2** (the one-quad sphere, two labellings) | 0 |
| closed orientable, F = 2, 3, 4 | 96; 9,504; 1,880,064 | 0 | 0 |
| open orientable, F = 1, 2, 3 (includes closed ones) | 8; 664; 119,232 | 2 at F = 1 (same sphere) | 0 |
| closed non-orientable, F = 1, 2, 3 | 9; 1,344; 570,112 | **128** at F = 3 (e.g. faces (0,1,2,3), (1,0,2,3), (1,2,0,3): a directed side twice and two quads on one vertex set) | 0 |

[C] The map's own soundness is not tested here: every enumerated map is a sound surface by construction, so this
tests (b)+(c) <=> storage, given (a). The non-orientable cases are outside the premise; (a) asks for
orientability and `numbers_mesh.py` counts "units glued the same way round", so the definition does catch them.
[I] Sizes 5 and up were not enumerated (Python, 2M maps take 3 minutes at F = 4). Every failure found is at
F <= 3, and the session note's argument covers F > 2; I found no gap in that argument.

## 2. The one-quad sphere through the track's own script (`synthetic_tmesh.py`)
A T-mesh of one 1 x 1 cell whose sides are glued in pairs (two edges, three nodes): quad (R, P, R, Q), R of valence 2,
P and Q of valence 1. [M] `numbers_mesh.build`: no check of (a) fires (V - E + F = 2, no split node, no pinch,
orientable), no self-edge, no double edge, one quad, so not a pillow. It counts "quads with a corner twice: 1"
and "vertices of valence 1: 2". So the script flags it, but definition numbers-are-a-mesh-1, which point 5's
lines will use, calls it a mesh. [I] A face with a corner twice is what Blender drops and OpenMesh crashes on
(the note's own table; I did not run the consumers on this case).
Reachable? [I] It needs two 3-quarter cones (valence 1) and the whole input quantized to one quad; Myles 2014
(section 7.2) treats valence-1 vertices as a degeneracy to avoid. Unlikely in practice, but the definition is
meant to be a guarantee. Smallest repair: add "and more than two quads" (or "no vertex of valence 1") to (c),
before any result of point 5. That is the track's decision, not mine.

The same storage model on the 12 fixtures' complexes (`synthetic_output.txt`) agrees with the note: held on 11,
u5 fails ("corner twice", "directed side twice"), and u5 is the only non-simple one.

## 3. Short closed paths: what can and cannot cut the surface
- [C, proof and enumeration] Every closed grid path that cuts the surface in two has even length. One side is a
  quad complex whose border is the path; it has 4F sides, two per inner edge and one per border side, so the
  border length is even. This is Eppstein 2008's own count in the proof of lemma 1 ("2|E| - B = 4|Q|"), so it is
  not new (checked against Kajetan's 2026-12-08 rule on new mathematics: nothing in this review is new
  mathematics, so nothing here is kept private). A self-edge (length 1) therefore never bounds a disc or any piece, on any genus.
  `discs_output.txt`: no disc with a border of length 1 for F <= 3 (none can exist for any F).
- [C] A disc bounded by a closed path of length 2 through a and b has inner valence defect exactly k_a + k_b
  (quarters), where k is the number of its corners at a and at b (Gauss-Bonnet, every side straight). The
  enumeration matches: k = (1, 2) gives 3, k = (1, 3) gives 4; least found for F <= 4 is 3. The note's ">= 2
  quarters" for length 2 is the right bound.
- So the note's "a length-1 path needs at least two quarters of positive cone inside" should read: a length-1
  path is always non-separating (like u5). Short cycles round a pair of close cones are length 2, not 1.

## 4. Valid for whom: the definition is weaker than the held literature's
[M, PDF text] Eppstein, Goodrich, Kim, Tamstorf 2008 (Motorcycle Graphs), section 2, "abstract quadrilateral
mesh", requirements that "encapsulate the requirement that the mesh must form an orientable manifold": (V, E) a
simple connected graph; each quad an oriented 4-cycle; each edge in one or two quads; **any two quads share a
single edge, a single vertex, or nothing**; shared edges oppositely oriented; vertex fans connected.
- The simple-graph part is the track's (b). So the condition is not new as a requirement on a quad mesh. [I] It
  is also standard for half-edge structures built from face lists (an ordered vertex pair names one half-edge);
  no held paper states that as a theorem, and I did not look outside the held papers.
- Eppstein's fourth rule is stricter: it forbids valence-2 vertices (two quads sharing two edges) and two quads
  sharing two opposite corners. [M] Every simple closed map with 3 or 4 quads breaks it (64 of 64, 2,304 of
  2,304), and 16 of 32 and 1,792 of 2,560 open ones at F = 2 and 3. The track allows valence-2 vertices on
  purpose (the field makes 16 on the fixtures). Myles 2014 (section 7, proposition 4) also keeps partition
  vertices at extended valence 3 or more. So "valid" here means "a vertex-indexed reader holds it", not "a quad
  mesh" in Eppstein's sense; the track should say which one point 5 promises.
- What may still be new [I]: stating it on the quantized numbers (closed grid paths of length 1 and 2 through
  cones and T-junctions) and the finding that `tq_loops_under_three` misses u5's kind. No held paper does that.
  Bommes 2013's "necessary and sufficient ... to stitch to a valid quad mesh" holds for a quad complex, not for a
  simple mesh; I agree with the note's reading (u5).

What was opened and how: `pdftotext -layout` of the 16 PDFs in `/mnt/project-files/papers/`, keyword search
(multi-edge, multiple/parallel edges, self-loop, loop edge, simple graph/mesh, polyhedral, non-manifold,
2-manifold, half-edge, degenerate quad/face, valence 1/2); hits read in context. Eppstein section 2 read in full
from `pdftotext` (pages 2 to 3, without `-layout`, since the two-column layout hides the list). Myles 2014 section
7.2 and supplement property 3 read around the hits. The four unnamed PDFs at the top of the project files have
the same sizes as Myles 2014, Shen 2019, Pietroni 2021 and Heistermann 2023 and were not opened separately.

## Attacks that found nothing, or that I could not run
- Borders [C, F <= 3 exhaustive]: no disagreement with borders. A double edge on the border always merges two
  border sides into one inner edge, so it changes the edge count and is caught.
- The note's open gap (pinch along a zero cell between two border edges) [I]: dropping such a zero strip cuts the
  surface along an arc from border to border, which raises V - E + F by 1, so (a)'s Euler test catches it unless a
  second defect cancels it. Not built as a T-mesh; untested.
- Cuts along a closed path that keep V - E + F (cutting a torus along a meridian) [I]: any such path runs through
  a T-mesh node, whose corners then fall into two vertices, which (a) catches. Not built; untested.
- Point cells (width and height 0) get no gluing in `numbers_mesh.py` (`pairs = ()`); their nodes are joined only
  by the pinch check. I argued one ring of cells round a point cell closes into one vertex, but built no case.
- Not run: T-mesh-level synthetic cases beyond the one-quad sphere (zero cells, pinches, higher genus); Blender
  and OpenMesh on the new cases; maps with 5 or more quads; the whole sets.

## What would falsify this
- A sound, orientable map with more than two quads, a simple edge graph, and a face with a corner twice, a
  directed side twice or two quads on one vertex set (my enumeration says none up to 4 quads).
- A disc bounded by a closed path of odd length.
- A held paper that states the condition on quantized numbers; or a reading of Eppstein section 2 in which the
  simple-graph rule is not part of the definition.

## What I did not re-check
- The consumers (Blender, OpenMesh): taken from the note's table; the storage model here is my own stand-in.
- Whether (a) as coded in `numbers_mesh.py` is complete (pinch, point cells); only the one synthetic case went
  through it.
- Whether any whole-set solve has a valence-1 vertex or a tiny component.
