# 2026-11-29 · Claude (cloud thread) · Guide loops: the remesher checks its rings and runs again
- Repos/commits: exp/guide-ring-cycles (experiment, no PR). 4f13a70 `guide_retry=N`, 0702a24
  `guide_retry_jitter=x`. Kajetan: build the retry first; can the algorithm check itself several times and always
  come out right, with a heuristic from enough data. He agreed to the edit in the fold fallback's block of
  `autoremesher.cpp` (conflict-prone file; `rerunMarked` got a draw number, guide_keep's extra draw a loop).
- Switches, off unless set; without them knight is byte-identical to the stack (144 of 144):
  - `guide_retry=N` (2 to 8): an island with a closed chain of marks whose marked run is unfaithful or leaves
    a guide ring broken (last `guide_rings` record: loops > 0, no broken loop) is run again on its input moved
    by one float32 ulp, up to N runs; the first faithful run with every ring closed is kept and the fold
    fallback judges it as it would the first. guide_keep's extra draw also becomes up to N draws, on draws of
    its own. Island record: `guide_retry_tries`, `guide_retry_kept`.
  - `guide_retry_jitter=x`: the retry's draws move each input coordinate by up to x quad widths, not one ulp.
- Runs: full stack against the same with the switch, new shapes, knight, phenebub, head at 3k (654 runs, 678
  loops), plain + 5 one-ulp replicates. Predictions written before each arm (`/tmp/why/prediction5.md`, `6`).

  | | stack | retry 3 | retry 6, jitter 0.001 |
  |---|---|---|---|
  | loops closed of 678 | 461 (68 %) | 526 (78 %) | 543 (80 %) |
  | change, by-mesh 95 % interval | | +45 to +86 | +49 to +120 |
  | inputs x targets closing in none of 6 runs, of 109 | 11 | 9 | 6 |
  | cpu seconds per run, mean | 3.64 | 4.97 | 6.15 |
  | runs over 10 s, of 654 | 15 | 74 | 110 |
  | solves per run | 1.87 | 2.62 | 3.24 |
  | runs with the guide dropped by the fallback | 55 | 30 | 18 |
  | folded faces per run | 1.29 | 1.35 | 1.36 |
  | non-quad faces, total | 5 | 6 | 2 |

- Retry 3 [M; C: fresh worker, own closure code, 676 of 678 verdicts equal, the two others at the threshold]:
  every replicate gains (+7 to +14), 46 cases up and 2 down, all shapes but spot. Under my bar of about 80 %
  (542). 256 of 654 runs retried, a retried run kept in 115.
- Retry 6 with jitter [M, not yet checked by a fresh worker]: at my bar (543 against 542), under my forecast
  of 82 %. Spot 60 -> 78 of 84 (retry 3: 60); knight 102 and phenebub 60 against 109 and 66 with retry 3, so
  the stronger nudge is not better everywhere. Tries and nudge were changed together and are not separated.
- What the fresh worker changed (`/tmp/disprove9`):
  - "Most failures are chance" is too strong. Counts hold (151 cases: 53 all six, 87 some, 11 none; 221 of 287
    failures in "some"), at tolerances 0.5 and 1.5 too. But 156 of those 221 are in cases that close 1 to 3
    times of 6; 65 in cases that close 4 or 5. Variance of the outcome: 59 % between runs of a case, 41 %
    between cases. One ulp is a real draw except on spot (identical connectivity in 130 of 180 replicate pairs
    there, 33 of 1,965 elsewhere).
  - "Saturates near 90 %" is not shown: the plateau of my estimate is the share of inputs with a success in six
    by construction. A beta-binomial fit gives 96 % at 12 tries. The ceiling is not identified.
  - The retry delivers about three quarters of what resampling forecast: 59 of 174 retried failing runs closed
    (34 %), against 43 % if a draw inside the remesher were like a replicate of the harness (forecast 550
    loops, got 526, interval of the difference -41 to -8). Why is not known.
  - Of the +65, about +12 come from guide_keep's draws (new seed, up to 3 of them), not from the ring retry;
    `guide_retry_tries` does not count those (490 extra solves, not 438).
  - The own check as coded agrees with the gate on 799 of 858 stack runs (9 closed by it and open by the gate,
    50 the reverse, 32 of those with no `guide_rings` record at all); my 801 / 7 / 50 had "cycles = loops" in.
  - Cost has a tail: runs over 10 s 2.6 % -> 11.9 %, the slowest 30 s against 13.5. Folded faces in the 175
    runs that changed: 1.49 -> 1.73 (interval -0.01 to +0.53).
  - Spot does not explain the shortfall: without spot 78.5 %.
- Answer to "always right": no. Three tries give 78 %, six with stronger nudges 80 %; 6 of 109 inputs x targets
  close in none of their 6 runs of the 6-try arm (36 tries each). A check after the solve works (93 % agreement
  with the gate and it can be made the gate's own test); a rule that says beforehand which try will work is
  not supported (no record predicts the failing run inside a case, AUC 0.49 to 0.58). Between rings the count of
  field disagreements does predict (AUC 0.78), enough to tell a user which guide is unlikely to close.
- Not done: head at 6k and 10k for the retry arms; tries and jitter separately; a fresh worker on the 6-try
  arm; an own check equal to the gate's test; retry counted against inputs without a closed guide.
- What would falsify this: a second seed set of retry 3 at 545 or more (then the shortfall is noise); 12 or 24
  tries on the never-closing inputs all failing (then a floor near 6 % is real).
- What I did not re-check: lane against the merge base at the new commits (switches off: knight identical,
  144 of 144); ctest at 0702a24; timing under equal load.
