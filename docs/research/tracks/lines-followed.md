# Track lines-followed: do the extractor's quads follow the held lines, and where is a line lost?

Asked by Kajetan on 2026-12-08 ("start a thread to look into it; the condition, if this is an actual new thing,
try to challenge it as much as possible; park it before O and X"). Worker branch `exp/lines-followed`, cut from
`exp/guide-ring-cycles` at `b2d37978`. Lane P (probe): no pipeline change, every result **unconfirmed** until the
coordinator runs the whole sets. Developed on the twelve fixtures only; the blade is not read.

## The finding to challenge
Track quad-relax-guard (`exp/quad-relax-guard`, `e4ff8ea4`, note `docs/sessions/2026-12-08-quad-relax-guard-fixtures.md`)
added after its results a line 2b: for every quad edge with both ends within `1e-9 x diag` of H (held walls of
step Z plus border edges), the length along H between its ends (shortest path in H's graph), summed, against
the length of H. It fails on all 5 `closed` fixtures that reach X (ratios 0.903, 0.974, `inf` on 3), before
and after relaxation. Read of its code (`cover_along`, before writing anything here): a quad edge that joins
two *different* held lines (for instance two held lines one unit apart, or the two sides of a thin part) has
both ends held and is summed too; that alone gives `inf` (the lines do not meet) or a ratio above 1. So 2b
mixes "a piece of H with no quad edge" and "a quad edge that is not along H". It cannot by itself say the
quads miss the lines.

What "held" is on `closed` (read from `src/AutoRemesher/tmesh.cpp`, `quadparameterizer.cpp`): a mesh edge is
flagged when it is a border edge, a hard edge with an isoline constraint (within 10 deg of the field), or
(`alignedNodeEdges`) an unflagged edge that lies exactly on a map line between two start points. An arc along a
flagged edge is critical (`held` in step Z) when the edge is aligned. On the six `closed` fixtures the record
gives `tmesh_held_unaligned` 0, `tmesh_border_unaligned` 0 and `tmesh_aligned_node_edges` 0 [M], so there H is
exactly the hard edges that got a constraint. Hard edges that got none (field more than 10 deg off, acute,
re-rounded) never reach the T-mesh; that loss is in the `crease_constraints` record, which the fixtures do not
keep (only the traced record). It is out of this track's measurement and named as such.

## Route P (second, independent check): in the map, not in 3D
Not the 3D distance to H, and no shortest paths. In the slice's triangle mesh each triangle has a place in the
plane per corner; the extractor puts a quad vertex at every whole point and a quad edge along every unit piece of
a whole line (Ebke 2013). For each held wall (a, b) of step Z that is in the slice mesh, in a triangle that has it:
1. Its image (pa, pb). *Collapsed*: pa = pb within `1e-9`. *On a whole line*: pa and pb share one coordinate
   and it is whole, both within `1e-9`. *Off*: neither.
2. For a wall on a whole line: the whole points on the closed segment [pa, pb] along the other coordinate, each
   with its 3D place (linear along the wall: the map is linear on the triangle).
3. Expected quad edges: walk H as a graph of mesh vertices; split it into pieces at vertices whose degree in H
   is not 2; along each piece, in order, the whole points found in 2, merged where two walls give the same point
   (same mesh vertex, or 3D places within `1e-9 x diag`). Each pair of consecutive whole points on a piece, a
   unit apart (the sum of the walls' image lengths between them is 1 within `1e-9`), is one expected quad edge.
   A pair not a unit apart is counted as *gap* (a stretch of H with no whole point for more than a unit:
   only possible if 1 failed somewhere between them).
4. Each whole point is matched to the extractor's vertex nearest in 3D; matched when within `1e-7 x diag`
   (the largest match distance is reported). An expected edge is *present* when both points matched and the
   two vertices form an edge of a quad.
5. *Cross edges*: quad edges whose two ends are matched whole points of H and that are no expected edge.

## Lines (written before any code of this track)
- **lines-followed-1 (reproduce).** The branch's own `tmesh_relax.py` (copied unchanged from `e4ff8ea4` into
  `tools/bench/review/2026-12-08-lines-followed/`) reproduces the five 2b ratios (0.903, 0.974, `inf` x3) on the
  `closed` fixtures, guarded arm, ratio before relaxation. If not, stop and report.
- **lines-followed-2 (is the failure real).** Route P on the 11 fixtures that reach X. Per solve: expected,
  present, missing, gap, cross edges, unmatched points. Verdicts, fixed now:
  - *real* on a solve if missing + gap >= 1;
  - *artifact of 2b* on a solve where 2b fails and route P has missing = gap = 0 and cross >= 1;
  - *route P defective* if on a `primitives` fixture (where 2b holds) route P reports missing or gap >= 1, or if
    a match distance exceeds `1e-7 x diag` on any solve. Then route P is fixed once (fix round 1) or reported
    as failed.
  - Control (damage, before any verdict is reported): on each solve with a present expected edge, delete
    every quad that holds the first present expected edge (both sides), and in a second damage every quad
    that holds the first quad edge that is no expected edge and has no end on H; route P must report exactly
    one more missing edge in the first case and none more in the second. A route that misses a damage is
    defective.
- **lines-followed-3 (where it is lost).** For every held wall, its 3D length in exactly one class, in path
  order: **Z** (held length removed or lost in step Z: `zero.count` "held walls removed", "length of held walls
  lost with zero stretches"; reported as lengths from Z's own counters, not re-measured), **N** (collapsed: the
  numbers give the stretch length zero), **S** (off: the map puts a wall of positive length off a whole line),
  **X** (on a whole line, but a missing expected edge covers it: the wall's length is counted as X when a missing
  edge's unit segment holds a part of it), **ok** (the rest). Per solve the shares of H; summed per set.
  - Second route for class N, before it is named as a cause: from the numbers alone (the T-mesh edge of the
    held arc has `x = 0` in the quantizer's dump), without the map. The two must agree wall by wall; where they
    do not, both counts are reported and N is not named.
  - Second route for class X, before it is named as a cause: the extractor's quad mesh has no vertex at that
    whole point at all (unmatched) or has the vertices but no edge; the two kinds are counted apart, and X is
    named as the extractor's only if a third route agrees: the expected edge's two whole points are joined by
    a whole line inside the slice's map (both on the same wall chain, step 3) *and* the extractor's output has
    both vertices; otherwise the loss is upstream of X and X stays inferred.
- **lines-followed-4 (reported, deterministic).** Two runs with different `PYTHONHASHSEED` give the same JSONL.

Expected, stated now: 2b's `inf` solves are cross edges between near held lines on thin parts (artifact);
whether anything real remains is open; if something is lost, I expect it in N (zero stretches), not in X.

## How to run
    python3 tools/bench/lines_followed.py run RUN_DIR SET OUT.jsonl --qex PATH/qex_map
    python3 tools/bench/lines_followed.py summary OUT.jsonl

## After the first run (2026-12-08, added after results; lines 1 to 4 above unchanged)
- **Fix round 1 (code defect, route P):** whole points given twice (the shared end of two walls) were merged
  before sorting, so a point and its copy could end up side by side and count as a `gap` of length 0. Merged
  after sorting now; the gaps were all of that kind (2 to 6 per `closed` solve, 0 after). No round left.
- **Measures added after results (reported, not pass lines):** per open piece of H, the stretch before its
  first and after its last whole point (*stub*), its share of H's length, what the end vertex is in the T-mesh
  (critical node, node that is not critical, no node), and a 3D look at the quad edge out of the end-most
  whole point (cosine with the stub). Cross edges split into those joining two different pieces of H.
- **The damage control as written was wrong once, the route right:** on ellipsoid t150 u2 deleting the two
  quads of the first expected edge removed 2 expected edges, because those two quads share two edges (a
  vertex of valence 2 on H). Line 2's "exactly one more" did not foresee that.
