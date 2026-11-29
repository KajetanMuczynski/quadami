# 2026-11-29 · Claude (cloud thread) · Guide loops: tracing each failure back to its stage
- Repos/commits: exp/guide-ring-cycles (experiment, no PR); no code change. Kajetan: "we don't have the exact
  reason why this fails ... this is walking blind through a maze". Data: the full stack arm
  (`2ac91a42d475+62923ad0`), 906 loops (drop-one inputs, head at 6k/10k, five new shapes), 6 runs per case,
  with its debug dumps. Scripts are scratch (`/tmp/why/`: trace.py, cones.py, signs.py, nofollow.py, bends.py,
  render.py). **Not yet attacked by a fresh worker**; every number below is [M] from my scripts only.
- Poles on failed paths. 130 loops fail with an irregular output vertex within half an edge of the drawn line
  (440 such poles). Each pole traced to the nearest record of the kept solve:
  - 348 (79 %): a field cone beside the guide whose separation in the continuous map was 0.08 rows (median)
    and which the row bound raised to exactly 1 row (345 of 348). A flipped triangle lies within 1.5 edges in
    the continuous map for 280 of them, after rounding for 299, after untangling for 199.
  - 50 (11 %): a field cone on a guide vertex. 25 (6 %): no cone and no fold near. 17 (4 %): a fold, no cone.
  - `map_valid` is 0 in all 130 loops.
- Cones hugging the guide decide the outcome. Field cones within half a row of the guide before rounding (first
  solve): none 125 of 137 loops close (91 %), one 82 %, two 84 %, three or four 74 %, five or more 77 of 186
  (41 %). Failing loops have 6.0 such cones against 2.2 on closing loops; 68 % of them sit on a face that
  touches the guide. Opposite pairs among them: none 83 % close, three or more 29 %. Ring length does not
  matter (68 to 79 % from under 16 to over 48 edges).
- Where those cones come from: bends of the guide's chain in T.
  - A chain vertex turns 7 degrees in the surface (median); 2.2 % turn more than 45.
  - The follow step re-rounds at 1,691 sites; the chain turns 67 degrees there (median), over 45 at 80 %.
    Cones on guide vertices: 60 degrees. Per run, disagreements (follow re-rounds + cones on guide vertices)
    against chain vertices over 45 degrees: Spearman 0.91; with no vertex over 30 degrees, 92 % of runs have
    none.
  - Follow turns a hidden quarter turn at the bend into cones beside the guide: with follow 3.4 cones within
    half a row per run and 0.9 opposite pairs, without it 2.0 and 0.4 (and 0.8 cones on guide vertices against
    0.3).
  - Runs by disagreements: none 352 of 403 loops close (87 %), 1-2 72 %, 3-5 67 %, 6-10 48 %, more than ten
    19 of 91 (21 %). Inside each shape the split holds (field agrees 77 to 93 %; three or more places 31 to
    50 %, suzanne excepted). All 59 "no closed smooth loop in T" failures are in runs with disagreements.
  - Bends go with kinks the remesher keeps as corners (none 78 % close, seven or more 12 %) and with stub edges
    left on the chain (none 83 %, seven or more 28 %); crease length under the ring is weak (Spearman -0.09).
- The chain, as far as measured: a bend over 45 degrees in T's guide chain -> the field rounds it to a quarter
  turn, a corner on the guide -> follow moves the cones one step aside and the row bound demands a row between
  cone and guide -> there is no room, the map folds -> a pole on the guide, or the fold fallback drops it.
  About one failing loop in seven has cones beside the guide with no bend (spot's cut ring ym09: a concave
  stretch); same ending.
- What weakens it:
  - Same ring, same target, replicates only (45 cases with both kinds): field agrees everywhere 109 of 139
    close (78 %), a disagreement 87 of 131 (66 %); per case +0.10, interval -0.04 to +0.23. Rings that never
    have one close 92 %, rings that always have one 43 %. So most of the difference is between rings, and what
    makes a ring bend is not separated from what else is hard about its place.
  - The stub arm on undecimated inputs (27 November) cut kinks by 30 % without closing more loops (158 -> 152
    of 228, interval -23 to +11). On this dose-response that arm was too small to decide, not a refutation;
    on decimated inputs the same collapse tripled closing.
- Looked at meshes for the first time (public shapes; `/tmp/why/fail1.png`, `fail2.png`): on the skull ring
  two bends at one spot carry the follow re-rounds, a cone on a guide vertex and all three poles, the rest of
  the ring is clean; on spot's staircase ring the poles sit at the two bend clusters.
- The test that would prove or refute it: make the field go straight through every guide vertex that is not a
  crossing or an end (a guide is never a corner), so no quarter turn can form at a bend. Prediction: closing
  rises from 68 % toward the 78 to 87 % of the bend-free runs, and the pole-on-path class shrinks by more than
  half. Refuted if closing moves by less than 5 points.
- What I did not re-check: anything here with a second route or a fresh worker; whether "no cone and no fold
  near" poles (6 %) are extractor repairs; why a ring's place makes its chain bend; the same trace on master
  without the stack.
