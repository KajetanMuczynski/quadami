# 2026-12-02 · Claude (cloud thread) · Truthful guide report
- Repos/commits: core 76a81ac (base), branch feat/guide-report
- Did: per-guide report from the core (interface 1.18: `RemeshRequest::guideEdges`, `QualityReport::guides`,
  CLI `--guide-edges`, new `guidereport.cpp`, measured only). The add-on sends the guide edges, shows a
  **Guides** row ("N of M unbroken"), a sentence on how many are broken at how many places (poles, turns,
  gaps) or not followed, and draws the breaks as red dots on the result while Show Guides is on.
  Replaces "Followed N guide edges", which counted edges sent.
- Found: a first version that kept loops only on edges within h/2 and 45 degrees of the guide counted
  many false breaks (a loop along a guide takes short edges up to 74 degrees across it; the zigzag of an
  input edge path turns neighbouring samples by tens of degrees). Final rule: trace the Alt+click loop
  from each edge on the guide while its next vertex stays within 3/4 h; h = median edge along the guide.
  A guide the core's fallback dropped (head 20k) shows as many breaks (58-68 per ring) next to the
  existing "not followed" warning; telling dropped from broken per guide would need the fallback to
  report which chains it dropped (autoremesher.cpp), left out on purpose.
- Measured: core "unbroken" vs tools/bench/guides_report.py "followed" on the guides set (1k-5k) and the
  private head with 3 guide rings (3k-20k), one run each: same count in 20 of 24 runs; the 4 others are
  closed loops at up to 0.6 h from the guide (bench requires 95 % within h/2). Report time 1-60 ms.
- Next: Kajetan's look in Blender (dots, wording); per-guide "dropped" from the fallback if the dots on a
  dropped guide confuse.
