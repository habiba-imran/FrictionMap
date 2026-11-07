# Final data preparation report

## 1. Introduction and objectives
This report documents the dataset-preparation contribution to FrictionMap, a semester project investigating behavioral indications of website task difficulty. The objective was to produce traceable numerical observations and defensible labels for subsequent classical ML research while establishing an event collection method. Training and predictive evaluation are outside this contribution.

## 2. Selection and justification
Eyenalyzer supplies independent participant difficulty reports linked to basic task performance. DUX supplies detailed timestamped UI events but no verified difficulty outcome. Their complementary strengths motivated separate research streams. A controlled custom experiment and browser automation were added to validate features unavailable in the public sources. The three datasets were never pooled or given a common difficulty label.

## 3. Original datasets
Eyenalyzer comprises performance, questionnaire, navigation-method, dialog-box and info-field workbooks. The task table contains 41 people completing 13 subtasks. DUX is a 255,636,183-byte tab-delimited file with 590,738 events, 41 columns and 36 observed session groups. Only event metadata and permitted structural fields were used for the DUX feature pipeline; raw typed contents were excluded. The custom application records consented anonymous task attempts, with all automated enrollments explicitly synthetic.

## 4. Data quality assessment
Required Eyenalyzer baseline cells and ratings were complete, the participant/subtask grid was intact, and no duplicated task key or invalid baseline measurement was found. Supporting-study blanks were profiled separately. DUX contained five exact duplicates, 53 weaker collisions and two source-order timestamp regressions; none was interpreted as proof of a network retry. Event-specific missingness was distinguished from missing required data. The final custom selection has no invalid streams or missing core measurements.

## 5. Cleaning methodology
Original files were preserved. Eyenalyzer required validation and reshaping rather than removal: all 533 observations, zero key counts and extremes were retained. DUX duplicates were retained and events stably ordered within session by timestamp/source position. No global filling of event-specific blanks was performed. Custom lifecycle, submission and validation-cycle contracts prevented invalid boundaries and double counting; incomplete historical diagnostic captures remain quarantined. No generated record was relabeled or removed to improve a distribution.

## 6. Preprocessing methodology
Participant/subtask and session/target grains were kept explicit. Ratings were encoded through documented categories, not assumed numeric compatibility. The prior participant split was frozen and copied with its row-aligned sidecar. Event aggregation creates counts, distinct-target measures, temporal gaps and supported navigation/validation summaries. Custom ratings are joined one-to-one only after feature calculation. Learned scaling, imputation and other model-dependent transformations were deferred to training folds.

## 7. Feature engineering methodology
The public supervised baseline uses duration_ms, click_count and keypress_count. The custom pipeline implements these plus unique_interacted_elements, validation_error_count, submit_attempt_count and failed_submit_count. Twelve advanced candidates capture repeat-target clicks, rapid bursts, field returns, edit-event counts, scroll bouts/reversals, interaction-gap p95, idle-gap proxies, visibility duration and step backtracking. Three same-target clicks within 1,000 ms form a burst, with overlapping windows merged. Idle proxies use internal eligible gaps strictly above 5,000 ms; their entire duration is summed. These are behavioral measurements, not verified frustration. Complete definitions, source fields, units, types, applicability and missingness are in `05_FEATURE_ENGINEERING.md` and `FEATURE_DICTIONARY.md`.

## 8. Synthetic generation methodology
Playwright operates the real profile and appointment UI in clear/confusing variants and records SDK events through FastAPI/SQLite. Six stochastic policies vary timing, errors, revisits, retries, scrolling, backtracking and outcomes. Seeds and full parameter plans are saved before execution. A passing 50-attempt pilot preceded final generation in an isolated database. Conditions are assigned before behavior: routine versus a modest probabilistic review-pressure intervention. They overlap behaviorally and are stored separately from human difficulty fields. Exact timings/UUIDs depend on runtime scheduling; the reproducible unit is the seeded policy/action plan and recorded provenance.

## 9. Final statistics
| Dataset | Final grain/count | Groups | Targets |
| --- | --- | --- | --- |
| Eyenalyzer train | 429 tasks | 33 people | 397 lower, 32 high |
| Eyenalyzer test | 104 tasks | 8 people | 96 lower, 8 high |
| DUX sessions | 36 rows × 31 columns | Observed sessions | None verified |
| DUX elements | 3,695 rows × 8 columns | Session/element | None |
| DUX transitions | 1,163 rows × 5 columns | Session/type pair | None |
| Synthetic final | 500 tasks, 60,922 events | 250 seeded contexts | 250 routine / 250 review_pressure; no human ratings |

