<!--
SPDX-License-Identifier: GPL-3.0-or-later
Copyright (C) 2026 Quadami contributors
Home page of the website (tools/site/site.json). The marker below is replaced by the download
link of the newest release when the site is built.
-->

# Quadami

Quadami is an automatic quad remesher for Blender. Select a mesh (a sculpt, a scan, a dense
triangle model), set how many quads you want, press **Remesh**, and you get a new object made of
quads that follows the shape, with edge loops that run along it. It is free software
(GPL-3.0-or-later) and runs on Linux, Windows and macOS (Apple silicon; experimental and untested), in Blender 4.2 or newer.

<!-- site:latest-release -->

![Koala sculpt: input left, Quadami output right](../gallery/img/koala.webp)

## Status

**A young release with known limits.** Its strong side is a clean result at the count you ask for: on the 13
public meshes of the [results page](../gallery/README.md) (sculpts, scans, hard-surface parts; 5 runs each)
every run had 0 non-quads and 0 holes, within 8 % of Target Quads. After every run the panel reports quads
against the target, non-quads, holes, folded faces and missing parts, so a bad result shows itself. New here?
The [quick start](../manual/QUICK-START.md) is one page.

What it does not do well yet ([user guide §7](../USER-GUIDE.md#7-sculpts-what-works-and-what-struggles) has the full list):

- **Edge loops** on organic models often spiral instead of closing, as with every automatic remesher.
  **Draw Guide** asks for a loop where you need one; on detailed sculpts expect a few breaks in it.
- **Thin parts** (leaves, vines, cloth, blade edges) thinner than one quad can lose their shape or
  pieces. The panel warns; raise Target Quads.
- **Folded sculpt input** (Twist, Rotate, Pinch brushes) is where most remaining defects sit.
  **Repair Folds and Re-run** repairs some of these spots, not all.
- The macOS build is checked only by automatic tests, not yet on a real Mac. The programs are not
  code-signed.

## Where to go next

- [Install](../USER-GUIDE.md#2-install-and-update): get the zip, install it in Blender, update or remove it.
- [User guide](../USER-GUIDE.md): your first remesh, every setting, every warning.
- [Results](../gallery/README.md): before and after on public meshes, with the numbers and the limits.
- [Community](community.md): what other people made with it.
- [Contact](../../README.md#contact): bugs, ideas and questions go to GitHub Issues; security
  problems to a [private report](../../SECURITY.md).
- [Credits and license](../../README.md#origin-and-credits): Quadami started as a fork of
  AutoRemesher by Jeremy Hu.
