# Track `order-free-z`: a step Z with no order in it. Design and proof, to be read before any code

Branch `exp/order-free-z`, cut from `exp/guide-ring-cycles` at `6464e0b8`. 2026-12-08. Nothing of step Z's code
is changed by this note. Labels: [M] measured, [C] checked by a second route, [I] inferred. In the proof:
[P] proved here, [T] a textbook theorem cited from memory and not opened today, [G] a gap, named.

## 0. Status after review (2026-12-08): the proof does not stand. No code is written from this note
A fresh reviewer, whose only task was to break this note, reported the same day. Its scripts are in
`tools/bench/review/2026-12-08-order-free/reviewer/` (copied with a header and relative imports; public sets
only); its counts below are its own [M], re-run by the author only where marked. Sections 1 to 11 are left as
written, as the record of what was reviewed.
1. **L3 is false on the public sets, with no fold involved.** Z'3 says a rung or zero edge with one cell on both
   sides is no wall any more, and L3(c) says such an edge is always met forth and back. It is not: a cell can
   pass the same class twice (355 cells in 184 `closed` solves), and a zero edge can then have the cell on
   both sides from two passages. Without it the cell's region is a ring. Regions that are no disc: 148 in 140
   of 422 `closed` solves with rule C(4) alone, 98 in 91 with the reviewer's reading of rule C; `primitives`
   0 and 12. Re-run by the author: `reviewer/check_regions.py` on the 250 sphere solves of `closed`, 21 of
   7,997 cells are no disc (Euler number 0 or -1, and the complement in as many pieces). Smallest case: fixture `closed` `torus_0.03/quality-t150/u5`, cell 55. "The proof holds for any
   choice of kept wall" is false, the theorem's last paragraph starts from a region that is no disc, and
   "the proof covers stage 1 up to L3" is withdrawn.
2. **On a mesh with a border the theorem is false as stated.** A pinch: two cells joined by a zero strip whose
   one long side is half border, half cell, and the other the reverse. A0, A1, A2, A4 hold (`classes.py`
   passes it; re-run by the author, `reviewer/synth_pinch.py`), the layout is not a surface at the class the
   two cells share. Missing: a class meets the border in at most one connected piece. 0 of 204 `primitives`
   solves are pinched; 24 have classes that touch the border at two or more lattice points. [G2] is false.
3. **All numbers zero** passes A0 to A4 as worded; a cell of non-zero size must be asked for.
4. **L4**: its K holds all rungs, Z'2 cuts only some. After Z'3 one class's walls are in two or more pieces
   joined only by an uncut rung in 51 `closed` and 12 `primitives` solves: "a tree of walls" is false there.
   [G3]'s concrete rule is not a regular neighbourhood when a mesh edge joins two vertices of K without
   lying in K [I, reviewer's argument]. **L5**: a unit edge with both ends at the point is crossed twice.
5. **Prior art was misreported in section 11.** Lyon 2019 does give a proof with a termination argument:
   proposition 6.1 and appendix A.3 (re-read by the author today, text lines 815 to 823 and 1433 to 1479):
   with the free-boundary separation test no state of its three local operators is stuck, and the count of
   zero patches still to collapse falls. Its hypothesis includes what item 2 misses (border nodes and arcs in
   the separation test; a zero arc between two border nodes only if border zero arcs join them). Myles'
   "zero loop" is A1, not only A2.
6. **What stood.** The counts of `classes.py` (the reviewer's own code: 0 differences on 626 solves, same
   partition as `Zero.layout`); the fold as cause, sharpened: on the fold solve it is stuck exactly when
   strip 34 comes before strip 54 (25 of 25 in 60 shuffles; strip 33 does not matter, so the table in
   section 2 is too coarse); 0 stuck of 480 shuffled runs on 40 solves without a fold; on other whole numbers
   on the same T-meshes 14 of 19 draws with a fold depend on order, 0 of 25 without. On closed surfaces the
   reviewer could not break the conclusion (2,597 random draws: the layout is always the surface), only the
   proof. Two defects in `classes.py` with no effect on the sets (a loop at a class of one point is not
   counted; the count is b1 minus b2).
7. **New, outside the note:** on other whole numbers that pass A0 to A4 and A3, today's step Z is stuck in
   every order on 11 of 44 draws ("a zero stretch between two nodes that cannot move"). Not with the
   quantizer's numbers on the public sets. So stage 1, which keeps that code, could not hold line Zr.

### 0a. The author's check of the two heaviest claims (2026-12-08, lane P)
Script `tools/bench/review/2026-12-08-order-free/confirm_stuck.py`, rows in `out/` beside it. Unconfirmed in
the sense of the evidence rule where marked: one script, no replicate of the pipeline's own numbers involved.
- **"Stuck in every order on valid numbers" (item 7): the numbers are not valid by the published test.** [M]
  The reviewer's draws could not be re-made (same seed, 2 of 28 rows in common: its draws come from a solver
  with a time limit, and it stored no numbers), so this is a fresh sample, drawn by its code: 53 draws that
  pass A0 to A4 and A3 by the reviewer's model and by `classes.py` (0 of 53 fail there). 10 are stuck on "a
  zero stretch between two nodes that cannot move", in the reviewer's plain order and equally in step Z as
  the gate runs it (receiver first, 8 orders). In 10 of 10 the stretch joins a critical node and a node on a
  critical arc (a marked line: two held walls beside the stretch), both at one layout point, and it is there
  before any strip is handled. That is the configuration Campen 2015 and Lyon 2019 section 5.2 reject (a
  critical node at distance zero from a point of a critical arc). A3 as this note and the reviewer counted
  it looks at critical nodes only. So: step Z refuses numbers it should refuse, and the assumption list of
  this note lacks the node-to-arc and arc-to-arc conditions. Whether the 10 pass the rest of the published
  test was not checked.
