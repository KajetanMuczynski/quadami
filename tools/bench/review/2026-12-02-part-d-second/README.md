# Scripts of the second review of part D's first tests (2 December 2026)

A second fresh worker, asked whether the first reviewer's code and conclusions
(`../2026-12-02-part-d/`) can be trusted. Kept as run; not maintained; session paths inside.

- `damage.py`, `damage_sum.py`: twelve kinds of deliberate damage against the first reviewer's `gridcheck.py`.
- `fz_ref.py`, `fz_new.py`, `fz_old.py`, `fz_scan.py`, `fz_harness.cpp`: `Untangler::firstZeroOfDeterminant`
  against exact rational arithmetic. These found the first rewrite of that function wrong below 1e-77; the author re-ran
  them against the corrected function (commit 673bd63e): no violation.
- The others are one-off looks (the first reviewer's energy and sliding results recomputed).
