# Track critical-ends: marked-line ends as quad vertices

Asked by Kajetan on 2026-12-08: make the reduced ends of held lines critical again, so every marked line ends on
a quad vertex, undoing the 12-02 choice taken from Campen et al. 2015 section 9.1 (plan addendum 2 of part B,
`docs/sessions/2026-12-02-results-part-b-line-ends.md`), "if the constraints will not cause the failure to become
a mesh, go for it; if it actually causes real meshes to become unusable, then skip it". Worker branch
`exp/critical-ends`, cut from `exp/guide-ring-cycles` at `1c015f2d`. Lane R (rule): this text before code;
developed on the twelve fixtures; the coordinator runs the whole sets. The blade is not read here.

## Background (read before writing this, from code and notes; no paper opened)
- `src/AutoRemesher/tmesh.cpp`: the end of a held line with a cone on it (`lineEnds`, `m_onlyDirection`) sends
  out one path only, the line's straight continuation, and its node gets `critical = false`
  (`vertexNode`). Ends of held lines without a cone keep three paths and are critical.
- `tmeshquantizer.cpp`: such an end has two arms of different kind (held arc, continuation arc), so it is never
  merged away; both edges get whole lengths. Being critical adds it to `valid()`'s checks (section 5.2 of
  Lyon 2019 as transcribed there: no other critical point on it, no critical line through it unless it is on
  that line, and M1: no straight run of zero edges from it to a critical node).
- `tmesh_zero.py` (step Z) pins critical nodes at whole heights (`held_units`, R2, Z2 (c)); other nodes are not
  pinned. track lines-followed (`f2a51df8`) measured on the fixtures that 14 of 15 held-line ends not at a whole
  point are nodes that are not critical, i.e. these reduced ends, and the quad loop overshoots there by a stub.
- Expected cost [I]: no new path (tracing is unchanged, only the flag), one more node that step Z must pin and
  that `valid()` keeps apart from other critical points, so some quantizer moves are refused and step Z may meet
  "two critical nodes at one height" more often.

## The rule (arm `critical_ends`)
**critical-ends-R.** With `--experiment critical_ends=1` (environment `AUTOREMESHER_CRITICAL_ENDS=1`), the node of a
held line's end that sends out one path only is critical, exactly as a held line's end without a cone. Nothing
else changes: same paths, same cells, same merge. Without the switch the product is unchanged.

## Arms and sets
- Arm A: the branch without the switch. Arm B: the switch on. Same build.
- Development: the twelve fixtures (`tools/bench/gate/fixtures`). The six `closed` fixtures are made again by
  the CLI from `make_synthetic.py`'s meshes and `ab.py`'s replicate inputs with the set's flags, in both arms.
  The six `primitives` fixtures have no reduced end (`tmesh_coned_line_ends` 0 on all six), so arm B is arm A
  there by construction; they are not made again here (needs bpy) and are left to the whole set.
- Test (coordinator): `primitives` and `closed` made again with the switch, against the sets as they are.

## Lines (written before any code of this track; not changed after results)
- **critical-ends-0 (switch off).** Arm A's traced record on the six `closed` fixture inputs equals the fixture's
  record, field for field, except `input` and `*_seconds`. If not, stop: the fixtures are not reproduced.
- **critical-ends-1 (ends on grid points).** On every solve with `tmesh_coned_line_ends` > 0 that reaches X in
  arm B, `lines_followed.py` reports 0 held-line ends that are a T-mesh node and not at a whole point (classes
  "node, not critical" and "critical node" both count). An end that is no node (a held piece lost in step Z,
  the known Z1 fixture) is reported, not counted. Fails on one such end: the rule does not do what it is for.
- **critical-ends-2 (the numbers are still a mesh).** Every solve whose quad complex is a mesh in arm A by both
  `numbers_mesh.py` (from `exp/numbers-are-a-mesh` at `072a2f84`, copied unchanged) and
  `review/2026-12-08-slice/complex.py` is a mesh by both in arm B.
- **critical-ends-3 (no new extractor failure).** Every solve where `tmesh_slice.py` gives a quad mesh with the
  quantizer's quad count (X1) in arm A does so in arm B.
- **critical-ends-4 (Z and T).** `tmesh_runs.py` on both arms: no solve stuck in step Z (in index order, and
  after V2's other orders) in B that is not in A; per solve, no line among Z1, Z2, Z4, T1, T1s, T2 fails in B that
  holds in A.
- **critical-ends-5 (quantizer).** No solve has `tq_failure` other than 0 in B where it has 0 in A.
- **critical-ends-6 (reported, no pass line).** Per solve, A and B: paths, cells, critical nodes (paths and cells
  must be equal; a difference is a defect of the arm), quantizer energy and largest ratio, refused-invalid
  moves, quads (quantizer and extractor), folded quads of the slice, stub share of held length, ends not whole.

## Decision (Kajetan's rule, made concrete before results)
- "Unusable" means: the quantizer fails (5), step Z is stuck or a Z/T line fails (4), the extractor gives no quad
  mesh or another quad count (3), or the numbers are no mesh (2), on a solve where arm A had none of these.
- **Go** if lines 0 to 5 hold on the fixtures and then on both whole sets. **Skip** if line 2, 3, 4 or 5 fails on
  any solve of any set. Line 1 failing means the rule does not reach its aim: reported as failed, also a skip.
- Quad counts and distortion (line 6) have no line: reported for Kajetan's judgement, not a hidden veto.
- At most two named fix rounds, for code defects of the arm only.
