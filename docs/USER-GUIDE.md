<!--
SPDX-License-Identifier: GPL-3.0-or-later
Copyright (C) 2026 Quadami contributors
-->

# Quadami user guide

For people who sculpt or model in Blender and want a clean quad mesh, and who are not programmers.
Written for **Blender 4.5 LTS**; Blender 4.2 and newer work the same way.

What the add-on does is checked against its code (`addon/quadami/`; every control and default of the panel
rechecked on master of 2026-12-10). The [panel reference](manual/PANEL-REFERENCE.md) is generated from that code and
lists every setting and button; this guide says when to use them. Blender's
own menus are described from memory where marked *(from memory, check)*: if a menu looks different on
your screen, trust your screen and tell us.

**Start here.** Quadami's strong side is a clean result at the count you ask for: on the 13 public test meshes
of the [results page](gallery/README.md) (5 runs each) every run had 0 non-quads and 0 holes, within 8 % of
Target Quads, and the panel flags in red whatever went wrong. So focus on **Target Quads** (the main knob,
[§4](#4-the-settings)), the **red rows** of the result box ([§5](#5-reading-the-result), [§6](#6-warnings-and-what-to-do))
and **Draw Guide** where you need an edge loop ([§4](#guides-edge-loops-where-you-want-them)). Leave the rest at
the defaults until that works; Hard Surface, Symmetry, Face Sets and Fit Surface each have limits, listed where
they are described. One page to print: [quick start](manual/QUICK-START.md).

Contents: [1 Words used here](#1-words-used-here) · [2 Install and update](#2-install-and-update) ·
[3 Your first remesh](#3-your-first-remesh) · [4 The settings](#4-the-settings) ·
[5 Reading the result](#5-reading-the-result) · [6 Warnings and what to do](#6-warnings-and-what-to-do) ·
[7 Sculpts: what works and what struggles](#7-sculpts-what-works-and-what-struggles) ·
[8 Folded input and Repair Folds](#8-folded-input-and-repair-folds) ·
[9 Troubleshooting](#9-troubleshooting) ·
[10 Textures: keep or bake](#10-textures-keep-or-bake) ·
[11 After remeshing](#11-after-remeshing)

Every setting and button with its default and
tooltip, generated from the add-on's code: [panel reference](manual/PANEL-REFERENCE.md).

---

## 1. Words used here

| Word | Meaning |
|---|---|
| **Remesh** | Throw away the old wireframe of a model and build a new one over the same shape. |
| **Quad** | A face with 4 corners. Animators and modellers prefer them: they bend cleanly and you can select whole loops of them. |
| **Non-quad** | Any face that is not a quad: a triangle (3 corners), a pentagon (5), and so on. A few are normal; the goal is zero. |
| **Edge loop** | A row of edges that runs around the model, like a line of latitude on a globe. |
| **Pole** | A vertex where more or fewer than 4 edges meet. Unavoidable on round shapes; good remeshes put few of them in sensible places. |
| **Folded face** | A face that is bent over itself: one of its corners points inwards, or it is twisted so far that it folds along both of its diagonals (a bow tie, or a sharply bent saddle). It shades badly and breaks loops. |
| **Island** | One separate piece of the mesh that does not touch the others, such as an eyeball next to a head, or each part of an object made with **Ctrl+J** (Join). |
| **Closed** | A mesh with no holes in its surface, like a ball. *Open*: it has borders, like a sheet or a cup. |
| **Hole** | A gap in a surface that was closed before remeshing. |
| **Non-manifold** | Geometry that cannot exist on a real solid surface: an edge shared by three or more faces (a fin), or a vertex where two surfaces only touch at a point. It breaks modifiers, 3D printing and many tools. |
| **Winding flip** | Two neighbouring faces that disagree about which side is "outside". Shows as dark patches with some shading. |
| **Genus** | The number of handles a shape has: a ball has 0, a doughnut or a mug 1. A good remesh keeps it: no new tunnels, no closed ones. |
| **Thin part / ribbon** | A part thinner than one quad is wide: leaves, vines, cloth, a blade edge. |
| **Pleat / folded input** | Places where the *original* sculpt surface is folded over itself, often from a Twist/Rotate brush or a crease pinched too hard. You may not see them; they are inside a fold. |
| **Modifier** | A non-destructive effect on an object (Subdivision Surface, Solidify, ...), in the Properties editor under the blue **wrench** tab. |

---

## 2. Install and update

The add-on is one `.zip` file with the remesher program inside. Do **not** unpack it; Blender installs
the zip itself. You need **Blender 4.2 or newer**. Marks used below: *(CI)* checked by the project's
automatic tests, *(from memory, check)* not checked on a real screen.

### Get the zip

Download it from the [Releases page](https://github.com/KajetanMuczynski/quadami/releases/latest):
under **Assets**, click the zip for your system. No GitHub account is needed.

| System | Zip on the Releases page | Tested on a real computer? |
|---|---|---|
| **Linux** (64-bit Intel/AMD, any distribution with glibc 2.28 or newer: Ubuntu 20.04+, Debian 10+, Fedora 29+, RHEL 8+) | `quadami-<version>-linux-x64.zip`. Blender from blender.org or the snap (`/snap/bin/blender`). Or build it yourself ([addon/BEGINNERS.md](../addon/BEGINNERS.md)). | Yes (Ubuntu, Blender 4.5 snap) |
| **Windows** 10 or 11 (64-bit) | `quadami-<version>-windows-x64.zip` (the program is not signed) | 0.1.0 and 0.2.1 on the maintainer's Windows computers; every build in CI (Blender 5.2, no window) |
| **macOS**, Apple silicon (M1 or newer), macOS 11.2 or newer: **experimental, untested** | `quadami-<version>-macos-arm64.zip` (not notarized, so macOS may block it) | No, only in CI |
| macOS on Intel, Linux on ARM, Windows on ARM | Not built. Intel Macs: build it yourself ([BUILDING.md](BUILDING.md)). | No |

`SHA256SUMS.txt` next to the zips lets you check a download; the release notes say how.

### Test builds between releases

Every change merged after a release is built as a test build: newer, but checked less than a
release. Use one only when asked to try a fix, and send its [build line](#which-version-do-i-have-the-build-line) with any report.

1. Sign in to GitHub (downloads of these files need an account).
2. Open <https://github.com/KajetanMuczynski/quadami/actions/workflows/ci.yml?query=branch%3Amaster>
   and click the newest run where the job for your system (**addon (linux-x64)**,
   **addon (windows-x64)** or **addon (macos-arm64)**) has a green tick. The run as a whole may be red
   only because the macOS job never got a computer; the Linux and Windows zips are still there *(CI)*.
   Linux and Windows are built for every merge; macOS only in the nightly run (event `schedule`), so
   a macOS test build can be up to a day behind.
3. Scroll to **Artifacts** at the bottom and click `addon-linux-x64`, `addon-windows-x64` or
   `addon-macos-arm64`.
4. GitHub wraps the add-on in a zip of its own. Unpack that outer zip once (Linux: `unzip`;
   Windows: right-click > **Extract All...**; macOS: double-click). The `quadami-<version>-<system>.zip`
   inside is the add-on: keep it zipped.

These files are deleted by GitHub after its retention period (90 days unless the repository says
otherwise *(from memory, check)*), so download a newer one if the link is gone.

### Install (first time and every update)

The same on every system:

1. Open Blender. **Edit > Preferences** (macOS: **Blender > Settings** *(from memory, check)*).
2. Left column: **Get Extensions**.
   <!-- screenshot install-1-get-extensions.png: Preferences window, Get Extensions selected in the left column, the down-arrow menu open at the top right with "Install from Disk..." highlighted. Blender 4.5 LTS, Linux, UI scale 1. -->
3. Top right of that window: the small **down arrow (⌄)**, then **Install from Disk...**, pick the zip.
   Dragging the zip from your file manager onto the Blender window does the same.
   <!-- screenshot install-2-file-browser.png: the Install from Disk file browser with quadami-0.5.0-linux-x64.zip selected (name visible), "Install from Disk" button bottom right. -->
4. **Restart Blender.** Needed if Blender showed "Missing Add-ons" before, and the safe habit after every
   update.
5. Check: **Edit > Preferences > Add-ons**, find **Quadami**, make sure it is ticked, and click the arrow
   left of its name. Under **Remesher executable** (leave that field empty) it must say
   **Using: .../bin/autoremesher-cli** with a tick (Windows: `autoremesher-cli.exe`). "not found" means
   the zip has no remesher inside, or one for another system: get the right zip.
   <!-- screenshot install-3-addon-prefs.png: Preferences > Add-ons, search box "quadami", Quadami ticked and expanded: Remesher executable field empty, "Using: .../bin/autoremesher-cli" line with tick, build line below. -->
6. Find the panel: close Preferences, click the default cube (or any mesh) in the 3D Viewport, move the mouse
   over the viewport and press **N** (or **View > Sidebar**). On the sidebar's right edge, click the vertical
   **Quadami** tab (scroll the tabs with the mouse wheel if there are many).
   <!-- screenshot install-4-sidebar-tab.png: 3D Viewport in Object Mode, default cube selected, N sidebar open with the vertical tabs Item / Tool / View / Quadami, Quadami tab active, the top of the panel (Shape, Target Quads) visible. -->
7. Check the version: scroll to the very bottom of the Quadami panel. The small grey **build line** must name
   the release you downloaded, such as `Add-on build v0.5.0 5b9a5b6 ...` for 0.5.0
   ([more on the build line](#which-version-do-i-have-the-build-line)). An older version there means Blender
   still runs the old copy: restart Blender.
   <!-- screenshot install-5-build-line.png: bottom of the Quadami panel with the grey build line "Add-on build v0.5.0 5b9a5b6 ..." (crop to the last few rows of the panel). -->

Installing a newer zip replaces the old copy (same add-on id, `quadami`). Every Blender version keeps its
own add-ons, so if you have two Blenders, install in the one you use.

All settings and buttons of the panel, with their defaults: [panel reference](manual/PANEL-REFERENCE.md).

### Common install mistakes

| What you see | Why | Fix |
|---|---|---|
| Blender refuses the zip, or installs nothing, and the file is called `addon-linux-x64.zip`, `addon-windows-x64.zip` or `addon-macos-arm64.zip` | That is GitHub's wrapper around a [test build](#test-builds-between-releases), not the add-on. | Unpack it once; install the `quadami-<version>-<system>.zip` inside. For a release, take the zip from the [Releases page](https://github.com/KajetanMuczynski/quadami/releases/latest) instead: it installs as it is. |
| You unpacked `quadami-<version>-<system>.zip` and cannot find what to install | Blender installs the add-on zip itself; a folder does not install. | Download the zip again and pick the zip in **Install from Disk...**, unopened. |
| The panel works, but **Remesh** fails at once, or the preferences say "not found" | A zip for another system (say the Linux zip on Windows), or the remesher blocked (macOS, [below](#macos-if-the-remesher-is-blocked)). | Install the zip whose name ends in your system: `linux-x64`, `windows-x64` or `macos-arm64`. |
| No **Quadami** tab in the sidebar | The sidebar of another editor, the add-on not ticked, or installed into another Blender. | Press **N** with the mouse over the **3D Viewport**. Check step 5 in the Blender you start (each Blender version keeps its own add-ons). |
| The tab is there, but the build line names the old version | Blender still runs the copy it loaded at start. | Restart Blender. |
| **Remesh** is grey | Not in Object Mode, no mesh selected, or a run is going. | The panel says which under the button; [§3](#3-your-first-remesh). |
| Linux: installed, but remeshing never starts | Blender from Flatpak: its sandbox cannot start the remesher. | Use Blender from blender.org (`.tar.xz`) or the snap. |

### Where Blender keeps it

| System | Folder (replace `4.5` with your Blender version) |
|---|---|
| Linux, blender.org `.tar.xz` | `~/.config/blender/4.5/extensions/user_default/quadami` |
| Linux, snap (`/snap/bin/blender`) | Usually the same folder, since the Blender snap may read your home folder (classic confinement). Installing with `/snap/bin/blender` worked on the maintainer's laptop (2026-10-22); which folder it used was not recorded. The install script below asks Blender and prints the folder it really uses. |
| Linux, Flatpak | Not supported: its sandbox cannot start the remesher. Use the `.tar.xz` or the snap. |
| Windows | `%APPDATA%\Blender Foundation\Blender\4.5\extensions\user_default\quadami` *(CI, with 5.2)* |
| macOS | `~/Library/Application Support/Blender/4.5/extensions/user_default/quadami` *(from memory, check)* |

The remesher program is in its `bin` folder.

### Remove it

**Edit > Preferences > Add-ons**, expand **Quadami**, open the **⌄** or **...** menu next to it >
**Uninstall** *(from memory, check)*. Or quit Blender and delete the `quadami` folder from the table
above. Results you already made stay in your files; they are ordinary mesh objects.

### Install scripts (optional, they also clean up)

- **Windows:** [windows-test/quadami-update.ps1](windows-test/quadami-update.ps1), described in the
  [Windows test sheet](windows-test/README.md) §4. Quit Blender, then in PowerShell:
  `powershell -ExecutionPolicy Bypass -File .\quadami-update.ps1 .\quadami-0.5.0-windows-x64.zip "C:\Program Files\Blender Foundation\Blender 4.5\blender.exe"`.
  It only lists what it would do; add `-Apply` to do it. Tried only against a stand-in Blender, not
  on real Windows.
- **Linux:** `quadami-update.sh`, the same for Linux, comes with the maintainer's test builds (it is not
  in this repository yet). Give it the zip and the Blender you start, for the snap
  `/snap/bin/blender`: `sh quadami-update.sh --apply <zip> /snap/bin/blender`.
- Both install with Blender's own command, which also works without the scripts:
  `blender --command extension install-file -r user_default -e <zip>` *(CI)*. With the snap, write
  `/snap/bin/blender` instead of `blender` if your shell does not find `blender`.

### macOS: if the remesher is blocked

The program inside the macOS zip is not signed by a registered Apple developer ("notarized"). Nobody has
tried it on a real Mac yet, so we do not know whether macOS blocks it. If a remesh fails at once or macOS
says the program "cannot be opened", quit Blender and in the Terminal run
`xattr -dr com.apple.quarantine "<the quadami folder from the table above>"`, then start Blender again.
Please report what happened either way.

### Which version do I have? (the build line)

Blender's extension list shows the release version (such as 0.5.0) for every build, so it cannot tell builds apart. Use the
**build line** instead: a small grey line at the very bottom of the Quadami panel (and in the add-on's
preferences), for example `Add-on build 4e9cdc7 2026-10-21`. The first part is the code version (a
commit), the second its date. Copy that line into every bug report.

- `pr65 abc1234+master`: a test build of a pull request, not a release.
- `-dirty` or `dev`: a developer's build.
- **Red** with a warning icon and a second line *Remesher build ...*: the add-on and the remesher inside
  it come from different builds. Reinstall the zip.
- No build line at all: a build older than 21 October 2026. Update.

---

## 3. Your first remesh

**Moving around on a touchpad.** Use the gizmo at the top right of the 3D Viewport: drag the coloured
axis ball to orbit, drag the magnifying glass up or down to zoom, drag the hand to pan. **View > Frame
Selected** brings the selected object into view. For Alt + drag to orbit: **Edit > Preferences > Input >
Emulate 3 Button Mouse**.

**A practice model.** Click the default cube, press **Delete**, then **Add > Mesh > Monkey** in the
viewport header. Press **Ctrl+2** to give it a Subdivision Surface modifier at level 2 *(from memory,
check)*. Target Quads 2000 is a good first try on it.

1. Stay in **Object Mode** (drop-down at the top left of the 3D Viewport). The Remesh button is grey in
   Sculpt or Edit Mode, when the selected object is not a mesh, and while a remesh is running; the panel
   says which under the button (a curve or text object: **Object > Convert > Mesh** first).
2. Click your model so it has an orange outline. Only this one (the active object) is remeshed; when
   more objects are selected, the panel says so under the button.
3. Mouse over the 3D Viewport, press **N** (or **View > Sidebar**). On the sidebar's right edge are
   vertical tabs; click **Quadami** (scroll the tabs if there are many).
4. Set **Target Quads** (start with 5000, see [§4](#4-the-settings)), click **Remesh**.
5. The bottom status bar shows `Quadami: 42% <step> (Esc to cancel)`. Blender stays usable meanwhile.
   **Esc** or the panel's **Cancel** stops it; nothing is added then. There is no time limit: after
   30 seconds the panel shows how long the run has taken, and the run goes on until it finishes or you
   stop it.
6. When done, a new object **<name>_remesh** appears and is selected, and your original is **hidden, not
   deleted**, in the viewport and in renders (Outliner, top right: click its closed eye icon to show it
   again; to render it again, also click its camera icon, which the Outliner's **Filter** menu can show).
   The panel shows the result rows ([§5](#5-reading-the-result)).

**What the result keeps:** the original's parent, position, rotation, scale and collections, so it
moves with the same parent (a rig or an empty). It is smooth shaded if the original mostly was, flat
if the original was flat. Under **Keep from Original** (a collapsed section of the panel):

| Option | Default | What the result gets | Limits |
|---|---|---|---|
| **Materials, Groups, Marks** | on | The original's materials and Sculpt Mode face sets (each face takes the material and face set of the original under it), vertex groups and colour attributes (blended from the original's surface), and its **sharp**, **crease** and **seam** marks. | The quads do not follow material borders, and they follow marked lines and face-set borders only with **Follow Marks**: otherwise a border or a marked line becomes the connected run of quad edges nearest to it (straight where the quads run along it, a staircase where they cross it). Lines shorter than about one quad are dropped. Shape keys are not kept. |
| **UV Maps** | off | The original's UV maps, with each face kept inside one UV island, so a texture still fits. | A face that crosses a UV seam reaches a little past its island's border in the texture (into the margin around the island); on test models with many small islands up to 6 % of the faces came out distorted. For a clean new map instead: keep this off, select the result, **Tab**, **A**, **U > Unwrap Angle Based** (Blender 4.2: **U > Unwrap**): the copied seams cut the same islands as on the original. Textured models: [§10](#10-textures-keep-or-bake). |

The panel line **"Copied from the original: …"** lists what came across. Copying takes a few seconds on
large models, and Blender waits meanwhile: at 50,000 quads about 1.5 s from a 330,000-triangle
original and 4 s from 1.3 million triangles, plus 3 s and 10 s with **UV Maps**.

**Remesh again, other settings:** with the result selected, change the settings and press **Remesh**.
It remeshes your **original** again (the panel's **Source** field under the button names it), never the
quad result, and the new result replaces the old one (the old one is hidden). To remesh the result
itself instead, clear **Source** with its **X**. If you changed the result since its run (sculpted on it,
applied a modifier, edited it in Edit Mode), the panel says so under **Source**: Remesh would still start from
the original and hide your changed result. **Show Original** below it shows the hidden original
(to compare, or to bake from it, [§10](#10-textures-keep-or-bake)); press it again (**Hide Original**) to hide it.
The original stays out of renders either way.

**Scale evenly, or apply the scale.** The remesher works on the object as if its scale were 1, so an
object scaled unevenly (say 3 along X, 1 along Y and Z) comes out with quads stretched 3 : 1. The panel
warns in red under **Remesh** when the scale differs by more than 5 % between axes. Fix: select the
object, **Ctrl+A > Scale**, then remesh.

To see the new wireframe: **Tab** into Edit Mode (Tab again to leave), or the **Overlays** drop-down in
the viewport header > tick **Wireframe** *(from memory, check)*.

**Modifiers count.** The add-on remeshes the model *as you see it*, with its modifiers (Subdivision
Surface, Solidify, Mirror ...) at their **viewport** level. You do not need to apply them first. The
result has no modifiers: a Mirror comes out as both halves, a Subdivision Surface as the smooth
surface. When the object has modifiers, the panel lists them under **Use Modifiers**. Untick it to
remesh the object's own mesh without them (say, the cube under a Subdivision Surface); to leave out
only some, turn off their viewport display (the monitor icon in the modifier's header) and remesh.

**Undo:** **Ctrl+Z** once should remove the result *(not tried in a real Blender window yet)*. The
original is still in the file either way.

---

## 4. The settings

From the top, the panel shows **Shape** and three settings, **Symmetry** ([below](#symmetry-remesh-one-side-and-mirror-it)),
the **Preview Density** box ([below](#density-preview-pick-target-quads-before-you-remesh)), **Follow Marks**,
**Use Modifiers** (only when the object has modifiers), **Guides** ([below](#guides-edge-loops-where-you-want-them)),
then the folded **Advanced** and **Keep from Original** sections (click a header to open it), and **Remesh**. Start with the
defaults and change one thing at a time. The [panel reference](manual/PANEL-REFERENCE.md) lists every
setting and button with its default, range and tooltip; this section says when to change them.

| Setting | Default | What it does | When to change it |
|---|---|---|---|
| **Shape** | Organic | **Hard Surface** gives all quads the same size: it sends Adaptivity 0 and greys the Adaptivity slider out (the slider keeps its value for Organic). | For machined, CAD-like and boxy models. On test boxes, cubes, cylinders and cones the quads along sharp edges came out close to square instead of thin strips (the most stretched 5 % of quads at most 4 : 1 instead of up to 12 : 1), and from about 4,000 quads their sharp and marked edges were followed as well as or better than with Organic; on a busy bracket fewer were (59 % of their length instead of 73 % at 4,000). At low counts small holes and rims can lose their sharp edges (a plate with one small hole at 1,000–2,500 quads, a cylinder at 1,000): raise Target Quads when edges come out rounded. Not for sculpts or detailed models: there the result strays 2–20 times farther from the input. It does not change how edge loops run. |
| **Target Quads** | 5000 | How many quads to aim for. The result lands near it (between 60 % and 150 % counts as normal). Memory: about 2 GB per 100,000 quads. | The main knob. 2000–5000 to judge the flow quickly; 10,000–20,000 for a detailed sculpt. Raise it when thin parts fold or details vanish ([§7](#7-sculpts-what-works-and-what-struggles)). Above 200,000 the add-on asks first and shows the memory it needs; the panel will not go above 2,000,000. |
| **Adaptivity** | 0.5 | 0: all quads the same size. 1: smaller quads where the surface curves strongly, bigger on flat parts. | 0 gives the fewest folded quads; 1 gives about twice as many. Use 0 for even topology (e.g. to sculpt further on it). It does **not** move quads onto thin parts. |
| **Sharp Edge** | 90° | Edges where the surface bends more than this angle are treated as creases: the quads follow them, but they come out slightly rounded ([§7](#7-sculpts-what-works-and-what-struggles)). An edge of exactly this angle counts (to within 0.1°), so the 90° edges of Blender's cube and cylinder are creases at the default. Marked edges are only used with **Follow Marks**. | Lower (e.g. 60°) for hard-surface models with bevels you want to keep, but it makes about twice as many triangles and other non-quads. Raise to 180° for soft organic sculpts, so nothing is treated as a crease. Tested quality numbers are for 90°. |
| **Follow Marks** | Sharp | Edges with a ticked mark (Sharp, Crease, Seam) keep a row of quad edges along them, whatever their angle, also on smooth parts (a design line, a sphere's equator). **Face Sets** (off by default) does the same for the borders between Sculpt Mode face sets: no need to turn them into Sharp first. The line under it counts the marks and face-set borders on the active object; after a remesh the panel says how many marked edges were followed. | For hard-surface models where you marked the edges to keep. On Blender's cube, cylinder, cone and bevelled boxes, a quad edge then follows 75–99 % of the marked length at 5,000 quads instead of 7–91 % (at 1,000 a cone's rim is still rounded off). Untick it and remesh again when you don't want the quads along your marks. When more than half of a mesh's edges (over 1,000 of them) carry a mark, as after many FBX or OBJ imports, that mark is left out with a warning. Marks that cross other creases at an angle or each other in many short lines can fold the quads; such a part is remeshed without its marks, and a warning says so. Face-set borders are experimental: on test sculpts an unbroken edge loop ran along about 5 times as many borders as without them, but a quarter to a half of the runs remeshed some part without its borders (the warning above), and often more folded quads near the borders. Borders that meet at many corners, or follow the triangles in small steps, fold most; fewer, larger face sets with borders smoothed in Sculpt Mode (Shift + Draw Face Sets) work best, and a higher Target Quads helps. |
| **Use Modifiers** | On | Shown only when the object has modifiers on show in the viewport, with their names. On: they are applied into the remesh, and the result has none of them. Off: the object's own mesh is remeshed without them, and the data the result copies (materials, groups, UVs) comes from that mesh too. | Off when a Subdivision Surface or Mirror should not shape the result, or when guides were drawn under a modifier that changes the edges (the add-on leaves such guides out). To leave out one modifier only, turn off its viewport display instead. |
| Advanced > **Resolution** | Quality | Quality solves on a finer mesh: cleaner quads, fewer flipped ones. Fast is quicker and rougher. | Fast to try settings quickly (Quality takes about twice as long), Quality for the result you keep. Quad size is about the same, but a Quality run puts its poles and edge loops elsewhere. |
| Advanced > **Anisotropy** | 1 | Lets quads stretch along the direction the surface curves least, like long quads on a cylinder (up to about 2.3 : 1). | 0 for square quads everywhere; the result then follows the shape 25–35 % less closely. Hardly changes anything else. |
| Advanced > **Edge Scaling** | 1 | Multiplies the quad size; 2 gives about a quarter of the quads. | Leave at 1 and use Target Quads instead; it is the same thing, less clearly. |
| Advanced > **Smooth Normal** | 0° | 0: follow the model's own flat triangles. Above 0: follow a smooth surface through them; a triangle that turns more than this angle from the average at its corner keeps its corner sharp. | Only for rounded low-poly input (big flat facets). Not on boxes or cylinders: a box corner turns 54.7° and a cylinder rim 45°, so higher values round them off and can tear the result (see §7). Sculpts are already dense: leave 0. |
| Advanced > **Quad Smoothing** | Keep Thin Parts | How the quads are evened out after they are found. Standard moves them in 3D, which rounds off ridges, swirls and sharp edges and thins out vines, laces and ear rims. Keep Ridges slides them along the surface everywhere. Keep Thin Parts moves them like Standard, but slides them where the model is thinner than about one quad or has a narrow gap. | Keep Thin Parts loses about half as much of thin parts as Standard with only a few more twisted quads. Keep Ridges loses the least and keeps ridges sharpest, but twists more quads (on some sets a third more). Standard is the old default. |
| Advanced > **Fit Surface** | off | Off: every vertex lies on the original, so a flat quad cuts the inside of each curve and sharp edge it spans. On: each vertex moves a little in or out along its normal so the quads follow the original as closely as they can; the quads themselves stay the same. **The vertices then no longer lie exactly on the original**: up to half a quad off it. | Experimental. When the result must hug the original closely, for example for baking or for props and scans with many sharp creases: on the test models the farthest 1 % of the original came 25 to 40 % nearer to the result, and its single farthest point 10 to 25 % nearer. It takes about a tenth longer (up to twice as long on a few meshes). Leave it off when you snap or shrinkwrap other meshes to the result and need its vertices on the original's surface, or when flat faces of a machined part must stay exactly flat: next to a sharp edge they can bulge by a few percent of a quad. |

Settings other than these defaults work, but the project's quality targets are checked at the defaults,
so expect a bit more variation.

### Symmetry: remesh one side and mirror it

Under the main settings, **Symmetry X / Y / Z** makes the result exactly symmetric across that plane of the
object: the add-on cuts the model at the plane, remeshes the kept side at half the Target Quads (a quarter for
two planes) and mirrors it back. The two halves are welded: the result has no seam hole, and its edge loops
cross the plane without a kink.

1. Select the model and click **X** (or Y, Z) under **Symmetry**. The planes go through the object's origin, in
   the object's own axes (as Blender's Mirror modifier does).
2. **Keep** picks the side that is remeshed and copied: **+** keeps the +X side, **-** the -X side.
3. Click **Remesh**. Target Quads still counts the whole result.

What to know:

- **The result copies the kept side.** Where the two sides of your model differ (an asymmetric sculpt, a
  pose, a scar on one cheek), the other side's shape is lost. **Check Symmetry** measures how far the sides
  differ and says so in the panel; Remesh checks it too and warns above about 3 % of the model's size. The
  add-on never averages the sides.
- **Keep matters.** Folds and lost thin parts are copied with the side. On a test head at 10,000 quads,
  keeping -X gave about 4 folded quads and keeping +X about 19 (without Symmetry: 9); at 3,000 it was the
  other way round. If the result has folds, try the other side.
- **Origin.** If the model is symmetric but its origin is not in the middle, the check says where the middle
  is: turn on **Fit Plane** to cut there, or move the origin (Object > Set Origin).
- **Mirror modifier.** If the object has a Mirror modifier, or Symmetry X/Y/Z turned on in Sculpt or Edit Mode,
  the panel offers **Use Object's Symmetry** to turn on the same axes. The modifier itself is still applied
  before remeshing (the remesher always reads the model as you see it), so without Symmetry the result is only
  roughly symmetric.
- It is usually faster than a normal Remesh (about half the time at 8,000-10,000 quads), since only one side is
  solved.
- At low Target Quads, a sharp tip that crosses the plane (a nose, a chin) can come out a little blunter
  than without Symmetry.
- Now and then the remeshed side comes out with a small hole next to the plane (on a test body: by the mouth or
  nose at some Target Quads). Mirrored, that would be a hole across the middle, so Remesh then runs the side
  again at 5 % more quads, up to three times, and keeps the first result without it. The report's Symmetry row
  says when that happened; the result then has a few percent more quads.
- **Preview Density** plans the whole mesh without Symmetry, so with Symmetry on its lines are not mirrored and
  Remesh starts from the beginning instead of going on from the preview (the panel says so).

### Guides: edge loops where you want them

A guide is a line you draw on the model; the quads keep a row of edges along it. Drawn as a closed loop (around a
limb, an eye, a belt), it is meant to come out as an edge loop that Alt+click selects whole, instead of a loop that
spirals over the model.

1. Select the original model and stay in **Object Mode** (Tab toggles; Draw Guide does not work in Sculpt or Edit
   Mode). Guides go on the original, not on a result: Remesh on a result remeshes its original and reads the
   guides from there. With a result selected, the Guides section says so and **Select Original** shows and
   selects the original (and hides the result).
2. In the Quadami panel, under **Guides**, click **Draw Guide**.
3. Click points on the surface, or hold the left mouse button and drag. The points are joined along the model's
   own edges (blue line). Middle mouse, the scroll wheel, Alt + left drag and the navigation circles at the top right
   still turn and zoom the view.
4. Click the first point again to close the loop (orange line). Enter keeps an open line instead, Backspace takes back
   the last point, Esc or right click cancels.
5. Click **Remesh**. The guides are always used, whatever Follow Marks says. The result's **Guides** row says how many
   guides came out as one unbroken edge loop (closed on a closed guide, end to end on an open one); below it the panel
   says where the others break: at a pole (a vertex with 3 or 5 edges) on the guide, a turn where the loop leaves it,
   or a gap. With the result selected and the eye icon next to **Guides** on, red dots mark the breaks in the
   viewport, seen through the model.

The guides stay on the model in the .blend file, so you can remesh again with other settings. The eye icon next to
**Guides** shows or hides them; the **X** next to Draw Guide removes them all. In Edit Mode, **Mark Guide** and
**Clear Guide** turn the selected edges into a guide or take them out of one (Select > Select Shortest Path helps there).

Known limits (0.5):

- A loop closes only when no pole (a vertex with 3 or 5 edges) lands on it. On the test meshes about two in five
  guide loops come out fully closed; on a real head sculpt none did yet: the loops follow most of each guide but
  are broken by 1 to 6 poles. The work continues.
- Draw guides on the model you remesh, not through modifiers that change its edges (the add-on warns and leaves the
  guides out then; untick **Use Modifiers** or apply the modifiers first). Subdivision Surface and Mirror pass the guides on (checked in Blender 5.2).
- On a low-poly model the guide follows the model's own edges, so it zigzags where they don't run along it; the
  remesher straightens it, but on coarse models a zigzag larger than a quad stays. Draw more points there.
- If following the guides would fold the quads of a part, that part is remeshed without them and a warning says so.

### Density Preview: pick Target Quads before you remesh

**Preview Density** (in a box under the main settings) shows how big the quads will be, drawn over your
model, without remeshing. It plans the run once (a progress bar; Esc cancels), which takes about half as
long as a Remesh at the same Target Quads. Then:

- **Grid** draws the lines the quads' edges are planned along, about one quad apart, over the model's own
  shading, so you can see whether a detail (an ear, a finger, a ridge) gets one quad or several and which
  way the quads run. Where lines meet in threes and fives (poles) or bend a little, the run still settles
  the exact loops and poles. The panel says about how many quads are planned
  and the quad edge length in scene units. **Tint** (off at first) adds a faint orange where the quads
  come out smaller than the median and blue where larger.
- Type or drag a new **Target Quads** within ±20 % of the planned count (the panel names the range): the
  grid follows at once, nothing is recomputed. The preview never changes Target Quads itself, so Remesh
  uses exactly the count the panel shows.
- **Remesh goes on from the preview.** The preview is the first half of a real Remesh, which waits. Remesh
  at the planned Target Quads, with the same settings and mesh, continues it instead of starting over (on
  a 140k-triangle head at 10,000 quads: the remesher's part takes about 5.6 s instead of 9 s). At another count it starts over;
  the panel says which will happen. The waiting run is stopped after 15 minutes, when you preview again or
  load a file.
- With guides drawn (Draw Guide), the panel says about how many quads go around each guide loop, which
  decides whether a ring can close.
- It is a plan, not the result, but a close one: a region's quads usually come out within about 5 % of
  the shown size, about as close as two Remesh runs of the same model are to each other. Small flat parts
  (leaves, flower cards) and flat CAD faces can be 10-30 % off, and at low Target Quads two runs of a
  sculpt can differ by about 10 % anyway. On a low-poly model (a box, a cylinder, a cone) each big face shows
  about its average size: the result's quads still get smaller toward its corners and rims, by up to about
  1.4×. It shows size only, never edge loops or poles.
- Editing the mesh hides the preview (undo brings it back at once); so does a Remesh. Changing another
  setting, or Target Quads more than 20 % away from the planned count, asks you to preview again. Click
  the button again to hide it; showing it again for the same mesh and settings needs no new plan.

**Re-runs of the same mesh are faster.** The first Remesh or Preview of a mesh keeps its cleaned-up copy
(welded seams, fold check, parts) in a cache file, so the next Remesh or Preview of the same mesh skips
that work and Blender does not write the mesh out again: about 20-50 % less time on sculpts of 0.4-1M
triangles, nothing to notice on small meshes. The result is exactly the same as without the cache. Any
edit to the mesh, and every new add-on version, starts a new file. The add-on keeps the 4 newest files
and at most 1.5 GB, in the `input-cache` folder of its user folder (Blender's extensions folder,
`.../extensions/.user/user_default/quadami/input-cache` *(from memory, check)*). The files hold your
mesh: delete the folder if you share the computer and want them gone.

---

## 5. Reading the result

The box under **Remesh** shows the last run. The title is **Done**, **Cancelled**, **Failed** or
**Invalid input** (with the reason under it). **Red rows are problems**; the rest is information. Clicking
another result object shows that object's own report.

| Row | Meaning | Good value |
|---|---|---|
| **Quads** | `N of T target (P %)`: quads made, the target, the ratio. | 60–150 %. |
| **Non-quads** | Triangles, pentagons and other faces that are not quads. | 0. A handful on a sculpt is common today; see [§7](#7-sculpts-what-works-and-what-struggles). |
| **Holes** | Only shown if your model was closed. Holes the remesh opened, with the number of border edges. | 0. Anything else is a defect; see [§6](#6-warnings-and-what-to-do). |
| **Handles** | Tunnels and loops through your model (the hole of a ring, a handle, an eyelet) compared with your model: `as input`, or how many were lost or added. | `as input`. Lost ones are tunnels too narrow for the quad size. |
| **Non-manifold edges** | Edges with three or more faces. | 0. |
| **Non-manifold vertices** | Points where surfaces only touch. | 0. |
| **Winding flips** | Neighbouring faces facing opposite ways. | 0. |
| **Folded faces** | Faces bent over or twisted ([§1](#1-words-used-here)); `N (T twisted)` says how many of the N are twisted quads. | 0. Up to about 2 per 1,000 quads is a known weakness, mostly where several poles sit close together; Adaptivity 0 gives fewer. |
| **Input cleanup** | Only shown when the remesher fixed your *input* before starting: open seams welded (pieces that only touched, as after an import without merging or an Edge Split modifier), duplicate faces and faces that use one vertex twice removed, pinched points (two parts of the surface sharing one vertex) split, paper-thin sliver pieces with no area left out, tiny broken triangles removed, triangles turned to face the same way as their neighbours. Your object itself is never changed. | Information, not a problem. |
| **Empty islands** | `E of N`: separate pieces of your model that got no quads at all. | 0 of N. |
| **Missing parts** | How far the farthest point of your model is from the result, counted in quad widths (the planned quad size). Red above 3: a part such as a vine, a limb or a spike did not come out; the warning under the rows says why ([§6](#6-warnings-and-what-to-do)). When a tenth or more of the surface is more than one quad width from the result, the row starts with that share ("38 % of the surface, up to 4 quad widths") and is red. | none. |
| **Time** | Seconds the remesher ran. | — |

To find defects on the result: select it, **Tab** into Edit Mode, press **1** (vertex select) or **3**
(face select), then:
- holes and non-manifold spots: **Select > Select All by Trait > Non Manifold**;
- non-quads: **Select > Select All by Trait > Faces by Sides**, then in the small panel at the bottom left
  set *Number of Vertices* 4 and *Type* **Not Equal To** *(from memory, check)*.

Viewport header **Overlays** drop-down > **Statistics** shows how many are selected *(from memory, check)*.

---

## 6. Warnings and what to do

Warnings appear under the rows, with a red icon when they are a problem.

| You see | What it means | What to do |
|---|---|---|
| Dialog **"Remesh to 200,000+ quads?"** with a memory estimate | The **Target Quads guard**: a big target can use all your memory (about 2 GB per 100,000 quads) and take long. Often a typo (an extra zero). | Press Cancel unless you meant it and have the memory. |
| **"Output has N holes where the input was closed (E open edges)"**, plus a hint, and a red **Holes** row | The remesh tore the surface open. On sculpts this happens almost only at folded input ([§7](#7-sculpts-what-works-and-what-struggles)). | Try another Target Quads (a few hundred up or down often closes it). Find the holes with the hint (Non Manifold). If they sit at swirls or pinched creases, smooth those in Sculpt Mode and run again. |
| **"Output has N handles fewer than the input …"**, red **Handles** row | Tunnels or loops only a few quads wide closed up (a ring's hole, a strap's eyelet, a tiny gap in hair). | Raise Target Quads; each step up keeps more of them, but tunnels much narrower than a quad close at any count you would use. If the tunnel should not be there, ignore it. |
| Red line under **Target Quads**: **"About N holes or handles go through the mesh: below X quads some of them close over or tear …"** and a **Set X** button | Shown before you remesh. Each hole through a closed part (a lace eyelet, a hole through a plate, the gap under a handle) needs extra quads around it. X gives every part at least 10 quads per hole or handle, counted from its share of the surface: on test plates and props below that, holes were lost in most runs. Holes in an open sheet do not count. | Press **Set X**, or raise Target Quads further: X is a minimum. Small holes need several times more (a boot's lace eyelets still lost a few at about 25 times X). If you do not need the holes, ignore it: they come out filled. |
| **"N parts have more holes and handles than their share of Target Quads can hold (chain mail, strung beads): remeshed as a closed shell over them. …"** | Parts with many tiny holes or loops (chain mail, beads on a string, feathers of crossing strands) were asked for fewer quads than their holes need: at least three quads per hole or handle. Quads cannot follow them, and in earlier versions such parts came out as long spikes or almost empty. Now each such part is remeshed as a closed shell a quarter of a quad outside it, which fills the small holes; a flat one-sided part becomes a thin slab. Where even that comes out torn or mostly missing (a fine weave, or a perforated plate much thinner than a quad), the shell is closed further until it holds, which can fill holes a few quads wide. The **Handles** and **Holes** rows can show what was closed. | Fine for a distant or small part. To keep the holes, raise Target Quads until the part gets about three quads per hole (chain mail with a thousand rings needs thousands of quads on its own), or remesh that part separately at its own count. |
| **"Output has N handles more than the input …"**, red **Handles** row | Two surfaces were joined across a thin gap. Rare; seen only on badly folded or very noisy input. | Try another Target Quads, or smooth the folded spot and run again. |
| **"Folded input: N faces in K spots. …"** and a **Repair Folds and Re-run** button | Your model's surface is folded over itself in K places, on sculpts usually left by a brush. The quads there may come out messy or with holes. | Press **Repair Folds and Re-run** ([§8](#8-folded-input-and-repair-folds)). |
| **"N folded faces in K spots could not be repaired safely and were left as they were"** | After a repair: these spots were too steep, too thin or too tangled to fix without changing your shape. | Smooth those spots in Sculpt Mode and run again ([§7](#7-sculpts-what-works-and-what-struggles)). |
| Red **Non-manifold vertices** or **edges** | Points or edges that are not a clean surface. | Same as holes: another Target Quads, or clean the input at that spot. Report it with the build line if it stays. |
| **"N of M islands produced no faces"**, red **Empty islands** | A small separate piece (an eyeball, a tiny flower) got nothing. | Raise Target Quads, or remesh that piece on its own: Edit Mode, select it, **P > Selection** to make it its own object *(from memory, check)*, and remesh both. |
| **"About N % of the input surface is missing from the result (farther than one quad width from it). Check the result before using it."**, red **Missing parts** | A large part of the model did not come out: the result covers only part of it, or collapsed into a much smaller shape. Seen on plates with many small holes, where the hole rims are sharp edges and the holes are only a few quads around. The other warnings say what was lost. | Do not use the result as it is. On a holed plate, raise **Sharp Edge** above 90° (for example 135°) so the hole rims are not treated as sharp, and give it 20 to 40 quads per hole or more: on test plates with 1 to 64 holes that kept the plate and its holes (at most 2 % missing), while with sharp rims part of the plate went missing even at 80 quads per hole. Fill holes you do not need. |
| **"Parts thinner than one quad are missing (up to N quad widths away). At T target quads there is no room for them: a limit of Target Quads, not a remeshing error. …"**, red **Missing parts** | A part thinner than one quad (a vine, a strap, a finger, a spike) was smoothed away or cut off: the quads are too big to follow it. That is what you asked for with Target Quads, not a bug. The model is still one piece where it was, so no other row shows it. | Raise Target Quads. On 10 test models, 1.5 to 8 times as many brought back the parts lost first on 7 of them and most of them on 2 more; on a flight helmet it depended on tiny changes to the input (2 of 6 tries). Each raise also makes the quads smaller, so finer parts (thinner straps, bristles) can now count as missing and the warning stays: check whether the parts you care about are back. Parts that must survive at a low count need thickening: Edit Mode, select the part, **Alt+S** (Shrink/Fatten) and move the mouse outwards. |
| **"… N separate pieces came out with no quads at all. Raising Target Quads brought some or all such pieces back …"**, red **Missing parts** | Separate pieces of your model got nothing: specks of a few triangles, or thin wire pieces. | Raise Target Quads: at 8 times as many, all lost pieces of an iron gate came back and half of a mosquito's, while smaller ones went missing instead. Delete specks you do not need; thicken pieces you want to keep. |
| **"Parts along open edges of single-sided surfaces (leaves, petals, cloth) are missing. …"**, red **Missing parts** | The border of a surface with only one side moved or was cut off. | Raise Target Quads: on a vase of flowers, twice as many brought back 9 in 10 of the missing petal rims; the rest stayed missing at 8 times. Or give the surface some thickness (a **Solidify** modifier, wrench tab > **Add Modifier > Generate > Solidify** *(from memory, check)*) and remesh again, or keep the original border. |
| **"Parts that are not thinner than a quad are missing … so Target Quads may not be the cause. …"**, red **Missing parts** | A part went missing that the remesher cannot explain by its size. | Try a higher Target Quads once. If the part is still missing, report it with the build line and the model if you can share it. |
| **"Try N Target Quads (1.5 times). …"** with **Set N** and an **X** button, under a missing-parts warning | The parts this run lost are thin parts, separate pieces or open edges, which more quads can bring back. No count can be worked out in advance (a higher count can even lose parts again), so the hint offers the next step: 1.5 times this run's count, then 1.33 times each further run, up to 8 times. | Press **Set N**, then **Remesh**. After that run the hint says how many of the points missing at the first count are back, measured at the first run's quad size, so finer parts the smaller quads now count as missing do not hide that your parts came back. Press **Set** again for the next step, or the **X** (Keep These Quads) to hide the hint for this object until its mesh or a setting changes. "Back" means within three quad widths of the first run: look at the parts yourself, and check for new folds (the hint says when there are more). The steps are counted per object and per setting: changing Adaptivity, Sharp Edge, Follow Marks, the mesh or Repair Folds starts over. |
| **"P % of the surface (S spots) is thinner than one quad at T target quads, a limit of Target Quads rather than a remeshing error: expect folds or lost parts there. At least N target quads (an estimate) would fit a quad across about half of it, but each raise also reveals thinner parts, so it can take several raises; thickening those parts also works"** | Parts of your model are thinner than one quad is wide (leaves, vines, a blade edge). A risk, not a defect: most runs it fires on have folds or lost parts there, but some come out clean. N is a first step, not the count that clears the warning: a higher count measures the parts more finely and finds thinner ones (on a vine-covered test sword the estimate was 1.6 to 2.1 times the count asked for at every count from 3,000 to 75,000). When no count fits, it says to thicken those parts. | Raise Target Quads to about N: the thin share shrinks (on that sword from 19 % at 3,000 to 3 % at 35,000), but it can take several raises, each costing more quads. Or thicken the part: Edit Mode, select it, **Alt+S** (Shrink/Fatten) and move the mouse outwards. |
| **"K islands came out with far fewer quads than planned (smallest: F of P)"** | A separate piece came out as a lump of a few quads instead of its shape, usually because it is thin or small for the target. | Raise Target Quads, or remesh that piece on its own (as for empty islands). |
| **"Followed N marked edges (Follow Marks). If you don't want quads along them, untick Follow Marks and remesh again."** | Information: the quads keep rows of edges along N edges you marked ([§4](#4-the-settings), Follow Marks). | Nothing, unless you did not mean those marks: untick the mark under **Follow Marks** and remesh. |
| **"N of M guides came out as one unbroken edge loop. K are broken at P places in all. …"**, red **Guides** row | Information on your guides: only N of them can be selected whole with Alt+click in Edit Mode; the others stop at the red dots (a pole, a turn or a gap). A guide "not followed" has no quad edges along most of it, usually because that part was remeshed without its marks (warning above). | Nothing, if a few breaks are acceptable: between them the quads still run along the guide, and on detailed sculpts some breaks are normal. Guides close most often on smooth parts, drawn without sharp bends and at least about 30 quads around. |
| **"Follow Marks left out Sharp: more than half of the edges carry it, as after an FBX or OBJ import, …"** | On a mesh with over 1,000 edges, that mark is on more than half of them, which looks like an import's marks rather than edges you chose. The remesh ran as if the mark were unticked. | Nothing, if you don't need marks: the remesh ran fine without them. To follow edges you choose: show the original (eye icon in the Outliner) and click it, press **Tab** (Edit Mode), **A** (select all), then **Edge > Clear Sharp** in the header; select the edges to keep, **Edge > Mark Sharp**, **Tab**, and remesh. Clearing Sharp can change how the original is shaded. The panel shows these steps too. |
| **"Marked edges were not used on N parts: they are too dense for the quad count …"** | The marks on those parts are longer than a quarter of their planned quad edges, so the quads cannot follow them all. | Raise Target Quads, or mark fewer edges. |
| **"Marked edges were not followed on N parts: following them folded the quads there …"** | Those parts were remeshed again without their marks, because the marked run folded next to every marked line (marks that cross other creases at a sharp angle, or each other in many short lines). Folds farther than about 3 quads from the lines do not count: they come and go between runs with or without marks. That part takes about twice as long. | Mark fewer or longer lines there, or untick Follow Marks. |
| **"Some marked edges were not followed on N parts: following those lines folded the quads next to them …"** | On those parts some lines (a guide, a marked loop) folded the quads next to them and were dropped; the others were kept. That part takes about three times as long. | Find the line the quads do not follow and redraw it away from creases and other lines, or raise Target Quads. |
| **"Sharp edges were not kept on N parts: keeping them changed the part's shape …"** | Those parts were remeshed again without their sharp edges (the **Sharp Edge** setting), because the run that kept them closed a hole or collapsed the part. The part keeps its shape and holes, but its creases come out rounded, and it takes about twice as long. | Raise Target Quads: creases on parts with few quads are what fails. |
| **"N marked edges are not an edge of the mesh and were ignored"** | Marked edges with no length or not on the surface (rare; zero-length edges after a merge). | Nothing; **M > By Distance** in Edit Mode clears zero-length edges. |
| **"Could not copy data from the original: …"** | Copying materials, groups, marks or UVs failed; the result itself is fine. | Report it with the message. Untick the options under **Keep from Original** to remesh without copying. |
| **"… is scaled unevenly (N : 1), so the quads come out stretched …"** | The object (or its parent) is scaled differently along its axes, and the quads stretch the same way. | Select the original, **Ctrl+A > Scale**, and remesh again ([§3](#3-your-first-remesh)). |
| **"Blender's mesh validation changed the result"** | Blender had to repair the remesher's result when building the object. Should not happen. | Report it with the build line and the settings. |
| Title **Invalid input** | The model cannot be remeshed as it is: no faces, broken coordinates, a target of 0 or above 2,000,000. The reason is shown under it. | Fix what it says. "The mesh has no faces" means you picked a mesh of only points or edges. |
| Title **Failed** | The remesher stopped (e.g. "remeshing produced no faces"). | Try another Target Quads or Fast/Quality, then report it ([§9](#9-troubleshooting)). |
| Title **Cancelled** | You pressed Esc or Cancel, or Blender stopped it (loading another file). If the remesher does not stop within 5 seconds, the add-on kills it. | Nothing to do. |

*Planned, not yet in the add-on:* a check *before* remeshing for self-intersections and thin
parts (today thin and missing parts are reported after the run, as above).

---

## 7. Sculpts: what works and what struggles

From the project's measurements on real sculpts and on synthetic brush tests (October 2026; details in
[ENVELOPE.md](ENVELOPE.md), the project's list of supported inputs).

**Works well**
- Smooth organic sculpts: Clay, Inflate, Grab, Mask-extrude, Noise strokes come out clean.
- Dense meshes: millions of triangles are fine (6.4 million measured in about 30 s); the model's
  wireframe does not matter, only its shape.
- Dyntopo sculpts with mixed triangle sizes.
- Several pieces joined into one object, eyeballs sunk into a head, pieces that intersect each other.
- Open models (with borders) keep their borders; separate pieces stay separate.
- Small broken bits in the input (zero-size triangles, faces facing the wrong way next to each other,
  duplicate faces, pieces that only touch along a seam, as after an import without merging or an Edge Split
  modifier) are cleaned up automatically (the **Input cleanup** row).

**Struggles, and what helps**

| Situation | What happens | What helps |
|---|---|---|
| **Thin parts** (vines, leaves, cloth, thin blades) thinner than one quad | Quads fold over the thin edge, and the count of handles and holes can come out wrong. Every remesher we compared folds there. | Raise Target Quads until the thin part is at least one or two quads across: on a ribbony test object, 12,000+ instead of 3,000 cut the "too thin" area from 46 % to 17 %. Adaptivity does not help. For flat sheets with no thickness (a leaf plane, cloth), add a **Solidify** modifier first (wrench tab > **Add Modifier > Generate > Solidify** *(from memory, check)*); the add-on uses it without applying. The panel warns when parts are thinner than one quad or missing from the result ([§6](#6-warnings-and-what-to-do)). |
| **Pleats from the Twist/Rotate brush**, creases pinched past themselves | The original surface is folded there. On our two test sculpts, about three quarters of the remaining defects sit within two quads of such spots; most of the rest are on thin parts. | In Sculpt Mode, smooth the spot (**Smooth** brush, or hold **Shift** while sculpting *(from memory, check)*) or voxel-remesh the sculpt (**Remesh** in the Sculpt Mode header, or **Ctrl+R** *(from memory, check)*) and remesh again. Or press **Repair Folds and Re-run** after the remesh ([§8](#8-folded-input-and-repair-folds)). |
| **Holes in a closed sculpt** at higher counts | On the head test sculpt, before libQEx became the extractor, holes appeared from 6,000 quads up in most runs, all at the pleats above. | As above; and the **Holes** row now shows them. |
| **Crevices narrower than a quad** (deep pinched grooves, eyelid lines) | Folded quads in the groove; at high counts sometimes an extra tunnel across the groove. | More quads, or soften the groove. |
| **Sharp tips and spikes** | A cone tip keeps its point (Blender's default cone, and cones up to about 2.5 times as tall as their base radius). A sharper spike, or a small spike on a noisy or sculpted surface, is cut off about one quad deep or gets a non-quad or a crowded pole. | More quads make the cut smaller, since it is about one quad. |
| **Hard edges** (box, cylinder or cone rims) | Slightly rounded. On Blender's cube an edge loop follows about 90 % of the edges at 5,000 quads (about 70 % at 1,000), on the cylinder about 80 % of the rims (about 75 % at 1,000); a cone's base rim is mostly rounded off. Rows of thin quads often line the edge. | Mark the edges Sharp (**Follow Marks** > Sharp is on by default): at 5,000 quads an edge loop then follows 90–99 % of a cube's or cylinder's edges and about 75 % of a cone's base rim (at 1,000 quads the cone's rim still almost none). Without marks, more quads make the rounding smaller. Edges sharper than Sharp Edge (90° by default, exactly 90° included) are kept as creases; lowering it keeps blunter edges too, but on detailed parts it makes more triangles and can change holes or handles, so check the **Holes** and **Handles** rows. |
| **Small tunnels** (a gap thinner than about 3 quads, e.g. between an arm and the body) | It may close. | Raise Target Quads until the tunnel is several quads wide. |
| **Very low-poly input** (big flat facets) | The result follows the facets. An icosphere also gets extra poles inside its facets, with or without Subdivision Surface (a UV sphere comes out clean from about 3,000 quads). | Add Subdivision Surface first. Smooth Normal only on rounded shapes: on a box (Blender's default cube) any value above about 55° (on a cylinder, above 45°) tears the result open, with holes, extra handles and hundreds of folded quads, and the run takes about 20 times as long. |
| **Very many tiny thin pieces** (a wrought-iron gate, wire ornaments, lace) | Some pieces may come out with no quads (red **Missing parts**). Before 0.2.1 such models could run for many minutes or run out of memory; since 0.2.1 a piece that would need far more quads than its share is left out instead, and our iron-gate test model finishes in 9-20 seconds at 3,300 and 4,000 quads (12 of 12 runs). | Raise Target Quads for the lost pieces, or delete the smallest ones. If a run still takes long, press **Esc** to cancel (Blender stays usable). |
| **A surface pushed through itself** | May fold there. Not measured yet. | Fix in Sculpt Mode. |
| **Very tiny or huge models** | Measured from 0.0001 to 10,000 times the default size, and up to 1,000,000 units from the origin: it works throughout, with the same quad count from 0.001 times up. | Nothing to do. |
| **Text or a curve converted to mesh** (Object > Convert > Mesh) | Blender leaves the letters' front, back and sides as separate pieces that only touch. The remesher welds them itself (the **Input cleanup** row), so the letters come out closed; thin strokes then lose area at low counts (about 9–19 % of the text at 1,000 quads on our test, and the thin-part warning fires). | More quads for thin strokes (§6, thin parts). |
| **Imported glTF models** (.glb, .gltf) | The importer splits the vertices along UV seams and, on flat-shaded models (or files saved without shared vertices), at every face. The remesher welds these seams itself (the **Input cleanup** row): on our test files the result matched the one from a merged copy. | Nothing to do. Seams with a visible gap (more than about 1/100,000 of the model's size) are not welded: then **Tab**, **A**, **M > By Distance**, **Tab** first. |

**Time.** Measured on a cloud machine: a 140,000-triangle test sculpt took about 12 s at
10,000 quads and 30 s at 20,000 (Quality). A laptop may be 2× slower.

---

## 8. Folded input and Repair Folds

Some sculpt brushes (Twist, Rotate, Pinch, Crease pushed too far) fold the surface over itself: a small
patch ends up upside down, like a pleat in fabric. You usually cannot see it in the viewport. The
remesher cannot lay clean quads on such a spot, so that is where messy quads, triangles and holes
appear.

Every remesh checks for these spots. If it finds any, the result shows a warning **"Folded input: N
faces in K spots"** and, below it, a **Repair Folds and Re-run** button.

1. Select the result object (the one the warning is shown for).
2. Press **Repair Folds and Re-run**. The remesher runs again, the same settings, from your original
   object, and this time first smooths out only the folded spots.
3. The new result replaces the old one (the old one is hidden). The rows show **Folds repaired: X of
   N faces** (counted in faces, because a repair can split one spot into several smaller ones); if some
   could not be fixed, a red **Folds left: F faces in S spots** row and a line saying so.

**Also Flatten Needle Spikes** (a checkbox above the button, off by default). Some folds sit on the
flank of a needle: a single vertex pulled far out of the surface. The normal repair cannot fix those
without moving the needle's tip, so it leaves them. With the box ticked, it lowers such a tip to the
middle of its base when that clears the fold, which **changes your shape** at that spot. Only tips
near a fold the normal repair left are lowered, never a spike on a clean surface. The result then
shows a **Spikes flattened** row, for example "1, tip lowered by up to 0.6 quads" (how far the
farthest tip moved, measured in quad edges at your Target Quads), and a line saying the shape
changed. On our test sculpts it lowered 1 or 2 tips per model.

What it does and does not do:
- **Your original object is never changed.** The repair works on the copy the remesher gets.
- It moves only the vertices in and right around each fold, sliding them along your surface. Spots
  that would need a real change of shape (a spike's flank, a thin flap, a fold along a hard edge) are
  left alone and counted under **Folds left**.
- It is off unless you press the button, because it does change the remeshed shape slightly at those
  spots. On most models with folds the result is cleaner; check the spots it reports.
- Folds wider than about 1 % of the part's size are not seen as folds (they look like a normal surface
  turned over). Smooth those by hand. Smooth bends are never counted, even tight ones (a thin vine curling
  back on itself): only spots where the surface flips over at an edge are.

## 9. Troubleshooting

| Problem | Try |
|---|---|
| **No Quadami tab** | Mouse over the 3D Viewport, press **N**; scroll the tabs on the sidebar's right edge. Check **Edit > Preferences > Add-ons**: Quadami ticked? "Missing Add-ons: ...quadami" means its files are gone in this Blender: install the zip again and restart Blender. Not listed at all: it was installed into another Blender version. |
| **Remesh button is grey** | Be in Object Mode, with a mesh object selected (orange outline, last clicked), and no remesh running. |
| **"Remesher executable not found"** | Preferences > Add-ons > Quadami: the line under *Remesher executable* must say *Using: ...* with a tick. Leave the field empty and reinstall the right zip for your system. |
| **Build line is red** | Add-on and remesher are from different builds: reinstall the zip. |
| **macOS refuses to start the remesher** | The program is not notarized by Apple. Untested on a real Mac: in the Terminal, `xattr -dr com.apple.quarantine <add-on folder>` (the folder that holds the `bin/autoremesher-cli` shown after *Using:* in the add-on preferences). |
| **The result is missing / my model vanished** | The original is hidden, not deleted: select the result and press **Show Original** in the panel, or click the original's eye icon in the Outliner. The result is `<name>_remesh`. |
| **"Cannot remesh the original: …"** | Remesh on a result runs on its original, which must be in the scene: not deleted, not disabled in viewports (the monitor icon in the Outliner), not in an excluded collection. Show it, or clear **Source** in the panel to remesh the selected result itself. |
| **Too few or too many quads** | Within 60–150 % of the target is normal. Thin parts and many small pieces push it around. Adjust Target Quads. |
| **Folded faces / non-quads in one area** | Look at the input there ([§7](#7-sculpts-what-works-and-what-struggles)): a pleat, a thin part, a narrow groove. Try ±10 % Target Quads; small changes in the count move defects around. |
| **It takes very long or the computer slows down** | Press Esc. Lower Target Quads or use Fast. Memory is about 2 GB per 100,000 quads. |
| **Red "No progress for N min in …" under the progress bar** | The remesher has not moved on for far longer than any step took in our tests at that Target Quads: 5 minutes up to about 150,000 quads, 19 minutes at 400,000, longer above. It may be stuck in one step, or only very slow. Nothing is stopped for you. | Press **Cancel** (or Esc) and lower Target Quads. If you wait, it can still finish. If it happens at a normal count, report it with the step name and the build line. |
| **Blender closed or froze** | The remesher runs as a separate program and cannot crash Blender by itself; report it. |

**Reporting a problem.** Use the [bug report form](https://github.com/KajetanMuczynski/quadami/issues/new?template=bug-report.yml) on GitHub (you need a free
account) or e-mail [quadami.contact@gmail.com](mailto:quadami.contact@gmail.com). The quickest way: select the result (or, after a failed run,
leave the panel as it is), press **Copy Report** at the bottom of the result box and paste the text into the
form's first field or the e-mail. It holds the build line, Blender version, operating system, the settings of
that run, the input's triangle count, every row and warning of the result box, the time of each step, the
remesher's last output lines (only for the last run since Blender started) and the full report as JSON. It
holds no mesh data, and folder names under your home folder lose your user name (`~/...`, `/home/<user>/...`).
Read it before you send it. Add a screenshot of the result and what you did. If you can share the model, say
so; models are kept private and only their numbers go into the project.

Without Copy Report (an older build), send the **build line**, the settings (Target Quads, Fast/Quality,
anything changed), a screenshot of the result box, and, if possible, start Blender from a terminal (Windows:
**Window > Toggle System Console**) and copy the text after `Quadami worker output:`.

## 10. Textures: keep or bake

The remesh looks at the shape only: textures, materials and paint never change where the quads go.
They reach the result in one of two ways: the result **keeps** the original's UV map and colours
(**Keep from Original**, [§4](#4-the-settings)), or you **bake** them from the original onto the result,
the usual step with any remesher.

### Which way

| Your model | Do this |
|---|---|
| Textured (image textures, a UV map), you want it to look the same, high Target Quads | Tick **Keep from Original > UV Maps** before **Remesh**. Quick, no extra steps. |
| Textured, for a game or export, or with a normal map, or low Target Quads | Remesh, unwrap the result, **bake** colour and normal map from the original (below). |
| Painted sculpt (colours painted in Sculpt or Vertex Paint Mode) | At 10,000 quads and up the kept colours (on by default) are often enough; for fewer quads, crisp paint or a texture for export, **bake**. |
| Several materials with their own textures | **Bake**: it puts everything into one texture on one material. |

**UV Maps is off by default.** On a textured model the result then gets the original's materials but no UV
map, so its textures show up wrong (one flat colour or smears). Tick **UV Maps** and run again, or bake.
When the original's materials read an image texture through its UV map, the panel says so below **Keep from
Original**, with the **UV Maps** tick in the warning; it goes away once the result has a UV map of its own.

What we measured (6 textured public models and one painted sculpt, Blender 4.5, rendered from 6 sides and
compared with the original; 5 runs each, all agreeing):
- **UV Maps off:** on 5 of the 6 textured models a third or more of the surface showed a clearly wrong colour.
- **UV Maps on:** at 10,000 quads the colours matched closely (at most 7 % of the surface clearly off, on the
  model with the most small UV islands); at 2,000 quads up to 13 %.
- **Normal maps:** the original's normal map, kept on the result, adds almost nothing: it was made for the
  original's surface, not the new one. Bake a new one. The panel notes this below **Keep from Original**
  while the original's materials have a **Normal Map** node fed by an image; on a result the note goes away
  once its material slots hold your new (baked) materials instead of the original's.
- **Baked:** colour as close as UV Maps or closer on most models, and the normal map brings back most of the
  small detail the quads cannot hold. On the painted sculpt at 2,000 quads, 18 % of the surface was clearly off
  with the kept colours and 2 % after baking; at 10,000 quads 4 % and under 1 %.

### Bake, step by step (Blender 4.5, Cycles)

You need the result and the original, both visible. Menu names are checked against Blender 4.5; where a
step is marked *(from memory, check)*, trust your screen.

**Bake from Original does all of it.** Select the result and press **Bake from Original** in the Quadami
panel (below **Show Original**). It does what **Prepare Bake** below does, bakes the colour and the normal map
with Cycles at 16 samples (progress at the bottom of the window; **Esc** stops it), packs both images into the
.blend (they are saved with the file; **Image > Unpack** in the Image Editor writes them out), and puts the
original back: hidden again, with its own materials, and the render engine and samples as they were. Blender
stays usable while it bakes, but leave the objects alone until it says it is done. The result keeps the new
material, UV map and images. **Remesh** again makes a new result without them: bake again then.

**Prepare Bake does steps 1 to 5 and leaves the baking to you.** Select the result and press **Prepare Bake** in the Quadami panel (below
**Show Original**). It makes a fresh UV map (`Quadami Bake`), gives the result one new material with two
empty images (`<name> color`, `<name> normal`, 1024 × 1024; for 2048 or 4096 open **Adjust Last Operation**
at the bottom left right after), shows and selects the original with the result active, and sets **Render
Properties > Bake** (Cycles, Diffuse colour only, Selected to Active, Extrusion one quad edge, Margin 8 px).
The result's copied material slots are replaced by the new material (the materials stay in the file). Then:
**Render Properties > Bake > Bake** for the colour, and for the normal map steps 7 to 9 (the normal image
node is called **Quadami Normal**). **Ctrl Z** undoes Prepare Bake.
- **Painted sculpt:** when the original has painted colours and no material that reads them (no material,
  or Blender's plain default one), Prepare Bake puts a `Quadami Paint` material in its slots, which shows
  the paint, so the bake picks it up. Its own materials stay in the file.
- **Warning about materials:** the colour bake reads Principled BSDF and Diffuse materials (also mixed).
  Emission, glass, node groups and other shaders bake black or wrong; Prepare Bake names those materials.
- After **Prepare Bake**, Bake uses the **Samples** of **Render Properties > Sampling > Render** (4096 by
  default): about 9 seconds for 1024 × 1024 on a simple model in our test. Our measured bakes used 4 samples
  (both maps in under 2 seconds there); lower it for the bake if it takes long. **Bake from Original** uses 16.

By hand:

1. **Unwrap the result.** Select the result (`<name>_remesh`), **Tab**, **A**, **U > Smart UV Project**, **OK**,
   **Tab**. (With seams copied from the original, **U > Unwrap Angle Based** gives fewer, larger islands;
   Blender 4.2: **U > Unwrap**.)
2. **Give it a material with an empty image.** With the result selected: **Properties** editor, **Material**
   tab (red sphere), remove the copied slots with **−** and press **New**. Open the **Shading** workspace
   (tab at the top). In the node editor: **Shift A > Texture > Image Texture**, press **New** on it, name it
   `colour`, size 2048 × 2048, **OK**, and connect its **Color** to the **Base Color** of the Principled BSDF.
   Add a second Image Texture, **New**, name `normal`, tick **32-bit Float**, **OK**, set its **Color Space**
   to **Non-Color**; add **Shift A > Vector > Normal Map**, connect image **Color** to Normal Map **Color** and
   Normal Map **Normal** to the BSDF's **Normal**.
3. **Show the original.** Quadami hid it. With the result selected, press **Show Original** in the Quadami
   panel (or click the original's eye icon in the **Outliner**). (A hidden original makes the bake stop with
   *"No valid selected objects"*.)
4. **Select both, the result last.** Click the original, then **Shift**-click the result, so the result is
   active (lighter orange outline).
5. **Bake settings.** **Properties > Render** tab: **Render Engine: Cycles**. Open the **Bake** panel, tick
   **Selected to Active** and set **Extrusion** to about one quad edge of the result (the median **Quad edge**
   the Density Preview shows, [§4](#4-the-settings)). Under **Output > Margin**, **Size** 8 to 16 px (we tested 8).
6. **Bake the colour.** In the node editor click the `colour` image node (it must be the selected node, white
   outline). **Bake Type: Diffuse**, under **Influence** untick **Direct** and **Indirect**, keep **Color**.
   Press **Bake**. It takes seconds to a minute.
7. **Bake the normal map.** Click the `normal` image node. **Bake Type: Normal**, **Space: Tangent**. **Bake**.
8. **Save both images.** In the **Image Editor** (bottom left of the Shading workspace) pick each image and use
   **Image > Save As** *(from memory, check)*. Baked images live only in memory until saved: closing Blender
   loses them.
9. Hide the original again (**Hide Original** with the result selected, or the eye icon). The result now carries its own textures.

Other maps (roughness, metallic) bake the same way into one more image node each; we did not test them.

### When it goes wrong

| What you see | Why | Do this |
|---|---|---|
| *"No valid selected objects"* | The original is hidden or not selected. | Step 3 and 4: original shown (**Show Original**), original selected, result active. |
| An error about no active image in the material, or the bake lands in the wrong image *(from memory, check)* | The image node to bake into is not the selected node of the result's material. | Click that image node before **Bake**. |
| The baked texture is black or patchy | Baking onto the UV map copied with **UV Maps** (instead of a fresh unwrap): many textured models reuse one area of the texture for several parts (mirrored halves, several materials), or lay their UVs outside the image's square. On 2 of 6 test models this baked black or mixed-up colours. | Unwrap the result (step 1) and bake again. |
| Black or smeared spots on the result | **Extrusion** too small: the rays start under the original's surface. | Double **Extrusion** and bake again. |
| Colour from a nearby part (a finger on the next finger, the inside of an ear) | **Extrusion** too large. | Halve it, or set **Max Ray Distance** to about twice the Extrusion. |
| Thin lines along the island borders | Margin too small for the texture's size. | **Margin Size** 16–32 px. |
| The normal map makes the result look dented or inside out | The `normal` image is not **Non-Color**, or the Normal Map node is missing. | Step 2. |

In our tests (3 models, 3 runs each) one quad edge for Extrusion was the best setting or close to it; a quarter
of that left more colour errors on the corset, ten times as much gave clearly worse colour and normals on the
lion statue.

---

## 11. After remeshing

What people usually do next with a quad result, and what we checked. Menu names are Blender 4.5;
where a step is marked *(from memory, check)*, trust your screen. Textures and normal maps: [§10](#10-textures-keep-or-bake).

### Get the detail back from the original

A remesh at a few thousand quads holds the big shapes, not the pores and wrinkles. To put the detail back on
the new topology, subdivide the result and pull it onto the hidden original (in ZBrush this is Divide +
Project All).

1. Select the result. **Properties** editor, **Modifiers** tab (blue wrench), **Add Modifier > Generate >
   Subdivision Surface**, **Levels Viewport** 2 (each level makes four times the faces; 3 for fine detail).
2. **Add Modifier > Deform > Shrinkwrap**, below the Subdivision Surface. **Target**: your original (pick it
   from the list; it can stay hidden). Leave **Wrap Method** at **Nearest Surface Point**.
3. To keep it as real geometry, apply both, top one first: the small arrow in each modifier's header > **Apply**.

**Nearest Surface Point, not Project.** Project lands closer to the original on average, but it throws
spikes: on a test body a few vertices shot out by up to 7 % of the model's size and hundreds of edges were
stretched more than 3 times, where Nearest Surface Point stayed under 0.5 %. On the test cow, head and body at
3,000 quads, Subdivision 2 + Nearest Surface Point brought the result 1.4 (body) to 8 (cow) times closer to
the original than Subdivision alone.

**To sculpt further on levels**, use **Multiresolution** instead of Subdivision Surface: press its
**Subdivide** 2 to 3 times, add the Shrinkwrap below it and apply the Shrinkwrap, which writes the shape into
the Multiresolution levels *(from memory, check; we measured the Subdivision Surface route only)*.

Folded quads in the result stay folded after subdividing (each becomes 16 folded faces): fix or avoid them
first ([§6](#6-warnings-and-what-to-do)).

### Keep hard edges hard under Subdivision

Subdivision Surface rounds every edge unless it carries a **crease**. With **Keep from Original > Materials,
Groups, Marks** on (the default), the result copies the original's crease marks onto the quad edges nearest
to them, so a creased original subdivides with hard edges. On a test box the creased result stayed 1.1 to 2
times closer to the original after Subdivision than without creases.

An original with no crease marks gets none. Before remeshing: **Tab** into Edit Mode, select the hard
edges (**Select > Select Sharp Edges** picks them by angle), **Edge > Edge Crease**, type **1**, **Enter**,
**Tab**. Tick **Crease** under **Follow Marks** too, so a row of quads runs along each creased line instead of a
staircase ([§4](#4-the-settings)).

### A clean half for a Mirror modifier

To keep modelling one side with a live **Mirror** modifier, remesh with **Symmetry X** (or Y, Z;
[§4](#symmetry-remesh-one-side-and-mirror-it)), then delete one half:

1. Select the result, **Tab**, press **1** (vertex select), **Alt Z** (X-Ray, so the back is selected too).
2. **View > Viewpoint > Front**. Drag a box over everything left of the centre line, *not* touching the
   vertices on the line itself. **X > Vertices**. **Alt Z**, **Tab**.
3. **Add Modifier > Generate > Mirror**, axis X, tick **Clipping** (keeps the seam on the plane while you edit)
   and keep **Merge** on.
4. Check the seam: **Tab**, **Select > Select All by Trait > Non Manifold**. Nothing should be selected.

On test bodies and heads this gave all quads and a closed seam. If step 4 selects edges on the seam (Quadami
0.4 did this in a few runs), remesh again with the other **Keep** side or a slightly different Target Quads. Don't use **Bisect** (in Edit Mode or on the Mirror modifier) instead of deleting the half:
on a result made without Symmetry the two sides do not match, so the cut leaves a row of triangles and other
non-quads along the plane (31 to 34 on the test body), and on a Symmetry result it left a strip of slivers.

### Lower levels of detail (LODs)

Make each LOD from the original, not from the result: select the original (**Show Original**, then click it,
or click it in the **Outliner**), set a lower **Target Quads** (say half, then a quarter) and **Remesh**. Each
run adds a new result (`<name>_remesh.001`, ...) and leaves the earlier ones; rename them to keep track. Remesh
with a result selected replaces that result instead. **Un-Subdivide** (Decimate modifier) does not work on a
result: it is not a subdivided mesh, so it leaves many triangles and other non-quads.

### Rigging

**Ctrl P > With Automatic Weights** worked on our results (a simple 4-bone chain on the cow and the body:
every vertex got a weight) and ran 3 to 10 times faster than on the original. A clean remesh is a common fix
when Automatic Weights fails on a sculpt (tiny faces, loose or intersecting parts). We have not tried a full
character rig (arms, fingers).
