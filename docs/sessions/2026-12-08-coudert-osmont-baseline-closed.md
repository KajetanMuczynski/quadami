# 2026-12-08 · thread coudert-osmont-baseline · Coudert-Osmont et al. 2024 quantizer on set `closed` (lane P, unconfirmed)
- Repos/commits: quadami `exp/coudert-osmont-baseline` (from `exp/guide-ring-cycles` at `2f38d46`);
  github.com/etcorman/RectangularSurfaceParameterization `ead787cc0b90466d1d84a1a589615ab4a4169f37`, directory
  `QuantizationYoann/` (AGPL-3.0-or-later by SPDX line per file, no root LICENSE), cloned outside the repo.
- Track file and lines (written before the runs): `docs/research/tracks/coudert-osmont-baseline.md`.
- Clean container: nothing from the blade pack or `private-sculpts` was read. None of the quantizer's code is in
  the repo or in this note.
- Paper: not held (Kajetan gets it 2026-12-09). Nothing here describes its method; only what the program reads,
  prints and writes (its `readme.md`, `main.cpp`, `mesh.cpp`, `cut_graph.cpp` were read to learn the file formats).

**Every number below is lane P: unconfirmed.** One run per mesh and target, no replicates.

## What it is and what it needs [M]
- A command-line program, `Quantization [options] seamless_map.obj`. Input: a triangle mesh with a place in the
  plane per corner (a seamless map, not rounded), feature edges as `l` lines; boundary edges are features. It
  refuses a map with any triangle of non-positive signed area.
- Output with `-r` (the option the RSP repo passes): the same triangle mesh with a new, integer seamless map
  and the feature lines. **No extraction step: the output is a map, not a quad mesh.** Quad columns below come
  from our vendored libQEx on its map (line 5), not from it.
- It cannot take a mesh alone: it needs a seamless map. Our only source is our own pipeline's map before
  rounding (`AUTOREMESHER_COVER_DUMP`, stage `continuous`, last solve), on the pipeline's own triangle mesh
  (line 2). So this is "its quantizer after our field and our continuous solve", not its whole method.
- Build: as cloned it does not compile with GCC 13.3 (`uint32_t` without `<cstdint>` in
  `src/refine/reembed.cpp`); built with `-DCMAKE_CXX_FLAGS="-include cstdint"`, no source change. Standard
  library only, Release, a few seconds.

## Did
- `python3 tools/bench/coudert_osmont/run_closed.py run <autoremesher-cli> <Quantization> <qex_map> <work> closed.jsonl`,
  then `summary`. 13 meshes of `closed` (`make_synthetic.closed_set()`), targets 150, 500, 2000, resolution
  `quality`, the `closed` run folders' experiment flags: 39 runs. Quantizer flags `-s 1 -r` (line 3).
- Tooling check before the set, on an ellipsoid outside it (0.7, 0.5, target 500): our continuous map has area
  500.0 (so one unit is one quad edge), the quantizer ended with an integer seamless map of area 510, libQEx
  gave 510 quads.
- One fix round, code defect in our runner only: `measure_quads` raised on an empty extractor output
  (torus_0.1 t150) and the run stopped after 30 rows; fixed to record 0 faces, resumed. No row was rewritten.
- JSONL: project files `coudert-osmont-baseline/closed.jsonl` (sha256 `70955a6a...04015`), not in the repo.

## Measured [M]
Columns: `flipped in` = triangles with signed area <= 0 in the map we gave it; `map area out` = area of its
output map (= the quad count an integer seamless map stands for); `flipped out` = such triangles in its map;
`seamless bad edges` = inner edges whose two sides do not differ by a quarter turn plus a whole translation
(1e-6); `singular off grid` = singular vertices of its map not on whole numbers / all singular vertices;
`features held` = feature edges on a whole-number line in its map / feature edges given (the closed meshes have
no marked lines; these are the edges our pipeline holds as sharp, on the thin ellipsoids); last three columns:
our libQEx on its map, `folded` by `metrics.folded_faces`. Non-manifold edges: 0 in every ended output map
and every libQEx output (column dropped below; it is in the JSONL).

