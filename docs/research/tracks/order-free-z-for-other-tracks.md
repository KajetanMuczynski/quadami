# From track `order-free-z` to the numbers and step-o tracks (2026-12-08)

Asked by the coordinator: one definition of the border condition shared by step Z and the numbers track, and
one line on step Z's fold against step O. Labels: [M] measured today, [R] read today in the paper's text,
[I] inferred, not tested. Nothing here is implemented.

## 1. For `numbers-are-a-mesh`: one separation condition, not two
Words: a class is a set of lattice points laid onto each other by zero edges, rungs and point cells
(`docs/research/tracks/order-free-z.md` section 3); two things are "separated" when no class holds both.
Critical node: `dump["nodes"][n][0]`. Critical arc: an arc with flag 2 in the geometry record (`g["arcs"]`),
which step Z calls a held wall; marked lines and aligned borders are such arcs.

Proposed single definition, to live in one module that the quantizer's check, step Z's refusal and
`classes.py` all call (today each has its own, and they differ):
- S1, node to node: no class holds two critical nodes. (This is A3 in the note and in `classes.py`.) [R:
  Campen 2015 through Lyon 2019 section 5.2]
- S2, node to arc: no class holds a critical node and a point of a critical arc that the node is not an end
  of. [R: Lyon 2019 section 5.2, "any critical node or any point on a critical arc"] [M: A3 without S2 lets
  through numbers on which step Z stops at once: 10 of 53 synthetic draws, each a zero edge between a
  critical node and a node on a marked line]
- S3, arc to arc: no class holds points of two critical arcs, except where the two arcs meet in a node of
  that class. Lyon 2019 does not test this: it argues that it follows from S1 and S2 because feature and
  border arcs end in critical corner nodes [R: section 5.2.1]. **A marked ring has no corner**, so for our
  inputs that argument does not apply and S3 has to be tested itself. [I] Whether our quantizer tests it was
  not looked at today.
- S4, border: with the plan's P2 (aligned borders only) border arcs are critical arcs and border corners
  critical nodes, so S1 to S3 cover Lyon's three border conditions (critical things apart from the border;
  different parts of the border apart from each other; no border loop collapsed to a point) only if border
  arcs carry the flag and S3 is tested. The reviewer's pinch (two cells joined by a zero strip between two
  stretches of border) is an S3 failure between two border arcs; A0 to A4 and A3 pass it. [M: re-run]
  On our sets: 24 of 204 `primitives` solves have a border, none is pinched. [M, reviewer's count]
- S5, not empty: every connected part has a cell of non-zero size, and no border loop is one class.
  (All numbers zero passes everything else.) [M, reviewer's case]
Questions this leaves for the numbers thread: does the C++ check implement S2 and S3 (0 stuck on the 646
real solves fits S2 being enforced, and proves nothing); is S1 to S5 the same condition as the one that
thread is deriving for "the numbers are a mesh", or weaker (addendum 16 showed Campen's S1 is not enough).

## 2. For `step-o`: no interaction with the "fold" of step Z
Step Z's "fold" (now called a double crossing) is a fibre that crosses one zero strip twice. It is fixed by
the T-mesh and the whole numbers before step Z starts. Step O runs after Z, T and S and only moves vertices
of the map, so it cannot remove a double crossing or make the stuck case go away; only the numbers (or the
T-mesh) can, which is the numbers track: 1 of 646 real solves has one, and a quantizer that refuses or
prices double crossings would remove the case at its source. [I] What step O does receive from step Z is
its cuts (1.8 cuts per `closed` solve today), that is thin triangles along new walls: input quality, not
validity.

## 3. First reading of Lyon 2019's proof (A.3), not a review [R]
- It shows that the three kinds of arcs that cannot be collapsed (critical to critical, critical to border,
  border to border) do not occur under the free-boundary separation test, then gives termination in three
  sentences (operator 2 adds zero arcs, operators 1 and 3 remove them and lower the count of zero patches).
- It rests on S3 following from S1 and S2, which fails for rings without corners (above).
- It does not speak of a zero patch met twice by one fibre; whether the operators handle a double crossing
  was not worked out.
If the probe route is taken, this argument needs its own reader before anything leans on it.
