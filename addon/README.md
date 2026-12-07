# Quadami for Blender (add-on internals)

Quad-remeshes the active mesh with Quadami's remeshing core. The name Quadami
lives in `quadami/names.py` plus `id`/`name` in `blender_manifest.toml`
(a test checks they agree). The core and its CLI keep their upstream code names
(`autoremesher-cli`, namespace `AutoRemesher`; why: [docs/BUILDING.md](../docs/BUILDING.md)).
The remesher runs in its own process, never inside Blender, so a crash or a
stuck solve cannot take Blender down.

License: GPL-3.0-or-later, like the rest of the fork.

This file is for building and packaging. **Using** the add-on: [docs/USER-GUIDE.md](../docs/USER-GUIDE.md).

## What it does

- **Sidebar > Quadami** shows the parameters of the core's `remesh()`
  (INTERFACE.md §3, in the maintainer's plan folder, not in this repository; the
  code side is `src/AutoRemesher/remesh.h`) and nothing else: target quads, adaptivity and sharp
  edge angle, and in a collapsed *Advanced* section resolution (Quality or
  Fast), anisotropy, edge scaling and smooth normal angle. Ranges and defaults
  are the Qt app's; the tooltips describe the measured effect of each. The
  default target is 5000 quads, not the CLI's 50000, so a first click on a
  laptop finishes quickly.
- **Remesh** reads the evaluated mesh (modifiers applied, object space; with
  Use Modifiers off, a temporary copy of the object without modifiers), starts
  the worker and returns control to Blender. Progress shows in the status bar
  and the panel.
- **Esc** (or **Cancel** in the panel) asks the worker to stop. The core stops
  at its next cancel point, which can take a few seconds inside one solve
  (measured up to 3.5 s, INTERFACE §8), so the add-on waits 5 s before it kills
  the process.
- On success it adds `<name>_remesh` next to the source with the same
  parent, local transform and collections, smooth shaded if the source mostly
  was (no edges marked sharp), hides the source in the
  viewport and in renders, and selects the result. The result points to its
  source (object property `quadami_source`, shown as *Source* in the panel):
  Remesh and Repair Folds on a result run on that source and hide the old
  result. Below *Source*, *Show Original* / *Hide Original* toggles the
  source's viewport visibility (`hide_set`, and clears "disabled in
  viewports"); `hide_render` stays on. The panel warns when the object's scale is uneven (more than 5 %
  between axes), since the quads then stretch with it.
- *Keep from Original* (`transfer.py`) copies from the evaluated source:
  materials (nearest source face per result face), vertex groups and colour
  attributes (Blender's Data Transfer modifier, nearest face interpolated,
  baked), sharp/crease/seam marks (each marked line becomes a shortest edge
  path through waypoints two result edges apart, edges off the line dearer)
  and, opt-in, UV maps (each result face takes the one UV island under its
  centre; corners from the nearest point of that island). A failure there
  becomes a report warning, never a lost result.
  While UV Maps is off and the source's materials read image textures through
  its UV map (`textures.py`), the panel warns, with the UV Maps tick inline.
  While the copied materials have a Normal Map node fed by an image, it notes
  that the normal map does not fit the result and needs a bake.
- *Prepare Bake* (`bake.py`, below *Show Original* on a result) sets the
  result up for a Cycles bake from the source: a new UV map `Quadami Bake`
  (Smart UV Project 66°, kept UV maps stay), one new material (Principled,
  colour image to Base Color, 32-bit Non-Color normal image through a
  tangent Normal Map, both reading that UV map; 1024 px, 2048/4096 in the
  redo panel) in place of the copied slots, the source shown, selectable and
  selected with the result active, and Render Properties > Bake set to
  Diffuse colour only, Selected to Active, extrusion one mean result edge
  (world space), margin 8 px Extend. A painted source whose materials read
  no image and no colour attribute gets a `Quadami Paint` material in its
  slots that feeds the active colour attribute to Base Color. It warns about
  source materials the colour bake reads as black (anything but Principled
  and Diffuse BSDFs, through Mix/Add Shader). The user presses Bake;
  `tests/blender_bake.py` (run by `blender_smoke.py`) does that in Blender.
