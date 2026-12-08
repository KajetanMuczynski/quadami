# 2026-12-08 · track lines-followed · do the quads follow the held lines? (fixtures, lane P)

- Branch `exp/lines-followed` from `exp/guide-ring-cycles` at `b2d37978`. Plan and lines before code:
  `docs/research/tracks/lines-followed.md` (`ac814d0`). Code: `tools/bench/lines_followed.py` (route P); the
  quad-relax-guard script copied unchanged from `e4ff8ea4` to `tools/bench/review/2026-12-08-lines-followed/`
  for line 1. No paper opened for this note; Campen 2015 section 9.1 is cited through our own notes of 12-01/12-02.
- Run: `qex_map` per `bench/qex_map.cpp` (Release, bundled TBB); fixtures by `research_gate.unpack_fixtures`;
  `PYTHONHASHSEED=1|2 python3 tools/bench/lines_followed.py run FIXTURES SET OUT.jsonl --qex qex_map --damage`,
  then `summary`. JSONL in project files `lines-followed/`. **Fixtures only, one replicate: unconfirmed.**

## Verdict
The quads do not miss the held lines on the fixtures. quad-relax-guard's line 2b fails for two reasons that are
in the check, not in the quads: quad edges between two neighbouring held lines (`inf`), and held lines that end
between two whole points (ratios below 1). The second is a property of our T-mesh rule for line ends (Campen 2015
section 9.1, adopted 12-02), not a defect in E, Z, T, S or X: the end of a held line with a cone is a node that is
not critical, so nothing makes its place whole, and the quad edge loop runs on past it to the next vertex.

## Measured [M]
| solve | expected quad edges on H | present | missing | cross edges (two pieces) | ends not whole | stub share of H | 2b ratio | 1 - stub share |
|---|---:|---:|---:|---:|---:|---:|---|---|
| ellipsoid 0.003 t150 u1 | 38 | 38 | 0 | 1 (1) | 4 | 0.0588 | inf | 0.9412 |
| ellipsoid 0.003 t150 u2 | 44 | 44 | 0 | 0 | 6 | 0.0973 | 0.902670676 | 0.902671 |
| ellipsoid 0.003 t500 u2 | 63 | 63 | 0 | 2 (2) | 3 | 0.0333 | inf | 0.9667 |
| ellipsoid 0.03 t150 u0 | 16 | 16 | 0 | 0 | 2 | 0.0261 | 0.973934161 | 0.973934 |
| torus 0.03 fast t150 u0 | 133 | 133 | 0 | 139 (139) | 0 | 0 | inf | 1 |
| 6 primitives | 414 | 414 | 0 | 0 | 0 | 0 | holds | 1 |
torus 0.03 quality t150 u5 fails X1 (known) and is not measured.
- Every held wall on the 11 solves lies on a whole line of the slice's map; none collapsed, none off [M].
  Matches of whole points to extractor vertices: worst 7.8e-16 x diag [M].
- Line 1: 2b reproduced exactly [M]. Line 4: both seeds give byte-identical JSONL [M].
- Line 2 control: every damage caught (+1 missing; +2 once, see track file), no false alarm off H [M].
- Ends not whole, by T-mesh vertex: 14 nodes that are not critical (reduced line ends), 1 no node (u2, where
  step Z loses 0.0187 of held length: the known Z1 fixture) [M]. Every whole end is a critical node [M].

## Checked [C]
- 2b's ratio below 1 is the stubs: on the two solves without cross edges, 1 - stub share equals 2b's ratio to
  1e-6 (2b: 3D distance and shortest paths; route P: places in the map). Two codes, one number.
- 2b's `inf` is cross edges: every cross edge joins two different pieces of H (139 of 139 on the torus).

## Inferred [I]
- That the stub lies under a quad edge running on past the line's end: the end's continuation is a wall on the
  same whole line (seen on all 14 node ends), and the extractor gives an edge on every unit of a whole line. The
  3D look is weak (cosine 0.66 to 1.0 on short stubs of a curved crease), so this is not checked.
- N's second route (T-mesh edge length zero) disagrees with the map on 7 to 11 walls per solve; all are walls
  on a whole line with positive length whose recorded T-mesh edge has x = 0, I assume relabelled by step Z. N is
  0 by the map, so no cause is named from it.

## What this means for the goal
- Inside a held line, the slice already gives quad edges along it, end to end, on these fixtures.
- At a held line's free end (with a cone on the line) the quad mesh has no vertex: the line's end is inside a quad
  edge, by design of the reduced line end. If Kajetan wants a marked line's end to be a quad vertex, that is a new
  rule (make the reduced end critical again, which costs one constraint per end and the extra paths 12-02 removed).
- A vertex of valence 2 on H appeared once (ellipsoid t150 u2); not measured further.

## What would falsify this
- A whole-set run (coordinator) with any missing expected edge or gap, or a stub at a critical node.
- A fresh reader of `lines_followed.py` finding whole points or pieces built wrongly (e.g. a chart turned
  between a wall's two triangles: `charts_disagree` is 0 everywhere, but that is the same code).

## What I did not re-check
- Whole sets, replicates, blade (not read). The 3D overshoot. The stale-label explanation for N's route.
- Hard edges that got no constraint before the T-mesh (field more than 10 deg off, acute, re-rounded): the
  fixtures keep no `crease_constraints` record, so the first stage (marked line to held arc) is not measured.
