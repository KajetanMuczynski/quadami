# 2026-12-09 · Claude (first thread, track `order-free-z`) · Reading rework R2, stages 1 and 2

- Kajetan attached QGP3D (read in full as text), then Brückler and Campen 2026 and Brückler, Bommes, Campen
  2024 (read in part); asked to remember proofs, and set a rule for reviews: a reported failure must be
  shown to come from the algorithm under review, with the place pinpointed.
- The shared branch was merged into this branch (`bcce921d`); the fast gate stayed green with H1.
- R2-1 (a strip's ends by distance): plan text before code, frozen `e9750de3`, every line holds.
- R2-2 (a side that passes a vertex twice): plan text before code, frozen `36b69fc5` after one fix round.
  Gate and three sets unchanged; valid draws stuck 0 of 48; one hard line fails as written on two draws
  that are not valid numbers, pinpointed in the track file. Not passed; decision with Kajetan.
- Used, not owned: `tools/bench/separation_check.py` of track `separation-checks` at `aea80e1e`, from a copy
  outside the repo (`r2_check.py` takes its path).
- Not done: the slit (third stage), the fresh reviewer on H1 and R2.
