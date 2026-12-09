# Brief: a step Z that does not depend on the order of its strips (design and proof first)

Track `order-free-z`. Owner: Kajetan, in his own chat outside this project; no thread here works on it unless he says so. This
track is the only one that edits `tools/bench/tmesh_zero.py`.

## The problem, measured
Step Z hands the triangles of each zero strip to a neighbour, one strip at a time, and must read each strip's
two ends as two points first. Whether it can depends on what was handed over before.
- In index order no solve of 646 is stuck. `closed` `ellipsoid_0.4_0.003/fast-t150/u4`, the one solve that was
  stuck before rule V1, is stuck in 115 of 200 shuffled orders without V1 and in 76 with it ("a strip whose
  ends are not two points"); V1 rescues 39 orders and breaks none. On 313 other `closed` solves in three
  other orders nothing else is stuck. Every run that ends passes an independent check of cells, areas, walls
  and quad count. (`docs/sessions/2026-12-07-results-addendum-13-receiver-first-and-repair.md`, reviewer.)
- Mechanism of the known case: zero strip 34 lies between two consecutive edges of strip 54's own side round
  a critical node with two walls; handing 34 into 54 leaves an edge with cell 54 on both sides. It passes
  exactly when 54 is handled before 34 (`2026-12-06-why-fourth-and-fifth-reread.md`).
- V2 (another order when stuck, addendum 14) hides this; it does not solve it. Two orders that both end give
  different embeddings of the same layout (32 of 422 `closed` solves differ in their floor numbers).

## What the papers give (read 2026-12-08 from the text of the PDF of Myles 2014's supplement, all 4 pages;
figures not seen; the main paper's section 7.2 read on 2026-12-07)
- A zero chain is a run of quads joined across zero edges, from an edge e0 to an edge en. A simple zero chain
  is one whose e0 has no T-joint.
- Proposition 3 with its proof: if there is a zero chain there is a simple one, found by walking from a side
  edge with T-joints into the sub-chain between two adjacent T-joints, again and again; the walk either ends
  at a simple chain or comes back to where it started, and in that case the lengths were not forced to zero.
- Property 3: a chain can be collapsed if its quads contain no zero loop and no vertex of valence 1.
- What a collapse needs: the two quads joined across an edge are different quads, and the ends of that edge
  have valence 3 or more; the two vertices merged are different, and the faces on both sides keep at least
  three vertices.
- Proposition 4 with its proof: by induction, the collapse of a simple chain goes through if every T-joint
  has extended valence 3 or more, no two valence-3 cones are joined by a zero path, and there is no zero
  loop. Where this fails the paper inserts 2 to 6 pairs of cones; that changes the numbers.
- Our inputs break the valence condition often: critical nodes with two walls or fewer are 137 of 2,190 on the
  blade, 48 of 5,384 on `primitives`, 560 of 5,716 on `closed` (`review/2026-12-07-papers/separated.py`).
- Lyon 2019 (section 6, A.3) and Heistermann 2023 (appendix A) give no order; the latter says its result
  depends on the order. Lyon 2019 does claim a proof that its operators never get stuck and end
  (proposition 6.1, appendix A.3), under its free-boundary separation test, which includes a border condition
  (section 5.2) that this branch checks nowhere (`docs/research/tracks/order-free-z.md`, section 0).

## First hypothesis, not tested [I]
Myles' order is "collapse a simple chain; repeat". Step Z's order is by index. "A strip whose ends are not two
points" may be exactly a strip that is not simple at the moment it is handled (its end edge still carries
another zero strip's T-joint), and V1 one case of "simple first". If so, the order rule with a proof is
proposition 3, and what remains open is only where proposition 4's conditions fail.

## What is asked
1. A probe (lane P): at every step of step Z, which strips are simple in Myles' sense; on the 200 shuffled
   orders of the known solve, is the stuck strip always not simple, and is a simple strip ever stuck.
2. A design: the order rule, what is done where proposition 4's conditions do not hold (list the cases by the
   valences involved; count each on the three sets), and what is done on the triangle mesh, not only on the
   T-mesh (the papers collapse the T-mesh; we also have to say which cell every triangle goes to).
3. A proof, written out, of: (a) the procedure ends; (b) at the end every cell of non-zero size is a disc
   whose border passes its nodes in the order and at the distances the numbers say; with every assumption
   named and each assumption counted on the three sets. Where a step is only believed, say so.
4. Only then code, as lane R: the stress arm is shuffled orders, and the line is "no order is stuck".
Kajetan reads the design and the proof before any code.

## Not in this track
Step T, the repair, the slice, the C++ quantizer.
