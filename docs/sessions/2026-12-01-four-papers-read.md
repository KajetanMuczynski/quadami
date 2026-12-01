# 2026-12-01 · Claude (cloud thread) · Four papers read before part B: motorcycle graph, QEx, Lyon 2021, Bi-MDF
- Asked (Kajetan): digest all four uploaded papers now, before going further; no web search for them.
- No code and no run in this session. Labels: [C] read in the paper's text or in our code, [I] my inference.

## What was opened, and how
All four from the uploaded PDFs, text taken with `pdftotext`. No figure was viewed in any of them, so everything
the papers define by an inset picture I have from the surrounding text only.
| Paper | Read | Not read |
|---|---|---|
| Eppstein, Goodrich, Kim, Tamstorf 2008, Motorcycle Graphs | sections 1-10 in full, table 1 | figures, references |
| Ebke, Bommes, Campen, Kobbelt 2013, QEx | sections 1-8 in full, algorithms 1-8 | figures; algorithm 2's formulas for rotation 1 and 3 came out garbled |
| Lyon, Campen, Kobbelt 2021, Quad Layouts via Constrained T-Mesh Quantization | sections 1-6 in full, prose of 7 and 8 | figures and insets (they define S_ij, n_i*, alpha_ij), digits of tables 1-2 |
| Heistermann, Warnett, Bommes 2023, Min-Deviation-Flow (Bi-MDF) | sections 1-3.4 in full; 3.5-5 and appendix A as prose only (lines of 45 characters or fewer were filtered out, which drops most formulas) | algorithms 1-2, the QuadWild appendix, tables 1-4, figures; 4.4 and 5.4 (polygonal patches) only skimmed |
Still not read at all: Lyon et al. 2019 (free boundaries), Mandad and Campen 2019 (exactly seamless maps),
Lyon et al. 2021b (relaxed singularities), Campen 2019, Capouellez-Zorin 2024. Garanzha 2021 not re-read.

## Eppstein 2008 [C]
- Defined on an existing quad mesh: one particle per edge leaving each irregular vertex, all moving one edge per
  step, straight on at regular vertices. A particle stops at a vertex already visited, at a border vertex, or
  head-on with another. Three or four arriving together all stop; two arriving at a right angle: one stops by a
  fixed handedness rule, the other goes on. All border edges belong to the graph.
- Every cell is a disk without irregular vertex, hence an a-by-b grid (lemmas 2, 3). The disk argument uses the
  irregular vertices: a mesh with none is a disk, an annulus or a torus and gets no particle at all.
- Moving all particles at the same speed is needed only for the result to be canonical. Different speeds or start
  times still give a valid partition (section 7).
- Size: at most 5n - 4X nodes, 8n - 8X edges, 3n - 3X cells for n irregular vertices, X the Euler characteristic.
- What is NP-complete here is finding the partition with the FEWEST cells (theorem 2, proof needs high genus).
  It says nothing about quantization. The motorcycle graph is within a constant factor of that optimum.
- "Small changes to a model may propagate and cause large changes to our partition."

## QEx 2013 [C]
- Guarantee: a valid quad mesh for a fold-free integer-grid map. With folds it usually still gives quads, but
  cones may be merged ("does not guarantee to preserve singularities") and hand-made cases fail.
- Cleaning before any tracing: (1) collapse edges of zero length in the map; (2) read each edge's transition from
  the map and round its rotation, then its shift, to whole numbers; (3) per vertex, cut the coordinates to the
  precision the largest of its charts can hold and carry the value round the fan, so that going round a vertex
  returns exactly; a cone is put on the fixed point of its accumulated transition, not merely rounded. After
  that one exact orientation test (Shewchuk) decides everything locally.
- Algorithm 5 walks from a grid point to the grid point ONE unit away, triangle by triangle, with a tie rule for
  lines through vertices and along edges, turning round when the map's orientation flips, and giving up at a
  border. It never tests one path against another.
- Folds inside one grid cell are invisible to it. Valence should come from the field, not from angle sums.
- At a border, faces crossing it are dropped: a border not on a grid line leaves the mesh short of the border.

## Lyon 2021 [C]
- Aim is a COARSE LAYOUT: minimise the total length of quad strips, subject to a bound alpha on how far a layout
  edge turns from the map's isolines. It is not a target-edge-length method; its comparison says the 2015 method
  gives more even quads and denser layouts.
- Paths do not stop at the first crash but run on until the alpha rule is met; smaller alpha, far more edges.
- Lemma 1: if on every path at least one edge between its start and its first meeting with an earlier path gets
  length 1 or more, no two cones collapse. One linear inequality per path. Sufficient, not necessary: it also
  forbids two cones being apart only in the minor direction, which the 2015 test allows. The paper says the lemma
  holds as well when paths stop at the first crash.
- Marked lines and borders: aligned in the map, traced as paths, and every path that runs into one must itself
  be 1 or longer (their alpha = 0 case).
