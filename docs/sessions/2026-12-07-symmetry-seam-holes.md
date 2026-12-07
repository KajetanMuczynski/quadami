# 2026-12-07 · cloud thread "Fix Symmetry holes at low targets" · Symmetry hole retry
- Repos/commits: core on master 975548b, branch `fix/symmetry-seam-holes`.
- Did: `remeshSymmetric` runs the half again at 5, 10, 15 % more quads when the mirrored result has more
  boundary loops than the input, keeping the first run with none extra and no more non-manifold edges than the
  first; report `symmetry.hole_retries` / `hole_retry_target_quads` (interface 1.22), panel Symmetry row,
  USER-GUIDE §Symmetry, `tests/symmetry_holes_test.cpp` (no retry on a closed sphere or on input holes).
- Found: not a lost thin part and not only low targets. The half's extraction leaves a small hole touching its
  border (fixHoleWithQuads refuses it); it is too long for a notch, so mirrored it becomes one loop across the
  plane at the face (MakeHuman mouth/nose, LPS face). MakeHuman holes at 1500, 2344 and 3500, none at 2000,
  2500, 5000. A 5 % retry at 2344 swapped the hole for a non-manifold edge (disprover), hence the second rule.
- Measured (ab.py, 6 replicates, `--symmetry=x`): MakeHuman + LPS at 1500/2000/2344/3500/5000 holes 14/60 ->
  0/60, non-manifold edges 5 -> 4, every run without a hole byte-identical; retried runs are byte-identical to
  master at the raised count (disprover), so their extra folds (MakeHuman 1500: 2 -> 18 over 6 runs) are the
  count's; retried runs take up to 1.8x. `symmetry` set ×6: 60/60 byte-identical.
- Next: the same hole can happen on a large closed island without Symmetry (no retry above 512 quads); not
  measured.
