# Other people's code for the same path: what exists, what was read

Found by web search on 2026-12-08 (Kajetan's question: is there no remesher with every step implemented?).
Until then this branch had searched for papers only; that was a gap. Licence rule: `docs/LICENSES.md` (MPL-2.0
is allowed with its notices kept; no code from a repository without a LICENSE; no GPL-3.0-only).

| Code | Licence | What it is | Read how |
|---|---|---|---|
| `github.com/komietty/metriko` (commit `7932da98`, 2026-10-27) | MPL-2.0 (LICENSE file and file headers seen) | Header-only C++, about 7,300 lines, libigl core only. The whole path of Campen 2015: cross field, integer-grid map by iterative rounding, motorcycle graph, quantization, collapse of zero arcs, snapping of the T-mesh onto mesh vertices, cut and Tutte map per patch, SLIM kept seamless, its own extraction after Ebke 2013. Closed meshes only; no marked lines | Shallow clone, read only, not built or run. Read in full: `lib.h` lines 55 to 125 (the driver), `tmesh/emesh_collapse_tq_prepare.ipp`, `tmesh/emesh_collapse_tq_execute.ipp`, `quantization/quantization_validation.h`. Comments and checks only: `tmesh/emesh_postprocess.ipp`, `tmesh/emesh_validate.h`, `tutte/tutte_slim.h`. The rest: file names only |
| `github.com/cgg-bern/quadwild-bimdf`, `nicopietroni/quadwild` | GPL-3.0; excluded here through CoMISo (`docs/LICENSES.md`) | Pietroni 2021 with Heistermann 2023's solver: patches and their side counts, another route than a T-mesh of a seamless map | Search result only |
| Coudert-Osmont et al. 2024, Quad Mesh Quantization Without a T-Mesh; code inside `github.com/mfagerlund/RectangularSurfaceParameterization` (folder `QuantizationYoann`) | Not looked at | Quantizes on a decimated mesh instead of a T-mesh; its abstract says this is easier to adapt to free borders and feature curves. Paper not held, not read | Search result only |
| `github.com/geometryprocessing/penner-optimization` | Not looked at | Code for the Penner-coordinates papers (a part A candidate) | Search result only |
| `github.com/marcgardent/openclare` (Rust), `SableLang/Geometry` | No licence shown: no code may be taken | Two young remeshers on the same route (T-mesh, whole numbers from 0, zero arcs merged, Tutte per patch). Their issue pages list the failures we know: zero arcs that must be held open, folded quads on creases | One issue page of each, through a fetch tool's summary |
| Lyon 2019, Lyon 2021, Myles 2014 | | No code found by these searches | |

## What metriko does at our step Z (read from the code, not from a paper)
- The driver repeats up to 100 rounds: collapse every zero edge that is a part of a longer side on both of
  its sides; then, for every zero quad whose two zero sides are a single edge each, collapse the quad; stop
  when no zero edge is left. Afterwards a check throws if a zero quad is left. This is Myles 2014's loop
  ("an isolated zero edge or a simple zero chain"), with no step for what cannot be collapsed.
- Collapsing a quad lays one "merged line" through it: points on its two long sides sorted by height, pieces
  along a side where two neighbours are on one side, a new line across the quad (shortest in the unfolded
  quad) where they are on opposite sides. This is our kept side with switches.
- The collapse works on the T-mesh as curves on the surface; mesh vertices come later ("snap", then a repair
  of T-mesh edges that cross after snapping).
- Its validity test of the numbers is Campen 2015's only: no two fixed nodes joined by zero edges.
- 68 places in the code stop with an exception. The README says the method "guarantees a valid result";
  nothing in the files read proves the collapse loop ends.
So it is the same method as the papers, built end to end, with the same open point as ours: it tries, and
throws when stuck. It does not replace `docs/research/tracks/order-free-z.md`; it is the first independent
implementation we can compare with.

## What to do with it
- Step O: `tutte/tutte_slim.h` is SLIM with the symmetric Dirichlet energy, kept seamless (the copies of a
  vertex across a wall move together under the quarter turn and whole shift; only cones are fixed), with
  libigl's line search that flips no triangle. This is version 2 of the step-o brief, already written by
  someone else under a licence we may use. The step-o worker reads it before designing.
- A baseline: build it and run it on the `closed` meshes (closed surfaces, which is all it takes): how many
  inputs throw, where, and how many folded quads its output has by `metrics.folded_faces`. Lane P.
- Step Z: its merged line is a second design to hold against ours; whether its loop is stuck on a fold was
  not tested.
