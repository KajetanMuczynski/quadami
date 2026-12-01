# 2026-12-01 · Claude (cloud thread) · PLAN: are wedges under 45 degrees between held edges what breaks the three models?
- Written and committed before the intervention runs. What is below under "found" is analysis of dumps of the
  milestone 1 runs (build 92fa37b63be0, plain inputs), done before this plan.
- Asked (Kajetan): look into what is wrong on the three models; "I want to know everything".

## Found in the dumps (no new switch) [M]
- pCylinder1 (26 islands): 90 % (5,000) and 94 % (20,000) of the bad faces left after the repair are in 8 small open
  islands (9 to 80 target quads). Their relaxed map is folded in half: 43 to 54 % of the faces mirrored, signed map
  area near 0, `continuous_rescale` 99 to 5,500 (about 1 to 2 elsewhere). Each is a lens-shaped piece whose border
  is held all the way round and meets itself at tips of 27 to 43 degrees.
- Dragon_Flail (91 islands): at 20,000 one island (28,350 triangles, a spike with a ridge) holds 1,401 of the bad
  faces, 74 % of them in three clusters in which every face is mirrored (up to 23 x 6 quad edges), lying along the
  held ridge; its outline and ridge meet at the tip under 24 degrees. The field asks 16 valence-2 and 4 valence-6
  vertices there.
- sword_piece_2: 16 and 1 bad faces left; it has no such wedge.
- Over every island solve of the three models (346, repeats and mirrored twins included): the 63 with a wedge under
  45 degrees between two held or border edges hold 7,165 of 8,200 bad faces (5.4 % of their faces; none is free of
  bad faces; 24 are over 20 % bad). The 283 without hold 1,035 (0.4 %; 177 have none; none is over 20 %).
- [I] Two held edges closer than 45 degrees in direction are read as one map direction, so they land on one
  isoline; where they meet, it is the same isoline, and the surface between them folds over to fit.
- Open borders are held on isolines wherever the field follows them within 10 degrees (`edgeConstraint`): the
  outside review's open question.

## Intervention
`release_wedges=45`: at every vertex where two held edges meet under 45 degrees (measured over the faces between
them), both are let go from the tip outwards for ceil(1.14 / sin(angle / 2)) triangle edges, about a cell and a
half of room. Nothing else changes (the field is still locked to those edges).
- Runs: `blend` (the three models, 5,000 and 20,000, marked lines, fold fallback off), plain + 5 replicates, with
  `continuous_repair=1`. Reference: `2fdc91bbf1ee+47064230/blend`.
- Gate: one run per model by hand with `release_wedges_debug` shows wedges found and edges released on pCylinder1
  and Dragon_Flail.
- PASS (the wedges are the cause): bad faces of the relaxed cover fall by 60 % or more on pCylinder1 and on
  Dragon_Flail (each summed over its 12 runs), and sword_piece_2 moves by less than 10 %.
- FAIL: a fall under 30 % on either. Between: partly.
- Reported, no threshold: clean runs and what is left after the whole-island repair, folded faces and non-quads of
  the output (the reference arm's outputs are the fold-fallback-off outputs).

## What a pass would not show
That letting go is the right remedy: it gives up the user's lines and the border's alignment near every tip. It
would show the cause; the remedy (a corner at the tip, one arm kept, or trying variants per tip) is a separate step.

## Where this meets earlier results
- Blade: 4 of 7 valence-2 requests at marked-line spikes (turns of 145, 145, 100, 97 degrees, so wedges of 35 to 83).
- The forced-flat triangle of this afternoon is the smallest case of the same thing (a 33 to 38 degree bend).
- 2026-12-01 morning: "the folds on pCylinder1 and Dragon_Flail do not follow the marked lines". Not in conflict:
  on pCylinder1 the held edges in question are borders, not marks.

## Addendum: a control, written after the intervention arm was read and before the control runs
Read: the intervention passes (bad faces before rounding -86 % on Dragon_Flail, -71 % on pCylinder1, -3 % on
sword_piece_2). But the switch found far more wedges than the dumps show (626 on Dragon_Flail at 5,000, 2,275 edges
released), because it runs before a later step that already drops some held edges. So the fall could come from
holding fewer edges at all, not from the wedges.
- Control: `release_wedges_control=1` releases the same number of stretches of the same lengths on held lines
  elsewhere (never an edge the wedge release would touch), chosen by a fixed hash. Same set, same replicates.
- If the wedges are the cause: the control leaves the bad faces before rounding within 30 % of the reference on both
  models. If the control also brings a fall of 60 % or more on either model, the wedge reading is REFUTED for that
  model: it is the amount of held edge. Between 30 and 60 %: the wedge release is only partly specific.

## Addendum 2: after the control and the outside reviewer, before the `acute_borders` runs
Read: the control brings -22 % on Dragon_Flail and -45 % on pCylinder1, and the output's folded faces improve as
much with the control as with the wedge release. The reviewer (fresh worker, own code) reproduced every count and
found: the wedge release let go 58 to 100 % of the held coordinates on the islands it fixed, so it is not a test of
"near the tips"; the effect is specific to wedges only on Dragon_Flail's repeated parts; and an existing rule,
`acuteSectorCorners` (TODO 2.5), already takes the isoline off hard edges at sectors under 45 degrees but skips every
sector that touches a border. All 146 wedges left in the dumps involve a border edge. I checked the code: true.
So the claim "wedges under 45 degrees break the two models" is withdrawn as worded. The narrower one is tested here.
- `acute_borders=1`: the existing rule, with border edges counted as edges of a sector and let go within its
  existing reach (one quad edge / sin(angle), angle at least 30 degrees: at most 2 quad edges from the tip).
  Same set and replicates, with `continuous_repair=1`. Gate: `border_edges_released` > 0 on pCylinder1.
- PASS (border corners under 45 degrees are what collapses the small pieces): pCylinder1's island-runs with
  `continuous_rescale` over 10 fall from 140 to 14 or fewer, and its bad faces before rounding fall by 60 % or more.
- FAIL: more than 70 of the 140 still collapsed.
- Dragon_Flail's repeated parts (wedge of 5 degrees, a strip half a quad wide and 14 long): I expect little, since
  the rule's reach is capped at 2 quad edges. Reported, no threshold.
- Reported: folded faces and non-quads of the output, islands without output and collapsed, against the reference
  and both earlier arms. If the small pieces keep their output here (unlike with the wedge release), this is a
  candidate fix and not only a test.