- One unknown per strip instead of per edge: at most 1.5 n unknowns for n paths.
- All edges set to 1 or more is always consistent, so the program always has a solution.
- Solved with Gurobi. Turning the result into a mesh: either the 2015 final solve, or the re-embedding of
  Lyon 2019 section 6, which they chose "for guaranteed reliability". Limitation named: blind to distortion
  already in the map.

## Bi-MDF 2023 [C]
- Consistency (opposite sides equal) is flow conservation on the dual of the T-mesh; it cannot always be
  oriented as an ordinary flow, so edges may have two heads or two tails. With a convex cost per edge and plain
  lower/upper bounds this is solved EXACTLY in polynomial time: start from a doubled ordinary min-cost flow, then
  improve by weighted perfect matchings until one round brings nothing (theorem 3.8 proves that is the optimum).
- Constraints of the kind "this PATH is 1 or longer" do not fit. Two ways: pick, greedily, single sides to hold
  at 1 (smaller search space, worse result), or quantize the two sides of a path separately ("half-arc"), which
  fits exactly but afterwards needs the T-mesh re-routed inside the triangle mesh (appendix A, the most intricate
  step of the paper) and loses Lyon's angle bound.
- Figure 1, one model (genus 548, 16,476 cells): 2015 method 812 s, energy 2,049.7; flow with greedy constraints
  2.91 s, 2,587.3; half-arc 3.29 s, 2,081.7. So on that example the 2015 heuristic had the lowest energy and was
  about 250 times slower. A generic solver can stall for hours on 126 cells (figure 3).
- It says an existing iterative method such as the 2015 one could be sped up by starting from a flow solution.
- Code: libSatsuma, with LEMON; the faster Blossom-V matching "is not available under a free license". Their
  T-mesh pipeline (libIGM) is not public.

## Checked in our tree [C]
- `docs/LICENSES.md` already clears libSatsuma (MIT) and forbids Blossom-V and quadwild-bimdf. LEMON has no row
  of its own.
- The vendored libQEx keeps transitions as whole numbers (`TransitionFunctionInt`, `ROUND_QME` on the shift in
  `extract_transition_functions`) and its cleaning and path code are private. It cannot clean or trace the map
  BEFORE rounding, where shifts are not whole numbers.

## What this changes [I]
1. Part B, gaps in the committed plan (addendum in `2026-12-01-plan-part-b-tmesh.md`, written before any code):
   a closed held loop with no cone on it had no start point (the plan said "at each end"; a loop has none), so
   the cell between two rings would be an annulus; arrivals at the same moment had no rule, and on the symmetric
   meshes of `primitives` they are the normal case; the contract "no bad face" was not tied to an exact test.
2. Part B, not specified by any paper read: testing one path against another and ordering the crashes. QEx gives
   the walk and the exactness idea only. Our own design, so B1-B3 are its only proof.
3. Part B, exactness on a map with non-whole shifts is my extension of QEx's cleaning (shifts cut to the same
   binary grid as the coordinates). Mandad and Campen 2019 is the paper on exactly this and I have not read it.
4. Part C: Lyon's lemma can replace the 2015 validity search (a walk over zero-length cells from every cone) by
   one sum per path. With paths that stop at the first crash the sum runs over the whole path, so the rule would
   read "every path, and every path ending on a marked line, is 1 or longer". That reading is mine, from the
   definitions; the paper states only that the lemma still holds. Cost: stricter than the 2015 test.
5. Part C solver: three routes now on the table. (a) The 2015 two-stage greedy as designed: small code, no
   dependency, no optimum, slow on thousands of cells. (b) libSatsuma: exact for plain bounds, fast, but the path
   constraints need either the greedy cover or the half-arc re-routing. (c) (a) started from (b). No decision
   needed before part B passes; B must record, per path, its edges in order, or none of them can be built.
6. The hardness statement in the professors' note needs narrowing: 2015 calls the whole task NP-hard and its
   method a greedy approximation; 2008's NP-completeness is about the smallest partition; 2023 shows that
   consistency plus a convex cost plus plain bounds is polynomial (matching). What stays hard is keeping cones
   apart. Keywords to add: bidirected flow, b-matching, T-join, binet matrices (Edmonds, Johnson).
7. Dragon_Flail's rings are tori without cones [I, not re-checked on the dumps]: the T-mesh of such a piece is
   one seeded cell and its quantization is two whole numbers. Parts B-D cannot be what fixes them; the thin-part
   floor stays a separate fix.
8. Lyon 2021b is cited as allowing paths traced directly in the field, without a fold-free map. If that holds it
   would bypass part A, the weakest part we have. Not read; flagged, not acted on.

## What would falsify this
- 4: a T-mesh where every path is 1 or longer and two cones still share a grid point.
- 1: an island with a closed held loop and no cone where the unamended plan already yields four-cornered cells.
- 7: a ring island of Dragon_Flail with a cone in its field.

## What I did not re-check
- Any formula of the 2023 paper; the handedness rule's exact wording against a figure; the 2021 insets.
- Whether seeded regions without cones always end as disks (no proof in 2008 for that case).
- LEMON's licence; libSatsuma's build without Blossom-V.
