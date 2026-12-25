## Plan review: none

- Writer: claude
- Writer model: claude-opus-5-6
- Run: 2026-12-25T02:32:19Z
- Candidate: d2b0165e5a30fbedac090b00f87cd02a4d1f5e4a
- Effort: medium
- Lenses: plan
- Skipped: astra (exited 1)
- Lines: 1
- Digest: d0e98b1c73c67d0f

No reviewer returned a plan review. This pass is not an approval.

## Plan review: none

- Writer: claude
- Writer model: claude-opus-5-6
- Run: 2026-12-25T02:35:45Z
- Candidate: d2b0165e5a30fbedac090b00f87cd02a4d1f5e4a
- Effort: medium
- Lenses: plan
- Skipped: astra (exited 1)
- Lines: 1
- Digest: d0e98b1c73c67d0f

No reviewer returned a plan review. This pass is not an approval.

## Plan review: astra (`gpt-6.3-astra` via `codex`)

- Writer: claude
- Writer model: claude-opus-5-6
- Run: 2026-12-25T02:38:32Z
- Candidate: d2b0165e5a30fbedac090b00f87cd02a4d1f5e4a
- Effort: medium
- Lenses: plan
- Lines: 22
- Digest: 4c716c41b7952360

1. **P1.** The threat model omits Windows installation. Section lines 56, 60 and 66. Path: Windows users install one of the three shipped schemes. Evidence: traced `.github/workflows/cursor-install.yml:3-14,19-44`. The Windows workflow runs on a separate platform and has path filters that the proposed red test and drift repair need not trigger. Include Windows, PowerShell, registry and filesystem failures in the model. Require a candidate-bound run of all three installation jobs, with installation read-back and recovery evidence.

2. **P1.** An interrupted repair can destroy the configuration. Section lines 51, 56, 61 and 65. Path: a scheduled repair receives an updated family list and is killed or runs out of disk space while writing it. Evidence: traced `tools/common/drift.py:187-196`. The existing implementation overwrites `family.json` directly. Require interruption and failed-write tests that preserve the previous complete file, followed by successful recovery. Report this defect to Icons and require adoption and verification of its repair before claiming the guarantee. A request number alone leaves the defect operational.

3. **P1.** The drift proof can certify an unverified repository. Section line 65. Path: GitHub or another family repository becomes unreachable during the final comparison. Evidence: traced `tools/common/drift.py:220-222,239-247`. An unreachable source can return exit 0, and the website row is omitted without `--built`. Require separate detection, repair and clean read-back runs, inspect every expected report row, and reject missing or unreachable evidence. Exercise all seven kinds in `family.json:185-261`, including values, About, family membership and links. Verify manual-only discrepancies remain reported and unchanged. Test stale live content using a controlled serving endpoint.

4. **P1.** The publication refusal experiment can pass for the wrong reason. Section line 66. Path: the recovery push reaches `main` before the failed commit's Site workflow evaluates publication eligibility. Evidence: traced `.github/workflows/pages.yml:27-47`. The newest-commit check independently prevents deployment of the older commit. Require the failed SHA to remain current until the refusal is observed, record the previous live deployment and unchanged content, then verify the recovery SHA publishes and passes live read-back. Also exercise a failing proposed drift repair and prove that neither landing nor publication occurs, as required by `.github/workflows/drift.yml:94-130`.

5. **P2.** The browser review misses required interactive states. Section line 64. Path: visitors reopen a shared choice, use a touchscreen or high-density display, disable scripts, or select a different pointer set. Evidence: traced `design/SPEC.md:7-20`, `tools/common/browser/check.mjs:13-26,43-49` and `tools/browser/product.mjs:4-18,72-86`. The prescribed sweep uses Chromium, ordinary pixel density and reduced motion. The interaction check changes to Mac at 64 pixels and checks URL output without reopening it. Require working-state assertions for all sets and sizes, background selection and URL restoration, touch offset, double-density artwork, script-free navigation and downloads, intermediate widths, all 25 pointer meanings, and animated hot spots. Include Firefox and WebKit in the interaction proof.

6. **P2.** The outside review can omit material while satisfying its evidence requirement. Section lines 49, 60 and 63. Path: the reviewer examines the enumerated files and records findings without examining the remaining tools, tests or guide sources. Evidence: traced `todo/01-cursors/TODO-01-cursors.md:49-63` and `family.json:40-55`. The detailed assignment omits `tests/`, the guide sources and several production tools, including `tools/pack.py`, `tools/release.py` and `tools/safe_files.py`. Require a commit-bound inventory of reviewed files, the pinned reviewer's completed verdict, and explicit coverage of files with zero findings. A findings document alone cannot establish coverage.

7. **P2.** The browser checkpoint lacks its build and installation prerequisites. Section lines 54, 64 and 69. Path: a reviewer starts from a clean checkout or has an old `build/site` directory. Evidence: traced `tools/common/browser/check.mjs:8-16` and `.github/workflows/pages.yml:58-66`. Require dependency installation, a fresh candidate build, browser installation and verification that the screenshots belong to that build. Use the required Bosun invocation and two-worker limit from `AGENTS.md:49`. The shared checker currently starts four viewport contexts concurrently at `tools/common/browser/check.mjs:25`.

8. **P2.** The final checkpoint cannot establish that all repairs shipped correctly. Section lines 61, 63-69. Path: a browser, workflow or shared-kit repair changes after the initial evidence was collected. Evidence: traced `tests/test_site.py:1-15`, `tools/common/test_common.py:30-91` and `.github/workflows/pages.yml:61-66`. Pytest does not execute the prescribed complete browser review or GitHub publication experiment. Require regression evidence for every confirmed code fault, including nonblocking ones, and rerun the affected browser, drift and workflow checks against the final repaired candidate. Bind each result to its commit and explicitly distinguish outstanding owner requests from verified repairs.

9. **P3.** The review record lacks an efficient reproduction path. Section lines 60-66. The strongest alternative for this review surface is GitHub Actions with Playwright Trace Viewer. Beat it on recovery time by giving each finding a direct evidence link, reproduction command, affected commit, expected and observed result, and verified repair or owner-request status. Group browser failures by page, viewport and theme so the operator can inspect a failure without reconstructing the entire run.

LENS plan: findings  
HIGHEST: P1  
PLAN: gaps  
OVERALL: needs-attention

- Planned: gap 1, Windows in the threat model and the installation run named, in d2b0165
- Planned: gap 2, a fault of tools/common is owned by Impossible Icons, and drift.yml adopts its repair without a step here, in d2b0165
- Planned: gap 3, every row looked at, none unreachable, the colour left to a person, a page that differs from the live one, in d2b0165
- Planned: gap 4, the red commit stays the newest until both refusals are seen, in d2b0165
- Planned: gap 5, the states that product.mjs does not prove yet, in three browsers, in d2b0165
- Planned: gap 6, three reads that name every file, in d2b0165
- Planned: gap 7, a fresh build before the browser check, in d2b0165
- Planned: gap 8, what a later repair touches is proven again on the last commit, in d2b0165
- Planned: gap 9, the evidence names commit, command and result, in d2b0165
