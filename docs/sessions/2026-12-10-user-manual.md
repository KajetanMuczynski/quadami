# 2026-12-10 · cloud thread · Quadami manual and install guide
- Repos/commits: master 5b9a5b6 (v0.5.0)
- Did: after the 0.5.0 talk (install confusion), added `docs/manual/PANEL-REFERENCE.md`, generated from
  the add-on's properties and operators by `tools/site/panel_reference.py` (ast, no Blender), checked in
  the `site` job (`tools/site/tests/test_panel_reference.py`: page current, every property and operator
  placed). On the website as "Panel reference". User guide §2: steps to find the tab and check the build
  line, a "Common install mistakes" table (wrapper zip, unpacked zip, wrong system, wrong Blender,
  Flatpak), and five screenshot slots as HTML comments.
- Found: the user guide already covered nearly every option; the gap was a complete list that cannot
  drift, and the install path. Blender downloads (download.blender.org and mirrors) and CI artifact
  downloads are blocked from the cloud container, so no screenshots could be taken here.
- Also: `docs/manual/QUICK-START.md` (one page: install, first remesh, what to change first; site page
  "Quick start", a print stylesheet keeps it to one A4 page), and the guide's panel-order line, Windows
  test row and "checked against" date brought up to date (every control and default compared with the code).
- Then (his ask after the talk: focus on the strongest sides): quick start, guide intro and home page Status
  lead with the gallery's measured result (13 public meshes x 5 runs: 0 non-quads, 0 holes, within 8 % of
  the target) and with Target Quads, red rows and Draw Guide; Hard Surface, Symmetry, Face Sets, Fit Surface
  and the limits under "Advanced and experimental". Home page Status no longer says 0.2.1. Rival comparisons
  left out: they are not in the repository's docs.
- Measured: nothing measured (quoted figures from docs/gallery/README.md at 8b15ab2).
- Next: screenshots from a real Blender 4.5 (names and contents in the HTML comments in §2) into
  `docs/manual/img/`, replacing the comments.
