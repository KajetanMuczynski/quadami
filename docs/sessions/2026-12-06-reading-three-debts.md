# 2026-12-06: the three reading debts, read

Experiment branch `exp/guide-ring-cycles`, no PR. Builds on `2026-12-06-results-own-checks-signed-graph.md` and
`docs/READING-REGISTER.md`. Nothing was measured here. Labels: [R] read in the paper, [I] my inference from it.

## What was read, and what was not
| Paper | Read | Not read |
|---|---|---|
| Lyon, Campen, Kobbelt 2021, doi:10.1111/cgf.142634 | all text, sections 1 to 8, from the attached PDF | reference list, table numbers; figures not seen |
| Pietroni et al. 2021, doi:10.1145/3450626.3459941 | all text, sections 1 to 8, from the attached PDF | reference list, table numbers; figures not seen |
| Heistermann, Warnett, Bommes 2023, doi:10.1145/3592437 | all text, sections 1 to 7 and appendix A, from the text file | reference list, appendix C tables; figures not seen; formulas broken by the text extraction and read from the sentences round them |

The three DOIs resolve to these titles, authors and years (Crossref, checked today); none is marked retracted.

## Heistermann 2023 (the flow paper)
- [R] With opposite sides equal, quantization is a flow problem on the patches' dual. It is a plain directed flow only if
  the patches can be oriented consistently, which fails already on a small example (section 1.3). Otherwise the
  network is bi-directed. Our check (a), "is the signed graph balanced", asks exactly whether that orientation exists.
- [R] Every circulation splits, without sign conflicts, into circuits, and a circuit passes a node at most twice
  (section 3.2, citing Chen 2017 and Kotnyek 2002). Our check (b) computed this on 171 small solves (no entry beyond
  2, chains of cycles). It is a cited fact, not a finding.
- [R] The 2015 quantizer's second stage adds and removes only some of the circuits and is therefore not optimal
  (section 2.1.2); the exact solver repeats a matching problem with a node limit of 2 and stops at the optimum
  (theorem 3.8, for a cost that is a sum of convex per-edge costs). Our check (c) re-found the first half.
- [R] Border edges become edges with one end, removed by one extra node that takes even amounts (section 3.2.1).
  Multiple edges and loops are part of the definition (3.1). This answers question 1 of the doc for the
  mathematicians, and matches what check (b) saw at borders (entries of total size 2).
- [R] The validity condition: the 2015 form (no path of total length zero between two cones, and by extension marked
  lines and borders) is exact but not convex and the set of paths grows fast, so it is checked lazily. Lyon 2021's
  set of "at least one" paths is sufficient, not necessary. In the flow it is modelled either by a greedy choice of
  single edges or sides that must be at least 1, which shrinks the set of answers, or exactly by giving the two
  sides of an edge separate numbers (section 4.3). The second changes the T-mesh afterwards and loses Lyon 2021's
  angle bound. This answers questions 2 and 3 of the doc as far as anything is published.
- [R] Appendix A re-embeds moved T-mesh edges by a shortest path inside a disc region and splits faces when the path
  would otherwise need border edges already in use. [I] That is the device our rule Q6
  uses (refine the region so that a path exists). Q6 is not ours.
- [R] The solver is published as a C++ library. Its licence was not checked; nothing is taken from it.

## Lyon 2021 (the layout paper)
- [R] Lemma 1: if on every trace one edge between its start and its first crossing with a trace from inside its
  quarter sector is at least 1, the numbers are valid. One linear row per trace. It is stricter than the 2015
  condition (it forbids separation only in the minor direction). The proof assumes traces that start at cones of a
  seamless map. [I] This is our planned stage 0. Two things are not covered by the paper: a surface with no cone
  (no trace starts anywhere), and whether our T-mesh meets the lemma's assumptions. Both have to be checked on our
  data before stage 0 relies on it.
- [R] Section 4.4: marked lines and borders are traced as part of the T-mesh, and every trace that crosses one gets
  an "at least 1" row, so that no cone is pulled onto the line from the side. Nothing forbids an edge of the marked
  line itself from being zero.
- [R] Section 6: after the numbers are found, the mesh is made by Lyon 2019 section 6: the T-mesh is put into the
  triangle mesh, zero edges are removed by re-embedding, T-junctions are extended to the opposite side, each patch
  gets a harmonic map. [I] These are our steps E, Z and T, in that order. Part D as a whole is an implementation of
  a published pipeline; what is ours in it is listed below.
