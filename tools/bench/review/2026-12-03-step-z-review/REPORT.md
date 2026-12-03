# Review of step Z (part D), 2026-12-03

The reviewer's report as it was handed back (as text; the reviewer could not write the file). Saved by the author
of step Z, wording unchanged apart from this note and the removal of the hand-back's first lines. Logs named below
are in the workspace (`/home/claude/ar-work/review_part_z/`), not in the repo.

Reviewer: fresh, did not see the work being made. Blade set (`axe`), 20 traced solves, run folder
`runs/7d1b6062a7c5+e9f4d5ca`. Labels: **[M]** measured (I ran it, number given), **[C]** checked (read in code or
data, place given), **[I]** inferred.

No mesh, picture or coordinate of the model was written anywhere; logs hold counts, indices and lengths only. No
git command that changes the repo was run; no file of the author was edited (instrumentation is by monkeypatch
inside my scripts).

What I opened and read: plan addenda 1 to 9 (lines 168-531), `tmesh_zero.py` (all), `tmesh_zero_paths.py` (all),
`tmesh_cellmap.py` (all), `tmesh_embed.py` (parse, Split.build, records; not snap, not check),
`review/2026-12-03-step-z/damage.py` (all), `quadcert.py` (lines 1-120), the dump writer in `tmeshquantizer.cpp`
(lines 648-690) and the geometry writer in `tmesh.cpp` (lines 994-1055), the author's results note
`docs/sessions/2026-12-03-results-part-d-step-z.md` (lines 60-110 only), the tails of the author's three logs. Not
opened: `gridcheck.py`, `mycheck.py`, the C++ quantizer itself.

## Verdicts (blade, 20 solves)
- **A: STANDS** (not broken by these tests). My own reader (no pins, no `Zero.read`, no `z2`) against my own
  layout: isomorphic on 20 of 20 in both arms, 4,215 cells. The author's places equal mine on 4,215 of 4,215. Five
  hand-made wrong states were caught by both checks; I found none that the author's Z1+Z2 accept.
- **B: STANDS within 3e-14, WEAKENED as an exact statement.** 435,578 / 328,474 triangles, 0 not positive in exact
  arithmetic; transitions, angle sums (1,700 cone vertices included) and cover all hold. But 1,472 of 21,002 cone
  corners are not on whole numbers to the last bit. The 12 tiny triangles sit in one 1 x 1 cell, in a chain of P4
  midpoints 18 deep where the distance from one wall falls about 4.6 times per level.
- **C: STANDS, one blind spot shown.** 7,376 paths reproduced; 325 have zero offset by the numbers (all loops). My
  own developer matches on 7,376 of 7,376. Emulated windings: 173 of 173 round cones noticed; 8 of 8 round marked
  points that are no cones not noticed. I could not build a real wound state.
- **D: failure count STANDS, stated cause DISPROVED in its main part.** x = 0 on 17 of 17 (true). But in all 17 the
  other strip side had no held wall in that unit; the code ignores a held zero piece at a strip's end. With that
  piece counted, held walls removed drop from 17 to 1, and Z1 holds on 19 of 20, Z2 and T1 on 20 of 20.

Worst thing found: the 17 losses are step Z's kept-side choice, not forced by the numbers. Addendum 9 says a side
is critical where "a held wall ends"; `held_units` (line 497) only counts `0 < height < top`. No single rule I
tried keeps all 17 (best: 16).

Second: T1 has no floor in floats. About 4 more pocket levels on a side at coordinate 1 or more would give an
exactly flat triangle (inferred from one cell).

Corrections to the author's numbers: 14 of the 17 edges are no walls at the end (length 4.661); 3 are walls again
without the held flag. Exactly one zero strip lies beside each piece, not strips on both sides.

