# 2026-12-02 · Claude (cloud thread) · RESULTS: part B again, line ends as in Campen 2015 section 9.1
- Plan: addendum 2 in `2026-12-01-plan-part-b-tmesh.md` (committed c24c4f75, before the code). Code: 88ecb322.
- Change: the end of a held line that has a cone sends out only the line's straight continuation; a line with
  no cone keeps full start points at its ends. Asked (Kajetan): "I would match it, since its confimed to work".
- All numbers [M], from `tools/bench/tmesh_summary.py`; first run of each set, no fix-and-rerun round.

| Set | Cover solves | Traced | Contract not met | Paths before -> after | Cells before -> after | B1-B3 failures | B5 | Verdict |
|---|---|---|---|---|---|---|---|---|
| Blade, plain + 5 replicates | 24 | 20 | 4 | 7,110 -> 6,152 | 6,184 -> 5,226 | 0 | 0 of 24 differ | PASS |
| `primitives`, plain + 5 replicates | 204 | 204 | 0 | 18,912 -> 18,912 | 14,450 -> 14,450 | 0 | 0 of 204 | PASS |
| `closed`, plain + 5 replicates | 468 | 422 | 46 | 18,586 -> 17,874 | 14,864 -> 14,152 | 0 | 0 of 468 | PASS |
| Three models, once (not in the pass line) | 288 | 226 | 59 (+3 refused) | 8,772 -> 8,252 | 7,215 -> 6,695 | 24 cells, as before | not checked | reported |
- Area check: at most 9.0e-15 (blade), 2.4e-15 (primitives), 5.7e-16 (closed).
- Stated before the run: paths lower or equal on every solve. Held: fewer in 20 of 20 (blade), 0 of 204
  (primitives, no such line end), 120 of 422 (closed), 97 of 226 (models); more in none.
- Line ends reduced to one path: 479 (blade), 356 (closed), 260 (models).
- B5 was taken against the earlier runs without the switch, a different build of the same solver code.
- New tests in `tests/tmesh_test.cpp`: a held line without a cone (three paths per end, six cells) and a held
  line that starts at a cube's cone (one path from its end, still six cells). Both pass.

## What would falsify this
- A solve with the contract met and a non-zero B1, B2 or B3, or an area difference above 1e-9, in the three sets.
## What I did not re-check
- No fresh disprover for this construction: the review of 1 December covered the earlier one. The change is
  one rule at line ends; B1-B3, the area check and the two new tests are what stands behind it.
- B4 remains true by construction. The models' 24 cells are the free-border case (see `2026-12-02-lyon-2019-read.md`).
