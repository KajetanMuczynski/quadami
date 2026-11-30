# 2026-11-30 · Claude (cloud thread) · Rounding: values and extremes on the axe; Kajetan's models; nothing generalises yet
- Repos/commits: exp/guide-ring-cycles 3dbc6c4 (switches `round_debug`, `round_batches`, `round_order`,
  `cover_period`, `size_creases=line`; off by default); baseline master 76a81ac. Follows
  `2026-11-30-axe-row-counts-and-wedge-bound.md`.
- Asked (Kajetan): look at the rounding values directly, or force extreme values to see what causes the failure;
  find out why the bracket needs small quads; then: which objects of his `MODELE_TEST.blend` are usable.
- Runs: `ab.py run`, plain + 5 one-ulp replicates. Predictions before each test; their outcome is listed.

## 1. The axe: rounding values (`round_debug`, blade, 5,541 quads, a failing and a passing input)
476 integers. 347-350 lie on their lattice after the relaxed solve and are fixed in pass 1 (shift under 0.13).
The other 126-129 are fixed 15 per pass in passes 2-10; 9-11 of them have period 1, the rest period 2. Their
distance to the lattice grows from 0.1 to 0.97 (at period 2, 1.0 is the midpoint), and their fixed values end
0.5-1.6 from the relaxed solution. [M] The failing and the passing run show the same pattern: what differs is
which of these near-midpoint decisions go the wrong way, not how many there are.

## 2. Extremes (blade, 24 runs, fold fallback off)

| setting | folded faces | runs with 5+ folded | runs with energy ratio 2.5+ |
|---|---|---|---|
| baseline (10 batches, period 2) | 278 | 14 | 9 |
| `round_batches=1` (everything after one relaxed solve) | 875 | 24 | 23 |
| `cover_period=4` | 786 | 24 | 21 |
| `round_order=largefirst` (period 2 before period 1) | 198 | 12 | 8 |
| `round_lookahead=0.25` | 132 | 13 | 4 |
| `round_batches=40` | 130 | 11 | 4 |
| `round_batches=200` (one integer per pass) | 134 | 13 | 4 |

`cover_period=1`, one run: rounded flips 229 against 2,693, but libQEx rejects the map (falls back to tracing,
14 non-quads), as expected: with odd translations cones no longer sit on integer points.
- [M] Both suspects are causes: a cruder schedule or a coarser lattice makes every run fail, a finer schedule
  halves the folded faces. [M] A floor stays: with the most careful rounding 11-13 of 24 runs still have 5 or
  more folded faces. [I] The floor is the period-2 lattice itself; untestable through libQEx as it is.
- Fallback on, all 4 blade lines kept of 24 (whole model: of 12): master 2 (2); `round_batches=40` 10 (4);
  `mark_turns=1.0` 19 (8); both 21 (8); both + lookahead 20 (6).

## 3. The bracket
cad_csg_bracket_rot: 112 of its 131 two-edge crease vertices lie on round creases of radius 0.30 (hole rims); the
quad edge is 0.19 / 0.09 at 1,000 / 4,000 quads. `size_creases=line` (crease vertices sized by the curvature of
the crease as a curve) + `cell_ratio_max=16`: bands 5 folded in 36 runs; bracket coverage 0.20 (ignore 0.19,
master 0.31); cylinder 0.81; wedge 0.88. [M] Not the missing piece; prediction (at least 0.28) failed. On master
the bracket itself is poor (coverage 0.31, 45 folded faces in 24 runs). Not found: what the uniform small size at
its creases buys it.

## 4. Kajetan's models (private, `MODELE_TEST.blend`, never in the repo)
8 mesh objects, no modifiers. Sharp marks on real creases with many turns: Dragon_Flail (2,120 of 6,226 edges,
92 parts), pCylinder1 (448 of 1,918, 18 parts), sword_piece_2 (1,231 of 2,979, 27 parts), Plane_034 (47,958 of
264,559, 331 parts; not run). Flooded marks (over half the edges): Cyborg_Weapon, polySurface25. Scans: a
1,000,000 triangle armour without marks, and one of 256,265 triangles with 124 marked edges (not run).
Exported the add-on's way (evaluated triangles, base-mesh Sharp edges as marks). 5,000 and 20,000 quads, 6 runs each.

Marked lines dropped by the fold fallback (5,000 / 20,000 quads):

| model | master | batches 40 + mark_turns | size fix (ignore + bound 16) | all four |
|---|---|---|---|---|
| Dragon_Flail | 37 % / 38 % | 4 % / 50 % | 48 % / 32 % | 63 % / 34 % |
| pCylinder1 | 46 % / 39 % | 51 % / 42 % | 26 % / 16 % | 18 % / 18 % |
| sword_piece_2 | 40 % / 0 % | 10 % / 0 % | 78 % / 22 % | 38 % / 9 % |

Folded faces in 6 runs, unmarked versions, master -> size fix: Dragon_Flail 715 -> 352 and 89 -> 218; pCylinder1
201 -> 172 and 837 -> 751; sword_piece_2 29 -> 68 and 38 -> 26; Cyborg_Weapon 33 -> 38 and 25 -> 18;
polySurface25 18 -> 18 and 24 -> 30.
- [M] The dropped lines are not an oddity of the axe: on three more real models master drops 37-46 % of the
  marked lines at 5,000 quads, and no run keeps them all.
- [M] No switch or combination helps on all of them; each makes at least one model worse. What was tuned on the
  axe and the bands does not carry over.
- [M] These models fold far more than the synthetic shapes on master without any marks (up to 145 folded faces
  per run). [I] Many small parts (18-92), each with few quads at these targets; not looked into.

## What would falsify this
- The same models as single parts, or at higher targets per part, keep their lines on master: then the part
  count, not the lines, is the driver.
- A fresh worker's counts on the same outputs differ.

## What I did not re-check
- Whether the marks are hand-made or came with an import; whether "lines dropped" on a network of marks with
  hundreds of branch points means what it means on the axe's four lines.
- No fresh worker; no public lane (started twice, never finished); cpu cost of any switch.
- Plane_034 and the marked scan were exported but not run.
