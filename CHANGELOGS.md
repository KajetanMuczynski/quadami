# Changelog

## Quadami 0.5.0

Feature release (release notes: [docs/releases/0.5.0.md](docs/releases/0.5.0.md)).
Changes since 0.4.0. With default settings, output differs from 0.4.0 on most models: Keep Thin
Parts smoothing (#237), island raise (#224) and same bits on every platform (#231). Interface
1.20 -> 1.24.

Blender add-on
- Bake from Original: colour and normal baked in one click as Blender jobs, images packed, scene put
  back (#226); Prepare Bake sets a result up for a manual Cycles bake (#223)
- Sculpt Mode face sets copied onto the result by the nearest source face (#222)
- Shape > Hard Surface sends Adaptivity 0 (#234)
- Advanced > Fit Surface, off by default (#233)
- Advanced > Quad Smoothing > Keep Thin Parts, the new default (#237)
- Why Remesh is greyed, only the active object is remeshed, result edited since its run (#228)
- Remesh asks first when the target needs more memory than is free (#236)
- Symmetry row says when the half was run again to close a hole (#232)
- User guide §11 "After remeshing" (#227)

Remeshing
- `QuadSmoothing::ThinPart` (`--quad-smoothing thin-part`), default; interface 1.24 (#237)
- Island raise: small islands that lost a part are run again with more quads, on by default
  (`--raise-islands`, interface 1.21) (#224)
- Opt-in surface fit of the output to the input (`--surface-fit`, interface 1.23) (#233)
- Symmetry: half run again at +5/10/15 % when the mirrored result has a new hole (interface 1.22)
  (#232); inner vertices kept off the mirror plane (#230)
- Isotropic remesh may coarsen staircase hard lines on smooth surfaces (#220)
- Same output bytes on Linux, Windows and macOS: `thirdparty/samemath`, no FMA contraction, scalar
  Eigen, ordered containers and full sort tie-breaks (#231)
- Keep-parts retry skipped for islands above 200,000 quads; the sharp-edge fallback stays (#236)
- Unused `RemeshPreview` API removed (#239)

Benchmarks and CI
- `same bits` job required through **CI passed** (#231); wall-time step in the release check (#229)
- Upstream's Qt GUI, qmake project and vendored TBB 2017 removed (#238)
- Branches no longer need to be up to date with master to merge (#225)

## Quadami 0.4.0

Feature release (release notes: [docs/releases/0.4.0.md](docs/releases/0.4.0.md)).
Changes since 0.3.0. With default settings, output differs from 0.3.0 only where the keep-parts
retry keeps a second result (#204). Interface 1.16 -> 1.20.

Blender add-on
- Symmetry X/Y/Z, Keep +/-, Check Symmetry, Fit Plane, Use Object's Symmetry (#201, interface 1.17)
- Remesh continues a waiting Preview Density run; plan quad lines (Grid), optional tint, plans kept
  per object and mesh content (#203, interface 1.18)
- Guides row "N of M unbroken" with red dots at breaks (#208, interface 1.20)
- Use Modifiers toggle and the list of modifiers applied or left out (#207)
- Target Quads too low for a part's holes and handles: warning with Set N (#212)
- Textures: UV Maps warning (#211), normal-map note (#214), Show/Hide Original (#215); user guide
  §10 on keeping or baking textures (#202)
- Follow Marks > Face Sets, experimental, off by default (#216)
- Marks copied onto the result are the ones sent to the remesher, not a modifier's (#205)
- With Symmetry on, the preview says Remesh starts over (#219)

Remeshing
- Symmetric remesh: cut at the plane, remesh one side, mirror back with a closed seam (#201)
- `planReady` callback and `--wait-after-plan`: a run can stop after planning and go on (#203)
- Keep-parts retry: an island that lost surface is parameterized again with protected cones, on by
  default (`--keep-parts`, #204, interface 1.19)
- A keep-parts retry that protects no cone pair stops after the singularity simplifier (same
  output, less time) (#218)
- Per-guide report (`--guide-edges`, measured only, output unchanged) (#208)

Benchmarks and CI
- `symmetry`, `handles`, `facesets` sets; `ab.py` `{sym_axis}`, `{input_stem}` placeholders
- **CI passed** is the required status check on master (#213); README workflow section (#209, #210)

## Quadami 0.3.0

Feature release (release notes: [docs/releases/0.3.0.md](docs/releases/0.3.0.md)).
Changes since 0.2.1. Results differ from 0.2.1 on hard-surface parts, cones, perforated plates,
lace and guided runs. Interface 1.11 -> 1.16.

Blender add-on
- Guides: Draw Guide tool, Mark/Clear Guide, Clear Guides, overlay; guide counts in the result box (#161); greyed on a result, Select Original (#200)
- Preview Density from the core's sizing plan; follows Target Quads within ±20 % (#164, interface 1.13; Change bar removed in #200)
- Next Target Quads hint with Set N after lost parts (#159, interface 1.12)
- Prepared input cached between runs (`input-cache`, 4 newest, 1.5 GB cap) (#194, interface 1.16)
- Panel notes: run time after 30 s, no-progress warning, how to clear imported Sharp marks (#169, #171)
- Missing-surface share in Missing parts and its warning (#178, interface 1.14); small-part floor
  warning (#181, warning only); warnings for sharp edges not kept, guides dropped, voxel-shell parts
- CI presses Remesh, Copy Report and Cancel in a real Blender 4.5 window (#170)

Remeshing
- Creases kept through the isotropic remesh (#166); crease vertices slide along T's creases in
  the smoothing (#195), and the finish with fewer folds on the input is kept (#199); cone apexes
  kept (#135)
- Islands: rerun without sharp edges when they break topology (#165); handle-heavy islands on a
  voxel envelope (#177, interface 1.15); lace islands closed further while broken (#184); small
  crowded hole rims dropped before the remesh (#193)
- Guides: drop only self-folding guides (#185); ear flips off guide lines (#191)
- Fixes: faces with a repeated vertex removed, no libQEx heap corruption (#173); Eigen AMD
  supervariable hash in 64 bits, no hang/segfault at 400k quads (#175)
- Speed: held rows deleted from the factor instead of refactorizing (#172), allocation-free
  untangler projection (#189), incremental clean-up after extraction (#190), nested dissection or
  AMD for large curl systems (#192), faster geodesic pass of the input fold survey (#198)

Benchmarks and CI
- Release gate decides by a per-case sign test (#180); coverage and handle metrics fixed (#174,
  #182); `plates` set

## Quadami 0.2.1

Fix release with one new button (release notes: [docs/releases/0.2.1.md](docs/releases/0.2.1.md)).
Changes since 0.2.0. Output is byte-identical to 0.2.0 on the standard test sets (770 runs).

Blender add-on
- Copy Report button in the result box: build, versions, settings, result rows, warnings, step
  times, the worker's last output and the report JSON on the clipboard; no mesh data, user names
  redacted from paths; works after a failed run
- Folded faces counts twisted quads too (two-diagonal test, quads bent along an input crease of 90° or
  more left out) and shows `N (T twisted)`; interface 1.11 adds `twisted_quads`,
  `folded_or_twisted_faces` and `crease_diagonal_quads`; `folded_faces` is unchanged
- Keep from Original no longer copies a mark that is on more than half of a large mesh's edges
  (zigzag sharp paths on FBX and OBJ imports)

Remeshing
- The fallback extractor leaves an island empty above libQEx's grid bound (8 per target quad +
  1,000), checked on the map's UV area before tracing and on the traced faces after; models with
  very many tiny thin pieces no longer run for many minutes or out of memory

## Quadami 0.2.0

Release with known limits (release notes: [docs/releases/0.2.0.md](docs/releases/0.2.0.md)).
Changes since 0.1.0. Results differ from 0.1.0 on most models. macOS is still experimental and untested.

Blender add-on
- Follow Marks (Sharp on by default; Crease, Seam): marked edges keep a row of quad edges along
  them; marks on more than half of a large mesh's edges are skipped with a warning
- Keep from Original: the result gets the original's materials, vertex groups, colour attributes and
  sharp, crease and seam marks (on by default) and, opt-in, its UV maps
- Missing-parts warning names the cause (thin parts as a limit of Target Quads, pieces with no
  quads, open edges of single-sided surfaces, other) and what raising Target Quads did on test models
- Advanced > Quad Smoothing: experimental Keep Ridges (tangential smoothing), off by default
- Panel text wraps to the sidebar's real width; CI fails on a cut-off label

Remeshing
- Input sanitizer: welds open seams, removes duplicate faces, splits pinched vertices, leaves out
  paper-thin sliver islands (they took minutes, many GB or crashed)
- Marked edges as hard edges (interface 1.10, OBJ `l` lines in the CLI), with a density guard and a
  per-island re-run without marks when the marked run folds
- One sharp-edge test with 0.1° tolerance, so 90° edges are kept at the default Sharp Edge of 90°
- libQEx guards against two endless loops and an out-of-bounds read after the n-gon merge; the
  island falls back to the built-in extractor
- An island whose cover elimination fills in fails on its own instead of taking many GB
- Lower peak memory with byte-identical output

Project
- A CI run for every master merge; macOS nightly instead of per merge
- Bench: crease, Blender primitives and thin-part test sets; metrics time limit; no silent missing numbers

## Quadami 0.1.0

First public release, with known limits (release notes: [docs/releases/0.1.0.md](docs/releases/0.1.0.md)).
Changes since the fork from AutoRemesher 1.2.0 (`4a49f82`). macOS is experimental and untested.
Test builds between releases keep the last version number; the build line in the panel tells them apart.

Blender add-on
- New Blender 4.2+ extension "Quadami": panel in the 3D Viewport sidebar, remesher in its own
  process, Esc to cancel, result next to the hidden original, modifiers used as shown
- Quality report after every run: quads against target, non-quads, holes, non-manifold edges and
  vertices, winding flips, folded faces, empty islands, input cleanup, time, with warnings
- Repair Folds and Re-run: detects folded sculpt input and, on request, repairs it before remeshing
- Build line in the panel and preferences; red when add-on and remesher come from different builds
- Confirmation above 200,000 target quads, with the memory estimate; Target Quads capped at 2,000,000
- Zips with the remesher inside for Linux x64 (glibc 2.28+), Windows x64 and macOS Apple silicon
- Warnings for parts thinner than one quad, missing parts and collapsed islands, and handles lost or
  added against the input
- Opt-in flattening of needle spikes that Repair Folds cannot untangle

Remeshing
- Quad extraction by libQEx, with a built-in fallback extractor for pieces libQEx cannot handle
- Fixes for holes in closed islands and for small islands that came out empty; the holes and empty islands that remain are reported
- Input cleanup: zero-length edges and inconsistently wound patches are fixed before remeshing
- Quad cover rounded greedily on one factorisation, then untangled with its integers held
- Validity check of the map before extraction
- Output projected onto the input surface and relaxed along it
- Default adaptivity 0.5 with a chord-error size law; Fast/Quality resolution setting
- Cones kept off needle tips; exact crossing keys far from the origin
- Clean-up passes no longer delete strips about two quads wide; pieces glued along an edge go
  through libQEx too
- Fixed a libQEx crash on some inputs (Happy Buddha)
- Folded-input detector counts a fold only where the surface turns over

Project
- License GPL-3.0-or-later (upstream MIT notices kept); renamed to Quadami
- CI on every pull request for Linux, Windows and macOS, with an output quality gate
- A/B benchmark harness (`tools/bench/ab.py`) that every quality claim must come from
- Release check on Linux, Windows and macOS against the previous release (`release-check.yml`)
- Tagged releases: draft GitHub release with the three zips, `SHA256SUMS.txt` and build attestations
- Documentation website built from the docs (GitHub Pages)

## AutoRemesher (upstream history, by Jeremy Hu and contributors)

1.2.0
- Reduce triangles and irregular vertices in quad extraction
- Support touch pad pinch and scroll zooming
- Fix parameterization for tiny size model
- Fix repeated file name in the Windows release zip

1.1.0
- Replace Geogram with a native quad parameterizer
- Add anisotropic quad sizing and the `--anisotropy` CLI option
- Improve UV parameterization and quad extraction
- Smooth and project extracted quads onto the input mesh
- Split six-edge faces during quad extraction
- Add source, isotropic, parameterization, and remeshed-model previews
- Show singular vertices and extracted connections in previews
- Fix remeshing of non-manifold meshes
- Fix a resampling data race
- Print headless progress as a percentage
- Add headless remeshing reports
- Enable high-DPI support with Qt 5
- Use Accelerate/BLAS on macOS
- Support Linux CPUs without AVX2
- Update Windows CI and build instructions
- Add a Contributors dialog
- Improve quad extraction and remeshing robustness
- Fix a crash when previewing very large input meshes
- Add mesh simplification and decimated mesh preview
- Allow direct numerical input for remeshing parameters
- Improve progress reporting

1.0.0
- Relicense from GPLv3 to MIT (reimplemented MIT-incompatible dependencies)
- Improve parameterizer, isotropic remesher, and quad extraction algorithms
- Add adaptivity parameter
- Add sharp edge parameter
- Add smooth normal parameter for low-poly mesh
- Replace density with target quads parameter
- Add command-line interface
- Refine main window, theme, and graphics widgets
- Replace app icon

1.0.0-beta.3
- Remesh isolated meshes separately   
- Improve quad extractor  
- Add edge scaling setting for generating low poly  
- Add rough progress reporting (Windows only)  
- Generate quad dominated mesh    
- Improve parameterization for thin surfaces  

1.0.0-beta.2
- Fix holes  
- Replace Poly budget with density setting  
- Remove laplacian smooth in preprocess  

1.0.0-beta.1
- Replace MIQ with QuadCover  
- Implement simple quad extractor  
- Remove libQEx  
- Add OpenVDB for uniform remeshing  

1.0.0-alpha.4
- Add constrained option: Better Edge Flow/Less Distortion  
- Fix libQEx access violation  
- Fix OpenMesh crash  
- Limit singularities to 320  
- Improve wireframe render  

1.0.0-alpha.3
- Support mesh with holes  
- Generate better edge flow by increase the default constraint ratio from 0.4 to 0.5  
- Alleviate spiral pattern by up-sampling  
- Speed up on complex mesh by reducing singularities   
- Add debug dialog  
