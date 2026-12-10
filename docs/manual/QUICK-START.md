<!--
SPDX-License-Identifier: GPL-3.0-or-later
Copyright (C) 2026 Quadami contributors
-->

# Quadami quick start

A short form of the [user guide](../USER-GUIDE.md) (where they differ, the guide is right). Every
button: [panel reference](PANEL-REFERENCE.md).

## What it is good at

- **The quad count you ask for, and a clean mesh.** On the 13 public test meshes of the
  [results page](../gallery/README.md) (sculpts, scans, hard-surface parts; 5 runs each), every run
  came out with **0 non-quads and 0 holes**, within 8 % of Target Quads.
- **It tells you when a result is bad.** The box under Remesh lists non-quads, holes, folded faces and
  missing parts in red, with what to do.
- **Free** (GPL), in Blender 4.2 or newer; Blender stays usable while it works.

Focus on three things: **Target Quads**, the **red rows** of the result box, and **Draw Guide** where you
need an edge loop.

## Install (written for Blender 4.5 LTS)

1. From the [Releases page](https://github.com/KajetanMuczynski/quadami/releases/latest), under **Assets**,
   download `quadami-<version>-linux-x64.zip`, `-windows-x64.zip` or `-macos-arm64.zip`. **Do not unpack
   it.** A file called `addon-<system>.zip` is a test build wrapped by GitHub, not the release: unpack that
   one once and install the `quadami-…zip` inside.
2. **Edit > Preferences > Get Extensions**, the **⌄** arrow at the top right > **Install from Disk...**,
   pick the zip. Then **restart Blender**.
3. In the 3D Viewport press **N**, click the vertical **Quadami** tab. The grey line at the very bottom
   names the version (`Add-on build v0.5.0 …`); an old version there means restart Blender. No tab, or
   "not found" in Preferences > Add-ons > Quadami: [common install mistakes](../USER-GUIDE.md#common-install-mistakes).

## First remesh

1. **Object Mode**, click your model, set **Target Quads** (5,000 to judge the flow, 10,000–20,000 for a
   detailed sculpt), press **Remesh**. **Esc** cancels.
2. A new object `<name>_remesh` appears; the original is **hidden, not deleted** (**Show Original**).
3. Read the result box. **Red rows are problems.** Details or thin parts missing, or folds: raise
   **Target Quads** (the panel often offers **Set N**) and press Remesh again; it remeshes the original.
4. Need a loop around a neck, an eye, a belt? **Draw Guide** on the original, then Remesh. The result box
   says which guides came out as one unbroken loop: on our test meshes about two in five closed fully;
   on detailed sculpts expect a few breaks.
5. Something wrong? **Copy Report** in the result box, and send it with your question.

## Advanced and experimental: leave at defaults first

- **Edge loops** often spiral over the model instead of closing (all automatic remeshers do this);
  Draw Guide is the fix where it matters.
- **Thin parts** (vines, laces, blade edges) thinner than one quad can be lost or flattened. Raise Target
  Quads; the panel warns.
- **Shape: Hard Surface**, for boxy and machined models: even quads along sharp edges. Not for sculpts
  (the result strays 2–20 times farther); small holes lose their edges at low counts.
- **Symmetry X/Y/Z** copies one side: where the sides differ, the other side's shape is lost
  (**Check Symmetry** measures it), and folds are copied too.
- Experimental: **Face Sets** (Follow Marks) puts quads along face-set borders, but a quarter to a half
  of runs drop some; **Fit Surface** hugs creases closer, but vertices leave the surface by up to half a quad.
