# 2026-12-08 · Claude (first thread, track `order-free-z`) · The step Z proof reviewed and broken; other people's code searched

- Asked (Kajetan): a second reader for the proof before any code ("yes, of course"); both stages if it
  survives; and whether no remesher has the whole path implemented.
- Done: one fresh reviewer whose only task was to break `docs/research/tracks/order-free-z.md`. Result: the
  proof does not stand (L3 false on the public sets; the theorem false as stated on a mesh with a border;
  Lyon 2019's proposition 6.1 misreported by the author). Record: section 0 of the track file. The reviewer's
  scripts: `tools/bench/review/2026-12-08-order-free/reviewer/`. No step Z code written.
- Done: a web search for code. One complete open implementation of the same path, `komietty/metriko`
  (MPL-2.0), read at its collapse and driver; not built (needs GCC 14; this workspace holds private data).
  Record: `docs/research/CODE.md`.
- Re-run by the author: the pinch counterexample; the disc check on the 250 sphere solves of `closed` (21 of
  7,997 cells no disc); Lyon 2019 lines 815 to 823 and 1433 to 1479 read again.
- Not re-checked by the author: the reviewer's other counts (148 regions in 140 solves, the fuzz draws, the
  480 shuffled runs), its reading of rule C, the textbook statements (the reviewer had them through a fetch
  tool's summaries only).
- What would falsify the review: listed at the end of the reviewer's report (a reading of Z'3 under which
  such an edge stays a wall; a bug shared by its two Euler counts; a pipeline rule that excludes the pinch).
- Open, for Kajetan: repair the proof and review again, or first a probe of whether today's stuck states are
  departures from Lyon 2019's three operators.

## Later the same day: the coordinator's five points
- Point 1 done (track file, section 0a): the "stuck on valid numbers" claim does not hold as worded (10 of 10
  stuck draws in a fresh sample of 53 join a critical node and a marked line, which the published separation
  test rejects); what remains is 5 of 28 double-crossing draws stuck with 8 orders; L3's smallest case
  checked by hand. Points 2 and 4 written: `docs/research/tracks/order-free-z-for-other-tracks.md`.
- Point 4's premise corrected: step O cannot remove step Z's "fold" (renamed double crossing).
- Not done: point 3 beyond a first reading; point 5 (nothing new to review yet); the reviewer's counts of 91
  to 140 solves; the full separation test on the stuck draws.

## Evening: the stuck state against the papers; rule H1
- Kajetan attached Brückler and Campen 2023 (read in full as text) and Lyon 2019 again (QGP3D is still to
  come). Probes: the stuck state is a strip glued to itself, which the papers allow and step Z cannot
  read (track file, 0b). Kajetan: "Do it" for the order rule, the reading rework by plan text, code, reviewer.
- Rule H1 written before code (0c), implemented in `tools/bench/tmesh_zero.py` (frozen `cd6ae9cc`), run on the
  fixtures and the three sets; results in 0d. All hard lines hold; on fresh draws H1 gains nothing.
- Reading rework: draft plan text only (0e), to be frozen after QGP3D.
- For the coordinator: `tmesh_zero.py` and `tmesh_runs.py` changed on this branch; four rows added to
  `docs/READING-REGISTER.md`; the fast gate has no fixture with a hairpin strip, so it cannot see H1.