The synthetic outcomes are 456 completions, 34 abandonments and 10 planned timeouts. Both task families have 250 rows and both variants have 250 rows. All 19 features are calculated where applicable; profile backtracking is null in 250 rows. Other feature cells are available. Median duration is 17,380 ms; median clicks 13; median keypresses eight. These task designs and event scopes differ from Eyenalyzer (median 58,210 ms, 18 clicks) and DUX (median observed span 937,022 ms); the comparison does not establish interchangeability.

## 10. Validation and quality assurance
The historical backend suite passed 29 tests and two recovery checks passed on copied real diagnostic streams. Independent replay recalculated every selected custom predictor and checked contiguous ordering, unique IDs, boundaries, submission/error cycles, label linkage and mode separation. Pilot/final identities and seeds are disjoint. The final data contain no exact full-feature duplicates; non-time signature repetition is reported, not removed. Fresh organization-specific evidence, including demo build/tests and transferred-package execution, is recorded in `archive/previous_reports/PROJECT_ORGANIZATION_REPORT.md` and machine-readable manifests. No predictive metric was calculated.

## 11. Labels and their limits
Eyenalyzer's original seven verbal categories range from very easy to very difficult. The positive class includes rather difficult, difficult and very difficult (40 of 533); indecisive and the easier categories form the operational lower class. The custom future human survey uses five anchors, with 4–5 high and missing skips. The synthetic condition is a preassigned intervention only. DUX emotion/experiment context supplies no validated task-difficulty target. There is no unified cross-source y.

## 12. Ethics and privacy
Automation uses fictional details. The custom event database excludes form contents, passwords, key values, clipboard data, DOM snapshots, fingerprints and sensitive URLs. Approved field identifiers and validation codes replace entered values. Survey events are excluded from task behavior, and synthetic ratings remain null. Raw public data should remain access-controlled; prepared DUX tables avoid sensitive contents. Genuine human participation and grouping across repeated enrollments require separate provenance confirmation.

## 13. Challenges and solutions
Different source grains, rating scales and event semantics required separate adapters rather than merging. Rare positives required preserving group integrity and documenting imbalance. Timestamp ties/regressions required stable ordering without deleting legitimate repeated interactions. A survey-transition stall during an earlier scale-up led to safe post-terminal UI recovery and a new pilot; the failed run remains auditable. A final-run browser POST buffer error recovered and was not hidden. The Windows environment used existing dependencies and cached Chromium; build/preview is the tested frontend route because conventional HMR previously met a filesystem permission limitation.

## 14. Deliverables and organization
`datasets/original/` holds the physically relocated original files; `datasets/final/` holds immutable selected data. Actual inspection, preparation, feature extraction, validation and generator implementations are under `scripts/`. `demo_website/` holds the working React, FastAPI, tracker and tests. `handoff/zainab/` remains independently transferable. Historical code/reports and full synthetic run provenance are immutable archives. The full reversible checkpoint and file classifications are recorded under `archive/checkpoints/` and `docs/cleanup/`. No permanent compatibility tree remains.

## 15. Limitations and future improvements
Limited participant groups, task reuse, uncertain DUX identities and scripted policies constrain generalization. Synthetic held-out recognition cannot establish human difficulty detection. Hidden time is constant; native control actions and task-specific missingness create shortcuts. Future work should collect a consented human pilot, verify event semantics/accessibility, obtain independent post-task ratings and use grouped and task-held-out evaluation. Zainab should keep the test split locked, fit preprocessing within training, and report uncertainty and rare-class metrics.

## 16. Reproducibility and evidence
Use `python handoff/zainab/scripts/load_datasets.py` to load explicit predictors and groups, and `python scripts/validation/validate_project.py` to verify hashes and datasets. The standalone handoff validator uses no raw workbooks, website or unrelated directory. Detailed preprocessing and optional generation commands are in chapters 04 and 06. Organization does not regenerate public features, synthetic research data or labels. SHA-256 inventories record before/after copies; retained original paths are verified in place. Source reports and machine outputs support observed quantities; simulation settings and future evaluation choices are explicitly assumptions/recommendations.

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
