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
The texts are in the workspace (`/home/claude/papers`, copies of `/tmp/papers`), not in the repo.

## Held as text
| File | Paper | Read so far (by my records) | Debt: read before |
|---|---|---|---|
| `qgp.txt` | Campen, Bommes, Kobbelt 2015, Quantized Global Parametrization | Section 9.1 (2026-12-03). Sections 9 and 10 and the conclusion in full (2026-12-06). Sections used for part C in earlier sessions; which, my notes do not say | stage 0 |
| `lyon2019.txt` | Lyon, Campen, Bommes, Kobbelt 2019, Parametrization Quantization with Free Boundaries | Definitions 6.1, 6.2, the three operators, the implementation paragraph, appendix A.3 | addendum 10 (sections 5.2.1 and 6 in full) |
| `lyon2021.txt` | Lyon, Campen, Kobbelt 2021, Quad Layouts via Constrained T-Mesh Quantization, doi:10.1111/cgf.142634 | All of the text, sections 1 to 8, from the PDF Kajetan attached (2026-12-06; same text as the file). Not read: the reference list, the numbers in tables 1 and 2. Figures not seen | none |
| `bimdf.txt` | Heistermann, Warnett, Bommes 2023, Min-Deviation-Flow in Bi-directed Graphs for T-Mesh Quantization, doi:10.1145/3592437 | All of the text, sections 1 to 7 and appendix A (2026-12-06). The formulas came out of the text extraction broken, so they were read from the sentences round them. Not read: the reference list, appendix C's tables. Figures not seen | the formulas of section 3 from the PDF pages, before any solver is written from it |
| `quadwild.txt`, `quadwild_flow.txt` | Pietroni, Nuvoli, Alderighi, Cignoni, Tarini 2021, Reliable Feature-Line Driven Quad-Remeshing, doi:10.1145/3450626.3459941 (the two texts are the same paper) | All of the text, sections 1 to 8, from the PDF Kajetan attached (2026-12-06). Not read: the reference list, table 1's numbers. Figures not seen | none |
| `14fieldtrace.txt` | Myles, Pietroni, Zorin 2014, Robust Field-aligned Global Parametrization | Lines 13 to 104 (abstract, introduction, overview) | addendum 10 (the collapse it describes); part A |
| `2025-Penner.txt` | Feature-Aligned Parametrization in Penner Coordinates (2025) | Not read | part A |
| `igm.txt` | Bommes et al. 2013, Integer-Grid Maps for Reliable Quad Meshing | No record | steps S, O |
| `direct_seamless.txt` | Direct Seamless Parametrization | No record | part A |
| `motorcycle.txt` | Eppstein et al. 2008, motorcycle graphs | No record | none planned |
| `qex.txt` | Ebke et al. 2013, QEx | No record | step X |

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
| Floater 2003, One-to-one piecewise linear mappings over triangulations | All 13 pages (text) | Step T is fold-free in exact arithmetic (theorem 6.1) |
| Zaslavsky, Signed Graphs and Geometry (lecture notes) | All 32 pages (text, figures not seen) | The system as a signed graph; frame circuits |
| Shen, Jiang, Zorin, Panozzo 2019, Progressive Embedding | All 13 pages (pages viewed) | No floor in floats; the repair for addendum 10 |
| Finnendahl et al. 2023, Efficient Embeddings in Exact Arithmetic | All 17 pages (text) | Not usable for step T (three border vertices only) |
| Huh, Kim, Park 2018/2020, On toric ideals arising from signed graphs | All 29 pages (text, figures not seen) | The Graver basis (theorem 3.1) |

## Known from an abstract or a search result only
Hemmecke, Onn, Weismantel 2007 (polynomial oracle-time algorithm for convex integer minimization); Smith and
Schaefer 2015; Born, Schmidt, Kobbelt 2021; Capouellez and Zorin 2024 (Penner coordinates).
