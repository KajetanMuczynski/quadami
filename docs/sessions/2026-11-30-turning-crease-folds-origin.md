# 2026-11-30 · Claude (cloud thread) · Folds on creases that turn: inherited, and doubled by PR #166
- Repos/commits: exp/guide-ring-cycles (docs only here). Follows `2026-11-30-marked-turns-on-creases.md`.
- Question (Kajetan): is the fold on turning creases inherited from upstream, and if not, where did Quadami get it?
- Inputs: the unmarked bands of `tools/bench/make_marked_turns.py` (band0 straight, band60/90/135 zigzag; the
  `l` lines removed), 2,000 and 8,000 quads, plain + 5 one-ulp replicates = 12 runs per band and version.
  Folded faces counted with `metrics.folded_mask` on every output; on v0.1.0-v0.3.0 the reports' own counts agree.
- Upstream: 4a49f82 (v1.2.0, the fork point), its core built Qt-free with the first bench driver (a23dd58),
  default options. Tags built by `ab.py run <tag> --set turnbands_plain --replicates 5`.

## Measured [M]
Folded faces in 12 runs (2,000 + 8,000 quads):

| Version | band0 | band60 | band90 | band135 | zigzag total | zigzag runs with a fold |
|---|---|---|---|---|---|---|
| upstream v1.2.0 | 21 + 2 | 20 + 36 | 11 + 40 | 22 + 48 | 177 | not counted |
| v0.1.0 | 0 + 3 | 0 + 5 | 1 + 9 | 0 + 25 | 40 | 10 of 36 |
| v0.2.0 | 0 + 0 | 0 + 8 | 1 + 7 | 3 + 24 | 43 | 16 of 36 |
| v0.3.0 (= master 76a81ac) | 0 + 0 | 0 + 16 | 2 + 23 | 6 + 57 | 104 | 22 of 36 |

Upstream returns 3,100-5,800 faces for 8,000 asked (1,100-2,300 for 2,000), so its rate per face is higher still.

Bisect over the 25 first-parent merges between v0.2.0 and v0.3.0 that change compiled code, zigzag total:
#153 43, #167 43, **#166 122**, #173 122, #181 119. First bad merge: 65c64d61, PR #166
`fix(cross-field): keep creases through the isotropic remesh [TODO 2.5]` (2026-11-12). Outputs are
deterministic per binary and input, and the step is the whole difference (43 -> 122; 104 at v0.3.0).

## What it shows
- [M] The weakness is inherited: upstream folds on these bands, and on the straight band as well.
- [M] v0.1.0 had cut it to under a quarter of upstream; PR #166 nearly tripled it again on these bands.
- [I] Why #166: before it the isotropic remesh did not keep creases, so the field and the map were not held to
  a crease that turns; since it, they are. #166 ran the full lane on every public set and three private ones;
  none of them has a crease that turns, so the cost could not show. Not checked: which of its two commits
  (0c52264 keep creases, 8dfba4f drop pieces shorter than three edges) carries the step.
- Not known: which stage folds (field, map, extraction) and where on the band. Nearly all folds are at 8,000
  quads, where the 0.45 wall is 1.4 quad edges high, against 0.7 at 2,000: a strip of non-integer width between
  two creases may be part of it [I, untested].

## What would falsify this
- Reverting #166 on master leaves the zigzag total near 104.
- Bands with a taller wall (4 or more quad edges) fold as much: then the strip width is not part of it.
- A fresh worker's fold count on the same outputs differs.

## What I did not re-check
- What #166 bought on the corpus (its log: Hausdorff x0.96 on the sculpt set); a revert would give that up.
- Upstream with Quadami's options (it ran with its own defaults); upstream's low face counts.
- Only these 4 procedural shapes; the private axe was not run on old versions.
- No fresh worker on this table.
