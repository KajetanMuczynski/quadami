# 2026-12-01 · Claude (cloud thread) · The 2015 paper read from the PDF; what it changes in the design; and how much of today's differences is noise
- Repos/commits: exp/guide-ring-cycles e7e7dd93. No new code, no new runs. The noise figures are from run folders
  that already existed (`/tmp/ledger/retarget.txt`, `7f42cf56cfbd+539267ef`, `92fa37b63be0+a2925206`, `7f42cf56cfbd+02708971`).
- Asked (Kajetan): why the cleanest input gave the worst result; the state of the design and of the four steps;
  read the 2015 PDF. He also asked that what was and was not opened be stated outright.

## What was read how (correction of earlier logs)
- Full text from a PDF Kajetan uploaded, read by me: Integer-Grid Maps (2013), Robust Field-aligned Global
  Parametrization (2014), QuadWild (2021), Feature-Aligned Parametrization in Penner Coordinates (2025), Direct
  Seamless Parametrization, and, as of this evening, Quantized Global Parametrization (2015, `campen_sa2015_qgp_medium.pdf`,
  12 pages; text read in full, figures not looked at, the weight formula's layout is garbled in the text extraction).
- NOT read as full text: Quad Layouts via Constrained T-Mesh Quantization (2021), Seamless Parametrization with
  Arbitrarily Prescribed Cones (2019), Seamless Parametrization in Penner Coordinates (2024): only through a web fetch
  that returns a small model's summary. Min-Deviation-Flow (2023): abstract only. Foldover-free maps (2021): not re-read.
- `2026-12-01-fold-free-map-reading.md` called the 2015, 2019, 2021 and 2024 papers "read in full". That was wrong
  for something read through summaries. The design's part C was written from such a summary.
- The file `190e2429-IGM_preprint.pdf` sent this evening as "the 2015 paper" is the 2013 paper, byte-identical
  (same MD5) to `c3579f96-IGM_preprint.pdf` of 14:26.

## What the 2015 paper says, against what the design said [C, from the text]
1. Input (section 7): the seamless map is solved WITH regularity (anti-flip) constraints by a solver for inequality
   constraints (IPOPT). The design's part A (least squares, then stiffening or the untangler) is our substitute,
   not the paper's method. The paper notes the initial problem can in theory be infeasible.
2. T-mesh (5.1, 9): the motorcycle graph of that map, traced along its isolines from the singularities, with the
   sanitization and tracing of the QEx paper; one arbitrary start point if there is no singularity. Feature curves
   are traced first and are edges of the T-mesh; a feature curve with no singularity on it gets virtual valence-4
   singularities at its end points; borders are handled as feature curves. Only the topology of the T-mesh is used.
3. Unknowns (5): one non-negative whole number per T-mesh edge; per cell the two pairs of opposite sides sum equal.
4. Validity (5.2, 9.1): from each singularity a breadth-first search over the cells at zero distance, along paths
   on which one coordinate of the accumulated difference stays zero, stopping where both are non-zero. Invalid if
   another singularity is reached at difference (0, 0), or any point of a feature edge at zero distance.
   The design's "no zero-length path between two cones" was a loose version of this and missed the feature edges.
5. Algorithm (6): start from all zeros. Stage I: while some edge is zero, add a generating vector through it (a
   minimum-weight circuit in a directed graph built on the T-mesh, by a Dijkstra-type search; entries 0, 1 or 2),
   taking zero edges by increasing weight; it ends with every edge positive, which is valid. Stage II: take the
   edge with the smallest add- or subtract-weight, tentatively add or subtract its vector, keep it only if the
   validity test still passes AND the sum of squared relative deviations from the ideal lengths falls; otherwise
   the next edge; stop when no edge improves. Three-tier weights from the ideal lengths of the continuous map.
   The design had one add-only loop and "stop when valid". Both were incomplete, as the outside review said.
   With borders: generating vectors are also paths between border nodes (two-sided search).
6. Final map (7): the same constrained problem (objective plus regularity constraints) with linear equalities
   between singularities along paths of the T-mesh: a spanning tree of the singularities plus a system of loops.
   First as a penalty (weight 1e6) with the regularity constraints re-linearised until the residual is under 1e-4,
   then as hard constraints. No strict guarantee; the strict one needs the 2014 method, removal of zero cells and a
   per-cell Tutte map. The design's "one linear solve" was not this; its count of constraints was right.
7. Limits the paper states (9.2, 10): borders that are not aligned are left to future work; the orientation of the
   T-mesh edges excludes quantizations in which close singularities swap order; the greedy method approximates an
   NP-hard problem; merging singularities is not handled.
8. On what Quadami does now (1.1): iterative rounding takes no measure against singularities collapsing and is
   called non-robust, most of all at coarse scales. That is what today's steps 2 and 3 found on the blade.
9. Names worth having: the "interval assignment" problem of mesh generation (10.1), and non-negative solutions of a
   homogeneous linear Diophantine system with its Hilbert basis (5.3, 6).

## What this means for Quadami [I]
- Quadami holds a border on a map line only where the field follows it within 10 degrees. Partly aligned borders
  are the case the paper leaves open.
  Correction, same evening: the blade is a closed mesh (0 border edges), and on the three models 98 to 100 % of the
  border length is held; see `2026-12-01-plan-part-b-tmesh.md`. This is not the blocker I took it for.
- Part D needs anti-flip constraints or a repair that enforces them; the untangler with the whole numbers fixed is
  the nearest thing we have, and step 2 shows it does not clear maps whose whole numbers are bad.

## Why the "cleanest input" arm looked worst: it is not established that it is [M]
Step 3's arm S3 (91 folded faces) against S2 (58), same target and replicate paired, 24 pairs:
| comparison | more / fewer / equal | difference of sums | chance of a difference this large if the arms were the same (sign-flip test) |
|---|---|---|---|
| S3 against S2 | 12 / 10 / 2 | +33 | 0.28 |
| S3 against `cones` + stiffening | 13 / 10 / 1 | +39 | 0.19 |
| S2 against `cones` | 8 / 14 / 2 | -14 | 0.41 |
| `cones` + stiffening against `cones` | 5 / 11 / 8 | -20 | 0.11 |
| S2 against `cones` + stiffening | 10 / 11 / 3 | +6 | 0.69 |
| S1 against master's lattice | 12 / 11 / 1 | +68 | 0.72 |
| `cones` against master's lattice | 4 / 17 / 3 | -206 | under 0.01 |
Resampling the six runs of each target, 90 % intervals of the sum: `cones` 56 to 90, + stiffening 42 to 62, S2 45 to
71, S3 55 to 133, master 188 to 378, S1 178 to 549.
- Two runs carry S3: 17 folded faces (692, plain input) and 21 (1,385, fifth replicate), 38 of the 91. In them the
  rounding made 144 and 383 bad map faces out of none; in the same two runs S2 made 23 and 88.
- One-ulp changes of the input move a run between 0 and 21 folded faces (S3 at 1,385: 0, 4, 0, 2, 3, 21) or between
  1 and 126 (S1 at 1,385). The sums are sums of such draws.
- So: only the step from master's lattice to `cones` is clear. 52, 58, 72 and 91 are not told apart by 24 runs.
  Stiffening's 72 -> 52, which I reported as an improvement, has a 1 in 9 chance of being nothing. The review's
  line of 50 cannot be decided at this sample size either way.
- What does stand from step 3: starting from a map with no bad face, greedy rounding still produces up to 383 bad
  faces. That is a statement about single runs, not about sums.

## What would falsify this
- More replicates (say 30 per target) separating the arms after all.
- The paper's details differing in the published version from this authors' copy.

## What I did not re-check
- The 2021 quantization paper and the 2023 one remain unread as full text. No fresh worker on the noise figures.
