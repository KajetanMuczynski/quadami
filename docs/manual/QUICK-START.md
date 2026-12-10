<!--
SPDX-License-Identifier: GPL-3.0-or-later
Copyright (C) 2026 Quadami contributors
-->

# Quadami quick start

One page: install, first remesh, what to change first. A short form of the [user guide](../USER-GUIDE.md)
§2 and §3; where the two differ, the guide is right. Every button: [panel reference](PANEL-REFERENCE.md).

## Install (Blender 4.2 or newer; written for 4.5 LTS)

1. From the [Releases page](https://github.com/KajetanMuczynski/quadami/releases/latest), under **Assets**,
   download the zip for your system: `quadami-<version>-linux-x64.zip`, `-windows-x64.zip` or
   `-macos-arm64.zip`. **Do not unpack it.** A file called `addon-<system>.zip` is a test build wrapped by
   GitHub, not the release: unpack that one once and install the `quadami-…zip` inside.
2. Blender: **Edit > Preferences > Get Extensions**, the **⌄** arrow at the top right > **Install from
   Disk...**, pick the zip.
3. **Restart Blender.**
4. **Edit > Preferences > Add-ons > Quadami**: ticked, and under **Remesher executable** (leave it empty) it
   says **Using: …autoremesher-cli** with a tick. "not found": wrong zip for your system.
5. In the 3D Viewport press **N**, click the vertical **Quadami** tab. The grey line at the very bottom of
   the panel names the version (`Add-on build v0.5.0 …`). Old version there: restart Blender.

## First remesh

1. **Object Mode**, click your model (orange outline).
2. Set **Target Quads** (5,000 to judge the flow, 10,000–20,000 for a detailed sculpt), press **Remesh**.
   **Esc** cancels. Blender stays usable meanwhile.
3. A new object `<name>_remesh` appears. The original is **hidden, not deleted** (**Show Original** in the panel).
4. Read the box under Remesh: **red rows are problems**; Quads at 60–150 % of the target is normal.
5. To try other settings, keep the result selected, change them and press **Remesh** again: it remeshes the
   original and replaces the result.

## What to change first

| You see | Try |
|---|---|
| Details or thin parts missing, folds on thin parts, red **Missing parts** | Raise **Target Quads** (the panel often offers **Set N**). |
| Machined or boxy model, thin strips along sharp edges | **Shape: Hard Surface**; mark the edges to keep **Sharp** (Follow Marks). |
| Quads should be the same size everywhere | **Adaptivity** 0. |
| An edge loop needed around a limb, an eye, a belt | **Draw Guide** on the original, then Remesh. Closed loops are not guaranteed. |
| Symmetric model | **Symmetry X** (or Y, Z). |
| Want to see quad size before a long run | **Preview Density**. |
| Something failed or looks wrong | **Copy Report** in the result box, and send it with your question. |

Known weak spots: edge loops often spiral instead of closing; very thin parts (laces, vines) can be lost at low
counts; CAD parts get a less tidy layout than hand modelling. Details: user guide
[§7](../USER-GUIDE.md#7-sculpts-what-works-and-what-struggles) and
[§6](../USER-GUIDE.md#6-warnings-and-what-to-do).