- *Bake from Original* (`bake.py`, above *Prepare Bake*) runs Prepare Bake,
  then both bakes (Diffuse colour, tangent Normal) at 16 samples as Blender
  bake jobs one after the other (a modal operator waits on
  `bpy.app.is_job_running("OBJECT_BAKE")`; in background mode the bake ends
  before `bpy.ops` returns), packs both images, and restores the source's
  visibility, selectability, its slot materials (paint route), the selection,
  render engine and samples. `blender_bake.py` covers the background path,
  `blender_operator.py` presses it in a window.
- The panel shows the quality report from the worker: status, quads against
  the target, non-quads, holes, handles, non-manifold edges and vertices,
  winding flips, folded faces, input cleanup, empty islands, missing parts,
  fold repair rows, time and warnings (`quadami/report.py`; meanings in the
  user guide §5 and §6); defects are drawn in red. The report is
  kept on the result object (custom property `quadami_report`), so it is
  still there after saving the file. A failed or cancelled run shows its
  status and message instead; the worker's last output lines go to Blender's
  console.
- **Preview Density** (`density.py`) runs the worker with `--plan-only` (the
  run up to its continuous cover solve, about half a run) and draws the
  planned quad size over the active mesh (a `gpu` draw handler; no data is
  written to the mesh). The plan, the mesh arrays and one GPU batch stay in
  memory; **Change** (±20 %, it sets Target Quads) and Target Quads only
  change a shader uniform. The preview is dropped when the object's geometry
  changes or a file loads, and hidden with "preview again" when a planning
  setting changes or Target Quads leaves ±20 % of the plan
  (docs/PREVIEW.md §4.5).
- **Copy Report** (in the result box) puts one text block for a bug report on
  the clipboard (`report.copy_text`): build ids, Blender, system, the run's
  settings (the core's `parameters` plus the panel-only ones the add-on stores
  under `addon` in `quadami_report`), input counts, the result box's rows and
  warnings, step times, the worker's last output (last run of the session
  only, at most 4,000 characters) and the report JSON. No mesh data; home and
  user folder names are redacted.

## How the worker works (and why)

There is no Python binding of the C++ interface yet (TODO G1), so the worker
is a separate program, `autoremesher-cli`: the remeshing core behind a
command line, without Qt (`src/cli/`, built with CMake from the top-level
`CMakeLists.txt`). `worker.py` wraps it (plain Python + numpy, no `bpy`, so
it is testable without Blender):

```
autoremesher-cli -i input.obj -o output.obj --report-json report.json --stdin-control \
    --target-quads N --adaptivity A ...
```

| Need | How |
|---|---|
| separate process | `subprocess.Popen` of the CLI (no console window on Windows) |
| progress | the CLI's `42% done. <step>` lines on stdout, read by a thread |
| cancel | `cancel` line on stdin (`--stdin-control`); kill after 5 s |
| Blender dies | its end of the pipe closes, the worker reads EOF and cancels itself |
| result | the OBJ the CLI writes, plus `--report-json` (schema `autoremesher.remesh-result`) |
| version check | the report's `interface_version` must be 1.x |

The Qt app's headless mode (`autoremesher -i ... -o ...`) takes the same
arguments and shares the `--stdin-control` code, so it still works as a
worker, but it needs Qt at run time.

The add-on looks for the CLI in this order: *Remesher executable* in its
preferences, `$AUTOREMESHER_EXECUTABLE`, the copy bundled in the add-on's
`bin/` folder, `autoremesher-cli` on `PATH`.

This differs from INTERFACE §4, which plans a Blender-Python worker hosting a
nanobind module and exchanging `.npz` files. Swapping in that worker later
only replaces `RemeshJob` in `worker.py`; the operator and panel only use its
`start / poll / cancel / done / outcome` methods. The cost of the CLI route
that the binding removes: OBJ text both ways, slow on multi-million-triangle
inputs (REFERENCE P4). The CLI writes coordinates with 17 significant digits,
so nothing is lost on the way back.

