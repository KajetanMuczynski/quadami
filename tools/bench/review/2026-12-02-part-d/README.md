# Review scripts for part D's first tests (2 December 2026)

Written by the fresh worker asked to disprove `docs/sessions/2026-12-02-results-part-d-first-tests.md`.
Kept as they were run; not maintained; they carry the session's paths (`/tmp/disprove_d`, the run folders).

- `gridcheck.py`: its own test of step E (arcs as paths, cells as discs with the tracer's border in order and
  direction, pieces inside their original face) and of step T as an integer-grid map (quarter turn and
  whole-number shift across every arc edge, angle sums at every vertex, critical nodes on whole points).
- `mutate.py`, `mutate2.py`: deliberate damage, to see what its checker and the author's catch.
- `c_verify.py`, `c_arith.py`: the P6 runs redone with its own copy of the driver, its own energy and its
  own count of flipped triangles; the arithmetic of the tables.
- `fuzz_check.py`, `fuzz_check2.py`: `firstInversion` against exact arithmetic.
- `d_floor.py`, `d_stop.py`: what limits the P6 runs (stop rule, eps, border vertices sliding along arcs, a bound).
- `tiny_area.py`: the three triangles under 1e-12, with a refined solve.
- The others are one-off looks.
