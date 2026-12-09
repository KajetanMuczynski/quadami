# 2026-12-08 · cloud thread · Pinpoint high-target hang cause
- Repos/commits: core 1542571 (master), branch fix/high-target-memory
- Did: head 400k on master with per-stage timing, RSS and stack samples (90-300 s); 1-ulp replicates;
  a probe build without the sharp-edge fallback and keep parts; peak memory at 100k/200k/300k.
- Found: no crash on master (the old one was the AMD hash, #175). The peak is the curl-correction
  factorization; the head is solved 2-3 times by the sharp-edge fallback (#165) and keep parts (#204)
  while the bar shows "95 %". A laptop with little free memory swaps or kills the worker there.
  `QuadExtractor::holdSingularLines` scans every connection for each cone (quadratic; tracer only).
- Measured: head 400k 2,144-2,997 s, 9.74-9.93 GB (3 runs); without the two retries 1,261 s, 8.07 GB
  (1 run, loaded machine); 100k 2.0 GB, 200k 4.9 GB (retries 804 of 1,270 s). Keep parts recovered
  nothing at 200k and 400k (lost quads equal before and after, 3 runs).
- Next: holdSingularLines index; Fast resolution at high targets (A/B running); own supernodal factor
  (estimate only). Research: research/high-target-hang-2026-12-08/.
- Decision (Kajetan, 2026-12-09): skip only keep parts above 200,000 quads; the sharp-edge fallback stays.
