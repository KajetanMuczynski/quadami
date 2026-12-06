# 2026-12-06 · Claude (cloud thread) · Stop keep-parts retries that cannot change anything
- Repos/commits: master 11e19b8; branch perf/skip-idle-retry
- Did: the keep-parts retry (#204) now stops after the singularity simplifier when it protected no
  cone pair (it would repeat the first run exactly).
- Found: on Kajetan's sculpts the retry ran in 13 of 22 cases and was kept in 5; runs that retry
  took about 1.8x as long as v0.3.0 for the same output.
- Measured: `ab.py lane 11e19b8 08fd29d` 484 public runs + 132 private runs byte-identical;
  sequential timing (3 rounds, medians) cube 6k 4.50 s -> 2.57 s (v0.3.0 2.55 s); sword 12k and
  vines 12k unchanged or ~10 % faster (their retries do protect pairs, then lose).
- Next: skip retries that cannot help thin parts (lost input thinner than a quad), TODO G18.
