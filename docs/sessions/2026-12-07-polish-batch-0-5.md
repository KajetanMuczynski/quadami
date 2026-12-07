# 2026-12-07 · Claude (cloud thread) · Polish batch for 0.5
- Repos/commits: master 975548b; branches docs/after-remeshing (#227), feat/panel-context (#228),
  fix/symmetry-crossed-vertex (#230)
- Did: USER-GUIDE §11 After remeshing (detail back with Subdivision + Shrinkwrap Nearest Surface Point,
  creases, a Mirror base from a Symmetry result, LODs, rigging); panel notes for G16 (a)(b)(c): why
  Remesh is greyed (also as its tooltip), only the active object, result changed since its run
  (fingerprint `quadami_built`); Symmetry seam fix: inner vertices kept 0.1 mean edge lengths off
  the mirror plane.
- Found: the Mirror-workflow seam defect (2 non-manifold edges + open loop) comes from an inner vertex
  put exactly on the plane (`crossed_vertices`), welded by the Mirror merge: 5 of 5 defects had one,
  0 of 82 clean runs. Separate: at low targets Symmetry results can have a hole where a thin part was
  lost (MakeHuman 1500 5/6), since an open half's island check accepts any boundary.
- Measured: Mirror sweep 72 runs 5 -> 0 defects; symmetry set x6 both sides no metric worse; lane light
  (484 runs byte-identical without Symmetry).
- Next: hole check for Symmetry halves (compare Euler characteristic and boundary loops with the cut
  input, retry or raise); G16 (d) constraints/animation, (e) local view.
