# Validation and quality assurance
Historical evidence: the collection backend suite passed 29 tests; synthetic plan checks and TypeScript compilation passed; two recovery checks against copies of real diagnostic records passed. Both selected pilot and final exports passed the independent oracle, which recalculates all 19 predictors without importing backend feature calculations. The selected final stream has zero duplicate event IDs, invalid captures, missing core cells, unplanned timeouts or implausibly fast completed tasks under the declared checks. No exact full feature rows repeat; the largest non-time signature is 1.6% of rows. These checks establish arithmetic/integrity, not human realism or predictive validity.

Organization checks are recorded in `archive/previous_organization/verification.json` and `archive/previous_reports/PROJECT_ORGANIZATION_REPORT.md`. They verify source and copy hashes, split alignment, participant separation, DUX counts, all final synthetic features, metadata/target linkage, local links and portable loading. Fresh website test results are distinguished from historical results in the organization report. The normal website tests generate isolated software-test records only; these are never added to final research CSVs.

```powershell
python scripts/validation/validate_project.py
python handoff/zainab/scripts/validate_package.py
```
The handoff script runs independently after the folder is transferred. It checks every packaged CSV against its SHA-256 manifest and the synthetic dataset using the existing independent replay validator. Empty human header files enable standard mode-separation checks; they do not imply human observations exist.

## Organization-phase verification (7 November 2026)

| Fresh check | Observed result |
| --- | --- |
| Original inventory and staged copy SHA-256 | 300 original files unchanged; 56 copies match |
| Locked original preparation split | All three CSV hashes match ml_data_preparation byte-for-byte |
| Standalone handoff | Loader and validator passed after copying away and clearing PYTHONPATH |
| Independent feature replay | All 19 features verified across 500 final synthetic attempts |
| Demo production build | TypeScript and Vite passed |
| Existing backend suite | 29 passed in 6.18 seconds; one dependency deprecation warning |
| Existing Playwright suite | 10 passed, reported 1.3 minutes; isolated software-test database |
| Research entry points | Three --help commands passed; Excel inspection used research interpreter |
| Documentation links | No broken local Markdown links in current docs/handoff |

Restricted runs initially stalled in Python's local socketpair creation; they were stopped and the existing suites passed with loopback networking enabled. The app-only environment lacks openpyxl, so Excel inspection requires the root research requirements. A legacy powershell command alias was unavailable; direct script invocation works. These are recorded execution constraints, not hidden test successes. No research dataset was regenerated. The demo tests' new software-test records are excluded from all final datasets. Evidence: `archive/previous_organization/execution_results.json`, `playwright_results.json`, `transfer_test.json`, `verification.json` and `locked_split_verification.json`.

## Final physical migration

The physical cleanup supersedes earlier staged-retention decisions. Original workbooks are now in `datasets/original/eyenalyzer/`, DUX in `datasets/original/dux/v1.csv`, working app code in `demo_website/`, and actual research/generation implementations in `scripts/`. Final dataset values and locked splits are unchanged. Historical reports and run provenance are archived, not active compatibility trees. See the root `FINAL_CLEANUP_REPORT.md` and `docs/cleanup/` for fresh verification. Commands to regenerate data remain opt-in; no research data was regenerated during cleanup.

## Verified final cleanup

The legacy root directories have been physically removed. Post-removal verification passed: 29 backend tests, 10 browser tests, 40 immutable data hashes, all 19 synthetic features and the independently transferred handoff. The only filesystem exception is an OS-restricted generated test-cache ancestor preserved intact under archive; it is unused by the app and datasets. See root FINAL_CLEANUP_REPORT.md and docs/cleanup for complete evidence. No new research data or models were generated.