## Claim A: step Z ends, strips gone, cells are the layout
How tested (`a_check.py`, `own_reader.py`, `own_layout.py`). `Zero(...).run()` makes the state; nothing else of
the author is called for the verdict. My reader takes only `tris`, `label`, the set of wall edges and the critical
nodes' vertices. My layout is my own construction, not quadcert's code: points and units keyed by T-mesh edge,
glued only by walking round the cells and across zero strips, node names never used for gluing; a second set of
point classes is made from the unit pairing alone (fans) and compared. The test is an isomorphism found without
any places given: round every cell the stretches between nodes with the stretch on the other side of each, the
same round every rectangle, one turn per cell, every turn of the first cell tried.

- [M] Not stuck on 20 of 20, split and snap.
- [M] 1,011 zero strips by the numbers, 0 cells zero both ways; 0 triangles carry a zero cell's name after the
  run, both arms.
- [M] My reading is my layout on 20 of 20, both arms: 4,215 positive cells, each one region, each a disc (Euler
  number 1 cut open, one border cycle), same number of stretches as its rectangle, every stretch's other side the
  layout's other side, every critical node's vertex at that node's layout point. Exactly one turn of the first
  cell fits on every solve.
- [M] The author's places (from `Zero.read`) are the places my isomorphism gives on 4,215 of 4,215 cells, both
  arms. Author's Z1 clauses other than the held ones: 0 failures; Z2: 0 failures (re-run by me).
- [M] Layout by the numbers: 54,356 quads, equal to the quantizer's on every solve; 0 units used other than once
  or twice, 0 pairs not opposed, 0 nodes at two points, 0 corners that are no node, fans = points.
- [M] Things the author's Z1 does not look at: 0 old vertices moved, 0 critical nodes on another vertex than
  step E's.
