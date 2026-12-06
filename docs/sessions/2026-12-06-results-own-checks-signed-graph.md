# 2026-12-06: the three own checks from the signed-graph papers

Experiment branch `exp/guide-ring-cycles`, no PR. Order set by Kajetan on 2026-12-03 ("the checks go first");
the checks are listed in `2026-12-02-plan-part-d-realization.md`. They concern how good part C's numbers are, not
whether they are valid, and nothing here touches step Z. Scripts: `tools/bench/tmesh_signed.py`,
`tmesh_graver.py`, `tmesh_mixed.py`. Labels: [M] measured, [C] checked by a second route, [I] inferred.

## (a) Is the quantizer's system a balanced signed graph? [M], all 646 solves
| Set | No odd-signed closed walk | With one |
|---|---|---|
| Blade | 0 | 20 |
| `primitives` | 24 (12 cube, 12 open cylinder) | 180 |
| `closed` | 156 | 266 |
- Every solve without a cone has no odd-signed closed walk (156 + 12). The cube has 8 cones and has none either,
  on 12 of 12 solves: so "imbalance comes from cones" was wrong as I put it. [I]: what decides is whether every
  family of strips can be given one crossing direction.
- On a solve without an odd-signed walk (and without border columns) the matrix is a directed graph's and the
  strips are the whole Graver basis (theorem 2.2 as cited in the paper): stage II lacks no move there.
- Not covered by the paper's assumptions: 479 pairs of rows joined by several columns on the blade (1,117 on
  `closed`, 24 on `primitives`), 96 border columns on `primitives`, 42 columns on `closed` whose two entries
  cancel in one row.

## (b) The Graver basis on small solves against my reading of theorem 3.1 [M]
171 solves with a full basis by Pottier's completion (36 of `primitives` with at most 20 columns, 135 of `closed`
with at most 24): 1,662 elements, 1,404 strips (both signs) and 258 mixed.
- No entry beyond +-2 (120 elements have a +-2).
- Every one of the 1,230 elements without a border column is a chain of cycles glued at rows, as the theorem says.
- The 432 elements that use a border column all have border entries of total size 2 (two border columns once
  each, or one twice) and 384 of them are no chain of cycles if a border column is read as a loop. So the theorem
  does not carry over word for word; [I] a border column behaves like half a negative loop, and the element is a
  path between two border entries. This is the first question of the doc for dr Naskręcki, now with data.
- Limit: nothing above 24 columns. One attempt on the solves with 45 to 48 columns gave no basis in 9 minutes.

## (c) Can a step stage II does not take improve the final numbers? [M]; validity [C] for the best steps
Small solves, complete answer (every Graver element tried at the final numbers): a valid improving step exists on
6 of 171, a mixed one each time, lowering the energy by 0.11 %; no valid improving strip on any.

Blade, a search (closed walks of at most 24 steps, cheapest per start state; not a proof that nothing else exists):
| | Solves with a valid improving step | Best single step lowers the energy by |
|---|---|---|
| Mixed step (turns back inside a cell) | 20 of 20 | 0.05 % to 99.5 %, median 31 % |
| Strip that is one simple closed walk | 17 of 20 | up to 44.6 %, median 0.15 % |
- 4,109 improving mixed steps found, 1,146 valid (812 of them one simple closed walk); 296 improving strips
  found, 62 valid (60 simple).
- Re-checks, all 20 solves: the energy computed here equals the quantizer's recorded `tq_energy_two`; 0 steps
  outside the kernel; the best step of each kind on every solve is also accepted by the first reviewer's
  certificate (`quadcert.py`, the layout is a quad mesh). Validity of all steps is by the reviewer's Python
  transcription of `Quantizer::valid()`, not by the binary.
- The transcription against the binary, run on 2026-12-06 after Kajetan asked why it had not been
  (`review/2026-12-02-part-c/port_quantizer.py`, blade, 143 s) [M]: replaying both stages from the ideal lengths
  gives the binary's stage I numbers, final numbers and counters (kept, refused as invalid, refused as worse,
  stage I steps) on 20 of 20 solves. So the transcription decides as the binary does on every state stage II
  visited; the mixed steps lead to states it did not visit, and for those only the hook into the binary settles
  it. Neither `valid()` nor its transcription uses floating point [C, grep of both].
- Why valid improving strips are left [C, read in `tmeshquantizer.cpp` lines 482-520 and 385-445]: stage II tries
  one strip per edge and direction, the cheapest; if that one is refused it tries no other strip through that
  edge, and it stops when no such first candidate is kept.
- The energy is carried by few edges (one solve has energy 3.1e5 against about 600 on the others), so "31 %" is a
  statement about the quantizer's objective, not about the mesh. No descent was run: how far the numbers would
  move over many steps is not known.
- `primitives`: the same search did not finish in 9 minutes 20 seconds and printed nothing (my mistake: run
  without per-solve output). Not run on `closed`.

## Not new: the 2023 paper already has this (added 2026-12-06 10:55)
Heistermann, Warnett, Bommes 2023, "Min-Deviation-Flow in Bi-directed Graphs for T-Mesh Quantization" (text in
`/tmp/papers/bimdf.txt`; read today: title, abstract, keywords, the first lines of the introduction; NOT the
method or the results) frames T-mesh quantization as a flow problem on bi-directed graphs (keywords "Bidirected
graphs, Binet matrices"), solves it exactly by matching in a double cover, and says that greedy heuristics give
suboptimal quality; its figure 1 compares with the 2015 quantizer and speaks of "greedily chosen separation
constraints". So checks (a) to (c) re-find, on our data, what that paper is about. I should have made the link on
2026-12-03, when I cited this paper for "the problem without the validity condition is polynomial". To do before
any question on this goes to dr Naskręcki: read the paper in full; questions 2 and 3 of the doc are probably
answered in it. Its code (quadwild-bimdf) is GPL-3.0-only and stays out of the repo (licence policy).

## What this means for the plan
- Part C's final numbers are not a local optimum, neither for the full Graver basis nor for stage II's own
  strips. This is about quality only; all 646 remain valid.
- Changing stage II changes every number downstream (zero edges, strips, what step Z meets). Proposed, for
  Kajetan to decide: keep it out of the way of part D (guarantee first), and take it up before line F compares
  quality.
- No fresh disprover has been run on (c). It is needed before anything is built on "median 31 %".

## What would falsify this
- A step counted valid here that the binary's `valid()` refuses (the transcription is the weak link).
- A descent from the final numbers that gains almost nothing in the mesh (quads, distortion) although the energy
  falls: then the finding is about the objective only.

## What I did not re-check
- No replicates beyond the sets' own. The search on the public sets. The 45-column solves' bases. Whether the
  mixed steps found are Graver elements (only "one simple closed walk" was counted).
