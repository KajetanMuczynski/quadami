# 2026-12-03 · Claude (cloud) · Require CI passed on master
- Repos/commits: master 47fe68a
- Did: read the `master` ruleset via the API (PR, no force push, no deletion, no status check, no
  bypass actors); proposed requiring **CI passed** (GitHub Actions) and up-to-date branches; updated
  CLAUDE.md and TODO 0.9 for the new rule.
- Found: #209 merged with `site` red and **CI passed** red, which only a required check prevents.
  The macOS drop exception cannot work under a required check without a bypass actor.
- Measured: PR runs of `ci.yml` 2026-11-03 to 2026-12-03: 150 runs, 10 needed a second or third
  attempt, all ended green; the 2 runs still failed are real `site` failures (#208, #209 branches).
- Next: none.
