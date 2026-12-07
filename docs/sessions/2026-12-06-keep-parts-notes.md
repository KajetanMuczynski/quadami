# 2026-12-06 · Claude (cloud thread) · 0.4.0 notes: keep-parts wording
- Repos/commits: master after #217 (v0.4.0); branch docs/keep-parts-notes
- Did: `docs/releases/0.4.0.md` "Small parts kept more often" now matches the published v0.4.0 release
  (Kajetan edited the draft before publishing).
- Found: "kept only if ... no worse" was wrong: the retry may add up to about one bad face per quad it
  recovers; ext_leeperrysmith 2k folded faces 1-2 (v0.3.0) -> 3-6 (v0.4.0), 6 runs each; 3k 8-10 -> 6-9.
