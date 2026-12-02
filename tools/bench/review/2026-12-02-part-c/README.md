# Review scripts for part C (2 December 2026)

Written by the fresh worker that was asked to disprove the part C result
(`docs/sessions/2026-12-02-results-part-c-quantization.md`). Kept as they were run, as the record of
that review: they are not maintained, and they carry the session's own paths (`/tmp/disprove_c`,
`/home/claude/ar-work/runs/...`), which have to be changed to run them again.

- `mycheck.py`: the reviewer's own validity check on a `tq_dump` (points at distance zero grouped; critical
  points together, a critical point on a foreign marked line, zero runs, loops that are not contractible).
- `quadcert.py`: builds the quad mesh the numbers imply and tests that it is one (manifold, Euler number,
  cone valences, one vertex per critical point, marked lines).
- `port_valid.py`, `port_quantizer.py`: a Python transcription of `tmeshquantizer.cpp`; replays the stage I
  numbers, the final numbers and the counters of every dump.
- `fuzz.py`, `fuzz2.py`, `hunt_misses.py`, `descent.py`: negative controls (changed numbers that must be
  caught) and a random descent that keeps only steps the transcribed validity test accepts.
- `torus_counterexample.py`, `torus_look.py`: the cone-free torus on which a whole period can go to zero.
- `extras.py`: recount of implied quads, ideal quads and the two energies.
- The others (`look.py`, `peek.py`, `border_look.py`, `diagnose_fp.py`, `trace_author*.py`) are one-off looks.

`fuzz2.py` and `trace_author_new.py` load the two versions of `tools/bench/tmesh_check.py` under review
(commits ee8b14f8 and 9f155566) from files next to them; take them from git to run these again.
