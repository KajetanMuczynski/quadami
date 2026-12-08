# 2026-12-08 · cloud thread "Add line separation and pinch checks" · track separation-checks, fixtures

- Branch `exp/separation-checks`, cut from `exp/guide-ring-cycles` at `bcce921d`. Plan and lines (written and
  committed before the code, `7a7e44c`): `docs/research/tracks/separation-checks.md`. Lane P: read-only, no
  pipeline change, every result **unconfirmed** until the whole sets are run.
- Built: `tools/bench/separation_check.py` (one script, reads the quantizer's dump only):
  SEP (QGP3D condition ii: S1, S2, S3x two lines, S3s a line onto itself, border on border), COLL (a ring or
  rooted loop of length zero), EMPTY (a part with no cell of non-zero size, S5), PINCH (Brückler and Campen 2023
  A.1 in 2D: PE zero inner edge between two border points, PR inner rung of a zero cell between two border
  points, PU border unit laid onto border unit). `--controls` runs lines 1 and 2.
- Labels: [M] measured by a script here, [C] checked by a second route, [I] inferred, [R] read.

## Results on the twelve fixtures

    python3 tools/bench/separation_check.py --controls
    python3 tools/bench/separation_check.py FIXTURES closed --runs      # and primitives

| Line | Result |
|---|---|
| separation-checks-1, pinch control | holds [M]: the reviewer's Z-shaped sheet with neck 0 gives PR 1 and SEP S3s, border on border; neck 1 gives nothing |
| separation-checks-2, ring control | holds [M]: a marked ring on a torus laid onto itself (gap 0) gives S3s 1; gap 1 gives nothing |
| separation-checks-3, second route | holds [C]: `numbers_mesh.py` (exp/numbers-are-a-mesh `f5314cdd`, own gluing on the final complex) flags S3 on one fixture, `closed` ellipsoid_0.15_0.003/quality-t150/u2, 2 vertices; SEP flags the same fixture and no other, 2 classes S3x |

Line 4, per fixture (failures from `tmesh_zero.py --map --runs`, arm split, and `tmesh_slice.py` with `qex_map`
built from this checkout):

| Fixture | SEP | PINCH | COLL / EMPTY | Z1 | stuck | extraction | folded quads (slice) |
|---|---|---|---|---|---|---|---|
| closed ellipsoid_0.15_0.003 t150 u1 | 0 | 0 | 0 | holds | no | ok | 11 |
| closed ellipsoid_0.15_0.003 t150 u2 | **S3x 2** | 0 | 0 | **fails** (held wall removed) | no | ok | 7 |
| closed ellipsoid_0.15_0.003 t500 u2 | 0 | 0 | 0 | holds | no | ok | 7 |
| closed ellipsoid_0.15_0.03 t150 u0 | 0 | 0 | 0 | holds | no | ok | 5 |
| closed torus_0.03 fast-t150 u0 | 0 | 0 | 0 | holds | no | ok | 0 |
| closed torus_0.03 quality-t150 u5 | 0 | 0 | 0 | holds | no | **fails** (QEx abort) | n/a |
| primitives (6 fixtures) | 0 | 0 | 0 | holds | no | ok | 0 to 3 |

[M], one replicate, unconfirmed. Read: on the fixtures SEP fires exactly on the one Z1 failure, and on nothing
else; the extraction failure (u5) is the edge-from-a-point-to-itself case of track numbers-are-a-mesh, not a
separation failure [M: `numbers_mesh.py` counts 1 such edge there, SEP 0]; folds do not line up with any flag.
PINCH fires on no real fixture (the two with a border, open cone and open cylinder, have no zero element at the
border) [M]. Twelve solves cannot say whether a flag predicts a failure; that is the whole sets' question. The
coordinator's whole-set count (S3 on 11 `closed` and 8 blade solves by `numbers_mesh.py`, Z1 failing on 1)
already says S3 is not by itself a cause of a Z1 failure.

## Addition: SEP2, doubled numbers (Brückler & Campen 2026, 4.1.2), same day
Asked by the coordinator after the results above; plan text `3dbe78b` before the code. Read: BC26 section 4.1.2
(pdftotext of the project-files PDF, the paragraphs "Searching the integer-grid graph" and "Non-simple
features"; the inset not seen as an image) [R]. On a ring, two stretches of length 1 whose ends are already joined
along the ring by zero edges can be laid onto each other with no lattice point inside them; SEP misses it. SEP2
runs SEP on the numbers times two.

| Line | Result |
|---|---|
| separation-checks-5, the paper's inset as a dump | holds [M]: joins of length 0 give SEP nothing, SEP2 S3s 1 (the blind spot was real in SEP); joins of length 1 give nothing on either |
| separation-checks-6, SEP2 covers SEP on the fixtures | holds [M]: u2 has SEP S3x 2 and SEP2 S3x 3 (one more class, a half point of the same collapse [I]); every other fixture 0 on both |

For a border loop the same blind spot is also closed by PU (a border unit laid onto a border unit) [I: by
construction; no control of its own]. SEP2 costs a second pass over a lattice twice as fine.

## What QGP3D says (paper first, code second) [R]
- Critical entities (definitions 5, 6): singular links, a maximal chain of singular arcs through regular nodes,
  "may connect two singular nodes, form a loop rooted at one singular node, or form a cycle"; boundary regions.
  In 2D the chain of marked or border edges through regular nodes; that is how the script builds entities.
- Condition ii (5.3.2): two critical points must not collapse "except within each of their containing critical
  entities": a zero path between p1 and p2 violates when it is not contained in D1 u D2, with D_i the
  intersection of the entities that hold p_i. So a ring pinched onto itself across a strip **is** a violation
  (both points on one ring, the path leaves the ring). This answers the open question of the collapse note.
  The search text of 5.4 says paths inside D1 u D2 "are not discovered" because the forest has no arcs in c and
  is monotone; it does not say how a return to c *outside* c is found. The code does find it [R code]: from each
  start (critical node, each node of a link's arcs, the inner whole places of each arc of length 2 or more) it
  first walks the zero paths that stay inside the start's own link and the links sharing its end nodes, and
  flags any critical node, arc or patch reached later that is not in that set, the start's own link included.
- Condition i (5.3.1): a link must not collapse to a point: sum of its lengths > 0; the code adds this only for
  links that are cycles or loops (an open link between two nodes is covered by condition ii). COLL here.
- Condition iii: a boundary region must not collapse to a point or curve; in 2D a border loop, COLL again.
  Condition iv (non-contractible cycles) is not checked here; the paper calls it practically irrelevant except
  for a regular torus (5.3.5).
- Search from lines as well as nodes: the code starts from every node of every link arc and from inner whole
  places of every arc. The script does the same by building classes over every lattice point (exhaustive, not
  lazy). [I] On a 2D T-mesh with non-negative numbers, "distance zero in a q-chart" between two points reached
  only through cells of non-zero size cannot happen without the chart overlapping itself, so classes from zero
  elements give the same pairs; not proved.

## Quantizer change this points to (described, not built)
`valid()` in `src/AutoRemesher/tmeshquantizer.cpp` starts its search only at critical nodes, and refuses a
critical node or a point of a line that the start is not on. To test S3 it would need [I]:
1. Border edges counted as line edges (today only `edge.critical`, held or border on a map line; most border edges
   are, the dump has no case of one that is not on the fixtures).
2. Starts at every whole place of every line edge, not only critical nodes; a start may reach the points it can
   reach along zero line edges of its own entity (QGP3D's D), and nothing else that is critical.
3. Links that are rings or rooted loops: total length kept > 0 (cheap, one sum per link).
Cost [I]: a search per lattice point of every line after every accepted stage II step; a class-based check
updated only around the strip just applied would keep it near today's cost. The pinch rule (PINCH) needs no
separate code once border edges are lines: on the controls SEP also flags the pinch (border on border). The
two can differ: PE flags a zero inner edge between two border nodes that a zero border edge already joins,
which SEP does not count; such a case was not seen.
Whether stage II then gets stuck more often, or the quad count grows, on the 11 `closed` and 8 blade solves, is
unmeasured.

## Not new mathematics
The checks are QGP3D's and Brückler and Campen's rules transcribed to 2D. Nothing written to
`private/discoveries/`.

## For the coordinator
Whole sets: `python3 tools/bench/separation_check.py RUN_DIR SET` (prints SEP and SEP2) (one line per flagged solve, totals at the end;
0.05 s for the six `closed` fixtures together). Compare the flagged set with Z1 failures (`tmesh_runs.py`), extraction
failures and folds (`tmesh_slice.py`); and against `numbers_mesh.py`'s S3 set (separation-checks-3 on the whole
sets). Register rows for QGP3D 2022 and Brückler and Campen 2023 are added in `docs/READING-REGISTER.md`
(new section at its end).

## What would falsify this
- A whole-set solve where `numbers_mesh.py` counts S3 and SEP does not (the second route breaks).
- A pinch (two stretches of border made one) on a whole set that neither PINCH nor SEP flags, or a flag on a
  solve whose extracted mesh is manifold along the border at that place.
- A reading of QGP3D 5.3.2 under which a link meeting itself away from itself is allowed.

## What I did not re-check
- The whole sets and the blade (not run, by the brief).
- QGP3D outside section 5 (keyword search only); its code beyond `StructurePreserver.cpp`'s start and stop rules.
- Whether every `closed` and `primitives` border edge is flagged critical in the dump (the script counts border
  edges as lines either way).
- The [I] claim that zero-element classes equal QGP3D's zero-distance pairs in 2D.
