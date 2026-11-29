# 2026-11-29 · Claude (cloud thread) · Guide loops: is the research moving? Split-at-the-ring probe and a sort of the failures
- Repos/commits: exp/guide-ring-cycles (experiment, no PR). Kajetan asked whether the work is making progress
  ("update 9 and no definites"), why a by-construction route came up only now, and to run the split test.
- Why only now [my error]: I read the brief as "fix the existing solve" and followed the measured failures one
  step at a time; I never asked what would close a loop by construction. `docs/TODO.md` 5.2/5.7 and
  `docs/REFERENCE.md` M8/M1 already name the routes to a guarantee (sector rule, every hard chain an integer
  isoline, Stage B quantization); I did not go back to them.
- Probe: split at the ring (`tools/bench/make_split_rings.py`, new: every guide edge becomes two boundary
  edges). 12 ring inputs (spot, suzanne, skull, head, knight; cut and staircase), two targets, plain + 5
  one-ulp replicates = 144 cases, 156 drawn loops. Each part remeshed alone with master (76a81ac, defaults),
  target split by area. A probe with direct CLI runs (`/tmp/split/probe.py`), not `ab.py`.
  - One file with both parts does not work as it is: the input cleanup welds the seam back
    (`input_welded_edges` 183 on spot) and the output is closed again.
  - Parts remeshed alone [M]: no part failed (300 remeshes), quads within 5 % of target. Both sides have a
    boundary loop on the ring in 133 of 156 loops.
  - Would the two sides stitch into a closed loop as they are: **0 of 156**.
    - Vertex counts on the two sides are equal in 10 of 133 loops; the median difference is 8 vertices (23 %
      of the longer side). The small part's boundary is the coarser one (skull cut ring at 6k: 38 against 20).
    - The boundary does not stay on the cut: d95 to the drawn line 0.65 edge (median), within 0.5 edge on 115
      of 266 sides; every boundary vertex on the cut on 92 of 266 sides.
    - Irregular boundary vertices per side: 9.5 (mean). Cut rings are close to clean (0 to 3; skull at 6k and
      spot at 3k: 0, d95 0.09 and 0.15); staircase rings are ragged (13 to 21, d95 0.5 to 1.9).
  - Reading: stop for the cheap version. Master does not reproduce a boundary as a line with a set number of
    vertices either, so splitting moves the problem instead of removing it. A split that stitches needs the
    same thing the unsplit guide needs: the line as an integer isoline with a prescribed length and no cone on
    it, which is REFERENCE F10's note ("needs boundary support in any Stage B quantizer").
- Sort of the failures (full stack, 906 loops: drop-one inputs, head at 6k/10k, 5 new shapes; from the gate's
  files and stage records, first rule that applies) [M]: 619 close, 287 fail.

  | why a loop fails | loops | share of failures |
  |---|---|---|
  | an irregular vertex of the output on the drawn path (cone on the guide) | 134 | 47 % |
  | the fold fallback dropped the guide | 82 | 29 % |
  | no closed smooth guide loop in T (51 of 59 on decimated inputs) | 59 | 21 % |
  | no closed loop near the line and no cone found on it | 9 | 3 % |
  | other | 3 | 1 % |

  The stack's row bound and follow step are soft answers to the first class and it is still the largest.
- Reading list for a guarantee (titles and abstracts only, not read through): QuadWild (feature lines as patch
  borders, reproduced by construction; its Bi-MDF backend is GPL-3.0-only, the paper is not), quantized global
  parametrization and T-mesh quantization (Campen et al. 2015; Lyon et al. 2019, 2021: valid integer lengths
  with guarantees, boundaries need care), feature-aligned seamless parametrization with features and
  holonomies as hard constraints (NYU, 2025). They agree with the plan's Stage B and sector rule.
- Verdict given to Kajetan: tuning the soft stack is finished (about two of three rings, three failure classes
  left); "every ring" needs the plan's hard pieces (5.2 sector rule so no cone can sit on a straight guide,
  then a rounding that keeps hard isolines valid), which is engineering in weeks, not another arm.
- Not done: no core test of the stub switch, no lane on the current commits, no look at a mesh, no code for
  the sector rule.
- What would falsify this: a boundary-count constraint (same integer length on both sides of the seam) that
  is cheap to add to the current solver would reopen the split route; a sector-rule prototype that leaves the
  cone class as large as it is would mean the cones do not come from the field.
- What I did not re-check: the probe with `ab.py` or a second route; why the small part's boundary is coarser;
  the failure classes by a second classifier (the gate's `cones_on_path` counts output poles on the drawn
  path, it does not separate field cones from rounding).
