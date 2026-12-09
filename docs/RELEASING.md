<!--
SPDX-License-Identifier: GPL-3.0-or-later
Copyright (C) 2026 Quadami contributors
-->

# Releasing the add-on

What ships is the Blender extension zip, one per platform: `linux-x64`, `windows-x64`,
`macos-arm64`. A release is a GitHub release with those three zips, `SHA256SUMS.txt` and notes. It
is made by CI from a tag and always starts as a **draft**: nothing is public until Kajetan presses
**Publish release** on GitHub.

## How it works

- Pushing a tag `v<version>` or `v<version>-<suffix>` runs the normal `ci` workflow on the tagged
  commit (`.github/workflows/ci.yml`): every check a PR gets, with all three add-on jobs, which
  build, test and upload `addon-<platform>`.
- Its last job, **release (draft)**, runs only when **CI passed** is green. `ci/release.py` checks
  that the tag matches the manifest version (`addon/quadami/blender_manifest.toml`), that the three
  zips carry that version, their own platform, the program, every license file and the same build
  id naming the tag (`v0.1.0 abc1234 2026-11-02`, shown in the panel's build line), and writes the
  notes from [releases/TEMPLATE.md](releases/TEMPLATE.md) and `releases/<version>.md`. Then it
  creates the draft release, or updates the draft of a re-run. A published release is never touched.
- Before that it attests the three zips (`actions/attest-build-provenance`, signed with Sigstore and
  stored by GitHub under the repository's **Attestations**): `gh attestation verify <zip> -R
  KajetanMuczynski/quadami` proves a download was built by this workflow from the tagged commit. The
  release notes tell users how. A checksum only proves the file matches the notes; the attestation
  also proves who built it.
- A suffix (`v0.1.0-rc.1`, `v0.1.0-test.1`) makes a **pre-release**; its notes file may be missing
  or unfinished. A plain `v0.1.0` needs `releases/0.1.0.md` with the sections *What changed*,
  *Warnings in the panel* and *Known limits* and no "TBD".
- A macOS job that GitHub drops for want of a runner turns **CI passed** red and skips the release;
  `rerun-dropped.yml` re-runs it (and the release job) up to attempt 3. After that: Actions > the
  tag's run > **Re-run failed jobs**. Any real failure leaves no release.
- The Linux zip is built in an AlmaLinux 8 container (`ci/build_linux_portable.sh`) and
  `ci/check_linux_libs.py` fails it if it needs anything newer than glibc 2.28 and GCC 8's libstdc++
  (the floor of Blender 4.2 itself), so it runs on Ubuntu 20.04+, Debian 10+, RHEL 8+ and the rest.
  Every PR builds it the same way, so what ships is what was tested.

## Versions

- The manifest version is the release version, `MAJOR.MINOR.PATCH`, and changes only in a release
  PR. While the major number is 0, the minor goes up for a release with new features that change
  output or the workflow, the patch for fixes and small additions that don't change output (Kajetan,
  2026-10-31: 0.2.1 adds the Copy Report button).
- Test builds between releases keep the last version; the build line in the panel tells them apart
  (`pr77 abc1234+master`, `abc1234 2026-11-03`, or `v0.1.0 ...` for the release itself).
- Not `0.1.0+<commit>` in the manifest: Blender would show it but every build would need its own
  manifest edit, and Blender 4.2's version check was not shown to accept build metadata. The build
  line already carries the commit.
- The extension id stays `quadami` (`bl_ext.user_default.quadami`): a new zip replaces the old one in
  place, and a renamed id would leave two add-ons installed side by side.

## Release checklist

Copy into the release PR's description and tick each line there.

1. **Gates.**
   - [ ] master CI green on the commit to tag (Actions > ci, branch master).
   - [ ] TARGETS release check ([TARGETS.md](TARGETS.md) §2.5, §5 "Releases") on all three
         platforms: **Actions > release-check > Run workflow**, `ref` = the commit to tag, `baseline`
         = the previous release's tag (`v0.4.0` for 0.5.0, the default; `v0.3.0` for 0.4.0; `v0.2.1` for 0.3.0; `v0.2.0` for 0.2.1; `v0.1.0` for 0.2.0; 0.1.0 used `877891d`, see below). Each
         platform builds both, runs corpus and closed sets with 5 replicates (about an hour; macOS
         longer) and `tools/bench/release_gate.py` decides in the job **verdict**, pooled over the platforms
         (TARGETS §5 "Releases"): per measure and set, a sign test over the cases that got worse or
         better, **fail** after Holm fails the check; a **lead** (p < 0.05 before Holm) does not, but
         re-check its listed cases with `ab.py run ... --replicates 5` on both sides before tagging.
         Any candidate crash fails unless the baseline crashed there too; tick **hard** for 1.0, where
         the structural gates must hold on every run. The verdict needs every platform's records: a
         dropped macOS job must be re-run.The
         job summary has the tables and `ab.py compare`; the artifact `release-check-<platform>` the
         run records. A macOS job dropped for want of a runner: re-run it from the run page.
   - [ ] **Wall time** against the baseline. Each platform's job also times a few public cases
         (`tools/bench/time_check.py`, step **Wall time**: one run at a time, candidate and baseline
         alternating, 3 repeats); a case at least ×1.3 and 0.3 s slower with separated repeats, or a set
         geo-mean of at least ×1.15, fails the job. Then time Kajetan's private sculpts in the cloud
         (they never go to CI), with the default thresholds:

             AR_CORPUS=/mnt/project-files/autoremesher/private-sculpts/corpus.json \
               python tools/bench/time_check.py run <candidate> <baseline> --set realsword \
               --only sword,sword_vines --targets 6000,12000 --cmake-arg=-DAUTOREMESHER_BUNDLED_TBB=ON
             # and --set realsculpt --only head,cube --targets 3000,6000

         (a few minutes each with both builds cached; private results stay out of the repo).
         A slowdown is a finding, not a veto: if it buys quality, Kajetan decides, and the release
         notes name it with its size. The column "extra passes" counts the core's island reruns
         (retries, keep-parts, island raise); a slower case with more passes names its cause.
   - [ ] The changes this release promises are merged. For 0.1.0 (Kajetan, 2026-10-22): the
         thin-parts (vines) fix and its panel warnings. For 0.2.0 (Kajetan, 2026-10-28): source
         data, sanitizer, sharp-edge tolerance, hang and crash guards, opt-in smoothing, the
         thin-part wording and lower memory; cone tips and crease preservation moved to 0.3. For 0.2.1
         (Kajetan, 2026-10-31): the fallback tracer cap (#153), no copying of flooded marks (#154) and
         Copy Report (#160); 2026-11-03: the twisted-quad count (#167). For 0.3.0 (Kajetan,
         2026-11-16, docs/TODO.md "Release 0.3 scope"): fallback cap (2.30), perforated-plate fix
         (2.34), perf items 8.9-8.12; closed head loops do not gate it. For 0.4.0 (Kajetan,
         2026-11-25): symmetry (G12, his main item), the preview rework (G7), texture tests and
         docs (G9); ship even without better edge loops; Face Sets ships experimental (5.4,
         2026-12-03). For 0.5.0 (Kajetan, 2026-12-06): reliability and polish, G9 and
         G18 first, plus the automatic bake (G-d); the 2026-12-09 candidate has face sets on the
         result, Bake from Original, island raise and Keep Thin Parts.
2. **Real-machine checks** (CI runs Blender without a window): install the master zip from CI on
   Kajetan's Linux laptop and remesh a sculpt; Windows and a Mac when one is at hand (unsigned
   program: SmartScreen and Gatekeeper behaviour are untested, write down what happened).
3. **Release PR** (`docs(docs): release <version>`): bump `version` in
   `addon/quadami/blender_manifest.toml`, write `docs/releases/<version>.md` (no TBD left), add the
   version's section to `CHANGELOGS.md`, point the install docs (README, USER-GUIDE §2) to the
   Releases page, and regenerate the public gallery at this commit (`tools/gallery/gallery.py`;
   about 10 minutes, needs bpy) so its renders and limits match the release.
   Merge after CI is green.
4. **Optional dress rehearsal**: tag the merge commit `v<version>-rc.1` and check the draft
   pre-release (zips, notes, build line after installing one zip). Delete that draft and tag after.
5. **Tag**: `git tag -a v<version> -m "Quadami <version>" <merge commit>` and
   `git push origin v<version>`. Wait for the run's **release (draft)** job.
6. **Review the draft** on GitHub > Releases: three zips plus `SHA256SUMS.txt`, notes read well, the
   build line names the tag. Install one zip from the draft, and check it with
   `gh attestation verify <zip> -R KajetanMuczynski/quadami` (exits 0 and names `ci.yml` and the tag).
7. **Publish** (Kajetan only). A mistake found later: publish a new patch version; never replace
   the assets of a published release.

## Gaps (not done by the workflow)

- **What the release check does not cover**: it tests `ab.py`'s CMake build of the commit, not the
  shipped binary (the same on Windows and macOS; on Linux the zip's CLI comes from AlmaLinux 8, so
  only the source is checked there); H7 (determinism); the sculpt and brush sets and Kajetan's
  private sculpts (Linux, by hand in the cloud); anything inside Blender (step 2).
- **What the wall-time check cannot see**: slowdowns on meshes it does not time (CI times spot,
  human_neutral, sword and ext_barramundi; the private sculpts only when someone runs them), effects under its
  thresholds (a 20 % slowdown of one case, 10 % over a set), slowdowns that need 1-ulp replicates to
  show, memory, and time spent in Blender (export, import, the add-on). CI runners are shared
  machines: a single slower case there is checked on a quiet machine before it is believed.
- **Baseline of the 0.1.0 check: `877891d`** (merge of #82), not the 2026-10-22 test build `0e9bec8`.
  #82 keeps thin parts the cleanup used to delete, which adds about 5 % folded quads and 4 % flipped
  faces on those parts while fewer runs miss the quad count; accepted as a trade by Kajetan on
  2026-10-26 and listed in the 0.1.0 notes (bisection and numbers:
  `docs/sessions/2026-10-26-fold-bisect.md`). Every core merge after it up to the 0.1.0 candidate
  gives byte-identical output (`ab.py lane`), so the check passes only if nothing else moved. The
  aggregate ratchet of 0.1-0.2.1 had no noise tolerance (any change in output showed **worse**
  rows); the per-case sign test replaced it (TODO 1.16). From 0.1.0 on, the baseline is the
  previous release tag (`v0.1.0` for 0.2).
- **What the sign test cannot see**: a regression confined to a few cases. With 72 corpus and 78
  closed cases and Holm over 24 tests, it fails only from about 9 worse cases and none better; a
  change that adds many folds to 3 cases passes, at most as a lead. Power comes from more meshes,
  not more replicates.
- **Structural gates fail on master today** (cloud dry run 2026-10-22, Linux, master `ae27301`
  against `0e9bec8`, byte-identical outputs): corpus 21 of 432 runs (human_neutral islands merged
  and holes, sword at 2k quads 11-22 % under target, csg_bracket u2 one hole), closed 114 of 468
  (thin ellipsoids at 150 quads drop the island or miss the count, tori over the count). Hence the
  0.x per-case comparison with the baseline; 1.0 needs them fixed (`--hard`).

## Tag ruleset for `v*`

**Active since 2026-10-22** (set up by Kajetan): only repository admins may create, move or delete
release tags; GitHub Actions' token and future collaborators with write access may not. Checked the
same day: Kajetan's push of `v0.1.0-test.2` printed "Bypassed rule violations ... Cannot create ref
due to creations being restricted", so the rule is on and his bypass works. To set it up again
(e.g. on a fork) *(from memory; Kajetan followed it without reporting a difference)*:

1. Repository **Settings** > **Rules** > **Rulesets** > **New ruleset** > **New tag ruleset**.
2. **Ruleset name**: `release tags`. **Enforcement status**: **Active**.
3. **Bypass list** > **Add bypass** > **Repository admin** (that is Kajetan, so his own tag pushes,
   including test tags and deleting them afterwards, keep working).
4. **Target tags** > **Add target** > **Include by pattern** > `v*`.
5. **Rules**: tick **Restrict creations**, **Restrict updates**, **Restrict deletions** and
   **Block force pushes**. Leave the rest.
6. **Create**. Check: Settings > Rules > Rulesets lists `release tags` as Active, targeting `v*`;
   an admin's tag push then prints "Bypassed rule violations".

Only Kajetan has write access today, so this mostly guards against a compromised workflow or token
(the release job holds `contents: write`) and against future collaborators. It does not stop an
admin's own mistakes; the draft-only release job is what does that.
- **Unsigned programs**: no Apple notarization or Windows code signing (both need paid
  certificates). The notes say so.
- No "update available" check in the add-on (not planned for 0.x).
