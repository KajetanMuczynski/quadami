# 2026-12-01 · Claude (cloud thread) · RESULT: the thin floor as planned FAILS (too many quads, on parts that did not need them)
- Repos/commits: exp/guide-ring-cycles 62a7ab12 (build c17224c30414). Plan `2026-12-01-plan-thin-floor.md`, committed
  before the runs. Dragon_Flail, 12 runs, fold fallback off, ledger on. Reference: this evening's ledger arm.
| | reference | `thin_floor=1` (primary) | `thin_floor=1.5` |
|---|---|---|---|
| folded faces, model | 1,151 | 860 | 656 |
| folded faces, the ten rings at 5,000 | 623 | 264 | 4 |
| folded faces outside the rings | 528 | 596 | 652 |
| faces at 5,000 (6 runs) | 32,520 | 45,209 (+39 %) | 68,179 (+110 %) |
| faces at 20,000 | 117,744 | 126,939 (+8 %) | 148,588 (+26 %) |
| non-quads | 0 | 0 | 0 |
| islands raised per run, 5,000 / 20,000 | | 51 / 24 | 51 / 24 |
- Gate: passed. All 60 ring-runs raised (factor 1.56 to 1.67 at one quad across); all 642 island-runs that were not
  raised are identical to the reference in planned quads, faces and folded faces.
- By the plan's lines, `thin_floor=1`: FAIL. Faces at 5,000 grow by 39 % (fail line: over 30 %). Also short of
  every pass line: rings -58 % (line 80 %), outside the rings +13 % (line 10 %); the model total, 860, is 3 under
  the fail line of 863.
- Why it fails [M]: at 5,000, 51 of the 91 islands are at least half thin, not ten. The 41 others are open pieces
  (a border, no tube to go around); they folded at 0.5 % of their faces before and 0.4 % after, on 2.5 times the
  faces: the floor spends quads there for nothing, and their folded count doubles with their face count (42 -> 86).
- What does hold [M]: the rings follow the same curve as before: 66 to 71 quads 3 to 17 % folded, 85: 2 %,
  106: 1 %, 149 and more: 4 folded faces in 8,554. My expectation of a factor of 2 to 3 was wrong (1.6); one quad
  across is not enough for a ring, one and a half is.
- Not run: the three models and the no-harm sets for this variant, stopped once it had failed on its own lines.

## What would falsify this
The open thin pieces folding more per face on another model (then they need the floor too).

## What I did not re-check
No second route, no fresh worker; one model.