| mesh | target | status | map triangles | flipped in | map area out | map area / target | flipped out | seamless bad edges | singular off grid | features held | quantizer s | quads (libQEx) | non-quads | folded |
|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ellipsoid_0.15_0.003 | 150 | refused | 2958 | 1 |  |  |  |  |  |  | 0.009 |  |  |  |
| ellipsoid_0.15_0.003 | 500 | ended | 4122 | 0 | 535 | 1.07 | 0 | 0 | 0 / 8 | 272 / 272 | 0.228 | 535 | 0 | 4 |
| ellipsoid_0.15_0.003 | 2000 | ended | 12242 | 0 | 1935 | 0.97 | 1 | 0 | 0 / 13 | 124 / 124 | 11.035 | 1933 | 0 | 10 |
| ellipsoid_0.15_0.01 | 150 | refused | 2436 | 1 |  |  |  |  |  |  | 0.009 |  |  |  |
| ellipsoid_0.15_0.01 | 500 | ended | 3950 | 0 | 548 | 1.10 | 0 | 0 | 0 / 11 | 164 / 164 | 0.288 | 548 | 0 | 2 |
| ellipsoid_0.15_0.01 | 2000 | ended | 12488 | 0 | 1970 | 0.99 | 0 | 0 | 0 / 7 | 9 / 9 | 0.717 | 1970 | 0 | 4 |
| ellipsoid_0.15_0.03 | 150 | ended | 2058 | 0 | 174 | 1.16 | 0 | 0 | 0 / 16 | 56 / 56 | 0.175 | 174 | 0 | 1 |
| ellipsoid_0.15_0.03 | 500 | ended | 3274 | 0 | 494 | 0.99 | 0 | 0 | 0 / 8 | 25 / 25 | 0.179 | 494 | 0 | 4 |
| ellipsoid_0.15_0.03 | 2000 | ended | 11454 | 0 | 2021 | 1.01 | 0 | 0 | 0 / 8 | 0 / 0 | 0.677 | 2021 | 0 | 5 |
| ellipsoid_0.15_0.1 | 150 | ended | 698 | 0 | 168 | 1.12 | 0 | 0 | 0 / 8 | 0 / 0 | 0.072 | 168 | 0 | 1 |
| ellipsoid_0.15_0.1 | 500 | ended | 2344 | 0 | 473 | 0.95 | 0 | 0 | 0 / 8 | 0 / 0 | 0.153 | 473 | 0 | 0 |
| ellipsoid_0.15_0.1 | 2000 | ended | 10112 | 0 | 1998 | 1.00 | 0 | 0 | 0 / 8 | 0 / 0 | 0.586 | 1998 | 0 | 3 |
| ellipsoid_0.4_0.003 | 150 | refused | 1342 | 1 |  |  |  |  |  |  | 0.006 |  |  |  |
| ellipsoid_0.4_0.003 | 500 | ended | 3930 | 0 | 513 | 1.03 | 0 | 0 | 0 / 8 | 250 / 250 | 0.244 | 513 | 0 | 1 |
| ellipsoid_0.4_0.003 | 2000 | refused | 8150 | 1 |  |  |  |  |  |  | 0.022 |  |  |  |
| ellipsoid_0.4_0.01 | 150 | ended | 1932 | 0 | 194 | 1.29 | 1 | 0 | 0 / 13 | 100 / 100 | 1.808 | 192 | 0 | 5 |
| ellipsoid_0.4_0.01 | 500 | ended | 3916 | 0 | 551 | 1.10 | 0 | 0 | 0 / 16 | 193 / 193 | 0.266 | 551 | 0 | 4 |
| ellipsoid_0.4_0.01 | 2000 | ended | 7936 | 0 | 2093 | 1.05 | 0 | 0 | 0 / 21 | 38 / 38 | 0.591 | 2093 | 0 | 11 |
| ellipsoid_0.4_0.03 | 150 | ended | 1620 | 0 | 183 | 1.22 | 0 | 0 | 0 / 12 | 118 / 118 | 0.097 | 183 | 0 | 2 |
| ellipsoid_0.4_0.03 | 500 | ended | 3672 | 0 | 504 | 1.01 | 0 | 0 | 0 / 10 | 128 / 128 | 0.225 | 504 | 0 | 3 |
| ellipsoid_0.4_0.03 | 2000 | ended | 8128 | 0 | 2059 | 1.03 | 0 | 0 | 0 / 8 | 13 / 13 | 0.494 | 2059 | 0 | 0 |
| ellipsoid_0.4_0.1 | 150 | ended | 1776 | 0 | 190 | 1.27 | 1 | 0 | 0 / 41 | 0 / 0 | 2.097 | 189 | 0 | 6 |
| ellipsoid_0.4_0.1 | 500 | ended | 3214 | 0 | 493 | 0.99 | 0 | 0 | 0 / 8 | 0 / 0 | 0.231 | 493 | 0 | 0 |
| ellipsoid_0.4_0.1 | 2000 | ended | 8288 | 0 | 2026 | 1.01 | 0 | 0 | 0 / 8 | 0 / 0 | 0.517 | 2026 | 0 | 0 |
| torus_0.03 | 150 | ended | 1214 | 0 | 356 | 2.37 | 0 | 0 | 0 / 0 | 75 / 75 | 0.114 | 356 | 0 | 0 |
| torus_0.03 | 500 | ended | 1882 | 0 | 525 | 1.05 | 0 | 0 | 0 / 0 | 16 / 16 | 0.162 | 525 | 0 | 0 |
| torus_0.03 | 2000 | ended | 9032 | 0 | 1881 | 0.94 | 0 | 0 | 0 / 0 | 0 / 0 | 1.681 | 1881 | 0 | 0 |
| torus_0.05 | 150 | refused | 518 | 2 |  |  |  |  |  |  | 0.005 |  |  |  |
| torus_0.05 | 500 | ended | 1982 | 0 | 476 | 0.95 | 0 | 0 | 0 / 0 | 0 / 0 | 0.453 | 476 | 0 | 0 |
| torus_0.05 | 2000 | ended | 9642 | 0 | 2080 | 1.04 | 0 | 0 | 0 / 0 | 0 / 0 | 2.167 | 2080 | 0 | 0 |
| torus_0.1 | 150 | ended, map all NaN | 550 | 0 | NaN |  | 0 | 825 | 275 / 275 | 0 / 0 | 0.136 | 0 |  |  |
| torus_0.1 | 500 | ended | 2052 | 0 | 517 | 1.03 | 0 | 0 | 0 / 0 | 0 / 0 | 0.308 | 517 | 0 | 0 |
| torus_0.1 | 2000 | ended | 8952 | 0 | 2024 | 1.01 | 0 | 0 | 0 / 0 | 0 / 0 | 1.452 | 2024 | 0 | 0 |
| torus_0.2 | 150 | ended | 624 | 0 | 144 | 0.96 | 0 | 0 | 0 / 0 | 0 / 0 | 0.107 | 144 | 0 | 0 |
| torus_0.2 | 500 | ended | 2230 | 0 | 495 | 0.99 | 0 | 0 | 0 / 0 | 0 / 0 | 0.268 | 495 | 0 | 0 |
| torus_0.2 | 2000 | ended | 8038 | 0 | 1988 | 0.99 | 0 | 0 | 0 / 0 | 0 / 0 | 1.205 | 1988 | 0 | 0 |
| torus_0.4 | 150 | ended | 628 | 0 | 154 | 1.03 | 0 | 0 | 0 / 0 | 0 / 0 | 0.09 | 154 | 0 | 0 |
| torus_0.4 | 500 | ended | 2116 | 0 | 506 | 1.01 | 0 | 0 | 0 / 0 | 0 / 0 | 0.276 | 506 | 0 | 0 |
| torus_0.4 | 2000 | ended | 8766 | 0 | 1954 | 0.98 | 0 | 0 | 0 / 0 | 0 / 0 | 1.431 | 1954 | 0 | 0 |