- **What does remain on other numbers:** of the 28 draws with a double crossing (this note's "fold"), step Z
  as the gate runs it is stuck on 5 for other reasons (3 "a strip whose ends are not two points", 2 "a
  strip with a wall of length zero on its border that is not held"); the plain order on 13. Whether those 5
  pass the full separation test was not checked. So 8 orders do not cover double crossings in general. [M]
- **L3 false (item 1): the smallest case checked by hand, with none of the reviewer's code.** [C] Fixture
  `closed` `torus_0.03/quality-t150/u5`: cell 55's border is 308, 101, 102, 103, 104, 99, 98 and passes node
  146 twice (before 101 and after 99); strip 56 has zero edge 101 and unit edge 99 next to each other at
  146. Give the top unit of 56 to cell 55: it is glued to 55 along 99, and 101 then has 55 on both sides, at
  55's two different passages of 146. Drop 101 as a wall (Z'3) and the region closes round node 146's
  other cells (across 98 and 308): a ring. One case is enough to refute L3 "for any choice"; the counts (91
  to 140 solves) are still the reviewer's script alone.
- A word to change: "fold" here means a fibre that crosses one zero strip twice. It is a property of the
  T-mesh and the whole numbers, not of any map, and has nothing to do with folded triangles or quads. From
  now on: "double crossing".

### 0b. Is the stuck state a departure from the papers? Tested (2026-12-08, lane P)
Read for this, in full as text, no figure seen as an image: Brueckler, Campen 2023 (the PDF Kajetan attached,
24 pages) and Lyon 2019 again (14 pages). Not held: Brueckler, Bommes, Campen 2022 (QGP3D), where their
separation test is.
What the papers say [R]: Brueckler and Campen do not say that collapsing arcs first gets stuck; they say it
makes special shapes that need more operators, and put cells before arcs "if they are executable" (section
6.2). They allow a cell to be glued to itself throughout (sections 3.1, 3.2). They state, without proof,
that the resulting connectivity is fixed by the numbers and that order changes only the geometry (6.2.1),
and that every zero element is collapsed if the numbers are valid, by reference to QGP3D (6.2). Lyon's
operator 3 lays one side of a simple zero patch onto the other and asks nothing about self-contact.
What the stuck state is [M] (`stuck_state.py`, and the border printed once): on the one real solve that
depends on order, all 25 stuck runs of 60 stop at strip 54, which is 4 units long with the line P0 P1 P0 P2
P3 in the layout: a hairpin, its first two units on one layout edge. Strips 33 and 34 lie inside the bend.
Once both have been handed to 54, the inner side of 54 is T-mesh edge 96 walked from P0 to P1 and back, P0
and P1 both critical nodes. In the papers' terms that is a zero patch glued to itself along a side, a legal
state. Step Z cannot read it: N4 wants an end to be one passage of the border, a side may not pass a vertex
twice, heights are stored per vertex (`side.ht`), and a run of one T-mesh edge is read as going one way.
Interventions [M] (`read_by_distance.py`; receiver first off, one order each; ended runs judged by Z1, Z2,
Z4 with the code of `tmesh_runs.py`):

| Arm | Real solve, 60 orders: stuck / end with the lines holding | 16 draws with a double crossing, 7 orders: "ends are not two points" / end with the lines holding |
|---|---|---|
| today's reading | 25 / 35 | 45 / 46 |
| ends chosen by distance along the sides | 25 / 35 | 39 / 52 |
| and a side may pass a vertex twice | 19 / 41 | 24 / 57, with two new stuck reasons (10 runs) |
| order only: strips crossed twice by one fibre first | 0 / 60 | 7 / 84 |

(In every arm 14 of the 112 draw runs are the two draws with a cone at distance zero from a marked line,
and 7 are one draw stuck on "a wall of length zero on its border that is not held".)
What this shows:
- The author's first hypothesis of the day (only the choice of the end is ambiguous) is false: 0 of 25.
- The order dependence on the real solve is caused by reading a hairpin strip after the strips inside its
  bend were collapsed into it: with that strip first, 60 of 60 end and hold the lines. [M], second route
  on other numbers: 45 to 7 of 112.
- An order rule is not a guarantee: on the draws, 2 of the 14 double-crossing draws that are not excluded
  by the cone-to-line case stay stuck in every order. Whether those two pass the full separation test (S2,
  S3 of `order-free-z-for-other-tracks.md`) is not known.
- The root is the reading, not the order: both papers work with cells glued to themselves, step Z's data
  structure cannot hold one. Letting a side pass a vertex twice without changing that structure is not a
  fix (new stuck reasons appear).
What would falsify this: a stuck run on the real solve with strip 54 first; a draw where the twice-crossed
strip is first and the lines fail; the border of strip 54 at the stuck moment turning out not to be a disc's.
Not re-checked: the two remaining draws; the 646 real solves under the order arm (only one has a double
crossing, so only it can change); whether the cells of the 60 ended runs are the same as with index order.

What follows from it [I, not tested]: today's step Z is Lyon 2019's section 6 in outline. If its stuck states
are places where our code departs from "apply the three operators until none applies", the cheaper route is
to find that departure and lean on Lyon's proposition, not on a new construction and a new proof. To be
decided by Kajetan; the next step is a probe, not code.

## 0c. Rule H1: hairpin strips first (lane R; written 2026-12-08 before its code and before its runs)
Kajetan, 2026-12-08: "Do it", and the reading rework after it by the same workflow (plan text, code, fresh
reviewer). This section is the plan text of the order rule only.

**Words.** A zero strip's line is its layout points at whole heights, L_0 .. L_top, as N4 reads them from the
strip's long side. A *hairpin strip* is a zero strip two of whose units lie on the same two layout points:
{L_i, L_i+1} = {L_j, L_j+1} for some i < j. Every strip that one fibre crosses twice is one; the converse
fails only where the layout has two edges between the same two points.

**Rule.**
- H1a. In every order of V2 (by index, reversed, shuffled) the hairpin strips are moved to the front. Among
  themselves they keep the order they had, and so do the others.
- H1b. V1 (receiver first) is not applied while the strip being handled is a hairpin strip.
- Nothing else changes. V2's eight orders stay. A switch `--no-hairpin-first` turns H1 off, for controls only.

**Why.** Section 0b: a hairpin strip cannot be read by step Z once the strips inside its bend have been handed
to it; read first, it can. The order of collapses is free in both papers (Lyon 2019 section 6.1: "until none
can be applied anymore"; Brueckler, Campen 2023 section 6.2.1: any order within a class).
**Prior art.** None for this rule: it works round a limit of step Z's own reading (a cell glued to itself),
which the papers do not have. It is not the guarantee; the reading rework is.
**Known limits, before any run.** Two hairpin strips that lie in each other's bends are not helped. On the
16 synthetic draws of section 0b one draw stayed stuck on this message in every order.

**Lines.**
- H-G, hard: the fast gate is green. On the three sets, split arm, against the reference files of addendum
  14 (`3aceaa1a`): stuck stays 0 / 0 / 0, and line G holds for Z1, Z2, Z4, T1, T1s, T2 (no solve that held a
  line fails it).
- H-1, hard: on the three sets V2 never fires (`orders_stuck` empty on every solve). Before: once.
- H-2, hard, a check of the code and not a test of the rule (the rule was found on this solve): `closed`
  `ellipsoid_0.4_0.003/fast-t150/u4`, the pipeline's own class, one order each, first orders 2 to 201
  (the 200 shuffles): stuck 0. Control: with `--no-hairpin-first` at least one of the 200 is stuck.
- H-3, the independent test: synthetic draws with a double crossing, drawn with seed 31 after this text is
  committed, numbers stored, each run by the pipeline's class as the gate runs it (receiver first, eight
  orders), H1 off and on. Hard: no draw that ends with H1 off is stuck with it on, and every run that ends
  holds Z1, Z2, Z4. Reported: how many more end, and why the rest do not.
- Reported: hairpin strips per set; solves whose rows differ from the reference at all.

**Sets and arms.** The twelve fixtures; `axe` (workspace only), `primitives`, `closed`; split arm. No stress
arm (the rule runs in the main arm). The blade's whole gate is run again only if the blade has a hairpin
strip, because without one step Z's order, and so its result, is the same by construction.
**If the whole sets take hours here:** every solve with a hairpin strip is run, and of the others a seeded
sample of 40 per set, whose rows must equal the reference rows; the note then says "sample", not "set".
**Fix rounds.** At most two, for defects of the code. A line that fails for the method is reported.

## 0d. Rule H1: results (2026-12-08; code frozen at `cd6ae9cc`, after fix round 1)
Fix round 1 (a defect of the code, found by the fast gate's restart control): the rule sat inside
`strip_order`, which that control replaces; it now applies to whatever order is given, and its counter is
written only where a hairpin strip exists. No second round.

| Line | Result |
|---|---|
| H-G, fast gate | green, 38 members, 0 differ from the manifest (no fixture has a hairpin strip, so the fixtures are unchanged to the last character) [M] |
| H-G, three sets, split arm | stuck 0 / 0 / 0. `axe` 20 and `primitives` 204: every row equal to the reference of addendum 14, no hairpin strip. `closed` 422: line G holds for Z1, Z2, T1, T1f, T1s; Z4 and T2 on 422; the one Z1 failure is the solve that failed before [M] |
| H-1 | V2 never fires on the three sets. **The rule text's "before: once" was wrong for this arm:** in the main arm it did not fire before either; the one firing of addendum 14 was in its other-first-order arms. So H-1 holds and shows nothing new [M] |
| H-2 (check of the code) | first orders 2 to 201 on the solve the rule was found on: with H1 200 of 200 end and hold Z1, Z2, Z4; control without H1: 48 of 200 stuck [M] |
| H-3 (independent test) | 21 draws with a double crossing, seed 31 (24 asked, 21 found), as the gate runs step Z. Hard part holds: 0 draws end without H1 and fail with it, every ended run holds Z1, Z2, Z4. Reported: **H1 gains nothing here.** 12 end both ways, 6 are stuck both ways on "a strip whose ends are not two points", 3 are the cone-on-a-marked-line case [M] |

Reported: hairpin strips: 0 on `axe`, 0 on `primitives`, 3 in 3 solves of `closed` (`ellipsoid_0.4_0.003`
`fast-t150/u4`, `fast-t500/u0`, `fast-t500/u2`); exactly those three rows differ from the reference (counters
of the other order; one also in its energy counts), their lines unchanged. The other two were never stuck
in 40 first orders with or without H1. The blade has no hairpin strip, so its whole gate was not run again.

What H1 is worth, plainly: on the real sets it removes the dependence on the first order for the one solve
that had it (200 of 200 instead of 152 of 200), without leaning on V2's retries. It is not a step toward
the guarantee. Why H-3 shows no gain [M]: in all 6 stuck draws the hairpin strip is handled first and still
cannot be read: its border already passes the end's layout point twice before any strip is handled.
That is the reading limit of section 0b, and only the rework below addresses it.

What would falsify: a first order on any of the three hairpin solves that is stuck with H1; a row of
`axe` or `primitives` that differs. Not re-checked: the other-first-order arms of addendum 14 on whole
sets (only the three hairpin solves can differ; two of them were checked on 40 orders, one on 200); the
blade's whole gate (not needed by the rule text); no fresh reviewer has seen H1.

## 0e. Reading rework (rule R2): plan text, frozen 2026-12-09 before its code and runs
Replaces the draft of 2026-12-08 (in the history at `857ad37f`). Kajetan, 2026-12-09: QGP3D attached;
"remember about proofs"; and a rule for every review from now on (below).

**Read for this** [R]: Brückler, Bommes, Campen 2022 (QGP3D), all 19 pages as text from the PDF Kajetan
attached; no figure seen as an image. What it gives: the validity conditions on the numbers (section 5.3: a
link must not collapse to a point; two points on critical entities must not collapse except within the
entities that hold them; a border region must not collapse; a non-contractible cycle must not collapse),
found by a search for zero paths from every critical entity, entities being whole links and border regions
and not only their end nodes (definitions 5 and 6: a link may be a cycle). What it does not give: any
statement that a collapse procedure ends. Its feasibility proof (5.5) is that the integer program has a
solution; that a valid choice "permits" a map is argued by a mental picture (5.1), and the collapse itself is
left to Brückler, Campen 2023, which in turn points back here (its 6.2). So neither paper proves that the
collapse of a valid quantization ends; both say it does.
**The separation test used below** is the one of track `separation-checks` (`tools/bench/separation_check.py`
at `aea80e1e`, its SEP and SEP2, written from the same section 5.3; that track's own results are unconfirmed).
A draw is *valid* here if SEP and SEP2 flag nothing.

**Where the stored draws stand before R2** [M] (37 draws with a double crossing, seeds 11 and 31, numbers in
`tools/bench/review/2026-12-08-order-free/out/`; step Z as the gate runs it, H1 in):

| Step Z | valid (SEP, SEP2 clean) | not valid |
|---|---|---|
| ends, lines hold | 22 | 2 |
| "a zero stretch between two nodes that cannot move" | 0 | 5 |
| "a strip with a wall of length zero on its border that is not held" | 0 | 1 |
| "a strip whose ends are not two points" | **4** | 3 |

The 4 are the target. In each the hairpin strip is the first strip handled. Three of them (seed 11 draw
`ellipsoid_0.4_0.003/fast-t150/u2` 69; seed 31 draws `ellipsoid_0.15_0.01/fast-t150/u4` 67 and
`ellipsoid_0.4_0.003/fast-t150/u2` 67): the border passes two different vertices pinned at one end's layout
point, no vertex and no wall twice. The fourth (seed 31, `ellipsoid_0.4_0.01/quality-t2000/u2` 63): the
border passes one vertex twice. The three real hairpin solves are valid by the same test.

**Rule, in two stages. Each stage has its own lines, frozen commit and runs.**
- **R2-1 (ends by distance).** Only where N4 today gives up with "a strip whose ends are not two points":
  every pair of passages of the border, one through a vertex pinned at each end's layout point (for a strip
  whose two ends are one layout point: every ordered pair of two different passages), is tried; a pair
  reads if both sides read under R1 as they do today (`read_heights`, sides that do not touch themselves).
  Exactly one pair reads: it is taken. None: the same message as today. More than one: stuck, "a strip
  whose ends can be read in more than one way". Control switch `--no-pair-ends`.
- **R2-2 (a side that meets itself).** A side may pass one vertex more than once, and one wall twice.
  Heights, pins and runs belong to positions along the side, not to vertices or walls; a run of one T-mesh
  edge is split where its places turn. Its plan text (which functions, which lines) is written after R2-1's
  results and before its code, in this file.
- Nothing else changes: kept sides, cuts, hand-over, N2, N3, N5, V1, V2, H1.

**Lines of R2-1.**
- R2-G, hard: the fast gate's manifest is unchanged to the last character. On the three sets, split arm,
  every row equals the row of the H1 run (`cd6ae9cc`), because R2-1 acts only where step Z gave up and it gave
  up nowhere there.
- R2-D, hard: on the 37 stored draws no draw that ends today is stuck, every run that ends holds Z1, Z2,
  Z4, and no draw gets a stuck reason other than the one it has today or the new "more than one way".
  Reported: which of the 4 valid stuck draws end. Expected from the border: the three with two different
  vertices; not the fourth.
- R2-F, the independent test: draws with a double crossing from seed 41, drawn after this text is committed,
  numbers stored, split by the separation test. Hard: among the valid ones, none that ends with
  `--no-pair-ends` is stuck without it, and every ended run holds Z1, Z2, Z4. Reported: valid draws stuck
  before and after, each remaining one by name with what the border shows.
- R2-C, control: with `--no-pair-ends` the three draws named above are stuck (the test can fail).
**Fix rounds.** Two per stage, for defects of the code. A line that fails for the method is reported.
**After both stages.** A fresh reviewer on H1 and R2 together. Then whether H1 and V2 can go.
**Prior art.** Lyon 2019 section 6.1 operator 2 places things on a zero patch by quantized distance to its
ends; R2-1 does that for the ends. The papers' collapses take self-adjacent cells by construction
(Brückler, Campen 2023 sections 3.1, 3.2); no code taken (C4HexMeshing and QGP3D's code are GPL-3.0; not opened
by this thread).

### R2-1: results (code frozen at `e9750de3`; no fix round)
| Line | Result |
|---|---|
| R2-G, fast gate | green, 38 members, manifest unchanged [M] |
| R2-G, three sets | `axe` 20, `primitives` 204, `closed` 422: every row equal to the H1 run; R2-1 fires in 0 solves [M] |
| R2-D, 37 stored draws | holds: 0 draws worse, 0 ended runs failing a line, 0 new stuck reasons. Of the 4 valid stuck draws 3 end and hold Z1, Z2, Z4, the fourth stays, as written before the run. One draw that is not valid also ends now [M] |
| R2-C, control | with `--no-pair-ends` the three named draws are stuck [M] |
| R2-F, seed 41 | 15 draws found of 30 asked; 8 valid, all end with the switch off and on; hard parts hold; of the 7 not valid, 2 more end. So no valid stuck draw was in this sample: the test shows no harm and no gain [M] |

Valid draws over the three seeds: 34; stuck before R2-1: 4; after: 1.
What would falsify: a valid draw that ends with `--no-pair-ends` and not without; a row of the three sets
that differs. Not re-checked: `separation_check.py` itself (another track's script, unconfirmed there); the
draws come from a solver with a time limit, so a seed does not re-make them; the numbers are stored.

### R2-2 (a side that passes one vertex twice): plan text, written before its code and runs
**Scope.** A side of a strip may pass one vertex more than once, at different whole heights at which that
vertex is pinned (the strip touches itself in a point). **Not in scope:** a side that walks one wall twice
(a slit, the state of section 0b on the real solve with H1 off); it stays stuck with today's message "a
strip side that touches itself" and is a third stage.
**What changes in `tools/bench/tmesh_zero.py`.**
- `Side`: pins by position (`pin`, parallel to the vertices) in place of the dictionary from vertex to
  height (`ht`); `over_at(position)` in place of `over(vertex)`; a vertex on a side is named by (vertex,
  how many times the side passed it before), which stays true when a wall of the side is split.
- `read_strip`: a side with a repeated vertex is read if no wall repeats; `read_heights` then asks that
  every passage of a repeated vertex is at a whole height, pinned, at a layout point of the strip's line.
- `held_units`, `spots`, `strip`: pins, floors, cut ends and sectors go by position. For a side with no
  repeated vertex inside it every pin is what the dictionary held before (for a strip that closes on
  itself that is the top height at both ends, kept so on purpose), so nothing changes there.
- Control switch `--no-side-touch`.
**Lines.**
- R2-G2, hard: fast gate manifest unchanged; on the three sets every row equals the R2-1 run.
- R2-D2, hard: on the 52 stored draws (seeds 11, 31, 41) no draw that ends with `--no-side-touch` is stuck
  without it, every ended run holds Z1, Z2, Z4, no draw gets a stuck reason it did not have. Expected, written
  before the run: the one valid stuck draw (seed 31, `ellipsoid_0.4_0.01/quality-t2000/u2` 63) ends.
- R2-C2, control: with `--no-side-touch` that draw is stuck.
- R2-F2, independent: draws from seed 51, drawn after this text is committed; hard and reported as R2-F.
- Reported only: the real hairpin solve with H1 and V1 off, 60 shuffled orders (25 stuck on slits today).
**Fix rounds.** Two, for defects of the code.

### R2-2: results (code frozen at `36b69fc5`, after fix round 1). One hard line fails as written
Fix round 1, two defects of the code found by the fast gate: the dictionary from vertex to height was
removed although a gate control (`review/2026-12-03-step-z/damage.py`) reads it, so it is kept in step
beside the pins; and the R2-2 counter was written with value zero. No second round.

| Line | Result |
|---|---|
| R2-G2, fast gate | green, 38 members, manifest unchanged [M] |
| R2-G2, three sets | `axe` 20, `primitives` 204, `closed` 422: every row equal to the R2-1 run; R2-2 fires in 0 solves [M] |
| R2-D2, 52 stored draws | **fails as written, on 2 draws that are not valid numbers.** On the 34 valid draws it holds, and the one valid stuck draw ends and holds Z1, Z2, Z4, as written before the run. (a) seed 31, `ellipsoid_0.4_0.01/fast-t150/u3` draw 51 (SEP: S2): ends, and Z1 fails (a held wall removed). (b) seed 41, same mesh, draw 11 (SEP: S2 three times, S3s): a stuck reason it did not have, "a side whose length is not the strip's" [M] |
| R2-C2, control | with `--no-side-touch` the valid draw is stuck [M] |
| R2-F2, seed 51 | 21 draws found of 30 asked, 14 valid. Hard parts hold. One valid draw is stuck with the switch off ("a strip side that touches itself") and ends, lines holding, with it on [M] |

Valid draws over the four seeds: 48. Stuck with H1, R2-1 and R2-2: 0. Before R2: 5.

**The two failures, pinpointed by the rule for reviews below** (scripts in the workspace, not kept):
- (a) The wall that goes is of T-mesh edge 50 (critical, number 0, from node 23 to the critical node 58).
  It is removed in `hand_over`, called from `strip`, while strip 7 is handled; the strip that R2-2 reads is
  strip 0. With the switch off the run stops at strip 0 in every order tried (also with strips 6 and 7 put
  first), so the two runs cannot be compared at strip 7: **the cause is not separated** between the
  numbers (a cone at distance zero from a marked line) and the state R2-2 leaves. What is shown: the same
  function removes a held wall on the real fixture `ellipsoid_0.15_0.003/quality-t150/u2` (edge 117, while
  strip 7), where neither stage of R2 fires, with the same Z1 clauses. So the place is code R2 did not
  touch, and the behaviour exists without R2. [M]
- (b) Stuck at strip 8 after strip 0 (the touching strip) was handled first. Strip 8 first and the switch
  on: the run ends. Strip 8 first and the switch off: strip 8 is read, the run stops at strip 0. With H1
  off and the switch on, the eight orders of V2 end it after one stuck order (Z1 then fails as in (a)). So
  the new stuck reason is **H1 forcing the hairpin strip first in all eight orders**, with R2-2 letting
  that strip through: the two rules together, at `read_heights` of strip 8. [M]
What this means under the rules of this branch: the line is not changed after the result, so **R2-2 has not
passed.** Its code is on the track's branch only. For Kajetan to decide: whether draws that the separation
test rejects may count in such a line at all (they are numbers the quantizer must never give), and what to
do about H1 now that a hairpin strip can be read (H1 is still what handles the slit on the real solve).
Not done: the slit (third stage); a fresh reviewer on H1 and R2; the reported-only run of the real hairpin
solve with H1 and V1 off.
What would falsify: a valid draw stuck or failing a line with all three rules on; a row of the three sets
that differs. Not re-checked: `separation_check.py` (another track's, unconfirmed there); that "valid" by it
is what our C++ quantizer enforces.

**Two more papers looked into on 2026-12-09, for the question whether the collapse is proved anywhere** [R]:
Brückler, Campen 2026 (flexible singularities) and Brückler, Bommes, Campen 2024 (integer-sheet pump). The
text of both was extracted from the PDFs Kajetan attached and searched for proof, theorem, lemma,
proposition, termination, collapse; of the 2026 paper its introduction, related work, sections 3.3, 4.1.2,
4.2, the start of 4.3, the collapse paragraph of its pipeline and the start of 7.1 were read; of the 2024
paper its contribution and the places that cite the collapse papers. Neither states or proves that the
collapse of a valid quantization ends; the 2026 paper collapses "using generalized collapse operators"
of the 2023 paper, the 2024 paper is about computing the numbers.

**Rule for reviews (Kajetan, 2026-12-09), for this track and passed to the coordinator for all tracks.**
A reviewer who reports that something fails has to prove that it fails because of the specific algorithm
under review, and pinpoint the place: the same input with the rule's switch off and on (or the commit
before and after), the first step at which the two runs differ, and the function and line where the failing
run gives up or goes wrong. A failure that is there with the switch off is reported as "not this rule's",
with the same pinpoint. "It fails on input X" alone is not accepted as a finding.

## 1. Verdict
- The order dependence has one measured cause, and it is not the one in the brief. My hypothesis there (the
  stuck strip is "not simple" in Myles 2014's sense, and Myles' order would cure it) is withdrawn: nothing
  measured supports it.
- Cause [M], [C]: a fold. In one solve of 646 a fibre (the set of points laid onto one point of the layout)
  crosses the same zero strip twice. Step Z hands a zero strip's triangles to its neighbour, the neighbour
  can be a zero strip too, and a strip that has grown this way across a fold can no longer be read.
- Design: never hand anything to a zero strip. For every unit of every zero strip, work out from the T-mesh
  and the numbers alone which cell of non-zero size it ends up in, cut each strip only inside its own
  untouched region, and merge nodes one layout point at a time inside a small disc. No step looks at what
  another step did, so there is no order to get wrong.
- Proof: under four assumptions on the numbers, each counted (all four hold on 646 of 646 solves), the
  procedure ends and every cell of non-zero size comes out as a disc with the border the layout says. Myles'
  valence conditions are not needed for that; they are about whether the result is a mesh, which is the
  track `numbers-are-a-mesh`.
- Cost: a second rewrite of step Z. It buys the proof, not better numbers on our sets (they pass already).

## 2. What was measured
Probes, both new, both read the quantizer's dump with code of their own:
`tools/bench/review/2026-12-08-order-free/classes.py` and `fold_orders.py`.

| | Blade (20) | `primitives` (204) | `closed` (422) |
|---|---|---|---|
| Zero strips | 1,011 | 2,572 | 3,320 |
| Fibres through 1 / 2 / 3 / 4 zero strips | 3,652 / 36 / 0 / 0 | 18,244 / 79 / 0 / 0 | 17,435 / 239 / 17 / 2 |
| Fibres that cross one strip twice (a fold) | 0 | 0 | 1 |
| Classes that hold two or more nodes | 1,832 | 5,036 | 5,518 |
| A1 to A4 hold | 20 | 204 | 422 |
The one fold is in `closed` `ellipsoid_0.4_0.003/fast-t150/u4`, the one solve that depends on the order.
There the fibre from cell 55's edge 121 goes through strip 54, strip 33, strip 34 and strip 54 again to cell
39's edge 120, round critical node 91, a node with two walls ([I]: read off the sides of cells 33, 34 and 54
in the dump; the probe finds one fibre of four strips with a fold in this solve [M]).

The same solve under 200 shuffled orders, rule V1 off, one order each [M]:
| | Ends | Stuck |
|---|---|---|
| Strip 54 (the folded one) handled before strips 33 and 34 | 76 | 0 |
| Strip 33 or 34 handled first | 44 | 80 |
All 80 are stuck while strip 54 is read ("a strip whose ends are not two points"). With V1 on, 47 of the 200
are stuck. So the order matters exactly through the folded strip: an intervention on the cause, which is the
second route the evidence rule asks for. [C]
Why reading fails [I], from the code (`read_strip`): a strip's ends are found as the border vertices pinned
at the layout point of its lowest and highest lattice point. Along a fold two heights of the strip are one
layout point, and once the strip has taken over a neighbour, a second pinned vertex of that point is on its
border.
Not the cause: 177 strips in 143 `closed` solves have a line that meets one class twice, and none of those
solves is stuck in any order tried (which kinds of strips these are was not looked at).

## 3. Words
- Lattice point: a T-mesh node, or a whole place inside a T-mesh edge of length 2 or more.
- Unit: a piece of length 1 of a T-mesh edge. Zero unit quad: one unit of a zero strip (size 0 by h, h > 0);
  it has two long unit edges, one on each long side of the strip.
- Three things lay lattice points onto each other: an edge of length zero (its ends), a zero strip at every
  whole height (the two points at that height: a rung), a cell of size zero both ways (its whole border).
  A class is a set of lattice points laid onto each other; in the layout it is one point.
- Fibre: zero unit quads joined across long unit edges, z_1, ..., z_k, between unit edges e_0, ..., e_k
  (e_0 on a cell P, e_k on a cell Q, both of non-zero size, or the mesh border). In the layout all of
  e_0, ..., e_k are one unit edge between P and Q.
- Kept wall of a fibre: the one e_j that stays. Then z_1..z_j go to P and z_(j+1)..z_k go to Q: their target.

## 4. Assumptions on the numbers, each refused with a message if it fails
| | Assumption | What fails without it | Holds on |
|---|---|---|---|
| A0 | Opposite sides of every cell have equal length | there is no layout | 646 of 646 (the quantizer's own rule) |
| A1 | Every class is a tree: its rungs and zero edges, with cells of size zero both ways filled in, hold no closed path | a piece of surface, or a handle, would go to one point | 646 of 646 [M] |
| A2 | No closed chain of zero unit quads (Myles 2014's zero loop) | a fibre with no end: a tube of width zero | 646 of 646 [M] |
| A4 | Every fibre has an end on a cell of non-zero size | a zero strip between two mesh borders | 646 of 646 [M] |
A3 (at most one critical node in a class: Campen 2015's "singularities kept apart") is not needed for the
proof. It is needed for a weaker promise, that each cone stays at its own vertex. 646 of 646 [M].
Not assumed: any valence. A layout point where one or two walls meet is allowed here.

## 5. The procedure
Input: the mesh after step E, the T-mesh on it (cells as discs of triangles, edges as paths, nodes as
vertices), the whole numbers.
- Z'0. Check A0, A1, A2, A4 on the T-mesh and the numbers. Stop with the reason if one fails.
- Z'1, no geometry. Build the fibres. For each choose the kept wall by rule C. Every zero unit quad now has
  its target, a cell of non-zero size.
- Z'2, cuts, each inside one zero strip as step E left it. In a strip, at every whole height where the unit
  below and the unit above have different targets, cut a rung from one long side to the other. A rung ends
  at the node at that height if the side has one; otherwise at a vertex inside the right T-mesh edge's path,
  the same vertex for the cell on the other side of that edge, heights in order along the path (the path is
  split where it has too few vertices). Rungs of one strip are cut from the bottom up, each in the piece
  above the last.
- Z'3, labels. Every piece of every strip gets its target. Rungs and zero edges with one cell on both sides
  are no walls any more.
- Z'4, one class at a time, in a disc round it that meets no other class's disc. What is left of the class
  is a tree of walls of length zero (and cells of size zero both ways). If two or more walls of non-zero
  length end on it at different vertices and it is a node of the layout: choose a centre (the critical node
  if the class has one), lead every such wall to the centre by a path inside the disc, in the order they
  cross the disc's border, and give the triangles between two neighbouring paths to the cell the border
  arc between them lies in. If the layout point is no node (two walls, no cone), the two walls are joined
  by one path. Cells of size zero both ways are inside these discs and are given out with them.
- Z'5. Read every cell and check the lines (as now: Z1, Z2, Z4).
Rule C, the choice of the kept wall. The proof holds for any choice; this one is for marked lines and cones:
(1) a held unit edge, if the fibre has exactly one (with several, the first is kept and the others are
counted as lost, as rule R5 does now); (2) else a unit edge that ends at the class's critical node, if one
does; (3) else the same position as the fibre of the unit below, if that fibre has the same strips;
(4) else the wall on the cell with the lower index.
Deterministic: strips, fibres and classes are taken by index. Another enumeration gives other paths, never
another outcome of "does it end".

## 6. Theorem and proof
Theorem. If A0, A1, A2 and A4 hold, Z'0 to Z'4 end, and afterwards every cell of size w by h, w and h not
zero, is an open disc whose border is 2(w + h) unit walls in the cyclic order of the layout, each two
neighbours meeting in one vertex; every triangle is in exactly one such cell; no wall of length zero is left.

L1, cuts [P]. In a triangulated disc, after a point is put inside every triangle and on every inner edge, any
two border vertices are joined by a path that meets the border only at its ends; it cuts the disc into two
discs. Proof: every triangle's inner point is joined to the inner points of its neighbours through the point
on their common edge, and the triangles of a disc are connected across inner edges, so the inner points are
connected; every border vertex is a corner of a triangle and so joined to its inner point. Take a shortest
such path. That a simple arc across a disc gives two discs is [T] (the polygonal Jordan curve theorem).
Today's refinement (Q6) splits inner edges only, and "a cut with nothing below it" is the case this lemma's
inner points remove. [G1]: a zero strip whose closure touches itself (a ring) is a disc only when unfolded;
the lemma is used on the unfolded disc, and the code must build that.

L2, fibres [P]. Every zero unit quad lies on exactly one fibre, and under A2 and A4 every fibre is a finite
path with an end on a cell of non-zero size. Proof: a zero unit quad has exactly two long unit edges; a unit
edge has exactly two sides, each a cell or the mesh border. So "joined across a long unit edge" has degree at
most two, and its components are paths or closed chains. A2 excludes closed chains. A path ends at a unit
edge whose other side is not a zero unit quad: a cell of non-zero size or the border (a cell of size zero
both ways has no unit edge). A4 gives the end on a cell.

L3, after Z'3 [P, with T]. For a cell P of non-zero size let D_P be P with all pieces whose target is P.
(a) Glued only along unit walls, D_P is a disc: every piece is a disc (L1), is glued to the piece before it
in its fibre, or to P, along one unit wall, and has at most one piece glued to its far wall; a disc glued to
a disc along an arc of both borders is a disc [T]. (b) Walking round D_P one meets, for each unit edge of
P's border in order, the kept wall of its fibre (the far wall of the last piece), and between two
neighbouring kept walls a walk through the rungs and zero edges of one class: the class of the lattice
point between the two unit edges. (c) By A1 that class is a tree, so the walk reduces to the one path in
the tree between its ends; what cancels are rungs and zero edges with P on both sides, met forth and back,
and closing such a slit from its root keeps a disc [T]. So after Z'3 every triangle of a zero strip is in
some D_P, and the walls are: the kept walls, and inside every class a tree of walls of length zero.

L4, the disc round a class [T, P]. A class with what lies on it (its zero edges, rungs, cells of size zero
both ways) is a connected piece K of the mesh with no closed path that is not filled (A1). A regular
neighbourhood N of K (the triangles that touch K, after the triangles round K are subdivided twice) is a
compact surface with border that contracts onto K [T: Rourke, Sanderson 1972, chapter 3]. Its first
homology is that of K, which is zero, and the only compact connected surface with border and no first
homology is the disc [T: the classification of surfaces]. Neighbourhoods of different classes can be chosen
apart, since classes are apart [T]. [G2]: at the mesh border N is a half disc; the argument is the same but
not written out. [G3]: "subdivided twice" is the textbook's sufficient condition; the code needs a concrete
rule (split every edge that leaves K, then every edge joining two of the new points) and a check that N
is a disc.

L5, the order round a class [P]. Walk once round the border of N. By L3(b) one passes, in turn, a kept wall,
then stays inside one D_P until the next kept wall, and so on; each stay is one passage of P's border
through the layout point (a corner of P, or a point on a side of P). Each unit edge of the layout at this
point has exactly one kept wall, so it is crossed once. Two cells that follow each other on this walk are
the two cells of the kept wall between them, which is how the layout joins cells round a point. The border
of N is one circle (L4), so the cells and unit edges round the layout point form one cycle, in the order met.
(So that the layout is a surface at this point follows from A1; it is not assumed.)

L6, the star [P]. In a triangulated disc with m border vertices and a vertex inside, after refinement there
are m paths from the border vertices to the inner vertex that meet only there. Proof: the first path exists
by the argument of L1; cut along it; the disc is still a disc, with the centre now on its border; every
further path is a cut between two border vertices of the piece that holds its start (L1).

Proof of the theorem. Ends: Z'1 is a finite computation (L2). Z'2 makes at most one cut per whole height of
each strip, each possible by L1 inside a region no other step has touched. Z'4 handles each class once, in a
disc (L4), with at most one star (L6). Nothing is repeated and nothing waits for anything else. Correct:
after Z'3 the walls are as in L3. In Z'4, inside N, D_P's part is, for each passage, the region between the
border arc of that passage, the two kept walls and the tree path; it is replaced by the wedge between the
same arc and two neighbouring paths of the star: a disc for a disc along the same arc, so each D_P stays an
open disc [T]. Its border is now kept wall, path to the centre, path from the centre, next kept wall: two
neighbouring unit walls meet in the centre, and the paths are part of those walls, so no wall of length zero
is left. By L5 the order is the layout's. Every triangle of N lies in one wedge. Where the layout point is
no node, the star with two paths is one wall passing through. ∎

What the proof does not say.
- [G4] That a cell's border has enough vertices for step T to place them at distinct places (a unit wall
  that is one mesh edge, between two lattice points, is fine; a side whose walls have fewer vertices than
  lattice points is not). The path splitting in Z'2 covers rungs' ends only.
- [G5] Anything about doubles: this is about triangles, paths and labels.
- [G6] That marked lines stay on walls. Rule C keeps what can be kept; a marked piece of length zero inside
  a class is kept only if a star path runs along it. Line Z1 measures it, as now.
- [G7] Quality: where the kept walls run decides how well the quads follow the field. Not measured.
- The proof is an argument on paper, written in one sitting and read by nobody else. It should be read by
  someone who did not write it before code is built on it.

## 7. What it costs, and a way to stage it
Today, per solve of `closed` [M, from the per-solve counts at `3aceaa1a`]: 7.9 zero strips, 1.8 cuts, 17.9
contractions of a zero stretch between two nodes, 6.3 refinements. The contractions are where today's code
can give up ("a zero stretch between two nodes that cannot move", "a wall beside a zero stretch") and where
nothing is proved. In the design: about as many cuts (a rung only where targets differ), and at most as many
stars as contractions.
- Stage 1: Z'0 to Z'3 (fibres, targets, rungs inside untouched strips), with today's contraction kept for
  the classes. Removes the order between strips, and with it the fold. The proof covers this stage up to L3.
- Stage 2: Z'4 (discs and stars) in place of the contraction. Completes the proof; it is the larger part.
What stays of `tmesh_zero.py`: the mesh edits (splits, walls, labels), the path search, the reading and the
lines. What goes: strips handled one after the other, the reading of a strip by pins, rules V1 and V2.

## 8. Papers
- Myles 2014, section 7.2 (text of the PDF, 7 Dec) and the supplement (text of the PDF Kajetan attached, all 4
  pages, today; figures not seen). Used: the zero loop (A2). Not used: the order of proposition 3 (it orders
  his collapses of chains on the T-mesh; here nothing is ordered) and the valences of proposition 4 (they
  are what his joins of faces and vertices need; a star in a disc needs none).
- Campen 2015 section 5 (7 Dec): A3. Lyon 2019 section 6.1 and A.3, Heistermann 2023 appendix A (7 Dec): they
  re-embed arcs one at a time; the latter says the result depends on order. (As first written this line
  said neither proves that it ends. Wrong for Lyon 2019: see section 0, item 5.)
- Rourke, Sanderson 1972, Introduction to Piecewise-Linear Topology: cited from memory for regular
  neighbourhoods; not held, not opened. The statement used should be checked in the book.
- Is the design in a held paper? Not looked for beyond the passages above. A keyword search of the held
  texts for "fibre", "decomposition" or "regular neighbourhood" was not run.

## 9. Lines, proposed for the day it is coded (lane R; not final until an addendum fixes them)
- Zr: a solve that fails A0, A1, A2 or A4 is refused with the reason, and no other solve is.
- Zo: the result is the same, bit for bit, when the T-mesh's cells and edges are numbered in another order
  (the stress arm: shuffled numbering in place of shuffled strip order).
- Z1, Z2, Z4, T1, T1s, T2 and the slice's S1t, X1 as now; G against the last frozen commit.
- The fold solve ends; reported: cuts, stars, refinements, triangles, against today's.

## 10. What would falsify this
- A solve where A0, A1, A2, A4 hold and a cut, a disc or a star cannot be made.
- A class whose neighbourhood, built by the concrete rule, is no disc although A1 holds.
- A cell that comes out with another border than the layout's although the steps ran.
- A second cause of order dependence: a solve without a fold that is stuck in some order of today's code.

## 11. What I did not re-check
- The proof by a second reader, and the textbook statements against the books.
- Whether the two probes agree with step Z's own layout (`tmesh_zero.layout`) class by class; they were
  written separately and compared on counts only (one fold, in the solve already known).
- The fold's fibre by hand beyond the dump of cells 33, 34, 54 (the chain was derived from their sides and
  matches the probe's "deepest fibre 4").
- V1 on: which strip is being read when it is stuck (the probe's attribution is off there; only the count,
  47 of 200, is reported).
- That a fold is the only way a strip grows into something unreadable: shown on one solve.
