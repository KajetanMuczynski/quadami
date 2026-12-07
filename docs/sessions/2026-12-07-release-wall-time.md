# 2026-12-07 · Claude (cloud thread) · Wall-time check in the release check
- Repos/commits: master 975548b; branch ci/release-wall-time
- Did: `tools/bench/time_check.py` (build both refs like `ab.py`, time each case one run at a time with
  the sides alternating, 3 repeats, count the core's extra island passes) and a **Wall time** step in
  `release-check.yml` on spot, human_neutral, sword and ext_barramundi; RELEASING.md runs it by hand on the private
  sculpts.
- Found: the 0.4 release check had no timing that could see the keep-parts slowdown (its times come
  from runs that share the cores with each other and with metrics.py, and nothing gated them).
- Measured (cloud, 4 cores, v0.4.0 against v0.3.0, 3 repeats): private sword/vines 6k-12k ×1.5-1.8
  and head/cube 3k ×1.6-1.7 flagged; public human_neutral 2k ×1.60 (0 -> 2 extra passes) flagged;
  same build against itself on the public cases passes (case ratios ×0.89-1.14); external
  ext_barramundi 3k/10k ×2.06/×1.69 and ext_plant 3k ×1.32 flagged, set ×1.32. On the GitHub runners
  (PR smoke, same core both sides) Linux, Windows and macOS pass with ratios ×0.92-1.01.
- Next: one release check run on real runners to see their noise; widen the public cases if a later
  slowdown shows only on other meshes.