- [R] The cost is linear (total strip length) and is solved to the global optimum by an integer program; "all
  edges at least 1" is always consistent, so the program is always feasible.
- [R] Section 4.1 measures the offset between two cones "in some path homotopy class". [I] That is the nearest any
  of the three comes to the winding question. It is not answered there.

## Pietroni 2021 (the marked-line paper)
- [R] Marked lines are patch borders from the start; patches may have 3 to 6 sides and T-junctions; every piece of
  every border gets at least one edge (section 6.1), so no piece of a marked line is ever zero. The price is extra
  irregular vertices inside patches.
- [R] The authors: "We do not possess a demonstration" that the required conditions can always be met (section 8).
  Their evidence is 9,877 of 10,000 models.
- [I] A different architecture from ours (no global grid map), so no rule of step Z comes from it.

## What this changes
1. **Candidates for "new" from the last message.** "Marked lines carried through with a guarantee" is not new as an
   aim or as a mechanism: Lyon 2021 section 4.4 (and by its account the 2015 paper) trace them into the T-mesh,
   Pietroni 2021 keeps them by construction. Dropped. "A certificate per result" is in none of the three; whether
   it is in the 2015 or 2019 papers is not known (both only partly read). The winding question is in none of the
   three.
2. **What is ours in part D, as far as these three go** [I]: the three deviations from Lyon 2019 recorded in the
   plan (heights from layout points, the kept-side rule, patches before arcs), lines Z1 to Z3 as checks, and the
   exact-sign check. The deviations are where our walls are.
3. **Questions for the mathematicians.** Questions 1, 2 and 3 are answered by Heistermann 2023 and its citations and
   should not be sent. Question 4 (winding) stays, after the 2015 paper is read in full (register debt).
4. **Stage II.** The published answer to "the greedy second stage is not optimal" is to solve the flow problem,
   not to widen the greedy search. Stays parked; when it is taken up, the choice is between the 2023 method
   re-implemented from the paper and a wider greedy, and the first has a proof.
5. **Addendum 10, held zero pieces.** Third wording. The first said every marked piece with number 0 must leave the
   cell borders (false: on the blade 849 of 866 such mesh edges stay walls). The second said nothing is left to
   decide (overshot, Kajetan's objection: the 17 lost edges are what allowing zero costs). What stands:
   - The choice between allowing zero on marked pieces (Lyon 2019/2021) and forbidding it (Pietroni 2021, every
     piece at least 1) is real. Forbidding it everywhere would force up 728 of the blade's 4,348 held T-mesh edges.
   - [M, reviewer] None of the blade's 17 lost pieces is shown to be inherent to allowing zero. Each is the last
     piece of a marked line with the trace running on from its free end; 16 are kept by counting a held zero piece
     at a strip's end as critical, the 17th by the other preference on ties; no single rule kept all 17 (review
     `REPORT.md`, claim D). So the losses measured so far are the kept-side rule, a matter for addendum 10.
   - [R, read today] Campen 2015 section 9.1: marked lines are traced first; a marked line with no cone gets
     virtual nodes at its end points; the numbers are invalid when any point of a marked edge is reached at zero
     distance from a critical node not on that line. Section 10: forbidding zero on an edge is one condition in
     their second stage (no step that takes the edge below 1).
   - [C, source read today] Our check has that rule: `valid()` in `src/AutoRemesher/tmeshquantizer.cpp` (lines 529
     to 612) rejects numbers when an edge of a critical line the start node is not on runs through the start's
     point; `tmesh.cpp` makes line ends and corners nodes and seeds a closed line that has none. No gap against
     the paper was found.
   - Kajetan, 2026-12-06: Thursday's answer stays for now (a lost piece is counted and the solve goes on). Whether
     anything is left to decide depends on whether addendum 10 finds one rule that keeps all 17.

## What would falsify this
- Any of the "[R]" lines failing against the paper's page.

## What I did not re-check
- The formulas of Heistermann 2023 section 3 against the PDF pages.
- The 2015 paper beyond sections 9 and 10 and the conclusion (read today), and the 2019 paper; Lyon 2021 leans on
  both for feasibility and the mesh step.
- Whether our T-mesh meets the assumptions of lemma 1.
- The licence of the 2023 solver library.