- [M] Teeth (`a_mutate.py`, 4 solves, split; author's Z1+Z2 / my reading): two cells' names exchanged, caught by
  both 4 of 4; one wall edge forgotten 4 of 4; one triangle renamed 4 of 4; a wall bulged onto a foreign node 4 of
  4; a wall bulged onto a plain vertex of another wall 4 of 4; my reading against stage I's layout caught 4 of 4.
  Two changes that leave the layout the same (a wall bulged over one inner triangle; a T-joint slid one mesh edge
  along its bar) pass both, 4 of 4, as they should.
- I did not find a wrong result that the author's Z1+Z2 accept. I did not build a wound state (see C); that Z1+Z2
  cannot see one is conceded in addendum 8 and follows from the test being combinatorial [I].

Cheating looked for [C]: none that changes a verdict.
- `Zero.run` catches only `Stuck` (line 757). Z2 is skipped when a cell could not be read, and such a solve cannot
  count as good (lines 1056-1062). Z3 skips stuck solves but prints "of N tested" (line 238).
- T1's verdict (line 1069) leaves out three counters: "cells where P4 did not end", "border vertices placed twice
  differently", "border chains with a step of length 0". All three are 0 in the author's logs, so nothing is
  hidden on the blade; they should be in the verdict.
- `fit` (line 762) returns the first turn that fits; a symmetric cell could give a false failure of Z2, never a
  false pass.
- The clause "critical nodes that are no node now" (line 831) can only fire for a critical vertex with no wall at
  all.

Not covered by the blade at all [M]: Q4 (0 cells zero both ways), every mesh-border branch (0 border half-edges),
handles (Euler number 2 on 20 of 20).

## Claim B: the per-cell map is a valid integer-grid map
How tested (`b_check.py`): per-cell maps taken from `ZeroMaps(...).run(reading).out`; everything else mine.

- [M] Cover: 432,322 mesh triangles (split) and 319,652 (snap), each in exactly one mapped cell, 4,215 cells;
  every cell's map is a disc whose border is exactly its walls; P4 changes a cell's surface area by at most
  2.1e-15 of it. Map triangles 435,578 and 328,474 (the difference is P4's 1,628 and 4,411 splits).
- [M] Area: 0 triangles not positive by the sign of the exact rational determinant of the float corners, both
  arms, all triangles. Cell area against W x H: at most 1.7e-13.
- [M] Walls: 89,175 (split) and 63,971 (snap) wall edges; across every one a quarter turn and a whole-number shift
  within 2.7e-14; turn and shift do not change along a stretch.
- [M] Angles: 217,829 (split) and 164,277 (snap) vertices, P4's included; 360 degrees, or quarters x 90 at the
  1,700 vertices of nodes with other quarters (137 with 2, 742 with 3, 786 with 5, 35 with 6); largest deviation
  7e-13 rad (split), 4.2e-12 (snap).
- [M] Quads 54,356, equal to the quantizer's on every solve.
- [M] Teeth: one inner class thrown across its cell: caught 3 of 3. One cell's places turned by one unit: caught 2
  of 3; the third is a 1 x 1 cell with its four corners as its only nodes, where the turned chart is the same grid
  map (`b_turn_look.py`), so it is no miss.

What weakens it:
- [M] Not exact. To the last bit: 1,472 of 21,002 corners of critical nodes are not on whole-number points (split;
  930 of 16,778 snap), farthest 1.4e-14; 60,709 of 89,175 wall edges have two images that are not the same; 1,376
  border classes lie off their rectangle's border (up to 2.8e-14). Rule P3 ("the same arc gives the same places in
  both cells") holds to 3e-14, not exactly. Cause [I], from `ZeroMaps.run` lines 1005-1016: `whole = sum(steps3)`
  against the running `done += step` (Python 3.13's `sum` is compensated; they differ on 642 of 2,000 random
  chains [M]), and the first node of every cell is overwritten by the last stretch's inexact end. Within the
  plan's 1e-9 (line S1) this is nothing; a later step that uses an exact predicate across walls, or trusts cones
  to be whole, must snap first.
- [M] The 12 tiny triangles (`b_tiny.py`): all in one cell of one solve (`t692/u5#82`, cell 141, 1 x 1, 37 mesh
  triangles). 18 of its 37 triangles have all three corners on one side (side 3, which holds 20 of the cell's 35
  border vertices). P4 adds 19 midpoints there; they form a chain 18 deep in which the distance from that side
  falls about 4.6 times per level: 0.026, 0.0045, ... 8.96e-14. The 12 triangles are those at depths 15 to 18.
  They are not slivers on the surface (smallest angles 3 to 33 degrees). So the cause is the uniform Tutte map on
  a pocket whose vertices all lie on one wall, not the embedding.
- [I] No floor. Side 3 is x = 0, where floats keep resolving; on a side at coordinate W or H of 1 or more the
  distance would fall under one ulp after about 4 more levels and the triangle would be exactly flat: T1 would
  fail. Snap arm: smallest 1.5e-11, 13 triangles under 1e-9.

## Claim C: line Z3
How tested (`c_check.py`; its `parts()` is a copy of the set-up in `z3`, lines 101-192).

- [M] Reproduced: 2,170 paths to critical nodes, 5,206 loops, 100 groups, 0 groups fail, 100 fix the quarter turn;
  smallest group 4 paths. Stage-I numbers (author's script, all 20): 100 of 100 groups fail.
- [M] Paths whose offset by the numbers is zero: 325, all loops (0 of the 2,170 node paths). On all 325 the map's
  offset is zero too. They cannot fix a quarter turn but would still show a map that gives a non-zero offset, so
  they test less, not nothing.
- [C] `develop` (lines 73-96) does carry a frame: at every path vertex it turns through the triangles on the
  path's left and subtracts the turn at every wall crossed.
- [M] My own developer (own turn at every crossed edge, found from the edge's two images) gives the author's map
  offset on 7,376 of 7,376 paths, difference 0.
- [M] Frame really carried: developed on the RIGHT of the path instead, the offset is the same on 287 of 287 paths
  with no cone inside them (largest difference 2.5e-14) and on 14,007 of 14,007 single traced edges; it differs on
  6,872 of 7,089 paths with a cone inside, as it must.
- [M] End frames, which Z3 does not compare: 5,371 paths in 1,869 classes (same group, same positive cell left of
  the last edge before and after); numbers and map disagree in 0.
- [C] Independence: the numbers' side uses only the traced state and x; the map's side only the final state and
  the maps. They share the path, `refined` and `Zero`'s constructor. Enough. One quarter turn per group is not too
  loose here: every group fixes it uniquely.

Can Z3 fail for the right reason? I could not build a wound final state. Instead the wound result is emulated
exactly: the final map f turned once round a closed curve c is f o T^-1, and its offset along a traced path P is
f's offset along P with c (or its reverse) spliced in at every crossing. Curves: borders of cells fattened by 1 to
3 rings of triangles, kept only if a disc with no critical vertex on its border; 205 curves.
- [M] Disc holds two or more critical nodes, a cone among them (a real winding): Z3 fails on 173 of 173.
- [M] Disc holds one critical node (the twist changes nothing): Z3 holds on 24 of 24, as it must. This is also the
  control that the splice direction is right.
- [M] Disc holds two or more critical nodes, none a cone: Z3 holds on 8 of 8: it does not notice. Reason [I]: the
  map's turn and shift round such a curve are nothing. All 8 curves touch a held wall, so a real result of this
  kind would have to move held edges and Z1's held clause would see it. That clause is the one that fails today
  (claim D).
- Not testable on the blade: winding round a handle.

Side note [M]: along 6,937 of 14,007 single traced edges the map's length is not the edge's x. No defect: only
critical nodes stay on their vertices; other T-mesh nodes move with Q5.

## Claim D: the held edges that stop being walls
How tested (`d_check.py`, `d_strips.py`, `d_intervene.py`).

- [M] Z1's held clause fails on 11 of 20 solves; 17 held mesh edges removed, all in `contract`, length 5.742
  (0.117 % of 4,913.31). Same in the snap arm.
- [M] Correction: at the end 14 of the 17 are no walls (length 4.661, 0.095 %). The other 3 are walls again, laid
  there by a later Q5 carry, with the held flag off and another T-mesh edge's kind.
- [M] Length zero in the numbers: true, 17 of 17 (final x = 0; stage I had 1 on 11 and 2 on 6). Every one is a
  single mesh edge and a whole T-mesh edge with the critical flag.
- [M] What the piece is: one end is a critical node on 16 of 17 (quarters 6 on 13, 5 on 2, 3 on 1), the other a
  plain node that before step Z had exactly one other wall, not held, x > 0. So it is the last piece of a marked
  line, with the trace running on from its free end. 15 of the 17 have the same length 0.3604.
- [M] Total: 98.07 of 4,913.31 held length (2.00 %) lies on T-mesh edges with x = 0; 728 of 4,348 held T-mesh
  edges; 866 of 22,919 held mesh edges.
- [M] The author's picture is wrong in one detail: before step Z exactly one of the two cells beside the piece is
  a zero strip (17 of 17), not strips on both sides. The piece lies in the zero run at that strip's end.

Is it a property of the numbers? No, for 16 of 17 at least.
- [M] In 17 of 17 the strip side that starts at the piece's plain end was not kept in the unit next to the piece,
  and the other side had no held wall in that unit. What decided: "nearest critical thing" on 13 (the other side's
  nearest held unit or node is 1 to 4 units away), "nothing critical, first side" on 4.
- [C] The code counts a held wall of length zero as critical only strictly inside a side (`held_units`, line 497:
  `0 < lo < top`) and never sees one in the end run, because the end runs are cut off before the sides are built
  (`read_strip`, lines 443-469). Addendum 9 says a side is critical at a whole height "if a critical node is
  pinned there or a held wall ends there", with no exception for heights 0 and top. Its "one change" paragraph
  ("exact rule as coded") names only held units and critical nodes. The addenda do not settle the strip's ends;
  the code took the reading that loses the piece.
- [M] Intervention (`d_intervene.py`, split arm, all 20; only `held_units` is wrapped): a held wall of length zero
  at the strip's end counts as a critical thing of the side whose end vertex is its plain end. Result: not stuck
  on 20 of 20; held walls removed 1 instead of 17; author's Z1 holds on 19 of 20 (was 9), Z2 on 20 of 20, T1 on 20
  of 20 (434,928 triangles, 0 not positive); my reading is my layout on 20 of 20. The pieces stay walls with their
  flag, as the start of the stretch that runs on from them, not as quad edges of their own.
- [M] The one left (`t2770/u4#74`, T-mesh edge 778, a strip one unit long) is kept with the other preference on
  ties (`--swap`); over all 20 that preference loses 4 pieces in 4 solves. So every one of the 17 is kept by one
  of two variants; I found no single rule that keeps all 17.
- [C] The rule that removes the piece ("it carries nothing and the stretch goes", `contract` lines 733-740) is not
  in the addenda; addendum 9 calls such a stretch stuck. It came in after the first run (commit `8394e57f`, named
  as fix round 1 in the results note). It is counted honestly and Z1 fails on it.

## Other things found
- [C] Addendum 7 promised `gridcheck.py` on the result as the second route. It was not run (the results note says
  so). Until this review "valid integer-grid map" rested on T1, which tests areas and the quad count only.
- [C] Q7 says a cell's vertices at the mesh's border are nodes; `nodes()` (line 655) makes a border vertex a node
  only if its wall count is not 2. No border on the blade, so untested.
- [C] `z2` builds its layout by a copy of quadcert's gluing inside the author's file (lines 837-900); compared
  with quadcert lines 20-57: same unions.
- [M] The intervention changes other counts too (switches of the kept side 24 to 129, 571 sides marked), so it
  shows the loss is avoidable; it is not a finished rule.

## What would falsify this review
- A: my layout and quadcert's share the definition that a zero strip glues its long sides point to point the
  opposite way. If that were wrong, both agree and both are wrong. Against it: B uses no layout and passes, and
  the quads equal the quantizer's.
- A: a state that is wrong in the combinatorics and passes my reading. None of my 5 damages did.
- C: the emulation rests on "the wound map's offset along P is the map's offset along the spliced path". A
  hand-built wound state with cones inside the curve that Z3 accepts would falsify "173 of 173".
- D: if "kept as a wall" must mean more than "its mesh edges are walls with the held flag, on a stretch of
  positive length", the intervention does not count. Also if its result fails a line I did not run on it (Z3, the
  snap arm).

## What I did not check
- `primitives` and `closed`; the mix-10 arm; anything in C++; step E and the quantizer (taken as given).
- Z3 and the claim C tests on the snap arm; the intervention on the snap arm; Z3 or my grid-map check on the
  intervention's result.
- A wound final state built for real; winding round a handle; Q4; every mesh-border branch.
- The cause of the last-bit differences by an intervention (read from the code; counts fit).
- The reference shapes (`tuv`) through step Z and P4; the author's `damage.py` was read, not re-run.
- Whether a deeper pocket than the blade's occurs on other sets.
- Every number is one run. Step Z is deterministic, but nothing was repeated on perturbed inputs.

## Commands (each 1 to 2.5 minutes, one at a time, `nice -n 10`)

    cd /home/claude/ar-work/review_part_z
    R=/home/claude/quadami/tools/bench/review/2026-12-03-step-z-review
    python3 $R/a_check.py --arm split --compare      # a_split.log   (--arm snap: a_snap.log)
    python3 $R/a_mutate.py --limit 4                 # a_mutate.log
    python3 $R/b_check.py --arm split                # b_split.log   (--arm snap: b_snap.log)
    python3 $R/b_check.py --limit 3 --damage flip    # controls: flip, turn
    python3 $R/b_tiny.py
    python3 $R/c_check.py --twists 12                # c_split.log
    python3 $R/d_check.py --verbose                  # d_split.log   (--arm snap: d_snap.log)
    python3 $R/d_strips.py                           # d_strips_split.log
    python3 $R/d_intervene.py                        # d_intervene_split.log  (--swap: ..._swap.log)
