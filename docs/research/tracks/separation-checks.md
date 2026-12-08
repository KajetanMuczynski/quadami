# Track separation-checks: line separation (S3, S5) and the pinch, as read-only checks of the whole numbers

Asked by Kajetan on 2026-12-08 (project chat, "Yeah, do so", after the coordinator's proposal from the note
`papers-notes/2026-12-08-bruckler-campen-2023-collapse.md` in the project files). Worker branch
`exp/separation-checks`, cut from `exp/guide-ring-cycles` at `bcce921d`. Lane P (probe): no pipeline change,
no change to the quantizer or to `tmesh_zero.py`; every result **unconfirmed** until the coordinator runs the
whole sets and the blade. Developed on the twelve fixtures only; the blade is not read here.

Sources: Brückler, Bommes, Campen 2022 (QGP3D), section 5 (PDF from the project files, pdftotext); Brückler &
Campen 2023, appendices A.1 and B (the coordinator's note above); QGP3D's code (GPL-3.0, read only, ideas
described in the session note, nothing copied).

## What is built (written before the code)
One script, `tools/bench/separation_check.py RUN_DIR SET [--only NAME] [--runs]`, reading only the quantizer's
dump (`tq_dump`: final numbers). It changes nothing.

Lattice points: a T-mesh node, or a whole place inside a T-mesh edge. Classes: points laid onto each other by
an edge of length zero (its ends), a cell of width zero (rungs between its two long sides at each whole
height), a cell of height zero (the same across), a cell of size zero both ways (all of its border). Under the
numbers, the points of one class become one point. (The same identification `valid()` walks in C++.)

Critical entities (QGP3D definitions 5 and 6, Brückler & Campen 2023 definition 1, in 2D): every maximal chain
of *line edges* joined at nodes that are not critical and have exactly two line-edge ends. A line edge is an edge
flagged critical in the dump (held or border on a map line) or a border edge (an edge on one cell side only). So
a chain is open between two nodes, a loop rooted at one node, or a ring with no node that ends it.

**SEP (QGP3D condition ii, separation)**: in each class, take its critical points (critical nodes and points on
line edges) and join two of them when a line edge of length zero joins them (a zero path that stays inside the
critical entities, QGP3D's D1 u D2). A class whose critical points fall into more than one group is a violation.
Each violating pair of groups is named by what the groups hold:
- S1: both groups hold a critical node;
- S2: one holds a critical node, the other only points of entities;
- S3x: neither holds a critical node and they share no entity (two different lines touch);
- S3s: neither holds a critical node and they share an entity (a line touches itself away from itself: a ring
  pinched across, or two stretches of one border).
Within S3x and S3s, also counted: pairs where both groups are on border entities only (border separation,
Lyon 2019 5.2).

**COLL (QGP3D condition i, and iii in 2D)**: a ring or a rooted loop whose total length is zero.

**EMPTY (S5)**: a connected part of the T-mesh (cells joined across edges) with no cell of non-zero size.

**PINCH (Brückler & Campen 2023, A.1, in 2D)**: a zero element that is not on the border and whose two sides,
which the collapse lays onto each other, are both on the border:
- PE: an edge of length zero that is not a border edge, both of whose ends are border points;
- PR: a rung of a zero cell, other than its two short sides, whose two ends are border points (a node on a
  border edge, or a place inside a border edge);
- PU: a unit of a zero cell's long side on the border, laid onto a unit of the other long side that is also on
  the border.
A local test (one element at a time), unlike SEP, which is transitive over a class.

## Lines (fixed before results)
- separation-checks-1 (control, must hold): PINCH flags the reviewer's synthetic pinch
  (`review/2026-12-08-order-free/reviewer/synth_pinch.py`'s dump, built by the same numbers in the script) with at
  least one element, and SEP flags it as border-on-border; with the neck's width set to 1 instead of 0, both flag
  nothing.
- separation-checks-2 (control, must hold): a ring made to touch itself (a synthetic annulus in the script whose
  middle strip has height zero between two stretches of one marked ring) is flagged S3s; with height 1, nothing.
- separation-checks-3 (second route, must hold on the fixtures): every fixture that `numbers_mesh.py` (track
  numbers-are-a-mesh, final complex, its own gluing) counts under S3 is flagged S3x or S3s by SEP. A fixture SEP
  flags that `numbers_mesh.py` does not is reported, not a failure (the two read different objects: classes of
  the numbers against vertices of the complex).
- separation-checks-4 (report, no pass line): per fixture, SEP / COLL / EMPTY / PINCH counts next to Z1, step Z
  stuck, extraction (slice: quads equal to the quantizer's) and folded quads of the slice. Twelve fixtures cannot
  decide whether a flag predicts a failure; that is the whole sets' question (coordinator).
- No tolerance, switch or exemption is added after results; a check that misses a control is reported as failed.

## Addition of 2026-12-08, 16:35 UTC (after the fixture results above; asked by the coordinator; written before its code)
Brückler & Campen 2026 (Flexible Singularities), section 4.1.2, "non-simple features": on a cyclic feature two
non-zero stretches can collapse onto each other while their ends are already joined along the feature by zero
arcs; with no whole point inside the stretches, a search from whole points sees nothing. Their fix: double the
numbers before the search, so every non-zero arc has a point inside. SEP as written has the same blind spot.
- **SEP2**: SEP run on the numbers times two (every T-mesh edge's number doubled; classes, groups and names as
  in SEP). Reported beside SEP; SEP, its lines and its results above are not changed.
- separation-checks-5 (control, must hold): a marked ring on a torus made of two stretches of length 1 joined by
  two edges of length 0, the cell between the stretches of width 0 (the paper's inset): SEP2 flags S3s, and SEP
  flags nothing (the blind spot is real in our script). With the joining edges of length 1: neither flags.
- separation-checks-6 (must hold on the fixtures): every class SEP flags, SEP2 flags too (a fixture with SEP > 0
  has SEP2 > 0, kind for kind). Extra SEP2 flags are reported, not a failure.
