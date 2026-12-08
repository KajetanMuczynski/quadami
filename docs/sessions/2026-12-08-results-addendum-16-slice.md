# 2026-12-08: results of addendum 16 (a thin slice to the end) and the handover for a project

Experiment branch `exp/guide-ring-cycles`, no PR. Asked (Kajetan, 11:28): "Go for the thing slice first. And do a
design + proof, give me the link for the myles"; then (11:42) a project with parallel workers and everything
needed to start it. Plan: addenda 15 (lanes) and 16 (`b57db04c`, before any code). Code frozen at `b4ae2db3`;
the test was run once, no fix round. Labels: [M] measured, [C] checked by a second route, [I] inferred.

## The slice: S (thin), no O, X (the vendored extractor), every solve, split arm, index order [M]
| | Blade (20) | `primitives` (204) | `closed` (422) |
|---|---|---|---|
| S1t (written mesh sound, edges a quarter turn and a whole shift apart) | 20 | 204 | 422 |
| X1 (extractor returns, quads the quantizer's, mesh manifold, same topology) | 20 | 204 | 412 |
| Quads out, on the solves that extract | 54,356 | 608,079 | 404,112 |
| The quantizer's count on the same solves | 54,356 | 608,079 | 404,112 |
| X2, reported: quads with a corner turned against the face | 266 (0.49 %) | 1,693 (0.28 %) | 3,904 (0.97 %) |
| Solves with no such quad | 0 | 48 | 80 |
- Every one of the 1,066,547 quads is where the whole numbers say: the count is exact on all 645 solves that
  give a mesh. The wall edges whose two sides differ in the last bits did not disturb the extractor.
- X1's 10 failures are all in `closed`: 1 abort ("vertex rotation does not close after face generation"), 8
  meshes that are not manifold with another Euler characteristic, 1 not manifold.
- Cause of the 10, from the numbers alone [C]: `review/2026-12-08-slice/complex.py` builds the quad complex
  from the quantizer's dump (no mesh, no map) and flags a solve when the complex has an edge from a point to
  itself, two edges between the same two points, a quad with a corner twice, or two quads on the same four
  corners. It flags exactly those 10 of the 646 solves, and nothing on `primitives` or the blade. So these are
  not failures of steps Z, T or X: the numbers do not describe a mesh a file can hold. Campen 2015's validity
  (singularities kept apart, which holds on all 646) does not exclude it. This is what stage 0 was for.
- X2 is not line F: no optimisation, none of the product's cleanup. For orientation, on the blade the
  product's greedy arm has 112 and its best arm 42. The map has no triangle the wrong way round (T1), so
  these are distortion: on the blade the folded quads have a median area of 0.14 of the mean, and half of all
  quads have a shortest edge under 0.54 of their longest.
- Not measured: the length of marked lines followed.

## What this changes
- Step O is the next thing that matters for the output; the open points of step T (narrow floor, last bits
  on walls) did not show in the extractor.
- A validity rule for the numbers is needed before the quad count can be trusted on thin handles.
- The order dependence of step Z did not show here (index order only).

## Myles 2014's supplement
Read today from the text of the PDF Kajetan attached (4 pages, all of it; figures not seen). What it gives for
step Z is in `docs/research/briefs/order-free-step-z.md`: proposition 3's proof is an order rule (a simple zero
chain always exists), proposition 4's proof needs valences our inputs do not have, and the paper's way out
there is to insert cones. The design and proof asked for are not written yet.

## Handover
`docs/research/README.md` (state, rules, how to run), `docs/research/PAPERS.md` (links), three briefs, and a
research section in `CLAUDE.md` on this branch. Outside the repo, to Kajetan: the project's instructions, the
first messages for each chat, and the blade's pack (private).

## What would falsify this
- A solve the probe does not flag on which the extractor fails, or a flagged solve that extracts a sound mesh.
- A solve where the extractor's quad count differs from the quantizer's.
- A folded quad that sits on a triangle of the map with area zero or less.

## What I did not re-check
- The probe by a second author's code (asked for in the brief `numbers-are-a-mesh.md`).
- The slice with another first order, or on the snap and mix10 arms.
- Whether the 10 solves' numbers break a rule the quantizer already has (`tq_loops_under_three` is 0 on the
  fixture among them); the C++ was not read.
- The regeneration of the public run folders from `source.json`.
- No fresh disprover ran on this note.
