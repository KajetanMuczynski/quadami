# Reading register (experiment branch `exp/guide-ring-cycles`)

Why this exists: on 2026-12-06 three checks re-found what a paper we already held is about (Heistermann, Warnett,
Bommes 2023). The paper had been cited for one fact and never read past its abstract. A gate over the code does
not catch that; this register and its three rules are meant to.

## Rules
1. Every paper cited in `docs/` has a row here that says what was actually read. The research gate fails on a
   citation without a row.
2. Before an addendum plans an experiment, a check or a rule on a topic, it carries a line "prior art": the rows
   consulted, the search run, and who already answers the question, if anyone. A row that says "abstract only" or
   "not read" for a paper on that topic is a debt: the paper is read first.
3. Every fresh reviewer is also asked: is this result already in a paper we hold? Name it.
4. (Added 2026-12-06, after the gate's first run.) A statement of what was read is made from the session notes
   named in this table, never from memory. The first version of this table was written from memory and was wrong
   on all eleven rows: it said "no record" or "abstract only" for papers whose reading notes were in
   `docs/sessions/` all along. Before a "prior art" line is written, the notes of every row on the topic are opened.
The texts are in the workspace (`/home/claude/papers`, copies of `/tmp/papers`), not in the repo.

## Held as text
Each row names the session note that records the reading. Figures were not looked at unless the row says so.
| File | Paper | Read, and the note that records it | Debt: read before |
|---|---|---|---|
| `qgp.txt` | Campen, Bommes, Kobbelt 2015, Quantized Global Parametrization | Full text, 12 pages, from the PDF (2026-12-01, `2026-12-01-qgp-read-and-noise.md`; the weight formula came out garbled). Sections 9 and 10 and the conclusion again on 2026-12-06. Sections 5 and 7.1.1 again on 2026-12-07 (`2026-12-07-results-addendum-13-receiver-first-and-repair.md`) | none |
| `lyon2019.txt` | Lyon, Campen, Bommes, Kobbelt 2019, Parametrization Quantization with Free Boundaries | All text of sections 1 to 8 and appendix A.1 to A.3 from the PDF; pages 5, 6, 8 and 9 also viewed as pages (2026-12-02, `2026-12-02-lyon-2019-read.md`). Section 6.1 and appendix A.3 again on 2026-12-06 for addendum 10. Pages 8 to 10 viewed as pages again on 2026-12-06 (evening, `2026-12-06-why-fourth-and-fifth-reread.md`): the operators' shortest-path re-embedding and the order "zero arcs before zero cells", which our step Z did not follow. Section 6.1 once more from the text on 2026-12-07 for addendum 12 (the rewrite; `2026-12-07-results-addendum-12-rewrite.md`). Section 6.1 and appendix A.3 again on 2026-12-07 (`2026-12-07-results-addendum-13-receiver-first-and-repair.md`) | none |
| `lyon2021.txt` | Lyon, Campen, Kobbelt 2021, Quad Layouts via Constrained T-Mesh Quantization, doi:10.1111/cgf.142634 | Sections 1 to 6 in full and the prose of 7 and 8 (2026-12-01, `2026-12-01-four-papers-read.md`). All text again on 2026-12-06 (`2026-12-06-reading-three-debts.md`). The insets that define S_ij, n_i* and alpha_ij not seen. Keyword search and the hits read on 2026-12-07 (`2026-12-07-results-addendum-13-receiver-first-and-repair.md`; not a re-reading) | none |
| `bimdf.txt` | Heistermann, Warnett, Bommes 2023, Min-Deviation-Flow in Bi-directed Graphs for T-Mesh Quantization (Bi-MDF 2023), doi:10.1145/3592437 | Sections 1 to 3.4 in full, 3.5 to 5 and appendix A as prose (2026-12-01, `2026-12-01-four-papers-read.md`). All text again on 2026-12-06. The formulas came out of the text extraction broken both times. Appendix A once more from a fresh text of the PDF (evening, `2026-12-06-why-fourth-and-fifth-reread.md`; figure 19 not seen) | the formulas of section 3 from the PDF pages, before any solver is written from it |
| `quadwild.txt`, `quadwild_flow.txt` | Pietroni, Nuvoli, Alderighi, Cignoni, Tarini 2021, Reliable Feature-Line Driven Quad-Remeshing, doi:10.1145/3450626.3459941 (the two texts are the same paper) | Full text from the PDF (2026-12-01, listed in `2026-12-01-qgp-read-and-noise.md`, no notes on its content). All text again on 2026-12-06 with notes. Keyword search on 2026-12-07 (`2026-12-07-results-addendum-13-receiver-first-and-repair.md`; no hit, not a re-reading) | none |
| `14fieldtrace.txt` | Myles, Pietroni, Zorin 2014, Robust Field-aligned Global Parametrization | Full text from the PDF (2026-12-01, listed in `2026-12-01-qgp-read-and-noise.md`, no notes on its content). The passage on zero chains and their collapse (lines 908 to 1012 of the text) again on 2026-12-06, notes in addendum 10's prior-art part; the collapse step and propositions 3 and 4 once more from a fresh text of the PDF (evening, `2026-12-06-why-fourth-and-fifth-reread.md`; the supplement with the proofs is not held). Section 7.2, propositions 3 and 4 and the limitations again on 2026-12-07 (`2026-12-07-results-addendum-13-receiver-first-and-repair.md`) The supplement with the proofs (`14fieldtrace_proofs.txt`, from the PDF Kajetan attached on 2026-12-08, 4 pages): all of it as text, figures not seen (`docs/research/briefs/order-free-step-z.md`) | the rest: re-read with notes before part A |
| `2025-Penner.txt` | Feature-Aligned Parametrization in Penner Coordinates (2025; cited in our notes as Capouellez 2025) | Full text from the PDF (2026-12-01, same list, no notes on its content). Keyword search and the hits read on 2026-12-07 (`2026-12-07-results-addendum-13-receiver-first-and-repair.md`; not a re-reading) | part A: re-read with notes |
| `igm.txt` | Bommes et al. 2013, Integer-Grid Maps for Reliable Quad Meshing | Full text from the PDF (2026-12-01, same list, no notes on its content). Keyword search and the hits read on 2026-12-07 (`2026-12-07-results-addendum-13-receiver-first-and-repair.md`; not a re-reading) | steps S, O: re-read with notes |
| `direct_seamless.txt` | Direct Seamless Parametrization | Full text from the PDF (2026-12-01, same list, no notes on its content). Keyword search on 2026-12-07 (`2026-12-07-results-addendum-13-receiver-first-and-repair.md`; not a re-reading) | part A: re-read with notes |
| `motorcycle.txt` | Eppstein, Goodrich, Kim, Tamstorf 2008, Motorcycle Graphs | Sections 1 to 10 in full, table 1 (2026-12-01, `2026-12-01-four-papers-read.md`). Keyword search on 2026-12-07 (`2026-12-07-results-addendum-13-receiver-first-and-repair.md`; no hit) | none |
| `qex.txt` | Ebke, Bommes, Campen, Kobbelt 2013, QEx (also written QEx 2013) | Sections 1 to 8 in full, algorithms 1 to 8; algorithm 2's formulas came out garbled (2026-12-01, `2026-12-01-four-papers-read.md`). Sections 1 to 3.1 again on 2026-12-07 (`2026-12-07-results-addendum-13-receiver-first-and-repair.md`) | step X: algorithm 2 from the PDF page |

## What the three texts read on 2026-12-06 settle
Notes: `docs/sessions/2026-12-06-reading-three-debts.md`. In one line each:
- Heistermann 2023: quantization is a flow in a bi-directed network; every circulation splits into circuits that pass
  a node at most twice; a search over strips (a subset of the circuits) is not optimal, a matching solver is. Our
  checks a, b and c of 2026-12-06 re-found this. Border edges and the validity condition are handled there too.
- Lyon 2021: validity as one linear row per trace (lemma 1, sufficient, not necessary); marked lines and borders are
  traced into the T-mesh (section 4.4); after quantization the mesh is made by Lyon 2019 section 6, which is our
  steps E, Z and T.
- Pietroni 2021: marked lines are kept by making them patch borders and giving every piece at least one edge; the
  authors state they have no proof that it always ends.

## Read from PDFs Kajetan attached (2026-12-03), full text
| Paper | Read | Used for |
|---|---|---|
| Floater 2003, One-to-one piecewise linear mappings over triangulations | All 13 pages (text). Keyword search on 2026-12-07 (`2026-12-07-results-addendum-13-receiver-first-and-repair.md`; no hit) | Step T is fold-free in exact arithmetic (theorem 6.1) |
| Zaslavsky, Signed Graphs and Geometry (lecture notes) | All 32 pages (text, figures not seen) | The system as a signed graph; frame circuits |
| Shen, Jiang, Zorin, Panozzo 2019, Progressive Embedding | All 13 pages (pages viewed). Sections 1 to 3.2 and the limitations again as text on 2026-12-06 (`2026-12-06-why-fourth-and-fifth-reread.md`); appendix A not re-read. On 2026-12-07 as text: section 3.2, algorithms 1 and 2, the text on stages 1 and 2, definition A.6, figure 5's caption, local smoothing (`2026-12-07-results-addendum-13-receiver-first-and-repair.md`); lemma A.11's proof not read. The first reading of algorithms 1 and 2 for addendum 13 was wrong in three places (addendum 13a) | No floor in floats; the repair for addendum 10. Names the exponentially small areas of Tutte's map as the cause of float failures (sections 2.1, 3.1), which is our fourth failure; its 1e20 test uses one equilateral reference triangle, ours the surface triangle |
| Finnendahl, Bogiokas, Robles Cervantes, Alexa 2023, Efficient Embeddings in Exact Arithmetic | All 17 pages (text). The passages on borders searched and read again on 2026-12-06 (evening). On 2026-12-07: the fixing method's limits and its comparison with Progressive Embedding (lines 1644 to 1656 and 2655 to 2705 of the text; `2026-12-07-results-addendum-13-receiver-first-and-repair.md`) | Not usable for step T (three border vertices only; the border cannot be prescribed) |
| Rourke, Sanderson 1972, Introduction to Piecewise-Linear Topology | Not held, not opened. Cited from memory on 2026-12-08 for regular neighbourhoods (`docs/research/tracks/order-free-z.md`, L4) | The statement used (a regular neighbourhood contracts onto what it surrounds) is to be checked in the book before the proof is relied on |
| Brückler and Campen 2023, Collapsing Embedded Cell Complexes for Safer Hexahedral Meshing (Campen 2023), doi 10.1145/3618384 | Read in full as text on 2026-12-08 by the first thread: all 24 pages of the PDF Kajetan attached (sections 1 to 9, appendices A and B; tables skimmed; no figure seen as an image). Used in `docs/research/tracks/order-free-z.md`, 0b. Another thread's note on it exists in the Project |
| Brückler, Bommes, Campen 2022, Volume Parametrization Quantization for Hexahedral Meshing, QGP3D (Campen 2022), doi 10.1145/3528223.3530123 | Read in full as text on 2026-12-09 by the first thread: all 19 pages of the PDF Kajetan attached (sections 1 to 8, both tables; no figure seen as an image). Used in `docs/research/tracks/order-free-z.md`, 0e. Also read by track `separation-checks` (its own row) |
| Brückler and Campen 2026, Volume Quantization with Flexible Singularities for Hexahedral Meshing (Campen 2026), doi 10.1111/cgf.70349 | Read in part on 2026-12-09 by the first thread, from the PDF Kajetan attached (18 pages): full text extracted and keyword-searched; read: introduction, related work, sections 3.3, 4.1.2, 4.2, start of 4.3, the collapse paragraph of section 6, start of 7.1. Not read: objective (section 5), results, appendix; no figure seen |
| Brückler, Bommes, Campen 2024, Integer-Sheet-Pump Quantization for Hexahedral Meshing (Campen 2024) | Read in part on 2026-12-09 by the first thread, from the PDF Kajetan attached (13 pages): full text extracted and keyword-searched; read: contribution, method overview, the places citing the collapse papers. Not read: the method and results |
| Coudert-Osmont, Desobry, Heistermann, Bommes 2024, Quad Mesh Quantization Without a T-Mesh (Coudert-Osmont 2024), doi 10.1111/cgf.14928 | Not held. Abstract only, through a search result on 2026-12-08 (`docs/research/CODE.md`) |
| Knöppel 2013 (globally optimal direction fields) and Bouaziz 2012 (shape-up projections) | Not held, not opened. Named only because the metriko code cites them (`docs/research/CODE.md`) |
| Huh, Kim, Park 2018/2020, On toric ideals arising from signed graphs | All 29 pages (text, figures not seen) | The Graver basis (theorem 3.1) |

## Cited in this branch's notes, not held and not read as full text
| Paper | How it is known |
|---|---|
| Bommes, Zimmer, Kobbelt 2009, Mixed-Integer Quadrangulation (Bommes 2009) | cited by the papers above and in `2026-11-30-cover-lattice-parity.md`; not opened in this branch |
| Campen et al. 2019, Seamless Parametrization with Arbitrarily Prescribed Cones | a web fetch's summary only (`2026-12-01-qgp-read-and-noise.md`) |
| Capouellez and Zorin 2024 (also written Capouellez-Zorin 2024), Seamless Parametrization in Penner Coordinates | a web fetch's summary only (same note) |
| Mandad and Campen 2019, exactly seamless maps (Mandad 2019) | not read at all (`2026-12-01-four-papers-read.md`) |
| Garanzha et al. 2021, foldover-free maps (Garanzha 2021) | re-implemented as the repo's repair step by another thread; not re-read in this branch |
| Rabinovich 2017 and Shtengel 2017 (optimisers) | named by Lyon 2019; citations only |
| Colin de Verdière and Lazarus 2005, system of loops (Verdière 2005) | named by Lyon 2019 and the 2019 cones paper; citation only |
| Chen 2017 and Kotnyek 2002 (circuits of bi-directed networks, binet matrices) | cited by Heistermann 2023 for the fact that a circuit passes a node at most twice; not opened |
| Hemmecke, Onn, Weismantel 2007; Smith and Schaefer 2015 (Smith 2015); Born, Schmidt, Kobbelt 2021 | an abstract or a search result only |
| Coudert-Osmont et al. 2024, Quad Mesh Quantization Without a T-Mesh, doi:10.1111/cgf.14928 | a web search result only (2026-12-08, `docs/research/CODE.md`); not held, not read |
| Corman and Crane 2025, Rectangular Surface Parametrization | not held, not read; named in `docs/LICENSES.md` as the repository that carries Coudert-Osmont 2024's code (its README read for the licence only, 2026-12-08) |
| Knöppel 2013 (cross field) and Bouaziz 2012 (shape-up projections) | not opened in this branch; named in `docs/research/CODE.md` as metriko's steps 1 and 7b, from metriko's code |
| Liu et al. 2021 (surface multigrid), Gillespie, Springborn, Crane 2021 (CEPS), Coiffier-Corman 2023 (moving frames), Dielen et al. 2021, Nagar and Raman 2018, Ray 2025 | not opened in this branch; licence rows of `docs/LICENSES.md` (older research threads, on master), cited for their code's licence only |