- refused (its input check: a triangle with negative determinant in our map): 5 of 39. In each, our map had 1
  or 2 flipped triangles (1, 1, 1, 1, 2); every map it ended on had 0.
- ended: 34 of 39 by line 4 (exit 0, output written). One of them, `torus_0.1` t150, wrote a map whose 1,650
  corners are all NaN (`vt -nan -nan`) with exit 0; libQEx returns 0 faces on it. Its status stays `ended`
  as the line defines it; it is not a usable result.
- The other 33: integer seamless by our check on all 33 (0 bad edges, every singular vertex on whole numbers),
  every given feature edge on a whole-number line (1,581 of 1,581), 0 non-manifold edges; 3 maps have 1 flipped
  triangle each (`ellipsoid_0.15_0.003` t2000, `ellipsoid_0.4_0.01` t150, `ellipsoid_0.4_0.1` t150).
  Map area 32,222 in total, 0.94 to 2.37 x the target (2.37: `torus_0.03` t150, 356 for 150).
- libQEx on those 33: 32,217 quads, 0 non-quads, 66 folded (0.20 %), 0 non-manifold edges. Its count equals
  the map area on 30; the 3 that differ (1 or 2 quads fewer) are the 3 maps with a flipped triangle.
- crashed, failed, timeout, no map: 0. Quantizer time 0.005 to 11.0 s (11.0 s: `ellipsoid_0.15_0.003` t2000;
  every other run under 2.2 s). Our pipeline, to write the maps: 21.7 s for all 39.

Not like for like with metriko's table (`docs/sessions/2026-12-08-metriko-baseline-closed.md`): metriko ran its
whole method on the raw meshes; here the quantizer runs on our remeshed mesh and our map, and the quads come from
our extractor.

## What would falsify this
- A seamless map from another source (the RSP repo's MATLAB pipeline, or our map with its 1 or 2 flips
  repaired) that the quantizer also refuses or fails on: then the 5 refusals are not only our flips.
- `torus_0.1` t150 ending with a finite map on a re-run, another compiler, or without `-march=native` on
  `cgls.cpp`: then the NaN belongs to this build, not to the program.
- A second integer-seamless check (other code) that disagrees with ours on any of the 33.
- Replicates (1-ulp inputs) changing which runs are refused (our flips) or giving another NaN run.

## What I did not re-check
- No replicates; no second scale; the folded count was not compared with a second metric code.
- The cause of the NaN map is not looked for (lane P: located only by its output).
- Whether the 66 folded quads come from the quantized map or from libQEx (no second extractor).
- The quantizer's other options (`-c` coarse, `-i` imprint, automatic scale `-s a`), any set but `closed`.
- Nothing about the paper: not held.