## Windows (10 or 11, 64-bit, Blender 4.2 or newer)

CI builds the Windows package; nothing has to be compiled or installed
besides Blender.

1. **Get the zip.** `quadami-<version>-windows-x64.zip` from the
   [Releases page](https://github.com/KajetanMuczynski/quadami/releases/latest)
   (test builds between releases: user guide §2). Do not unpack it.
2. **Install it.** Blender: *Edit > Preferences > Get Extensions*, the small
   down-arrow at the top right, *Install from Disk...*, pick
   `quadami-<version>-windows-x64.zip`.
3. **Check.** *Edit > Preferences > Add-ons*, expand *Quadami*: the line
   under *Remesher executable* must say *Using: ...\bin\autoremesher-cli.exe*
   with a check mark. Leave *Remesher executable* empty.
4. Continue with the user guide, [docs/USER-GUIDE.md](../docs/USER-GUIDE.md) §3.

`autoremesher-cli.exe` links the C++ runtime and oneTBB statically, so it
needs no Visual C++ Redistributable and no other DLL beyond the ones every
Windows has (CI checks the import table: `ci/check_dll_imports.py`). Its
licenses and the source location are in the zip's `licenses/` folder.

To build it yourself instead (Visual Studio 2022 or newer with the C++
workload, CMake, Git, Python 3.11+):

```
cmake -S . -B build/cli
cmake --build build/cli --config Release --parallel 2
cmake --install build/cli --config Release --prefix build/cli-install
python addon/package.py --cli-prefix build/cli-install
```

The first configure downloads oneTBB from GitHub (pinned commit).

## macOS (Apple silicon, macOS 11.2 or newer, Blender 4.2 or newer)

Experimental and untested on a real Mac. CI builds the macOS package the same
way: `quadami-<version>-macos-arm64.zip` from the
[Releases page](https://github.com/KajetanMuczynski/quadami/releases/latest),
then *Install from Disk...* with that zip and check
*Using: .../bin/autoremesher-cli* in the add-on preferences as above.

`autoremesher-cli` links oneTBB statically and needs only macOS's own
libraries (CI checks with `otool -L`). It is only ad-hoc signed, not
notarized. Not yet tried on a real Mac: if macOS refuses to start it, run
`xattr -dr com.apple.quarantine` on the add-on's folder (shown in the add-on
preferences). Intel Macs: build it yourself as for Linux below
(`brew install cmake`).

## Build and install from source (Linux, Blender 4.2 or newer)

For the ready-made zip see the user guide §2. A zip built this way needs the
same Linux (glibc) as the machine it was built on.

1. **Blender.** Any Blender 4.2 or newer from blender.org (the Linux `.tar.xz`,
   extracted anywhere) or the Snap. Not the Flatpak: its sandbox cannot start
   a program from your home folder. On older GPUs (Intel before Kaby Lake,
   NVIDIA before GeForce 900, e.g. the E7450's HD 5500) use 4.5 LTS: Blender
   5.0 raised the minimum GPU to those generations
   (https://www.blender.org/download/requirements/).
2. **Zip with the remesher**, from the repository (this checkout):

   ```
   sh addon/package.sh
   ```

   It builds `autoremesher-cli` with CMake in `build/cli` (Release,
   `nice -n 10`, two jobs; refuses while another build runs), installs it to
   `build/cli-install` and prints the zip's path,
   `build/addon/quadami-<version>-linux-x64.zip`, with the CLI inside.
   Build dependencies: CMake, a C++17 compiler, `libtbb-dev`. No Qt.
3. **Install the zip.** Blender: *Edit > Preferences > Get Extensions*, the
   small down-arrow at the top right, *Install from Disk...*, pick the zip.
   (Dragging the zip onto the Blender window works too.)
4. **Check.** *Edit > Preferences > Add-ons*, expand *Quadami*; the line
   below *Remesher executable* must say *Using: .../bin/autoremesher-cli*
   with a check mark. To use another build, set *Remesher executable* or
   start Blender with `AUTOREMESHER_EXECUTABLE=<path>`.
5. **Which build.** The grey line at the bottom of the *Quadami* panel (and
   in the preferences) is the build id: commit and commit date, e.g.
   `4d15d5f 2026-10-21` (`-dirty`: uncommitted changes; `pr52 abc1234+master`:
   a PR's CI zip, built from that head merged into master; `dev`: the add-on
   runs from the source tree). The manifest version stays 0.1.0, so Blender's
   extension list cannot tell builds apart. If the add-on and the remesher it
   uses come from different builds, both ids show in red.

`python3 addon/package.py` without arguments makes a zip without the CLI
(`quadami-<version>.zip`, any platform), which then needs the executable
path in the preferences.

To update after a code change: run step 2 again, then in *Get Extensions*
remove Quadami and install the new zip (or restart Blender after reinstalling).

## Using the add-on

How to use it (panel, settings, result rows, warnings, troubleshooting) is in
the user guide, [docs/USER-GUIDE.md](../docs/USER-GUIDE.md), the only
user-facing guide; keep usage instructions there, not here.

Headless check without a window:

```
AUTOREMESHER_EXECUTABLE=build/cli/autoremesher-cli <blender> -b --factory-startup --python-exit-code 1 --python addon/tests/blender_smoke.py
```

It should end with `blender_smoke: OK`. CI runs the same check on the
installed zip with its bundled CLI (`blender_smoke.py -- --installed`).

## Tests

Worker side, against a built CLI (no Blender needed):

```
AUTOREMESHER_EXECUTABLE=build/cli/autoremesher-cli python3 -m unittest discover -s addon/tests -v
```

Covers the manifest matching `names.py`, OBJ round trip, report rows, finding
the bundled CLI, a remesh of a 16k-triangle sphere (counts match the report,
progress non-decreasing), a temporary folder with non-ASCII characters in its
path, cancel by `cancel` line and by closed stdin (worker exits by itself and
reports `cancelled`), kill after the grace time, a rejected input and a
worker that crashes without a report.

Inside Blender, headless (`blender_smoke.py`): reads a sphere through the
add-on, runs the worker and builds the result object, then checks counts,
quads within 0.6-1.5x of Target Quads, transform and the Copy Report text
(build line against `SOURCE_COMMIT` when set, the Folded faces row).

In Blender's window (`blender_operator.py`, installed zip, Xvfb on CI): presses
Remesh on a sphere and on a thin torus, Remesh again on a result, Copy Report
(read back from the clipboard) and Cancel, and checks each run the same way.
Not covered by either: how the panel looks (`blender_panel_shot.py` takes
screenshots for a person to look at), Esc from the keyboard, undo, and
anything on Windows or macOS beyond `blender_smoke.py`; those stay manual.

CI (the `addon` jobs of `.github/workflows/ci.yml`) runs all of it on Ubuntu 24.04 (Blender
4.2 LTS, the oldest supported), Windows (MSVC, Blender 5.2) and macOS on Apple
silicon (Blender 5.2): CMake build,
DLL check (Windows), CLI argument checks, the worker tests, packaging,
`blender --command extension validate` and `install-file` on the zip, then
`blender_smoke.py --installed`. Linux also installs the zip into the current
LTS (4.5) and runs `blender_smoke.py --installed` and `blender_operator.py` there.

## Status (2026-10-22)

- Tested here: `test_worker.py` on Ubuntu 24.04 against `autoremesher-cli`
  with the system oneTBB and with the static oneTBB build Windows and macOS use.
- CI (every PR; docs-only PRs skip macOS): the full add-on check on Linux (Blender 4.2), Windows and
  macOS Apple silicon (Blender 5.2), headless.
- In a real Blender window: only on Linux (the maintainer's laptop, Blender 4.5
  snap). Not covered anywhere: a real Windows desktop, a real Mac (Gatekeeper),
  Windows on ARM, Intel Macs.
