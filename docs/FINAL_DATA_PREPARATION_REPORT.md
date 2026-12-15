# FrictionMap master project report

Habiba's original data preparation report is preserved in Sections 1–16 and the subsequent organization and cleanup notes. Zainab's later work and the current project status are recorded after those notes. The original preparation-phase scope and historical references describe the work and workspace at that time; the Step 6 section records the state of the GitHub clone.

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

## Step 6 — Repository Setup, Environment Configuration and System Verification

This step was completed by Zainab after Habiba's dataset preparation and experimental website work. Its purpose was to establish the development environment, verify the prepared handoff and confirm that the existing collection system operated locally. The results below describe setup and software verification; they are not model-training results.

### GitHub setup

The private repository is `habiba-imran/FrictionMap`, and the working branch is `feature/ml-training`. The completed setup was committed and pushed to GitHub. At the end of Step 6, the working tree was clean and the branch was synchronized with its remote-tracking branch. These statements describe the checkpoint before subsequent documentation changes.

### Python environment

The project was configured on Windows using VS Code, PowerShell and Python 3.11, with a project-local virtual environment. The research and machine-learning dependencies were installed from the project requirements, and the FastAPI backend requirements were installed for the experimental website.

### Prepared datasets and handoff

The prepared Eyenalyzer split contains 429 training and 104 test tasks, with no participant overlap. DUX contains 36 session rows, 3,695 element rows and 1,163 transition rows. The synthetic dataset contains 500 attempts and 19 engineered features, subject to the applicability and missingness described in Section 9. The standalone handoff integrity validation passed. Original raw public-data files were not distributed in this Git clone; the prepared files are available. This checkout distinction qualifies the historical statements above about the earlier local workspace's original files.

### Existing website and SDK

The existing experimental system comprises a React/Vite frontend, a FastAPI backend, a SQLite database and a JavaScript interaction-tracking SDK. A manual experimental session was completed successfully. Local SQLite persistence recorded the following test activity:

| Record | Local count |
| --- | ---: |
| Participants | 1 |
| Task attempts | 2 |
| Interaction events | 93 |
| Submissions | 5 |
| Validation occurrences | 2 |
| Ratings | 2 |

These are local software-test records, not research training observations.

### Problems and solutions

| Problem | Resolution |
| --- | --- |
| Missing scikit-learn dependency | Installed the required research and ML dependencies in the project environment. |
| npm `Invalid Version` lockfile problem | Corrected the lockfile and verified a clean dependency installation. |
| Vite security advisory | Updated Vite to 6.4.6 and checked the resulting dependency audit. |
| Missing test-results directory | Ensured the directory existed before writing test outputs. |
| Incorrect Playwright Python path | Corrected the Python executable path used for browser testing. |
| Port 8000 conflicts | Cleared the port conflict before starting the backend. |
| Missing Chromium installation | Installed the Playwright Chromium browser needed for browser tests. |

### Final testing

| Check | Step 6 result |
| --- | --- |
| `npm ci` | Passed |
| `npm audit` | Zero vulnerabilities |
| Frontend production build | Passed |
| Backend tests | 29 passed |
| Playwright tests | 10 passed |
| Git commit and push | Verified |

The backend tests emitted a non-blocking TestClient dependency deprecation warning. The counts above are the completed Step 6 verification results, not new experiments performed for this report update.

## Project progress and future scope

Habiba completed Steps 1–5, covering the research, dataset preparation, feature engineering and experimental website described above. Zainab completed Step 6 and reviewed Step 7. Step 8 implemented the regression data-loading pipeline. Step 9 completed initial candidate training and grouped cross-validation. Step 10 analyzed those training-side predictions. Step 11 selected, refitted and evaluated an experimental research model. Step 12 implemented the approved offline display interpretation. Step 13A and Step 13B's current technical project scope are complete. Step 14 implemented the provisional offline interaction-pattern detector; Step 15 implemented offline evidence-based investigation recommendations. Step 16 is technically complete for the constrained local prototype. Independent human collection and external website validation were not conducted and remain future research. Step 17 established the developer portal, browser SDK and analytics dashboard. Step 18 integrated a separate fictional client website; the local technical scope is complete subject to manual acceptance and Git closure. Deployment, hosted verification and final academic submission remain future work.

The selected direction for subsequent ML work is regression only: Linear Regression, Random Forest Regressor and Gradient Boosting Regressor, with a numerical difficulty score and a derived difficulty level. The original proposal specified binary classification. Zainab subsequently confirmed that the supervisor directed the team to use its best research findings and did not require separate approval. Zainab approved the project-defined display thresholds for the experimental prototype in Step 12; they are not established psychological thresholds. DUX has no verified difficulty target, and synthetic assigned conditions are not human difficulty ratings. Step 11 selected an experimental Linear Regression pipeline; it has not been deployed or validated on the FrictionMap website.

For Step 7 and each subsequent step, update this same master Markdown report with the implementation, methodology, test evidence and results in the appropriate section; update the progress summary; and regenerate the same master PDF. Preserve earlier sections and avoid duplicate or separate step reports. The handoff documentation is a preparation-phase transfer snapshot, while this file is the continuing project report.

## Step 7 — Regression Experiment Design and Methodology

### Scope and project context

Step 7 specifies an experiment; it does not train, tune, evaluate, select or save a model. The proposed regression-only revision replaces the original binary-classification direction for this experiment. The original preparation documents and loader retain their historical binary-label definitions. After the initial Step 7 draft, Zainab confirmed that the supervisor directed the team to use its best research findings and that no separate approval was required; this clarification supersedes earlier approval-pending statements.

The existing React experimental website sends interaction events through the JavaScript SDK to FastAPI and SQLite. Backend and research code extract behavioral features for export and analysis. A difficulty regressor, inference integration, developer dashboard and recommendations are planned, not implemented. Detecting potentially problematic interactions will require separate event-level analysis: a regressor using three task-level totals cannot identify the exact responsible interface element or establish causation.

The documentation review covered the available checkout, including the master report, preparation chapters, feature dictionary, handoff, cleanup evidence, code and the existing master PDF. The historical `archive/` and original proposal are not in this clone, so their contents and any diagrams could not be inspected. Earlier workspace-specific claims about those files remain historical. Zainab authorized proceeding with the material available in this checkout. The master PDF was previously generated from this Markdown using a temporary local renderer; no durable repository PDF-generation procedure was found.

### Objective, target and predictors

The supervised objective is to estimate the numerical representation of a person's reported website-task difficulty from three task-level interaction measurements. The response is the original seven-category ordered human rating encoded as integers, not a directly observed continuous quantity. Regression produces a real-valued estimate: for example, 5.6 is a model estimate on the chosen numeric encoding, not a human response or a probability. The ordering is supported, but equal spacing between verbal categories is an assumption; MAE and RMSE consequently depend on that assumption and do not establish a psychological measurement scale.

| Original verbal rating | Encoded value |
| --- | ---: |
| very easy | 1 |
| easy | 2 |
| rather easy | 3 |
| indecisive | 4 |
| rather difficult | 5 |
| difficult | 6 |
| very difficult | 7 |

The prepared inputs are `datasets/final/eyenalyzer/eyenalyzer_train.csv` and the locked `eyenalyzer_test.csv`. The row-aligned `eyenalyzer_split_metadata.csv` supplies `difficulty_raw`, `difficulty_ordinal_7`, `participant_id`, `task_attempt_id` and the one-based `split_data_row`. The target is `difficulty_ordinal_7`, ordered by `split_data_row` within each split; the existing `load_eyenalyzer` return value `y` is instead `difficulty_binary` and must not be mistaken for the regression target. The full `all_task_features.csv` supports a read-only reconciliation by `task_attempt_id`. Identical prepared files are also available in the standalone handoff. No CSV needs to be rewritten to load the ordinal target.

| Predictor | Meaning and unit | Training observations: minimum to maximum |
| --- | --- | --- |
| `duration_ms` | Recorded task duration, milliseconds | 8,655–339,335 |
| `click_count` | Recorded click count, events | 4–108 |
| `keypress_count` | Recorded keypress count, events | 0–198 |

The ranges describe this training partition only; they are not universal validity limits. Valid zero keypresses and legitimate extremes are retained. Operational inputs should be finite numerical values with positive duration and nonnegative counts, and deviations from observed training ranges should be flagged for review rather than silently clipped.

### Read-only data integrity checks

The available prepared files were checked without fitting a model. The three inputs are integer-valued and contain no missing cells in either split. The metadata has 429 training rows from 33 participants and 104 test rows from eight participants, with no participant overlap. For both splits, row numbers are consecutive; identifiers, original ratings, ordinal labels, all three predictors and existing binary labels reconcile with the corresponding records in `all_task_features.csv`. The seven-category encoding above agrees with every prepared metadata row. All 34 distributed prepared-data files listed in the source manifest matched their SHA-256 hashes. The standalone handoff validator also passed from a temporary transferred copy with PYTHONPATH cleared, checking its 17 manifest files and independently replaying the synthetic features. These checks establish consistency among the distributed files, not independent comparison with the unavailable original workbooks. Test data were inspected for integrity only, not used for design or model selection.

Training target counts for values 1–7 are 87, 170, 88, 52, 25, 5 and 2 respectively. The rare high categories limit evaluation and uncertainty estimates. The frozen 429/104 split and participant memberships remain unchanged.

### Candidate models and reference baseline

The three candidate families use the same approved X and y; only the training partition and participant-grouped folds may be used for design selection.

| Method | Purpose and proposed configuration | Strengths and limitations |
| --- | --- | --- |
| Linear Regression | Ordinary least squares with intercept; standardized inputs inside a pipeline. | Interpretable baseline with coefficients in scaled units; assumes an additive linear relationship and may extrapolate outside 1–7. |
| Random Forest Regressor | Average randomized decision trees. Proposed grid: `n_estimators` 200 or 500; `max_depth` 3, 6 or none; `min_samples_leaf` 1, 3 or 5; `max_features` 1.0 or 0.67. | Captures nonlinearities and interactions; depth and leaf sizes constrain variance. Ensembles can overfit and provide no causal explanation. |
| Gradient Boosting Regressor | Sequential trees correcting residual errors. Proposed grid: `n_estimators` 100 or 200; `learning_rate` 0.03 or 0.1; `max_depth` 1 or 2; `min_samples_leaf` 3 or 5; `subsample` 0.8 or 1.0. | Models nonlinear relationships; shrinkage, shallow trees and larger leaves constrain complexity. Results can be sensitive to settings and scarce ratings. |
| Dummy Regressor | Training-fold median prediction, evaluated under the same grouped splits. | A reference for MAE, not a fourth deployment candidate. A separate mean baseline can aid interpretation of R². |

Use `random_state=42` for stochastic estimators, fixed package versions and a recorded environment. Search spaces are candidate settings to be tested later, not tuned results. On the limited data, treat the grids and any later changes as preregistered choices, record the number of fits and avoid enlarging the search in response to test-set performance.

### Preprocessing and leakage controls

The feature matrix contains only `duration_ms`, `click_count` and `keypress_count`, in that order. Participant IDs are used only for grouping; task IDs, metadata, ratings and binary labels are excluded from X. Validate schema, units, finiteness and missingness explicitly. Because no approved predictors are missing in the prepared snapshot, the initial policy is to fail with a clear validation error on missing or non-finite input, not silently replace it. A future imputation policy, if justified, must be documented and learned only within each training fold; distinguish invalid capture from genuinely missing measurements.

Use scikit-learn pipelines so transformations are fitted on each fold's training rows only. Standardization is proposed for Linear Regression to improve numerical conditioning, although ordinary least squares does not require scaling. Tree ensembles do not generally require feature scaling and should use passthrough preprocessing. Inference must apply the saved pipeline and the same column order, validation, units and fitted transformations. Neither scaling, imputation nor feature selection may be fitted using validation or locked test rows.

### Participant-grouped validation and tuning

Use five-fold `GroupKFold(n_splits=5, shuffle=False)` on the 429 training rows, grouped by `participant_id`; keep the aligned X, y and groups in the same row order. The read-only split check found validation sizes of 91, 91, 91, 78 and 78 rows, corresponding to 7, 7, 7, 6 and 6 participants. No participant appears on both sides of any fold. Category 7 is absent from validation folds 1, 3 and 4; category 6 is absent from fold 2. All validation folds contain multiple target values. GroupKFold does not guarantee equal rating distributions, and the two training observations in category 7 cannot populate five validation folds.

For future tuning, use nested participant-grouped validation: within each outer training partition, run a four-fold GroupKFold grid search on that partition alone, with negative MAE as the optimization scorer; fit every pipeline separately inside each inner training fold. Assess the inner-selected configuration on the untouched outer validation fold. Record the group assignments, category counts, fold sizes, search grids, versions and random states. Generate one outer out-of-fold prediction per training row. Compare candidate families using pooled out-of-fold MAE, with fold-level MAE and RMSE, participant-level errors and variability as supporting evidence. Nested estimates describe each family and its search; choosing a family using those same estimates can still introduce selection optimism. The locked test remains the final independent assessment.

After the family is selected from training-side evidence, perform its documented five-fold grouped search on the full training partition to choose final hyperparameters, then refit its complete pipeline on all 429 training rows. Do not use the locked 104 rows for fold design, feature choices, thresholds or hyperparameters. Evaluate that chosen pipeline once on the locked test set. If R² is undefined because a validation target is constant or has fewer than two observations, report it as undefined and retain MAE and RMSE; do not silently replace it with a finite number. The scikit-learn default can replace non-finite R² values, so diagnostic calculation should explicitly disable that replacement and record non-finite cases.

### Metrics and selection

MAE is the primary comparison metric: the average absolute difference between observed and predicted encoded ratings, in rating points. RMSE gives larger errors more weight. R² compares squared error with a mean-prediction reference and can be negative; it is not a percentage of correct predictions. Report fold-level values and their spread, pooled out-of-fold MAE and RMSE, and clearly distinguish pooled metrics from unweighted fold means. Include the percentage of estimates within one rating point, actual-versus-predicted and residual plots, error by observed low/middle/high rating group, and participant-level error variation where sample sizes permit. Preserve denominators and flag small groups. Because participants, not tasks, are independent units, describe uncertainty using participant-aware methods rather than treating 429 rows as independent people.

Select using grouped training-side MAE first, then review RMSE, fold stability, participant variation and the median Dummy baseline. Compare training and validation errors for overfitting. Prefer the simpler model when observed differences are small relative to fold and participant variability; document the comparison and judgment before examining the test set. No fixed meaningful-improvement margin has been approved. If every candidate performs poorly against the baseline, report that result rather than claiming success; do not repeatedly inspect the test set to rescue the result.

### Proposed difficulty-level display

The following display thresholds are a proposal for project review, not established psychological or clinical boundaries and not an established classification system.

| Unrounded score after display clipping | Proposed level |
| --- | --- |
| 1.0 to below 3.5 | Low |
| 3.5 to below 4.5 | Moderate |
| 4.5 to 7.0 | High |

The boundaries place encoded categories 1–3 in Low, 4 in Moderate and 5–7 in High. Exactly 3.5 is Moderate and exactly 4.5 is High. Preserve raw, unclipped predictions for the prespecified primary evaluation and diagnostic plots. For the proposed display only, clip values below 1 or above 7 to that range and determine the level from the unrounded clipped value. Show a rounded score with enough precision, or a boundary-aware notation such as `<3.50`, to avoid displaying a score that appears inconsistent with its level. Near-boundary outputs should be described as borderline, and any uncertainty interval must come from a separately justified, validated method; do not invent a probability or confidence. At Step 7 these rules remained proposed for review; Zainab subsequently approved their use for the experimental prototype in Step 12.

### Dataset limitations and future validation

Eyenalyzer supplies human-reported ordinal task difficulty and only the three baseline predictors. Repeated tasks and 41 participants constrain generalization, and participant-held-out validation alone does not establish performance on new tasks or websites. DUX contains real behavioral records but no verified difficulty target; it is reserved for behavioral analysis, not supervised difficulty regression. The 500 synthetic attempts and 19 engineered features have no genuine human difficulty ratings. Their routine and review-pressure conditions are assigned simulation settings, not numerical human difficulty. Artificial labels inferred from these features cannot establish perceived difficulty.

The custom website's optional human survey uses a 1–5 scale, unlike Eyenalyzer's seven-category scale. Do not pool or convert targets without an independently justified, approved methodology. A separate consented human-rated study on the experimental website, with sound grouping and attention to task and capture differences, is needed before claiming transfer to that environment. These requirements do not imply such a study has been completed.

### Reproducibility and next step

The Step 7 environment reported Python 3.11, scikit-learn 1.9.1, pandas 3.0.1 and NumPy 2.3.5; the root requirements file did not yet declare scikit-learn. Before future training, record and pin the verified environment and dependency versions without changing frozen data. Log input hashes, schema and target mapping, code revision, group assignments, seeds, grids, per-fold and aggregate metrics, exclusions, warnings and approval status. Store later results separately from prepared datasets; save a selected fitted pipeline and its feature schema only after the planned training and evaluation steps. Future regression code can be placed in a focused `ml_training/` area with separate responsibilities for loading/validation, experiments, evaluation and artifacts; no directories or placeholder results are needed during design.

Step 8 was expected to prepare and review the regression loading and validation workflow according to the agreed methodology. At the time of the initial Step 7 draft, approval of the regression revision and review of the display thresholds and selection conventions were recorded as pending; the later supervisor-direction clarification is recorded above. No model was fitted, tuned, evaluated or saved in Step 7.

## Step 8 — Regression Data Preparation and Loading Pipeline

### Objective and scope

Step 8 implements and tests a reusable, leakage-conscious loader for the existing Eyenalyzer regression experiment. It does not rebuild or edit prepared data, fit a scaler or imputer, train a model, tune hyperparameters, or calculate predictive performance. The original frozen test partition remains reserved for later final evaluation. Research sources remain separate: DUX has no verified difficulty target, and synthetic conditions are not human ratings.

### Data, identities and target boundary

The loader reads the existing `datasets/final/eyenalyzer/eyenalyzer_train.csv`, `eyenalyzer_test.csv`, `eyenalyzer_split_metadata.csv` and `all_task_features.csv`. It returns 429 training rows for 33 participants and 104 locked test-feature rows for eight different participants. Training X contains exactly `duration_ms`, `click_count` and `keypress_count`, in that order and in their original units. Training y is `difficulty_ordinal_7`, the documented numerical encoding of the original seven ordered human ratings. The existing `difficulty_binary` column is never returned as the regression target or included in X. The previous handoff binary loader remains unchanged.

The split metadata is checked in its documented one-based `split_data_row` order; invalid order is rejected rather than silently sorted. Each metadata identity must be unique, its `task_attempt_id` must match its participant/task fields, and its participant, task, attempt and predictors must reconcile with the full task-feature row bearing that ID. Training ordinal values are checked against the original verbal rating and the full task-feature record. Missing, invalid or mismatched data raise `DataValidationError`; no observations are repaired, relabeled or discarded. The original public workbooks are absent in this clone, so reconciliation verifies the distributed prepared records rather than independently rereading the raw source.

The ordinary API returns training labels but only test features, groups and attempt IDs. Test-target values are not used in validation, model preparation or returned objects. CSV row parsing may transiently read a complete line before the held-out rating fields are discarded; this boundary is methodological and an API design, not cryptographic access control. The full metadata and test CSVs remain accessible as project files. A future evaluation-only target interface has not been implemented and must be designed separately when final evaluation is authorized.

### Implementation and grouped folds

The regression-specific implementation is `scripts/regression_data.py`. Its `load_regression_data(project_root=...)` returns a `RegressionData` object: `train.X`, `train.y`, `train.groups` and `train.attempt_ids`, plus target-free `test.X`, `test.groups` and `test.attempt_ids`. The configurable root defaults to the repository location. `make_grouped_folds(data)` returns five `GroupedFold` objects containing zero-based indices into the training object. `verify_prepared_hashes()` checks the distributed prepared-file manifest. Feature schema, numeric and finite values, positive duration, nonnegative integer event counts, missingness, target mapping, row counts, source hashes and participant/attempt separation are checked explicitly.

The approved `GroupKFold(n_splits=5, shuffle=False)` produces training/validation sizes 338/91, 338/91, 338/91, 351/78 and 351/78. It checks participant separation, excludes all locked test attempts and verifies that every training observation appears in exactly one validation partition. The training data contain only two examples rated 7, limiting evaluation of the hardest tasks; several validation folds lack a high rating. No learned preprocessing is performed. Any future scaling or imputation belongs within training-side model pipelines.

### Verification and compatibility

The read-only command `.\.venv\Scripts\python.exe -B -m scripts.regression_data` passed with exit code 0. It reported training shape `(429, 3)`, locked test-feature shape `(104, 3)`, 33/8 participant groups, the three approved predictors, the ordinal target name, 34 matching prepared-data hashes, five folds and zero participant overlap in each fold. It does not print participant identifiers or test-outcome distributions.

The command `.\.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider tests/test_regression_data.py` passed with exit code 0: **26 tests passed**, including temporary-copy negative cases for missing targets or features, duplicate or misaligned IDs and metadata, invalid ratings, participant overlap, invalid or infinite inputs, negative counts and changed hashes. Tests also checked the legacy binary training loader, target-free test interface, reproducible folds and full training validation coverage. No warnings were reported by that test run.

The existing project and standalone handoff validators both passed on an isolated temporary project copy, checking 34 and 17 hashes respectively and independently replaying synthetic features without changing the original validation reports. The first isolated project-validator attempt failed only because two README-linked files were omitted from the temporary copy; after including them, the complete check passed with no broken links. No website, SDK or backend code was changed, so frontend/browser integration tests were not rerun for this data-only change.

The implemented files are `scripts/regression_data.py` and `tests/test_regression_data.py`; root `requirements.txt` now declares the installed scikit-learn and pytest versions for reproducibility. This master Markdown and its existing PDF were updated. All distributed prepared datasets retained their original manifest hashes. At the end of Step 8, Step 9 training was still upcoming and no model artifacts had been created.

## Step 9 — Regression Model Training and Grouped Cross-Validation

### Objective and training inputs

Step 9 executed an initial, fixed-configuration regression experiment on the 429 Eyenalyzer training tasks. The target is `difficulty_ordinal_7`, the ordered human-reported difficulty category encoded from 1 to 7. X contains exactly `duration_ms`, `click_count` and `keypress_count` in that order. Participant IDs and task attempt IDs remain separate for grouping and alignment. The original 104-row participant-held-out test partition was not used to fit, tune, predict, score, rank or select any model.

The existing Step 8 loader in `scripts/regression_data.py` gained a backward-compatible `training_only=True` option. It returns the validated training data and held-out identity metadata for separation checks, without returning or evaluating test features or targets. The standalone Step 8 preflight, run before this training experiment, did read test features solely for its existing split-integrity checks; no test outcomes or model performance were calculated. During training, the frozen test CSV was read as bytes only for its manifest hash; shared CSV parsing can transiently read complete lines before held-out feature and target fields are discarded. This is an API and methodology boundary, not a security mechanism.

### Fixed candidates and preprocessing

`scripts/regression_training.py` implements four pipelines with the same five participant-grouped folds and predictors. These are initial configurations, not tuned or selected models. The Dummy Regressor is a median-prediction reference, as specified in Step 7. Linear Regression uses ordinary least squares with an intercept and a `StandardScaler` fitted inside each fold to improve numerical conditioning; scaling is not a requirement of ordinary least squares. Random Forest uses 200 trees, maximum depth 6, minimum split 2, minimum leaf 3 and `max_features=1.0`. Gradient Boosting uses 100 trees, learning rate 0.03, maximum depth 2, minimum leaf 3 and subsample 1.0. Both stochastic estimators use `random_state=42`; Random Forest uses one worker for repeatable, laptop-friendly execution. Neither tree pipeline scales inputs.

Each fold uses a fresh pipeline fitted only on that fold's training rows. Its validation predictions are raw, unrounded and unclipped. Exactly one out-of-fold prediction is assigned to each training row for each estimator. Training-fold metrics are recorded separately as an overfitting diagnostic and are not presented as unseen-data performance. Each candidate was also fitted on all 429 training rows for an in-sample prediction smoke test; those fits were not saved, selected as final or evaluated on the test set. A fitted Linear Regression pipeline exposes its scaled-input coefficients via `named_steps['model'].coef_`; because Step 9 retains no fitted model, interpretation would require a future documented refit. No hyperparameter search or deployment was performed.

### Aggregate training-side results

The following are actual five-fold grouped cross-validation results. MAE and RMSE are in encoded rating points. Mean CV values are unweighted means of the five fold metrics; pooled OOF values are computed across all 429 held-out-fold predictions. The two summaries need not be equal because fold sizes differ. R² may be negative; the median Dummy baseline is not the mean-based R² reference.

| Model | Mean CV MAE | Mean CV RMSE | Mean CV R² | Pooled OOF MAE | Pooled OOF RMSE | Pooled OOF R² |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Dummy Regressor | 0.898168 | 1.312986 | -0.174441 | 0.895105 | 1.311594 | -0.161834 |
| Linear Regression | 0.822924 | 1.058161 | 0.234595 | 0.818839 | 1.061494 | 0.239009 |
| Random Forest Regressor | 0.869316 | 1.100678 | 0.171911 | 0.865893 | 1.105690 | 0.174320 |
| Gradient Boosting Regressor | 0.841070 | 1.062788 | 0.229191 | 0.837927 | 1.065935 | 0.232627 |

The corresponding population standard deviations of fold MAE, RMSE and R² are respectively: Dummy 0.048631, 0.084871 and 0.071229; Linear 0.076263, 0.113504 and 0.118530; Random Forest 0.087893, 0.125158 and 0.134230; Gradient Boosting 0.073426, 0.104580 and 0.100197. No final winner is declared here. These results are preliminary and do not establish performance on an unseen website or the locked test set.

### Fold-wise validation results

Each row below is based on its participant-held-out fold. Folds 1–3 have 338 training and 91 validation rows; folds 4–5 have 351 training and 78 validation rows. Validation groups contain seven, seven, seven, six and six participants respectively, with zero overlap in every fold.

| Model | Fold | Validation MAE | Validation RMSE | Validation R² |
| --- | ---: | ---: | ---: | ---: |
| Dummy | 1 | 0.824176 | 1.181357 | -0.262232 |
| Dummy | 2 | 0.901099 | 1.374813 | -0.127016 |
| Dummy | 3 | 0.868132 | 1.244769 | -0.150762 |
| Dummy | 4 | 0.961538 | 1.400549 | -0.251862 |
| Dummy | 5 | 0.935897 | 1.363442 | -0.080332 |
| Linear | 1 | 0.797865 | 1.004364 | 0.087654 |
| Linear | 2 | 0.808928 | 1.178319 | 0.172117 |
| Linear | 3 | 0.727167 | 0.899202 | 0.399487 |
| Linear | 4 | 0.819622 | 1.010841 | 0.347883 |
| Linear | 5 | 0.961040 | 1.198076 | 0.165833 |
| Random Forest | 1 | 0.847808 | 1.038190 | 0.025165 |
| Random Forest | 2 | 0.888100 | 1.257629 | 0.056921 |
| Random Forest | 3 | 0.759084 | 0.932748 | 0.353845 |
| Random Forest | 4 | 0.827612 | 1.040240 | 0.309400 |
| Random Forest | 5 | 1.023978 | 1.234583 | 0.114222 |
| Gradient Boosting | 1 | 0.804954 | 0.990015 | 0.113537 |
| Gradient Boosting | 2 | 0.842492 | 1.183532 | 0.164776 |
| Gradient Boosting | 3 | 0.772043 | 0.948999 | 0.331134 |
| Gradient Boosting | 4 | 0.804877 | 0.996461 | 0.366305 |
| Gradient Boosting | 5 | 0.980984 | 1.194936 | 0.170201 |

For an illustrative training-side held-out-fold sample, three actual Linear Regression predictions were 3.591054, 2.950083 and 3.267097 for observed ratings 5, 4 and 5 respectively. Their absolute errors were 1.408946, 1.049917 and 1.732903. These are not final test predictions. The training set has only two rating-7 observations, and some folds lack rating 6 or 7; overall MAE can conceal weak performance on rare difficult tasks. Treating ordinal categories as equally spaced is an interpretive assumption, not a verified continuous psychological scale.

### Artifacts, verification and reproducibility

The final run is `results/regression_step9/initial_v3/`. Its `configuration.json` records fixed settings, seed, package versions, input and source hashes and the Git revision before execution; `fold_metrics.csv` records fold counts, distributions and training/validation metrics; `summary.json` records fold means, population standard deviations, pooled metrics and in-sample smoke-test ranges; and `status.json` records completion and the absence of saved model artifacts or test evaluation. These aggregate files contain no participant IDs. `oof_predictions.csv` contains individual training-side results linked by anonymous training-row number and is Git-ignored; keep it local or private. The reproducibility run is under the Git-ignored `scratch/regression_step9_repro_v3/`.

The command `.\.venv\Scripts\python.exe -B -m scripts.regression_training run --output results/regression_step9/initial_v3` completed successfully. Artifact verification with the `verify` subcommand passed for four models, 20 fold rows and 1,716 OOF rows. The `compare` subcommand compared a second run with tolerance `1e-10`; the maximum absolute difference over all 1,716 OOF predictions was 0.0, with matching fold metrics and full-training prediction ranges. The combined Step 8 and Step 9 test command `.\.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider tests/test_regression_data.py tests/test_regression_training.py` passed 42 tests without warnings. All 34 distributed prepared-data hashes matched before and after training. Existing binary loading remains covered by the Step 8 tests.

During implementation an artificial non-finite-prediction test initially failed because its mock estimator did not mark itself as fitted; the fixture was corrected and the complete suite passed. Earlier provisional experiment runs were preserved under Git-ignored `scratch/` while source-hash recording and comparison handling were improved; none was overwritten. No prepared data, SDK, backend or website code was modified. The temporary PDF renderer was reused for this report; a durable repository export workflow remains future work.

Step 10 should examine these training-side outputs, fold variability and participant-aware errors in detail. Final model selection, final test evaluation, artifact management, dashboard integration and difficulty-level presentation remain later steps.

## Step 10 — Detailed Model Evaluation and Comparison

### Evaluation objective and provenance

Step 10 analyzed the fixed Step 9 models without fitting or tuning any research model. The original `results/regression_step9/initial_v3/` configuration, source and input hashes, fold metrics, summary and locally retained out-of-fold (OOF) predictions were checked against the Step 8 training-only loader. The verification reconstructed the participant-grouped folds, matched every target and fold assignment by validated training row, checked the 20 fold records and all 1,716 finite predictions, and recalculated saved metrics. Each of the four models has 429 predictions generated when the corresponding participant was held out. The Step 9 repeat experiment also matched all predictions to tolerance 10⁻¹⁰. The 104-row test partition was not used for prediction, scoring or model comparison. As documented in Step 9, the loader uses held-out identities and hashes only for integrity and separation checks; shared CSV parsing may transiently read fields before discarding them.

The fixed candidates remain the median Dummy Regressor, Linear Regression with fold-fitted scaling, 200-tree Random Forest and 100-stage Gradient Boosting. No model or hyperparameter was changed. `scripts/regression_evaluation.py` is an analysis-only command. Its results are in `results/regression_step10/initial_v3/`; participant-linked details remain local and Git-ignored. The reproducibility configuration records input hashes, software versions, code hash, seed and bootstrap method.

### Overall and fold-level comparison

The table reports unweighted means over five folds and pooled OOF metrics across tasks. MAE and RMSE are expressed in ordinal rating points; the standard deviation is the population standard deviation across folds. Mean fold and pooled measures differ because folds have different sizes and the metrics aggregate differently. The absolute and percentage improvements below use pooled OOF MAE relative to Dummy.

| Model | Fold MAE | MAE SD | Fold RMSE | Fold R² | OOF MAE | OOF RMSE | OOF R² | MAE gain |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Dummy | 0.898 | 0.049 | 1.313 | -0.174 | 0.895 | 1.312 | -0.162 | Reference |
| Linear | 0.823 | 0.076 | 1.058 | 0.235 | 0.819 | 1.061 | 0.239 | 0.076 (8.5%) |
| Random Forest | 0.869 | 0.088 | 1.101 | 0.172 | 0.866 | 1.106 | 0.174 | 0.029 (3.3%) |
| Gradient Boosting | 0.841 | 0.073 | 1.063 | 0.229 | 0.838 | 1.066 | 0.233 | 0.057 (6.4%) |

Linear has the lowest observed mean-fold and pooled MAE, but this is not a final model decision. Its mean-fold advantage over Gradient Boosting is 0.018 rating points. Linear has lower validation MAE in folds 1, 2, 3 and 5; Gradient Boosting is lower in fold 4. All three candidates have greater validation MAE than Dummy in fold 5. Linear and Gradient Boosting predictions are strongly correlated on matched OOF observations (Pearson 0.919; Spearman 0.926), though individual absolute errors differ by as much as 1.212 points. The full per-fold MAE, RMSE, R² and training scores are retained in `fold_comparison.csv`.

![Figure 10.1. Mean participant-grouped validation MAE for the four fixed models; lower is better.](../results/regression_step10/initial_v3/figures/01_model_comparison.png)

### Participant-level variation and paired uncertainty

Each of the 33 training participants contributes 13 observations. Thus pooled task-weighted MAE and equally weighted participant MAE coincide in this dataset, although they are different estimands in general. Participant MAE varies considerably: Linear has median 0.777 and range 0.378–1.425; Gradient Boosting has median 0.795 and range 0.426–1.397; Random Forest has median 0.822 and range 0.447–1.427. Linear and Gradient Boosting each beat Dummy for 21 of 33 participants; Random Forest does so for 20. Linear beats Gradient Boosting for 21 participants and Gradient Boosting is better for 12. The advantage is therefore not consistent for every participant.

Exploratory participant-level Spearman correlations between MAE and mean duration, mean clicks and mean keypresses are respectively 0.256, 0.203 and 0.099 for Linear, and 0.257, 0.243 and 0.014 for Gradient Boosting. Correlation with the participant's proportion of ratings 5–7 is 0.363 for Linear and 0.440 for Gradient Boosting. These are descriptive associations among only 33 people, not causal explanations or evidence that a feature should be changed.

A paired participant-cluster bootstrap resampled 33 participant IDs with replacement, carrying all tasks for each selected participant and preserving multiplicity. The same resamples were used for every model. It used 5,000 replicates, seed 42 and 95% percentile intervals for the equally weighted mean participant MAE difference. The sign is model A minus model B; negative favors A.

| Model A minus model B | Difference | 95% interval | Participants favoring A / B |
| --- | ---: | ---: | ---: |
| Linear − Gradient Boosting | -0.019 | -0.043 to 0.005 | 21 / 12 |
| Linear − Dummy | -0.076 | -0.179 to 0.025 | 21 / 12 |
| Gradient Boosting − Dummy | -0.057 | -0.156 to 0.041 | 21 / 12 |
| Random Forest − Dummy | -0.029 | -0.135 to 0.076 | 20 / 13 |

All intervals span zero, so these descriptive results do not establish reliable superiority. They are conditional on the existing OOF predictions and one grouped CV design; they do not capture the full uncertainty of retraining on new participants, alternative splits, other websites or population sampling. The small number of independent participants and reuse of training data across folds further limit inference. No causal or definitive significance claim is made.

![Figure 10.2. Paired participant-bootstrap intervals for MAE differences; negative values favor the first model.](../results/regression_step10/initial_v3/figures/07_paired_intervals.png)

### Difficulty rating and residual diagnostics

The following OOF MAEs are descriptive by observed human rating. Rating 6 has only five examples and rating 7 only two; their values are highly unstable and should not be treated as reliable estimates for very difficult tasks.

| Observed rating | Count | Dummy MAE | Linear MAE | Random Forest MAE | Gradient Boosting MAE |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 87 | 1.000 | 1.129 | 1.051 | 1.117 |
| 2 | 170 | 0.000 | 0.386 | 0.478 | 0.409 |
| 3 | 88 | 1.000 | 0.633 | 0.716 | 0.662 |
| 4 | 52 | 2.000 | 1.334 | 1.347 | 1.305 |
| 5 | 25 | 3.000 | 1.767 | 1.826 | 1.869 |
| 6 | 5 | 4.000 | 2.053 | 2.244 | 2.300 |
| 7 | 2 | 5.000 | 4.004 | 4.434 | 4.252 |

For the two rating-7 observations, mean predicted values are approximately 3.00, 2.57 and 2.75 for Linear, Random Forest and Gradient Boosting respectively. All three underpredict both observations, but two examples cannot establish population behavior. At rating 1 the three models overpredict on average. These findings suggest compression toward middle ratings within this sample.

![Figure 10.3. OOF MAE by observed rating. Rating 7 has only two observations.](../results/regression_step10/initial_v3/figures/06_rating_mae.png)

Residual is defined as observed minus predicted: positive indicates underprediction. Mean OOF residuals are 0.490 for Dummy, 0.007 for Linear, 0.004 for Random Forest and 0.006 for Gradient Boosting. Overall means near zero do not remove the strong rating-specific errors. The proportions within one rating point are 80.4%, 65.3%, 66.4% and 67.6%, respectively; these are tolerance diagnostics, not classification accuracy. Maximum absolute errors are 5.00, 4.95, 5.44 and 5.10 points. None of the recorded OOF predictions falls outside 1–7; predictions were not clipped. Residual-versus-feature Spearman correlations for the three candidates are small in this sample and cannot establish causation. Detailed values, ±0.5 and ±2 tolerances and nine figures are retained with the results.

### Training-versus-validation and research limitations

Mean training versus validation MAE is 0.895 versus 0.898 for Dummy, 0.807 versus 0.823 for Linear, 0.651 versus 0.869 for Random Forest, and 0.760 versus 0.841 for Gradient Boosting. The larger Random Forest gap merits investigation but does not by itself prove harmful overfitting. Training scores are not estimates of unseen-person performance. Five folds alone cannot establish stability.

These regression metrics treat adjacent categories of an ordinal human rating as equally spaced, an assumption rather than a measured continuous psychological scale. Predictions are approximate numerical estimates, not probabilities. Proposed Low/Moderate/High boundaries have not been optimized or validated here. Eyenalyzer cross-validation does not establish performance on the FrictionMap website. A consented human-rated target-website evaluation is planned for Step 13 if feasible; its 1–5 survey scale cannot simply be merged with the Eyenalyzer 1–7 scale without a justified and approved design.

### Verification, reproducibility and next steps

Two independent executions of the analysis with the same existing OOF inputs and seed produced matching output files. The combined regression data, training and evaluation tests passed 62 tests. The prepared-data manifest verified 34 files. No new research model was trained, no final model or deployable artifact was selected, and no backend or SDK integration occurred. The ordinary evaluation command requires the local ignored Step 9 OOF file; if absent, explicitly reproduce Step 9 in a new directory and compare it with the recorded aggregate artifacts before analysis. The existing master PDF is regenerated from this Markdown using `node scripts/render_master_report.cjs` and the installed Playwright/Chrome environment.

Step 11 may review the verified training-side comparisons, participant uncertainty, high-rating errors and complexity before choosing a candidate and considering the previously planned final held-out evaluation. Any tuning, final selection and deployment must follow the separately approved later workflow; Step 10 itself does not make that decision.

## Step 11 — Final Regression Model Selection, Held-Out Evaluation and Model Artifact

### Selection and approval

The objective was to select one experimental regression pipeline using only the previously recorded training-side evidence, refit it on the frozen training partition and perform the single approved participant-held-out evaluation. The three candidates and median Dummy baseline were compared in Steps 9–10. Linear Regression had the lowest mean grouped-CV MAE (0.823 rating points) and a relatively simple, interpretable structure. Gradient Boosting was close (0.841), and the participant-bootstrap interval for their difference crossed zero; the selection is a pragmatic research choice, not proof of superiority. Random Forest had a higher mean CV MAE (0.869) and a larger observed training–validation gap. The Dummy is a reference rather than a deployment candidate.

Zainab explicitly approved the Linear Regression configuration and one held-out evaluation. Before test outcomes were accessed for this evaluation, the approved configuration, rationale, dataset and source hashes, code revision, versions, baseline and test protocol were written to `results/regression_step11/initial_v1/selection_lock.json` and verified. Its SHA-256 is `2defd9ba7588194802856d61a29de9c092df33bed248e5f0a5b98033f20dd1ff`. This is an audit safeguard, not cryptographic access control. The code revision before the lock was `57b5550d5473c2797485cc931c837588d8b8ae53`; the lock also records hashes for the newly written, then-uncommitted workflow code.

### Frozen configuration and training

The approved feature order is `duration_ms`, `click_count`, `keypress_count`; the target is the original ordered human difficulty rating encoded as `difficulty_ordinal_7` on 1–7. The pipeline is `StandardScaler(copy=True, with_mean=True, with_std=True)` followed by `LinearRegression(copy_X=True, fit_intercept=True, n_jobs=None, positive=False, tol=1e-6)`. The separate reference is `DummyRegressor(strategy="median", constant=None, quantile=None)`. No hyperparameter search or predictor changes were performed.

The selected pipeline and Dummy were fitted on all 429 training tasks from 33 participants. The scaler was fitted only on training inputs. The complete Linear pipeline and Dummy were saved locally; the Linear model reloaded with identical predictions on eight training-side feature rows, maximum absolute difference 0.0 at tolerance 10⁻¹². This is a serialization check, not an estimate of generalization. The model is experimental and research-only.

### One held-out evaluation

The selection lock was verified before the held-out evaluation. A durable start marker was created before reading the held-out labels. The existing loader checked the frozen features and participant identities; the evaluation-only code reconciled each held-out target with the original rating, task identity and split-row metadata. It then evaluated only the frozen Linear pipeline and training-fitted median Dummy on 104 tasks from eight participants, with no train–test participant overlap. No model fitting or tuning occurred during evaluation. Errors below use raw, unclipped predictions; residual means observed minus predicted.

| Held-out metric | Linear Regression | Median Dummy |
| --- | ---: | ---: |
| MAE, rating points | 1.027 | 1.058 |
| RMSE, rating points | 1.289 | 1.448 |
| R² | 0.140 | -0.084 |
| Mean residual | -0.011 | 0.404 |
| Median absolute error | 0.967 | 1.000 |
| Within ±1 rating point | 51.9% | 78.8% |
| Maximum absolute error | 3.840 | 5.000 |
| Predictions outside 1–7 | 0 | 0 |

The within-one-point figure is a tolerance diagnostic, not classification accuracy. Linear's held-out MAE is modestly lower than the Dummy's, but its within-one-point fraction is lower. Linear's held-out MAE of 1.027 is higher than its training-side mean grouped-CV MAE of 0.823 and pooled OOF MAE of 0.819. These summaries use different participant sets and aggregation, so the difference does not establish a precise generalization gap. Only eight independent held-out participants are available. No arbitrary research-performance threshold was set; successful execution does not imply acceptable prediction quality for every use.

### Participant and rating-level limitations

Each held-out participant has 13 tasks. Linear's participant-level MAE has a mean of 1.027, median 0.994 and range 0.632–1.802; the Dummy range is 0.462–2.077. Participant-linked rows and individual errors remain local and Git-ignored. The following rating-specific results are descriptive, with particularly small counts at the high end.

| Observed rating | Test count | Linear MAE | Dummy MAE | Linear mean prediction |
| ---: | ---: | ---: | ---: | ---: |
| 1 | 34 | 1.202 | 1.000 | 2.202 |
| 2 | 29 | 0.383 | 0.000 | 2.366 |
| 3 | 19 | 0.639 | 1.000 | 2.590 |
| 4 | 14 | 1.388 | 2.000 | 2.621 |
| 5 | 4 | 2.030 | 3.000 | 2.970 |
| 6 | 3 | 3.821 | 4.000 | 2.179 |
| 7 | 1 | 3.664 | 5.000 | 3.336 |

The model substantially underpredicted all three rating-6 tasks and the one rating-7 task. These tiny groups cannot support reliable category-level performance claims, but the observed errors are concerning. Similar underprediction of the two training-side rating-7 OOF observations was already reported in Step 10. The human rating is ordinal, and regression assumes equal numeric spacing between categories; predicted values are approximate scores, not probabilities. Neither this Eyenalyzer result nor technical serialization establishes reliability on FrictionMap's own website. Its 1–5 survey scale differs from the 1–7 training target and requires a justified study design before any merging.

### Artifact, verification and remaining work

The locally saved `artifacts/regression_step11/initial_v1/linear_pipeline.joblib` has SHA-256 `37670ee93df16d25dc0e7ac786c4eee90d2ab2f280fc3c731937fe396035e15b`; its accompanying manifest records schema, versions, the selection-lock hash and intended research-only use. The Linear and Dummy serialized files are Git-ignored. Joblib/pickle deserialization can execute code: load only trusted local artifacts after checking the manifest and hash, in the recorded Python 3.11.0, scikit-learn 1.9.1, NumPy 2.3.5, pandas 3.0.1 and joblib 1.6.0 environment. The standalone inference utility validates exact feature names and order, numeric finiteness, positive duration and nonnegative integer counts; it preserves raw predictions.

The saved evaluation was audited without rerunning the held-out evaluation or rereading held-out source labels: frozen predictions reproduced with maximum absolute difference 8.88 × 10⁻¹⁶ at tolerance 10⁻¹². Forty-one new Step 11 software tests passed; the combined selected Step 8, Step 9, Step 10 and Step 11 suite passed 83 tests. The other prior Step 8 corruption tests were not rerun because their fixtures repeatedly copy real held-out metadata; the selected Step 8 checks include the loader, split, hashes and historical binary-loader compatibility. All 34 prepared-data manifest hashes matched after evaluation. No original data, frontend, SDK, backend or dashboard functionality changed.

At the close of Step 11, display interpretation remained future work; its subsequent implementation is described in Step 12 below. Separate consented human-rated validation is needed before claiming that this model predicts difficulty on the FrictionMap website. UI-element attribution and recommendations require separate behavioral analysis. No production readiness or website-specific reliability is claimed.

## Step 12 — Difficulty Score Interpretation and Level Mapping

Step 12 adds an offline interpretation layer for the saved experimental Step 11 Linear Regression pipeline. On 30 November 2026, Zainab explicitly approved the following project-defined display policy for the prototype. The boundaries are not empirically calibrated, scientifically validated, clinical or psychological thresholds. The prediction is an estimated numerical encoding of perceived difficulty, not an observed rating, probability or confidence value.

| Unrounded raw prediction | Difficulty level | Original integer rating categories |
|---|---|---|
| Below 3.5 | Low | 1–3 |
| 3.5 to below 4.5 | Moderate | 4 |
| 4.5 or above | High | 5–7 |

Exactly 3.5 is Moderate; exactly 4.5 is High. The level uses the unrounded raw prediction. For display only, finite predictions outside the 1–7 rating range are bounded to that range and explicitly flagged by `was_bounded`; the raw prediction remains unchanged. The default display has two decimal places. If rounding a value just below a threshold would falsely suggest that it had crossed the boundary, the display uses `<3.50` or `<4.50` and explains that the estimate is near the boundary. This notation is a text display field, not a modified model output. No confidence or uncertainty interval is fabricated.

The reusable `scripts/difficulty_interpretation.py` returns a JSON-serializable result with the full-precision `raw_prediction`, numerical `bounded_score`, textual `display_score`, `difficulty_level`, `was_bounded`, scale, thresholds, `policy_version` and an experimental-use note. The policy version is `frictionmap-difficulty-display-v1.0`. Booleans, strings, missing values, arrays, NaN and infinities are rejected by the pure interpretation function. Finite values outside the rating range remain valid and are flagged rather than silently changed.

The standalone `score` command uses no model. The `predict` command accepts duration in milliseconds, click count and keypress count, in the existing approved schema, then calls the existing Step 11 inference function. This reuses feature validation and trusted local artifact, manifest, version and selection-lock checks. The model must be available locally and is intentionally Git-ignored; the same environment versions are required. Lock verification hashes protected dataset files as bytes for integrity, including the held-out files, but the interpretation workflow does not parse held-out rows or outcomes, fit a model or calculate held-out metrics. The raw prediction and all saved Step 11 evaluation outputs remain unmodified.

| Demonstration | Raw prediction | Display | Level | Bounded |
|---|---:|---|---|---|
| Hypothetical boundary value | 3.4999999999999996 | `<3.50` | Low | No |
| Hypothetical exact boundary | 3.5 | 3.50 | Moderate | No |
| Hypothetical out-of-range value | 7.4 | 7.00 | High | Yes |
| Local model with 60,000 ms, 10 clicks and 4 keypresses | 2.3028038628840646 | 2.30 | Low | No |

The local model example verifies software compatibility only; it is not a new research performance result. The new `tests/test_difficulty_interpretation.py` suite passed 49 tests, including exact and adjacent thresholds, misleading rounding, invalid values, bounding, schema, deterministic behavior, frozen-model compatibility and manifest tampering. Thirty-nine relevant existing Step 11 tests passed; two tests that fit artificial models were deliberately excluded from this Step 12 run. All 34 prepared-data hashes verified. The selection lock verified at SHA-256 `2defd9ba7588194802856d61a29de9c092df33bed248e5f0a5b98033f20dd1ff`, and the existing model artifact matched its manifest. No model was retrained or tuned, no held-out evaluation was repeated, and application and SDK code were unchanged.

The model uses only duration, clicks and keypresses; it cannot identify the exact UI element causing difficulty. The original target is an ordered seven-category rating, so treating its intervals as equal is an approximation. Step 11 showed substantial underprediction of the sparsely represented highest ratings: a Low or Moderate estimate cannot rule out serious difficulty. No comparable human-rated study has validated the model on the FrictionMap website, whose existing survey uses a different 1–5 scale. Those scales must not be merged without a justified methodology. The interpretation is for research and demonstration, not production or diagnosis.

At the close of Step 12, Step 13 and later work remained future activities. Subsequent Step 13A software preparation is described below. Website model integration, element-level behavioral analysis, recommendations and genuine consented validation require their own implementation and evidence.

## Step 13 — Genuine Human Data Collection and External Website Validation

### Scope, approvals and current status

Zainab approved Step 13A software development and the proposed versioned seven-category question. This approval does not establish institutional permission or authorize recruitment. The researcher contact, retention period, withdrawal deadline, institutionally required wording and final consent text remain unresolved. The server therefore rejects pilot and main-study enrollment even if a local configuration claims approval. Only explicitly configured, visibly identified software QA or synthetic sessions are available. Genuine collection cannot start until the outstanding details and final consent text are reviewed and approved, institutional requirements are confirmed, and the research-enrollment gate is deliberately revised and tested. The planned pilot target is eight distinct consenting adults, two assigned tasks each; this target is not a recruitment count or a statistical-power guarantee.

The existing React/Vite participant website, scoped JavaScript tracker, FastAPI collector, SQLite persistence, two task families, A/B variants, four-block assignment, fictional values, task lifecycle and 19 feature calculations were retained. The default historical database was inspected read-only and contained one human-mode manual software-test session, two attempts, 93 events and two ratings; it does not establish a genuine participant. One attempt was complete and one incomplete. The canonical prepared human feature file remained empty; 500 synthetic attempts are simulated, not human study observations. An independently maintained coordinator registry is needed to establish genuine provenance and repeated-person grouping.

### Feature compatibility and instrument

| Model input | Eyenalyzer evidence | Website measurement and limitation |
|---|---|---|
| `duration_ms` | Source task time in milliseconds; exact start/end and hidden-time rules are not established in available source materials. | First eligible task interaction to terminal event, in milliseconds; elapsed time includes hidden intervals. Survey is excluded. Partially comparable; boundaries remain uncertain. |
| `click_count` | Source click count; exact target and activation rules are not established. | Primary click events on allowlisted task controls; decorative, label-duplicate and survey clicks are excluded. Keyboard-generated clicks depend on browser behavior. Partially comparable; scope remains uncertain. |
| `keypress_count` | Source key count; repeat, navigation and modifier rules are not established. | Allowlisted-control keydown events, including repeat and navigation keys, without recording key values. Survey is excluded. Partially comparable; original counting rules remain uncertain. |

The original raw workbooks are not distributed in this clone. Matching names and units do not establish measurement equivalence; no rescaling or SDK semantic change was made to force a match. When permitted, the pilot should examine capture quality, feasibility and participant comprehension. Numerical external model comparisons are exploratory and require a justified, documented assessment of the remaining domain and measurement differences.

For new QA sessions, the independent post-task question uses the approved seven Eyenalyzer-style labels: 1 Very easy, 2 Easy, 3 Rather easy, 4 Indecisive, 5 Rather difficult, 6 Difficult and 7 Very difficult. A skip remains missing; no rating is inferred from task variant or behavior. The word Indecisive may be ambiguous and requires pilot comprehension checks; any post-pilot anchor change needs approval and a new instrument version. Matching labels alone does not establish equivalent measurement. Historical 1–5 ratings and their binary mapping are never converted to 1–7.

### Software safeguards and data separation

The server requires an explicit QA configuration and QA request for human-mode software tests; ordinary research enrollment is blocked. Development consent configuration is versioned and exposes pending placeholders, not a claim of institutional approval. The QA UI identifies test records and provides a decline action that creates no session. The QA withdrawal action stops further recording, marks the session withdrawn and excludes its records from new exports; it does not promise deletion of prior exports or backups. Final genuine-study withdrawal, deletion and retention rules remain pending.

New isolated databases have additive `study_context` and `ratings_1_7` tables. The former records study phase, protocol, consent-policy and instrument versions and QA withdrawal; the latter stores an explicit nullable 1–7 rating linked by attempt ID. Historical `ratings` retains the old 1–5 and binary fields. Existing legacy databases are rejected for writable startup rather than automatically migrated; the existing exporter can read them in read-only mode. New QA records are marked `qa`, synthetic records `synthetic`, and unversioned historical records `legacy_unverified`. A human-mode flag alone never makes a row genuine. The human-labeled training export remains empty until a separate approved provenance workflow exists.

The participant-facing download link and unauthenticated HTTP export routes were removed. A researcher uses the existing local exporter with an explicit database and a new private output directory; it refuses to overwrite an existing directory or write to an unapproved repository location. It is not a multi-user authentication system: a person with access to the researcher's operating-system account may access local files. The application remains loopback-only. Private databases, registries and exports must be access-controlled, backed up privately and excluded from Git. QA, pilot and main study require separate databases and directories; no real study storage or real participant record was created here.

The private coordinator registry utility records only pseudonymous IDs, phase, consent/provenance attestations and withdrawal status. Its attestations require human verification and do not prove identity or institutional approval. The offline external-validation utility rejects missing approvals, hash mismatches, unconfirmed/withdrawn/QA/synthetic records, incorrect instruments, mixed historical labels, invalid capture and invalid predictors. It requires matching frozen model, Dummy and selection-lock hashes before inference and keeps results private. Its checks cannot independently establish the truth of coordinator attestations, informed consent, or feature equivalence. No real external metrics were calculated.

### QA verification and remaining work

The current backend and Stage 13A software tests passed 60 tests; the offline-validation, private-registry and Step 12 compatibility suites passed 79 tests. The existing Step 11 compatibility selection passed 39 tests with two artificial-fit tests deliberately deselected. The browser suite passed 12 tests, including synthetic scenarios, the two-task seven-point QA journey, consent refusal and QA withdrawal; the frontend TypeScript/Vite production build passed. A saved isolated browser QA export was independently checked for event references, ordering, boundaries, core feature arithmetic, submission pairing and rating separation: it contained two QA attempts with 63 events and 16 synthetic attempts with 399 events. These are software fixtures, not human research observations. The backend emitted the existing non-blocking TestClient deprecation warning; browser execution emitted a Node color-environment warning.

The original local SQLite database SHA-256 remained `82ad2828e764a7aede265678b01d37c13d9682fe3b16b75f35ac41ceed908b9b`. All 34 prepared-data manifest hashes passed. The Step 11 selection lock and saved model hashes remained unchanged; Step 12 interpretation and its thresholds were not changed. Integrity hashing reads protected files as bytes but does not repeat held-out evaluation. No model was fitted, no human difficulty ratings were fabricated, and no original dataset or task instrumentation was changed.

### Additional frontend verification and closure audit

On 1 December 2026, two temporary Playwright scripts exercised the existing site in headless Chromium 151 using a fresh, Git-ignored SQLite database and loopback-only services. The health response identified the specific QA run and reported genuine research enrollment disabled. All twelve frontend checks below passed for the tested scenarios. This was an additional isolated browser verification, not a rerun of the 12-test browser suite or a replacement for its earlier results reported above. No real participant was recruited and no actual consent was collected.

| Frontend check | Observed QA result |
|---|---|
| Introduction | QA-only banner, fictional-data instructions, metadata notice and consent control appeared. |
| Consent refusal | Start required acknowledgment; decline created no records, and false-consent registration returned HTTP 422. |
| Consent acceptance | Acknowledgment created a pseudonymous QA session and two assigned tasks. |
| Profile registration | Invalid entries produced feedback; corrected fictional details completed both variants. |
| Appointment booking | Both variants supported validation, service and availability selection, review, back/next and fictional confirmation. |
| Task variants | All four task-order blocks matched the protocol; retries reused the registration without advancing allocation. |
| Seven-category survey | All seven anchors were selectable; responses were linked to the correct task under the versioned 1–7 instrument. |
| Survey timing | Eight completed tasks reached a terminal boundary before the survey; event counts did not increase during the tested survey actions. |
| Skip rating | A completed-task skip and skips after abandonment and interruption remained null and allowed continuation. |
| Completion | Four two-task sessions reached completion; attempts remained separate and further page interaction produced no task events. |
| Export restrictions | GET and POST requests to the tested export routes returned HTTP 404; the separate local export succeeded. |
| Withdrawal | The session remained withdrawn after reload; a later event was rejected with HTTP 409 and new exports excluded the session. |

The final QA database contained 11 software-test sessions, 22 assigned attempts and 194 events. Only eight attempts were completed; one was abandoned, three were incomplete and ten were not started. There were no historical 1–5 rating rows; the ten versioned 1–7 rating records comprised seven numeric responses and three explicit null skips. One session was withdrawn. The subsequent saved export contained 20 attempts, 192 events, ten rating records and zero human-labeled training rows; the withdrawn session's two assigned attempts and two events were excluded. An independent saved-CSV validator passed schema, identifier, reference, ordering, boundary, core feature arithmetic, submission-pairing, missingness and mode-separation checks. A fresh audit export to a new private directory and its saved-CSV validation also passed without overwriting prior exports. The records are explicitly QA, not verified human observations. Withdrawal does not automatically erase previously created exports or backups.

The audit independently matched each exported rating to an attempt, checked unique event and attempt IDs and verified that exported records were QA-only. The checked fictional name, email, telephone, date of birth, country, appointment service, date and slot did not occur in stored event payloads. The event allowlist and these sample checks support privacy for the tested paths; they do not prove that all possible privacy or security risks have been eliminated. The temporary script recorded no unexpected browser page errors, console errors or failed requests. At a 390-pixel viewport the introduction had no horizontal overflow and keyboard focus was visible; the focused skip link temporarily overlapped part of the logo. This limited review is not accessibility certification. Screenshots, scripts, database and run evidence remain in the ignored private QA directory, not in the research datasets.

During the closure audit, eight targeted existing tests of the disabled, pilot and main enrollment gates, policy configuration and HTTP export restrictions passed in temporary storage. They emitted the existing non-blocking TestClient deprecation warning. This targeted run is separate from both earlier test runs and did not repeat model evaluation.

For the closure audit, all 34 distributed prepared-data entries in `datasets/source_manifest.json` and all 17 handoff manifest entries matched their hashes. The prepared Eyenalyzer split remained 429 training and 104 test observations from 33 and eight disjoint participants, respectively; the synthetic file retained 500 attempts. Original public raw files remain unavailable in this clone. The frozen Linear and median Dummy artifacts matched their model manifest, and the selection-lock hash matched its recorded value. The Step 12 interpretation source and tests had no changes against the committed baseline; direct boundary checks retained Low below 3.5, Moderate from 3.5 to below 4.5 and High from 4.5. The original SQLite hash remained unchanged. These are integrity and software checks: no model was trained or refitted, and the held-out evaluation was not repeated during this audit.

Before any real participant session, Zainab must confirm recruitment and institutional requirements, finalize and approve researcher contact, retention and withdrawal arrangements and the full consent wording, review access controls and backups, and separately approve activation of genuine enrollment. The QA-only run instructions and researcher export command are in the existing demo README. A genuine pilot, provenance review, eligible-data freeze and appropriately justified external analysis are future work. At this historical checkpoint Step 13 remained incomplete; the later current-scope decision is recorded below. Steps 14–19 had not begun.

### Step 13B — protocol preparation and researcher dry run

On 5 December 2026, Zainab identified this as a Bahria University, Islamabad semester project and confirmed that university ethics requirements, supervisor permission for genuine collection, institutional approval, researcher contact, final consent wording, retention, withdrawal deadline, deletion, backup handling and authorized access are pending. These statements do not establish whether formal review is required or imply that any permission exists. The backend continues to reject genuine pilot and main enrollment. Zainab may personally exercise the website in a separate QA database; her dry run is a software test, not an independent participant or a human validation observation. No genuine participant data or external evaluation result is reported here.

The following protocol is a proposal for team and institutional review, not an approved study. The proposed purpose is to examine feasibility and, only if justified, explore the relationship between independently reported task difficulty and the three recorded interaction features. Suggested eligibility is consenting adults aged at least 18 who meet the university's eventual requirements; the team must decide recruitment, accessibility needs, exclusion criteria, and how to prevent coercion or repeated-person double counting. Planning targets of eight distinct pilot volunteers and approximately 15–30 main-study volunteers are provisional and do not establish adequate statistical power. A separate pilot review and explicit decision are required before any main study. The profile and appointment tasks use the existing fictional details, task variants and four-block assignment. Participants should not receive a suggested rating or be told which variant is expected to be harder.

Draft consent wording for review only: “You are invited to try two fictional website tasks for a university project. Taking part is voluntary, and you may decline, stop a task, skip a rating or withdraw under the final approved policy. The software records interaction counts, timing, task progress and validation outcomes; do not enter your real personal information. Typed form contents are not intended to be collected. Your coded records may be used for the approved research purposes. The researcher contact, who may access the data, the retention period, the withdrawal deadline, and how existing exports and backups are handled must be supplied and approved before participation.” This draft is incomplete: the actual contact, institutional wording, potential risks, data-access details and policy terms must be confirmed before use with real participants.

The proposed data plan uses physically separate private QA, pilot and main-study databases, with access restricted to authorized researchers and approved backup and deletion procedures. The existing coordinator registry stores pseudonymous IDs and attestations, but cannot independently prove consent, identity or person uniqueness. A coordinator must verify provenance and repeated-person grouping under the approved procedure. QA, synthetic, withdrawn, unverified, invalid-capture and incompatible-instrument records must not be treated as eligible human evaluation observations; skipped ratings remain missing. Retention, withdrawal and deletion of prior exports or backups remain undecided. Current QA withdrawal excludes records from new exports but does not delete older exports or backups. Git ignore and loopback binding do not themselves provide encryption, user authentication or a complete security policy.

The seven-category instrument remains `eyenalyzer-style-1-7-v1`; the middle anchor “Indecisive” needs a comprehension review during any approved pilot. Any change to its wording requires a new version and prior approval. The proposed evaluation must be declared and the eligible dataset and registry frozen before prediction errors are inspected. Only the existing ordered inputs `duration_ms`, `click_count` and `keypress_count` would be supplied to the frozen model and Dummy baseline. Original Eyenalyzer task boundaries, idle and hidden-time handling, click scope and keyboard repeat/navigation rules remain insufficiently documented. The website measures elapsed time from first eligible interaction through the terminal event, including hidden time, and counts only scoped controls; survey actions are outside the task interval. Matching feature names does not establish comparability. If approval, provenance, capture quality or measurement comparability is inadequate, the study must report descriptive feasibility rather than claim valid external predictive performance. No model will be refitted or tuned for this proposal.

The initial Step 13B audit found the Step 13A commit `476e04e7eb93439ba7d1fc0b0ad364eb701e7edf` on the working branch and a clean working tree before this documentation update. All 34 distributed prepared-data hashes and 17 handoff hashes matched their manifests; the 429/104 participant-disjoint Eyenalyzer split, 500 synthetic attempts, frozen Linear and Dummy artifacts, selection lock, original SQLite hash and Step 12 interpretation boundaries remained intact. The original database contains historical software-test records, while the canonical prepared human files contain no records. Raw public source workbooks are not present in this clone. The backend and Step 13A suites passed 60 tests with one non-blocking TestClient deprecation warning; the existing registry, offline-validation and interpretation suites passed 79 tests. These are software checks using fixtures, not genuine research collection. The originally held-out Eyenalyzer evaluation was not repeated.

A separate automated preparation run used a fresh QA database and headless Chromium. It exercised refusal and acceptance, four assignment blocks, the two task families and variants, validation and correction, surveys and skips, completion, registration retry, denied export routes and QA withdrawal. All scripted assertions passed; the browser recorded no unexpected errors or failed requests. The isolated database contained seven QA sessions, 14 assigned attempts and 189 events, of which eight attempts were completed. After withdrawal, the new export contained 12 attempts and 187 events; independent saved-CSV validation passed and no human-labeled training rows were exported. Some assigned attempts were intentionally unstarted or incomplete; these counts are not participant recruitment. This run is separate from both Step 13A browser runs. Zainab's own hands-on dry run was still pending at the time of this automated run and is documented below.

The next checkpoint is Zainab's review of the draft protocol and confirmation of the actual institutional, supervisor, contact, consent, retention, withdrawal, deletion, backup and access requirements. An approved research-mode implementation, a genuine pilot, pilot review, main-study collection, data freeze and any justified external analysis remain future work. Do not enable research enrollment on the strength of this draft.

### Step 13B — recovery investigation and personal software QA

Zainab subsequently completed a researcher dry run in an isolated QA database. The records are software-test observations from the researcher, not independent human research observations, and they must not enter a human-labeled training or external-validation set. The existing proposed protocol and draft consent above remain unapproved. No research participant was recruited and no external model-performance metric was established.

The earlier manual investigation found that a 34-event session was marked withdrawn while a later six-event session remained active; future exports correctly excluded the marked session. Available evidence did not establish why the action targeted that session. Other personal attempts included interrupted Profile captures labeled reload, but that label alone does not prove the participant manually refreshed. The original completion screen could appear after surveys even if a task capture was incomplete. A separate controlled browser probe reproduced a specific multi-tab defect: a second tab restored a session and the recovery endpoint marked the first tab's running task incomplete, preventing normal completion. This reproduction does not prove the cause of the earlier personal interruptions.

The correction assigns a server-checked 30-second ownership lease to a running task and renews it while the owner remains active. A second tab receives an active-task message instead of interrupting the owner; transactional checks reject conflicting or expired-owner event, termination and interruption requests. Page exit attempts an authenticated interruption; if an owner disappears, a later recovery after expiry marks the capture incomplete without inventing a terminal event. Timeout and withdrawal remain distinct. During an end-save retry the measurement interval stays frozen while the ownership lease can renew. Completion feedback now distinguishes a finished procedure from tasks that were interrupted, abandoned, timed out or otherwise unavailable; export validation remains necessary to establish capture integrity. Suspension or connectivity loss can still expire a lease, so this mechanism does not guarantee a valid capture in every browser condition.

The strict one-session personal verifier correctly rejected a database containing an extra QA session. A separate session-scoped baseline was created from the successful control session and original export; the failed one-session check was not relabeled as a pass. The first scoped helper also incorrectly assumed an earlier unfinished session could not receive later events. After that session was resumed, its later Appointment capture added 37 events and subsequent ratings. The revised private helper checks the original snapshot and historical event payloads for deletion or alteration while allowing later sequential records. It compares all retained session rows across the pre- and post-withdrawal exports. The earlier failed and interrupted records remain negative QA evidence, not fabricated completed captures.

The successful control session contained 314 events across two completed, capture-valid task attempts. The independent checks reconciled event identifiers, ordering and payloads against the database and original export; start and end boundaries and the three predictor calculations agreed. Appointment Booking recorded 14,332 ms, seven clicks and zero keypresses, with a numerical 1–7 rating of three. Profile Registration recorded 107,332 ms, 13 clicks and 163 keypresses, with an explicitly saved null skip. A zero keypress count is a valid measurement. The checked event schema contains no survey event types, and checked fictional form-value samples did not occur in those payloads; this supports the tested privacy paths but is not a complete privacy or security certification.

The saved pre-withdrawal snapshot contained four QA sessions, eight assigned attempts, 409 events and six rating records; four captures were valid. The final export contained the three non-withdrawn sessions, six assigned attempts, 399 events and six rating records; four captures were valid and no human-labeled training rows were exported. Assigned attempts include incomplete or unstarted tasks and must not be counted as completed tasks. An independent read-only recheck of the saved comparison confirmed the intended session was withdrawn, the control and other non-withdrawn records remained, the earlier exports retained their hashes and saved-CSV integrity validation passed. A fresh controlled replay against the matching QA backend was rejected with HTTP 409 and did not increase the withdrawn attempt's event count. The personal run had no saved screenshots or terminal log in the inspected run directory; the saved exports, baselines and database support the comparison, while the fresh replay supplies the current HTTP evidence. Withdrawal does not delete old exports or backups.

The final correction audit ran 65 backend, Step 13A and ownership tests; 79 registry, offline external-validation gate and Step 12 interpretation tests; the 12-test existing website browser suite; four recovery browser tests; and one personal-QA helper browser rehearsal. Each execution passed. The backend tests emitted the existing non-blocking TestClient deprecation warning. To preserve the already-running personal QA services, the browser suites used separate fresh databases and alternate loopback ports with an audit-only static proxy; the personal-helper test copy changed only its local destination port. These software fixtures do not supply research outcomes. The production frontend build passed. All 34 distributed prepared-data hashes and 17 handoff hashes matched; the 429/104 Eyenalyzer split remained participant-disjoint and the synthetic set retained 500 attempts. The historical database, frozen Linear and Dummy artifacts and Step 11 selection lock matched their recorded hashes. Original raw public files remain unavailable in this clone; no model was refitted, tuned or evaluated on the held-out set during this audit.

Step 13B technical preparation and software QA are complete, subject to the project's Git review; the genuine human study and external validation are not complete. Before any genuine enrollment, the team must confirm supervisor permission, applicable university ethics and any required institutional approval; approve researcher contact, final consent wording, authorized access, retention, withdrawal deadline, previous-export deletion and backup policies; implement and test an approved genuine-enrollment mode; and conduct an appropriately consented independent pilot and any approved main study. Participant provenance, dataset validation and freeze, and measurement-feature compatibility must be assessed before any justified external evaluation of the frozen model. The QA-only enrollment gate remains in force, and matching feature names or successful software QA do not establish external ML validity.

### Step 13B — final scope closure and future research

For the current semester-project development scope, Zainab decided not to conduct independent human-participant research at this stage. Step 13B is complete for its technical project scope, and Step 14 may proceed separately. This decision is not institutional approval and does not complete the proposed human study. The earlier research protocol and consent wording remain unapproved and unexecuted; genuine pilot and main-study enrollment remain disabled. An appropriately approved independent study, provenance review and justified external model validation remain future research.

The supervised evidence remains the original Eyenalyzer experiment: 429 training tasks from 33 participants and 104 held-out tasks from eight separate participants, with the frozen StandardScaler–Linear Regression pipeline and training-fitted median Dummy comparator. The existing 500 simulated attempts and 19 behavioral features support separate instrumentation and feasibility work; the researcher dry run and automated website tests are software QA, not independent human ratings or model-validation observations. The Step 12 project-defined difficulty levels remain an experimental display interpretation, not validated psychological boundaries.

The previously saved, single Eyenalyzer held-out evaluation reported Linear MAE 1.027, RMSE 1.289, R² 0.140 and 51.9% within one rating point. The median Dummy reported MAE 1.058, RMSE 1.448, R² −0.084 and 78.8% within one point. These are different metrics: the tolerance percentage is not classification accuracy. Only eight held-out participants were available, the seven ordered ratings are treated numerically, and high ratings were sparse. Neither these results nor the software QA establish reliability on the FrictionMap website. The existing evaluation outputs and their recorded hashes were verified; the held-out evaluation was not repeated.

For feature compatibility, the documented Eyenalyzer time unit and the website's duration unit are both milliseconds, but start/end boundaries and hidden or idle time treatment are not sufficiently established as equivalent. The website counts primary clicks on approved task controls and scoped keydown events, including repeats; the original Eyenalyzer click and keypress scopes and repeat rules are unknown. The seven verbal difficulty anchors are aligned, but equivalence of participants' interpretation and task context is not established. Eyenalyzer and the fictional profile and appointment tasks differ in population and setting. Accordingly, shared names and units provide partial support only; they do not establish interchangeable measurements. Original public source workbooks remain unavailable in this clone.

The previously verified website evidence covers the two task families and variants, counterbalanced assignment, interaction capture and 19-feature extraction, seven-category ratings and null skips, allowlisted telemetry, ownership and recovery, capture validity, QA withdrawal and saved-export validation. The successful personal control contained two valid completed attempts and 314 events; the separate withdrawn QA session was excluded while the control remained intact. The earlier fresh suites reported 65 backend/ownership tests, 79 registry/offline-gate/interpretation tests, 12 website browser tests, four recovery browser tests and one personal-helper browser rehearsal passed; these counts are separate software-test runs. Privacy checks support tested paths but are not a complete security certification.

At this scope closure, 34 distributed prepared-data hashes and 17 handoff hashes matched; the original historical database, frozen Linear and Dummy artifacts and Step 11 selection lock matched their trusted recorded hashes. The participant-separated split and 500-by-19 synthetic dataset remained intact, and the Step 12 interpretation source was unchanged. No model was refitted or tuned, no new participant was enrolled, and no external metric was calculated. The model remains experimental and research-only; the independent study and any website-specific evaluation require the outstanding approvals, policies, provenance and measurement-compatibility review described above.

## Step 14 — Explainable Interaction-Pattern Detection

### Objective and relationship to regression

Step 14 implements a deterministic, versioned rule engine for observable interaction patterns that may merit interface review. It operates independently of the frozen Linear Regression difficulty estimate and does not train or call a model. Its findings do not prove frustration, confusion, intent, an inaccessible interface or a causal defect. The project-defined thresholds and severity labels are provisional engineering choices, not validated clinical, psychological or human-struggle cutoffs. No classification probability or confidence percentage is produced.

The existing custom event contract and `extract_features` remain authoritative for input schema and capture validity. The nineteen established feature definitions are unchanged. Element-localized rules require actual allowlisted event targets; task-wide failed submissions and backtracking are not assigned to a specific element. The existing extractor supplies all nineteen measurements, but high keypress counts, input changes, scrolling and idle or hidden time are not themselves evidence of difficulty.

### Rule registry and severity

The machine-readable registry is available through `python -m scripts.struggle_cli registry`. Rule version `step14-rules-1.0` and a SHA-256 of the configurable threshold values accompany reproducible results. Click-window limits are inclusive, and overlapping qualifying windows merge into one episode; distinct elements break a same-element click run. Clicks while hidden are ignored for click rules, and visibility transitions separate episodes. For all rules below, evidence must come from a valid, explicitly active attempt. Counts below the Low threshold do not trigger a finding.

| Rule | Observable evidence and context | Low / Moderate / High | Scope |
| --- | --- | --- | --- |
| R01 | Same-control primary clicks; at least three within a 2,000 ms rolling window | 3 / 4–5 / 6 or more clicks in the merged episode | Element |
| R02 | Same-control primary clicks; at least three within a 1,000 ms rolling window | 3 / 4–5 / 6 or more clicks in the merged episode | Element |
| R03 | Distinct validation cycles reporting errors on the same field, across the attempt | 2 / 3 / 4 or more cycles | Field |
| R04 | Failed or validation-blocked submission results across the attempt | 2 / 3 / 4 or more results | Task |
| R05 | Return to a previously focused field after focus moved to another field | 2 / 3 / 4 or more returns | Field |
| R08 | Backward page-step transitions in the appointment flow | 2 / 3 / 4 or more transitions | Task |

R03 groups multiple error rules from one validation cycle as one cycle and links related submission results where available. R04 does not attribute a failure to an element. R05 can reflect deliberate checking; R08 is not applicable to the profile task and can reflect ordinary navigation. No fixed time window is applied to R03, R04, R05 or R08 beyond the task attempt. R01 and R02 use the same concept of consecutive same-target clicks as the existing 1,000 ms burst primitive, while the 2,000 ms rule is a separate, explicitly versioned detector threshold; neither changes the stored feature definition.

R06 is unsupported because input-change counts cannot establish corrections or intent. R07 is unsupported because reading and other activities can explain a long visible gap; hidden time is not hesitation. R09 is unsupported because scrolling or direction changes alone do not establish confusion. R10 remains a separately reported terminal or interruption status rather than a behavioral finding or severity. These unsupported cases are explicit in the registry and result contract.

### Implementation, validity and privacy

`scripts/struggle_detection.py` separates strict input validation, configuration, event-evidence extraction, rule evaluation, severity, deterministic identifiers and overlap grouping. Its reusable `analyze_attempt` entry point expects a minimal attempt record, the complete ordered allowlisted event stream and an explicit trusted withdrawal state. This state is an upstream assertion, not proof of consent or provenance. Withdrawn attempts are excluded; unknown withdrawal status, missing boundaries, unstarted or interrupted captures and unavailable durations return insufficient evidence without inventing events or treating missing features as zero. Valid completed captures are analyzed normally. Valid abandonment, failure or timeout captures can be analyzed with every finding explicitly marked partial; the outcome is not itself severity.

The structured result distinguishes findings, no findings, insufficient evidence, exclusions and invalid input, with unsupported and task-inapplicable rules. Each finding includes a deterministic ID, attempt and rule IDs, rule version, safe allowlisted element or task context, severity, numerical evidence, event references, time range, explanation and limitations. Event references may be sensitive in a real study and require access controls. The detector rejects unknown event fields, malformed IDs, duplicate events, invalid timestamps and mismatched attempt identity without echoing rejected values. It does not accept typed form contents or ownership tokens. Findings sharing event IDs are linked transitively as evidence clusters; individual rules remain visible and severities are not added. Linked findings must not be counted as independent problems. No finding is not proof of usability.

The included deterministic fixtures show normal text entry with no finding, three quick clicks producing linked R01 and R02 Low observations, two same-field validation cycles producing R03 and task-level R04, repeated failed submissions on different fields producing R04, and an interrupted capture returning insufficient evidence. These are software fixtures, not participants or labels. `scripts/struggle_cli.py` provides the demonstrations and descriptive synthetic analysis; no participant frontend, backend endpoint, recommendation engine or dashboard was added in this step.

### Synthetic descriptive analysis and verification

The detector analyzed the existing hash-verified synthetic export, not new simulations or human observations. All 500 attempts were capture-valid and eligible for rule analysis: 456 completed, 34 abandoned and ten timed out; the latter two outcomes remain explicitly partial. There were zero unavailable attempts. The authoritative extractor reproduced all 9,500 prepared feature cells, including applicable nulls. Of 500 attempts, 337 produced at least one finding and 163 produced none. These proportions are not prevalence estimates for people.

| Rule | Findings | Severity | Findings |
| --- | ---: | --- | ---: |
| R01 | 115 | Low | 518 |
| R02 | 100 | Moderate | 283 |
| R03 | 92 | High | 179 |
| R04 | 118 | Element or field scope | 802 |
| R05 | 495 | Task scope | 178 |
| R08 | 60 | Linked overlap groups | 175 |

The 980 rule findings include shared evidence and are not 980 independent issues. Profile A, profile B, appointment A and appointment B each contained 125 attempts, with findings in 74, 83, 84 and 96 attempts respectively. The aggregate machine-readable summary, source and code hashes, configuration fingerprint and unsupported analyses are in `results/step14/synthetic_summary.json`. These software-generated records lack genuine human struggle annotations, so accuracy, precision, recall, F1 and external validity cannot be calculated from them.

The Step 14 and existing Step 12 interpretation tests passed together: 106 tests, including 57 detector tests and 49 interpretation tests. The existing website backend test suite separately passed 29 tests with one non-blocking TestClient deprecation warning. The new checks cover thresholds, inclusive windows, distinct elements, visibility, long normal typing, incomplete and partial outcomes, withdrawal, malformed or sensitive inputs, overlapping evidence, deterministic output and the existing feature extractor. All 34 distributed prepared-data hashes and 17 handoff hashes matched. The original historical database, frozen Linear and Dummy models and Step 11 selection lock matched their trusted hashes; the Eyenalyzer split and Step 12 interpretation were unchanged. No held-out evaluation was repeated, model retrained or synthetic data regenerated. Raw public source workbooks remain unavailable in this clone.

At the close of Step 14, later work was expected to consider integration of the offline contract into the broader application, with explicit authorization, withdrawal-state handling, privacy controls and user-facing limitations. That step did not claim production readiness, genuine human validation or website-level predictive reliability. Independent human research remains future work under the Step 13B scope decision.

## Step 15 — Evidence-Based UI Investigation Recommendations

### Objective, evidence and knowledge base

Step 15 implements a deterministic, offline recommendation engine that turns validated Step 14 rule findings into developer investigation hypotheses and potential improvements. It does not infer psychological state, prove a causal design defect, establish accessibility compliance or guarantee that a suggested change will help. No new model, external API, HTTP route, participant interface or dashboard was added. The frozen regression prediction is optional supplementary context only: a high estimated difficulty cannot create a recommendation and is not independent confirmation of the behavior that helped produce it.

The versioned knowledge base `step15-templates-1.0` maps the existing detector rules to five categories. Each has a safe title, cautious evidence explanation, investigation steps, potential improvements, applicable context, limitations and suggested follow-up verification. Recommendations use safe element keys where supported, not invented labels or claims about user intent.

| Template | Source rules | Investigation focus | Attribution |
| --- | --- | --- | --- |
| REC01 | R01, R02 | Control feedback, responsiveness and legitimate repeated clicks | Observed control |
| REC02 | R03 | Field requirements, validation guidance and error recovery | Observed field |
| REC03 | R04 | Submission feedback, failure handling and recovery | Task only |
| REC04 | R05 | Field labels, examples, organization and legitimate returns | Observed field |
| REC05 | R08 | Appointment navigation, progress and preservation of inputs | Task only |

REC01 suggests duplicate-action safeguards only when control semantics justify them; clicking a help control does not imply a payment action. REC03 does not attribute failure to the network, backend or a specific field. REC05 is limited to the currently supported appointment context. Step 14 remains tied to its existing study task and event allowlist; general third-party collection and element mapping require later work. The unsupported R06, R07 and R09 interpretations and status-only R10 are not converted into recommendations.

### Validation, consolidation and aggregation

`scripts/recommendation_engine.py` validates the Step 14 schema and rule versions, configuration fingerprint, attempt linkage, known rules, scope, severity, evidence metrics, event-reference formats, deterministic finding IDs, capture and partial status, and overlap membership. Unknown versions or mappings, malformed or contradictory inputs, and duplicate attempt records fail safely. A trusted caller must provide current withdrawal state and project, namespace, task, variant and optional session context; the engine cannot authenticate an externally supplied finding, consent or authorization. Withdrawn records are excluded, unknown withdrawal or incomplete captures produce no recommendation, and valid partial terminal captures retain that limitation. Input values and ownership tokens are not copied into outputs. Future server integration must generate and authorize findings server-side and protect pseudonymous event references.

Within an attempt, findings are consolidated only when their recommendation template and supported element or task context match. Thus R01 and R02 on the same control become one REC01 with both finding IDs, rule IDs and unique event references. Separate controls and different templates remain distinct, even if R03 and R04 share submission-cycle evidence. The machine-readable `step15-result-1.0` contract contains stable identifiers, source and template versions, configuration hash, evidence metrics, maximum source severity, partial status, actions and limitations. Identical valid inputs are deterministic; reference IDs should remain private when associated with real data.

Cross-attempt aggregation separates project, element namespace, task context, supplied variant, detector configuration, recommendation category and safe element. The numerator is distinct affected eligible attempts; the denominator includes all eligible attempts in that same task and variant scope, including attempts without findings. REC05 therefore uses appointment attempts, not all website attempts. Eligible and affected sessions are counted separately when every relevant session ID is available; sessions are not verified distinct people. Element exposure is not measured, so the element-exposure denominator and exposure-specific rate remain unavailable. Website, page and analysis-time details are not invented. Aggregate references are bounded, and partial attempts and severity distributions remain visible.

### Investigation priority and illustrative behavior

Priority policy `step15-priority-1.0` is a configurable ordering heuristic, not a validated risk score. With the default policy, recurrence can elevate priority only with at least three eligible and two affected attempts. High priority requires High source severity and recurrence of at least 50%; Moderate applies to a High source severity even with limited support, or to Moderate source severity with at least 25% recurrence and the minimum support. Other cases are Low. An isolated High finding is therefore visible as Moderate priority but explicitly marked limited support. Partial evidence is flagged in the priority explanation. Priorities sort High to Low with stable scope, template, element and ID tie-breaks; overlapping findings cannot increase priority by being counted twice.

The deterministic demonstrations exercise normal interaction with no recommendation; linked R01/R02 clicks producing one REC01; field validation producing separate REC02 and REC03; failed submissions producing task-level REC03; field revisits producing REC04; appointment backtracking producing REC05; incomplete and withdrawn cases producing no recommendation; and unrelated controls remaining separate. A three-attempt software example has two affected attempts and one no-finding attempt, so its recurrence denominator is three rather than two. These examples are software fixtures, not independent research participants.

### Descriptive synthetic analysis and verification

Before Step 15 analysis, the complete saved Step 14 synthetic summary was reproduced and compared, including 500 eligible attempts, 980 findings, 175 overlap groups and 9,500 verified feature cells. The recommendation analysis then regenerated Step 14 findings from the existing hash-verified synthetic events; it did not infer results from the summary alone. All 500 attempts were eligible; 337 produced recommendations and 163 produced none. The 980 raw findings became 880 consolidated attempt-level recommendations, a reduction of 100; 29 recommendations retained partial-evidence flags. There were 702 element/field and 178 task-level recommendations. The 250 simulated sessions and 223 sessions with recommendations are not verified human participants.

| Category | Attempt recommendations | Aggregate recommendations |
| --- | ---: | ---: |
| REC01 | 115 | 8 |
| REC02 | 92 | 12 |
| REC03 | 118 | 4 |
| REC04 | 495 | 12 |
| REC05 | 60 | 2 |

The 38 aggregate recommendations comprise 18 Low and 20 Moderate priorities under the provisional policy; none is High. Profile A, profile B, appointment A and appointment B each have 125 eligible attempts, with recommendations in 74, 83, 84 and 96 attempts respectively. The aggregate JSON at `results/step15/synthetic_summary.json` records per-scope recurrence, input and code hashes and policy versions without publishing attempt, session, event or finding IDs. These counts describe software fixtures, not real-world prevalence, recommendation accuracy or intervention effectiveness.

The combined new Step 15, existing Step 14 and Step 12 suites passed 168 tests in a fresh run. The 34 prepared-data hashes and 17 handoff hashes matched, the participant-separated Eyenalyzer split remained 429/104, and the historical database, frozen Linear and Dummy models and Step 11 selection lock matched their trusted hashes. Step 12 and Step 14 source and saved results were unchanged; the original held-out evaluation was not repeated and no model was fitted. Original raw public workbooks remain unavailable in this clone.

Public offline entry points are `recommend_attempt`, `aggregate_attempts`, `priority_for` and `template_registry`; `scripts/recommendation_cli.py` exposes demonstrations, templates, limitations and synthetic analysis. At the close of Step 15, later integration of these interfaces required server-side authorization, verified withdrawal state, appropriate private-data handling and clear presentation of limitations. Independent human research and external website validation remain future work.

## Step 16 — Product Backend Integration

### Step 16.1 — Developer accounts and project foundation

Step 16.1 establishes a separate product FastAPI application under `product_backend/`; it does not convert the experimental `demo_website` study system into the product or import its databases, participant records, QA exports or synthetic research data. The product service defaults to loopback port 8010 and a separate Git-ignored SQLite file. The study backend remains on its own configuration and its genuine enrollment gate remains disabled. Event ingestion, visitor consent handling, feature extraction, frozen-model inference, the Step 14 detector and Step 15 recommendation integration are not implemented in this foundation.

The product uses Python 3.11, existing FastAPI, Pydantic, Uvicorn and SQLite dependencies. Since Argon2 was not installed in the project environment, password hashing uses Python's maintained OpenSSL-backed `hashlib.scrypt` with N=16384, r=8, p=1, a random 16-byte salt and 32-byte derived key. Passwords support 12–256 characters and up to 1,024 UTF-8 bytes; plaintext and hashes are never returned by account APIs. Email addresses are normalized and unique but are not verified. Email verification and password-reset delivery are not implemented.

Schema version 1 separates developers, opaque authentication sessions, owned projects, exact approved origins and immutable numbered instrumentation configurations. Every connection enables SQLite foreign keys, queries use parameters, and writes requiring multiple records use transactions. Initialization marks the database with a product application ID, is repeatable without erasing data, refuses unmarked existing databases and unknown schema versions, and protects the study/data directories. Only initialization from an empty database to version 1 is implemented; future schema migrations require a tested, deliberately applied migration and backup rather than an automatic reset. The product SQLite file is excluded from Git.

Login creates a cryptographically random opaque server-managed session; only its SHA-256 digest is stored. The session cookie is HttpOnly and SameSite=Strict, with Secure required in production. Login returns a separate CSRF token, which the developer frontend must keep out of logs and send as `X-CSRF-Token` on authenticated state-changing requests. Session expiration and logout revocation are enforced server-side. Exact developer frontend origins are configured for credentialed CORS; wildcard origins are not accepted. The default local setup is loopback-only. Production configuration requires an explicit database, HTTPS frontend origins, TLS certificate and key; the launcher does not trust proxy headers. A bounded per-IP, per-process authentication rate limiter and request-body limit provide prototype abuse controls, not complete internet-facing protection.

Authenticated project operations derive developer identity from the session and enforce ownership server-side; non-owned identifiers return 404. Developers can create, list, read, update, archive and reactivate projects, manage approved exact HTTP/HTTPS origins, and write or retrieve versioned task and element instrumentation. Archived projects remain readable but reject origin or instrumentation changes. Registration does not fetch the website or prove ownership of its external domain. The separate public project identifier is not an administrative credential and cannot establish visitor authenticity. Static task and element identifiers have bounded formats; no free-text instrumentation labels or visitor values are accepted. Format checks cannot prove that every developer-chosen identifier is non-identifying, so responsible configuration remains necessary.

| API area | Implemented foundation |
| --- | --- |
| Health and account | Health, registration, login, current account and logout |
| Project ownership | Create/list/read/update/archive owned projects |
| Integration configuration | Read/replace origins; read/write versioned instrumentation; read SDK configuration |
| Future SDK and analytics | Public project identifier and configuration only; SDK and ingestion explicitly pending |

The SDK configuration does not claim that an ingestion endpoint or browser installation snippet exists. CORS and an allowed Origin are not proof of caller identity, and the public integration identifier does not authorize analytics or administrative access. SameSite=Strict requires a suitable same-site frontend/API arrangement; no cross-site deployment architecture is claimed. The per-process rate limiter resets on restart and is not a distributed defense. The prototype lacks production security review, email verification, account recovery, robust internet-facing abuse protection and domain verification. Configuration, setup, API routes, schema initialization and an isolated smoke procedure are documented in `product_backend/README.md`.

The isolated product backend suite passed 41 tests, including initialization and persistence, foreign keys, password and session protection, expiry, revocation, CSRF, request limits, CORS, origin and instrumentation validation, archived-project behavior and bidirectional ownership checks for two developers. It emitted one non-blocking Starlette TestClient deprecation warning. A real loopback-server smoke test used disposable accounts and a temporary product database, verified health, two project creations, owner configuration access, cross-owner read/update rejection and rejection of a revoked session, then stopped its own server. The existing Step 12, Step 14 and Step 15 regression suites separately passed 168 tests.

All 34 prepared-data hashes and 17 handoff hashes matched. The historical study database, frozen Linear and Dummy model artifacts and Step 11 selection lock matched their trusted hashes. Step 12 interpretation and Step 14 and Step 15 source and saved results remained unchanged. No model was retrained, no original held-out evaluation was repeated and no research data were migrated. Raw public source workbooks remain unavailable in this clone. Step 16.1 is complete for this prototype foundation; consent-aware visitor event ingestion and analytics processing remain Step 16.2, dashboard-ready analytics APIs remain Step 16.3, and the developer frontend and browser SDK remain Step 17.

### Step 16.2 — Consent-aware ingestion and automatic attempt analytics

Step 16.2 extends the separate product backend without converting the experimental study application or importing historical participant data. A versioned schema adds visitor sessions, credential digests, attempts, strictly validated events and one persisted result per attempt. The explicit schema-1 to schema-2 migration commits its schema and version marker in one transaction; temporary populated fixtures verified preservation, rollback, foreign keys and restart. Existing persistent product databases were not migrated, and their upgrade remains restricted to isolated test mode. A fresh local development database can be initialized explicitly using `init-ingestion-v2-fresh`, which refuses an existing path. Backup, copy-validation and recovery guidance is in the product README.

A project owner registers static tasks, approved elements, optional fields and ordered steps in immutable versioned instrumentation. Public configuration requires an active project and approved exact origin and does not itself create tracking records. An explicit acknowledgment of `product-consent-ack-v1` is required to issue a pseudonymous project-scoped session and random expiring bearer credential; only its digest is stored. This acknowledgment and the Origin header do not independently establish informed consent, a human participant or caller identity. They are prototype controls, not institutional approval. The genuine study enrollment gate remains disabled.

The versioned public ingestion API creates attempts and accepts strict event-specific batches. It rejects unknown fields and typed content, enforces configured event and element scopes, contiguous sequence numbers, nondecreasing elapsed times, explicit start and terminal boundaries, batch limits and transactional writes. Identical event retries are deduplicated; conflicting identities, gaps, invalid scopes and late events are rejected. Attempt requests and finalization are idempotent. Existing sessions retain their instrumentation version; project archival or origin removal stops new collection. The developer frontend uses separate cookie, CSRF and ownership checks. Public bearer credentials do not authorize developer analytics.

The following compatibility matrix compares the established custom-study features in `FEATURE_DICTIONARY.md` with the generalized product extractor. Both measure recorded events under their declared instrumentation; they do not establish equivalence to Eyenalyzer's incompletely documented click, keypress and task-boundary collection. Every listed product measurement requires a valid complete capture. When a required capability is absent, the product returns an unavailable value rather than an assumed zero.

| Feature | Historical and product calculation | Product availability and qualification |
| --- | --- | --- |
| `duration_ms` | Elapsed start-to-terminal time in milliseconds. | Explicit start and end; includes hidden intervals. |
| `click_count` | Number of approved primary-control click events. | Click capability; product integrator must emit primary activations only. |
| `keypress_count` | Number of keydown events, including repeats and navigation keys. | Keydown capability; no key values are recorded. |
| `unique_interacted_elements` | Distinct targets in click, focus and input-change events. | All three capabilities and registered element scope. |
| `validation_error_count` | Distinct cycle, field and rule tuples. | Validation-error capability; product rule categories are allowlisted and may be coarser. |
| `submit_attempt_count` | Count explicit paired submission attempts. | Submission-attempt and result capabilities; pairing required. |
| `failed_submit_count` | Count explicit failed or validation-blocked results. | Both submission capabilities; no causal element is inferred. |
| `repeat_target_click_count` | Sum of extra clicks per target, including later returns. | Click capability. |
| `rapid_click_burst_count` | Overlapping same-target triples within 1,000 ms form one burst. | Click capability; shared historical burst primitive. |
| `field_revisit_count` | Returns to a prior field after focusing another field. | Focus capability and registered field identities. |
| `input_change_count` | Count declared input-change occurrences without values. | Input-change capability; client must avoid duplicate browser events. |
| `scroll_bout_count` | New visible scroll bout after a gap greater than 250 ms. | Scroll, visibility and step-change capabilities; sampling matters. |
| `scroll_direction_change_count` | Visible scroll offset sign changes; changes below two pixels ignored. | Same capabilities; step and visibility transitions reset context. |
| `interaction_gap_p95_ms` | Linear 95th percentile of adjacent eligible visible-interaction gaps. | All purposeful-event and visibility capabilities; unavailable with fewer than two eligible events. |
| `idle_gap_proxy_count` | Count eligible internal gaps strictly greater than 5,000 ms. | Same capabilities; gaps are not proof of idleness. |
| `idle_gap_proxy_total_ms` | Sum the full duration of those qualifying internal gaps. | Same capabilities; excludes time before the first and after the last interaction. |
| `hidden_duration_ms` | Sum hidden intervals within the task. | Initial visibility and visibility-change capability. |
| `visible_duration_ms` | Elapsed duration minus hidden duration. | Visibility capability; includes reading and other inactive time. |
| `page_backtrack_count` | Count explicit backward steps in an ordered task flow. | Step-change capability and a configured ordered flow; otherwise unavailable. |

Compatible software fixtures reproduced all 19 historical calculations in a combined appointment-style event sequence; separate fixtures checked repeated-click parity, supported zeros, missing values, invalid capture, idle and scroll boundaries. This is arithmetic compatibility under those fixture assumptions, not proof that an external SDK emits all relevant events. Product event types have bounded schemas and require explicit developer instrumentation. Client-provided static identifiers must not contain visitor data; format validation cannot guarantee this.

Eligible finalization commits a pending state, then synchronously validates the authorized stored stream and computes the feature result, experimental prediction, supported findings and recommendations. Processing and result persistence occur in one SQLite transaction serialized with withdrawal. A crash rolls back to the earlier pending state; an authenticated owner can explicitly retry pending, interrupted or failed work. A model-load or inference failure yields a partial result while independently supported behavioral analysis remains available; that transient failure can also be retried. Repeated finalization and reads do not duplicate or rerun completed analytics. The owner-only attempt analytics endpoint exposes stored results and provenance without raw event bodies or visitor credentials.

Only the approved `duration_ms`, `click_count`, `keypress_count` values in that order enter the trusted, cached StandardScaler and Linear Regression artifact. The pinned artifact hash, selection lock, manifest and environment are verified before deserialization. Model inference requires a valid completed capture with all three finite values; missing predictors and abandoned, failed, timed-out, invalid or incomplete captures do not receive a score. Input values are never clipped; out-of-training-range inputs are flagged. Step 12 preserves the raw estimate, bounds only its display and applies the approved Low, Moderate and High thresholds. All product estimates are experimental, are not probabilities and have not been externally validated on the registered website.

The generalized product detector has its own schema and configuration hash and supports R01 and R02 for repeated and rapid same-control clicks, R03 for distinct same-field error cycles, R04 for failed or blocked submissions, R05 for field returns and R08 for explicitly ordered backward steps. It preserves the Step 14 thresholds, evidence IDs, time ranges, severity, overlap links and partial-evidence indication. Missing capabilities are reported and a lack of findings is not proof of usability. R06, R07 and R09 remain unsupported; R10 is task status, not severity. None of these rules establishes emotion, intent or a causal interface defect.

The separate product recommendation validator checks the product detector schema and configuration by recomputing the entire result from authorized, schema-validated source events and registered task context. Equality checks cover finding identity, event references, severity, overlap, scope and partial evidence. The historical Step 15 validator and saved research outputs remain unchanged; no generalized task is renamed as a study task. The adapter reuses the five established investigation categories with a distinct product template version. R01/R02 on the same control consolidate into REC01; validation and submission concerns remain REC02 and REC03, field revisits REC04 and ordered navigation REC05. A difficulty estimate alone does not produce a recommendation. These are investigation hypotheses, not demonstrated recommendation effectiveness.

On withdrawal, the same SQLite write boundary serializes against ingestion and analytics processing; session-linked attempts, events and analytical records are logically deleted and credentials are revoked for collection. Withdrawal remains possible using the original credential for seven days from session creation, including after its one-hour ingestion expiry; there is no recovery API beyond that window. Minimal revocation metadata remains. Automatic retention cleanup and deletion from backups, exports or storage remnants are not implemented. Concurrent and restart tests confirmed that deleted analytics were not restored in the tested prototype.

The real-server software-only smoke demonstration used a temporary schema-2 product database. A normal 10,000 ms task with one click and zero keypresses produced raw score 1.7925250864619997, display 1.79 and Low, with no findings or recommendations. A three-click task produced raw score 1.7873119016206944, display 1.79, R01 and R02 evidence, and one consolidated REC01. Both click counts are below the training range of 4–108 and were flagged as extrapolation. A task without keydown capability kept keypresses and prediction unavailable while still producing R01/R02 and REC01. The demonstration also verified duplicate retries, a controlled processing failure and owner retry, persistence across server restart, two-developer isolation and deletion on withdrawal. These are software fixtures, not independent human observations.

The product suite passed 128 tests with one non-blocking Starlette TestClient deprecation warning; the historical Step 12, 14 and 15 suites separately passed 168 tests. The integrated real-server demonstration passed after an initial script-only missing-import failure was corrected. All 34 prepared-data hashes and 17 handoff hashes matched, as did the historical database, frozen Linear and Dummy artifacts and selection lock. The original split and synthetic files were preserved by their prepared-data hashes; the held-out evaluation was not repeated and no model was retrained. Original raw public workbooks remain unavailable in this clone.

Step 16.2 is complete for this constrained local prototype. Owner-restricted attempt results and versioned provenance are available for Step 16.3; aggregate dashboards, production hardening, executable browser SDK, real consent review, independent human research and external model validation remain future work. The per-process rate limiter, client-declared instrumentation and Origin checks cannot provide production-grade abuse resistance or strong visitor authentication.

### Step 16.3 — Developer Analytics APIs and Backend Handoff

The local product backend now derives project summaries from retained, non-withdrawn product attempts and their previously persisted analytics. It does not import study data or execute model inference for dashboard reads. A developer's server-managed session and project ownership are checked before each request. A SQLite read transaction provides a consistent snapshot for each response. No aggregate cache or database migration is introduced. The query rejects a date range containing more than 5,000 attempts rather than silently reporting a truncated total; callers must narrow the range. This bound is a local prototype safeguard, not a production scaling claim.

The attempt cohort uses UTC attempt creation time with an inclusive start and exclusive end, a default of 30 days and a maximum of 366 days. Daily or Monday-start weekly trend buckets include zero attempts and null means where appropriate. Sessions created in the date range use consent time and are not narrowed by attempt filters; sessions represented by attempts are distinct non-withdrawn session IDs in the selected attempt cohort. Neither measure establishes unique people. Completion rate is completed attempts divided by all finalized attempts; active attempts are excluded and failed, abandoned, timed-out, incomplete and invalid outcomes remain in the denominator. Capture validity, terminal status and processing state are separately reported.

Difficulty summaries use persisted experimental predictions, including valid predictions in a partial processing result. Raw and display-bounded means, level counts, coverage, unavailable reasons and extrapolation counts are separate. The result is not participant-reported difficulty or model accuracy. Task and element summaries keep task and instrumentation-version context; element findings do not establish element exposure. Attempt pages have bounded size and stable ordering, and raw event contents and reusable credentials are not returned.

The generalized project recommendation aggregation uses only persisted product detector and recommendation records. Compatible groups are separated by task, instrumentation version, element or task scope, category, detector configuration and template version. An eligible no-finding attempt contributes to the denominator if its valid capture supports the relevant rule; REC01 requires both R01 and R02. Unsupported or invalid attempts are not negative observations. Distinct affected attempts form the numerator, so overlapping R01/R02 findings do not duplicate an attempt. Groups report the numbers of eligible and affected attempts with partial terminal evidence; the priority includes a caution when affected evidence is partial. The existing Step 15 priority function supplies a transparent provisional investigation ordering; it is not a confidence score or proof of a defect. Rule, severity, category and priority filters affect the returned groups after cohort denominators are calculated. Evidence references are bounded and their total counts reported. Recurrence is task-scope, not a measured element-exposure rate.

The owner API provides overview, difficulty, trends, tasks, elements, paginated attempts, findings, recommendations and integration status. The existing individual attempt and retry routes remain available. Integration status reports retained configuration and activity; browser SDK installation and domain ownership are not verified. Withdrawal removes associated records from subsequent aggregates, and recomputation uses current data rather than a stale cache. The seven-day withdrawal credential limit, lack of automatic retention cleanup and lack of deletion guarantees for backups remain. The Step 17 technical handoff is in `product_backend/STEP17_INTEGRATION.md`.

In the isolated real-server software demonstration, five attempts included four completed and one incomplete, giving a finalized completion rate of 4/5. Three predictions were available and two were unavailable; the three raw and bounded predictions had the same mean of approximately 1.78384, all three display levels were Low, and one prediction was flagged for an input outside its training range. For a compatible REC01 group, two affected attempts and one eligible no-finding attempt gave recurrence 2/3 and High provisional priority; an unsupported task and an incomplete attempt did not increase that denominator. Withdrawing the no-finding session changed the group to 2/2 and Moderate priority because the existing policy's minimum eligible support was no longer met. A server restart retained the updated result. These are test fixtures, not independent human participants or external validation.

The complete product backend test suite previously passed 143 tests with one non-blocking TestClient deprecation warning, and the historical Step 12, 14 and 15 suites passed 168 tests. A subsequent closure audit corrected the omission of partial-evidence warnings from aggregated recommendations and passed 29 targeted dashboard, attempt-processing and recommendation tests, including both withdrawal scenarios and the 5,000-attempt boundary. A separate reference-limit test passed, confirming that capped evidence lists do not truncate aggregate counts. The Step 16.3 isolated real-server demonstration also passed after the correction; the Step 16.2 demonstration passed in the earlier verification. The prepared-data integrity check matched 34 hashes, the separate handoff manifest matched 17 hashes, and the original historical database, frozen Linear and Dummy artifacts and Step 11 selection lock retained their recorded SHA-256 values. The demonstration's five attempts are a functional workload, not a benchmark or production scalability test.

The underlying frozen model, held-out evaluation, prepared data and historical Step 12, 14 and 15 results were not changed. Original raw public workbooks remain unavailable. The developer portal and browser SDK remain Step 17 work, and this local backend is not production-security certified.


## Step 17 — Developer Portal and Browser Integration

### Step 17.1 — Developer Portal and Original UI Foundation

The separate React, TypeScript and Vite developer portal provides a local interface to the existing product backend. Its design uses an original angular interaction-path mark, a restrained ink and teal palette, clear labels and consistent navigation. The landing page describes the Observe, Understand and Improve workflow and identifies the experimental nature of model estimates. Future analytics destinations are explicitly marked unavailable; the browser SDK is pending Step 17.2 and the analytics dashboard remains Step 17.3. No usage claims, fictitious measurements or working SDK installation snippet are presented.

The workspace supports account registration and login, project listing and creation, owner-only editing, archive and reactivation, origin configuration, versioned task instrumentation and backend-derived integration readiness. It uses actual supported task, element, field and ordered-step identifiers and event capabilities; the backend does not provide arbitrary labels or element types. Explicit instrumentation is required and identifiers must not contain personal data. Origins are not domain-ownership verification. If a configuration request fails after project creation, the same project remains available for resumed setup. Changing instrumentation creates a new version without rewriting the configuration attached to existing sessions.

The backend manages the HttpOnly developer session cookie. The portal sends the login response's CSRF value only in memory on state-changing requests. On a browser reload, the account is restored through the current-account endpoint, but the CSRF value is unavailable; the developer must confirm their password before mutations or logout. This creates another backend session, with older sessions subject to expiry and session limits. The implementation does not store reusable authentication credentials in web storage or alter the backend's authentication policy. API base URL and exact backend frontend-origin configuration are documented in the portal README.

The interface provides labels, semantic headings, visible focus, a keyboard-operable archive dialog, reduced-motion styling and responsive navigation. These measures support accessibility but are not a formal WCAG conformance assessment. Desktop, tablet and mobile browser screenshots and the reproducible smoke procedure are generated locally under the Git-ignored `developer_portal/test-results/screenshots` directory; screenshots contain disposable software-test accounts only.

The isolated real-browser test exercised registration, invalid inputs, project creation, a deliberately injected configuration failure and recovery, origin and instrumentation setup, browser reload and password reconfirmation, an actual CSRF-protected edit, archive and reactivation, project switching, separate-account ownership isolation, responsive navigation, logout, login and session expiration. It starts its own loopback servers and a temporary schema-v2 product database, then stops the servers and removes the temporary database. The frontend TypeScript and production build passed. The full existing product backend suite passed 147 tests with one non-blocking TestClient deprecation warning; the existing Step 16.2 and Step 16.3 isolated real-server smoke demonstrations passed. These use software fixtures and do not establish research validity or production security.

The prepared-data integrity check verified 34 hashes and the handoff manifest verified 17 hashes. The historical study database, frozen Linear Regression and Dummy artifacts, and Step 11 selection lock retained their recorded SHA-256 values. No model was retrained and the original held-out evaluation was not repeated. Genuine enrollment, independent human research and external model validation remain outside the completed local prototype.


### Step 17.1 - UI, UX and HCI refinement

The existing portal was refined without changing the backend contract. It retains the interaction-path logo and ink, teal and amber identity, with shared design values for spacing, contrast, controls, focus and motion. The landing page now includes a keyboard-operable five-stage Friction Journey. This educational example explains that repeated clicks can contribute to R01 and R02 findings and an REC01 investigation suggestion when their required evidence is present; it does not represent actual analytics or a delivered browser SDK. The first-project empty state explains website registration, observation choices and integration preparation. Setup progress, task instructions, draft warnings and integration next actions support recognition and recovery.

The session is restored in read-only mode after a browser refresh because the backend does not return the prior CSRF value. A protected action opens a password-confirmation dialog; cancelling leaves the action unexecuted, and successful confirmation resumes that action once using the new in-memory CSRF value. Invalid passwords are reported in the dialog. Logout uses the same protected flow. This maintains the backend security contract but creates another session on reauthentication; earlier sessions remain subject to the existing limit and expiration. The mobile navigation uses a focused, keyboard-operable menu. Instrumentation draft changes are indicated, with a warning before leaving the draft or closing the page; task removal is confirmed before saving.

The heuristic review considered system status, consistency, familiar wording, user control, error prevention and recovery, recognition, minimalism and contextual help. Examples include explicit pending SDK status, a cancellation path for reconfirmation, editable setup after a failed request, a review summary, and explanations beside instrumentation controls. Keyboard checks exercised the educational journey, menu and dialogs; reduced-motion behavior was tested. Selected foreground/background color pairs were calculated: ink on white 14.55:1, teal on white 4.85:1 and slate on the canvas 5.67:1. These are sampled color checks, not a comprehensive contrast or WCAG conformance audit. No independent usability study or participant satisfaction score is claimed.

The isolated real-browser workflow checked registration, validation, ownership, project creation and switching, a deliberate configuration failure and recovery, configuration persistence, a cancelled reconfirmation, incorrect and correct passwords, one subsequent CSRF-protected mutation, archive and reactivation, logout and expiration. Responsive overflow checks covered 1440, 1280, 1024, 768, 390, 375 and 320 pixels with long project and URL test data. Safe screenshots of the landing, journey, authentication, setup, integration, dialogs, tablet and mobile views are generated in the Git-ignored `developer_portal/test-results/screenshots` folder. The browser test now retains bounded startup diagnostics on failure rather than silently discarding server errors. The frontend type check and production build passed, the product backend suite passed 147 tests with one TestClient deprecation warning, and both existing backend smoke tests passed. No additional backend behavior, research data or trained model was changed. Step 17 remains in progress: the browser SDK and full analytics dashboard are future steps.

### Step 17.2 — Consent-Aware Browser SDK and Integration

The framework-independent browser SDK connects an explicitly instrumented host website to the existing product ingestion service. Version 1.0.0 is built locally and served through a fixed, versioned backend route; the portal checks that the built artifact exists before presenting it as available. The installation example uses the actual public project identifier and configuration endpoint. Availability or copied code does not demonstrate installation, domain ownership or independent participation. The developer integration screen groups installation, consent, task instrumentation and received-evidence guidance while retaining the established portal design.

Configuration can be loaded before consent, but visitor session creation and behavioral listeners require an affirmative action. A single SDK instance supports one active configured task at a time and multiple sequential attempts. The host explicitly identifies a connected task root and registered, non-sensitive controls. Supported configured capabilities include primary click, keydown occurrence, field focus and input occurrence, scoped scroll, visibility changes, task boundaries, and explicit validation, submission and ordered-step hooks. The SDK constructs an allowlisted event payload and does not send typed values, key identities, page text, full URLs or developer cookies. Sensitive controls and unregistered interactive controls invalidate complete capture; a removed task root also prevents completion. Sensitive-field detection cannot establish that every possible sensitive field has been identified.

Events use monotonic relative timing and stable identifiers. Queue and request sizes are bounded; safe retries retain event identities and payloads. Finalization flushes events before the explicit outcome is sent. Failure or uncertainty is reported rather than presented as a complete capture. The SDK requests no referrer on configuration and ingestion calls, and the installation script tag also specifies no referrer; this limits disclosure of the host page address even under a permissive host referrer policy. It does not control the host's unrelated requests. Visitor authorization is held in memory only. Withdrawal stops local collection and requests server deletion within the existing credential policy; loss of the in-memory credential on reload or tab closure may prevent a later request. Server deletion is not a backup deletion or retention policy, and the prototype has no automatic retention cleanup. The consent interaction is not a claim of legal or institutional approval.

Verification used a separate-origin fictional admission fixture, the actual SDK artifact and a temporary schema-version-2 database. In one real-browser run, an ordinary completed task produced 10,592 ms duration, 6 clicks and 15 keypresses; the existing frozen pipeline produced a raw estimate of 1.6527917332954578, matching direct inference for the same features. A separate 633 ms repeated-click example produced R01 and R02 findings and the consolidated REC01 recommendation. An attempt lacking a supported predictor produced no difficulty prediction. Before withdrawal the disposable database contained four attempts, 58 events and three analytics records; afterward it contained zero of each for that visitor. These are software-test observations, not independent research results. Privacy checks used fictional sentinels in the page, fields and URL and inspected actual requests and persisted analytical data.

The SDK TypeScript check and build passed, along with 13 SDK unit tests and the real-browser integration workflow. A targeted closure review subsequently added referrer protection and tests for failed withdrawal and delayed delivery; all 16 SDK unit tests and the affected browser workflow passed, including a host configured with a permissive referrer policy. The existing portal build and browser workflow passed; the product backend suite passed 148 tests with one non-blocking TestClient deprecation warning, and the existing analytics and dashboard smoke tests passed. Prepared data and handoff manifest hashes, the historical study database, the frozen models and selection lock remained unchanged. No retraining or repeated held-out evaluation was performed.

Step 17.3 may use the existing owner-authorized analytics APIs to present received attempts, experimental predictions, findings and recommendation aggregates, including unavailable and partial evidence. The current SDK and fixture are local software prototypes, not a production deployment or independent website validation. Genuine research enrollment remains disabled and the study policies described earlier remain unresolved.

### Step 17.3 — Explainable Developer Analytics Dashboard

The existing React developer portal now presents owner-authorized results from the product backend. The workspace retains its ink, teal and amber visual identity and provides Overview, Tasks and Trends, Attempts, Difficulty, Struggle Insights and Recommendations. The shared UTC cohort filters, explicit refresh, project-specific state and cancellation of obsolete requests support consistent navigation and withdrawal updates. Date selection includes the selected end day while the API uses an exclusive end boundary. Backend errors and unavailable measurements are presented explicitly; task and instrumentation versions remain distinct. An empty project shows setup guidance rather than fabricated measurements.

The Difficulty page presents the frozen StandardScaler and Linear Regression pipeline as an experimental estimator using duration in milliseconds, click count and keypress count. Available and unavailable predictions, raw and display-bounded means, backend-assigned Low, Moderate and High categories, and observations outside the training range are distinguished. The project-defined Step 12 levels use the unrounded raw estimate; display bounding and rounding do not change its category. These estimates are not observed ratings, probabilities or accuracy, and an in-range input does not establish validity on a new website.

Struggle Insights uses a grouped task-and-rule evidence table as the Friction Matrix equivalent. It does not treat an absent group as an evaluated zero or sum overlapping rules as distinct attempts. Recommendations retain the existing investigation priority, task-scope affected and eligible denominators, partial-evidence and limited-support cautions, and capped reference disclosures. Evidence Explorer links safe supporting references to authorized individual attempts. Attempt details separate outcome from processing, show available feature measurements and model or detector provenance, and use the existing CSRF-protected retry where applicable. Unavailable features are not converted into observed zeroes. Cohort filters and output filters have different roles: filtering recommendation output does not change the eligible denominator.

An integrated real-browser software test used an isolated schema-version-2 product database, the actual SDK, an authorized developer portal and a fictional admission fixture. One ordinary attempt had 10,239 ms duration, 6 clicks and 15 keypresses; its raw frozen-model prediction was 1.6487723170115878. A separate repeated-click attempt produced R01 and R02 findings and an REC01 investigation recommendation. A configuration without a required predictor reported prediction unavailable. The disposable store contained four attempts, 58 events and three analytics records before visitor withdrawal and zero of each afterward. The test checked refreshed dashboard results, supporting evidence, project isolation, session restoration and logout. These are software observations, not independent human research or a model performance evaluation.

The integrated browser run, portal TypeScript and production build, and focused SDK installation example test passed. The browser workflow inspected representative desktop, tablet and mobile widths from 320 to 1440 pixels, keyboard access, contained analytical table scrolling, loading, error recovery and empty states. Safe fixture screenshots are generated in the Git-ignored `frictionmap_sdk/test-results/screenshots` directory. The interface uses visible status, labels, control and recovery paths, consistent navigation, contextual explanations and non-colour-only information; these checks are not formal accessibility certification or independent usability feedback. Earlier unaffected backend, SDK and historical analytical verification remains documented in the preceding sections.

All 34 prepared-data hashes and 17 handoff hashes matched; the historical study database, frozen Linear and Dummy artifacts and Step 11 selection lock retained their trusted hashes. The original model was neither retrained nor evaluated again on its held-out set. The local startup and reproducible fixture are documented in the portal and SDK READMEs; `product_backend/STEP17_INTEGRATION.md` provides the separate-client handoff. An independent client was subsequently integrated in Step 18. Genuine human study, external model validation, research approvals and retention policies remain future work. This prototype does not establish production security or legal compliance.

### Step 17.3 — Difficulty result presentation refinement

Following manual review, the Overview and Difficulty pages emphasize the mean bounded prediction on the 1–7 display scale, the number of available predictions and a segmented scale. The descriptive Low, Moderate or High range is determined from the unrounded mean using boundaries of 3.5 and 4.5; an inequality is shown when ordinary rounding would cross a boundary. This range describes the mean of available instrumented task estimates and is not a backend-assigned classification of a whole website. Prediction coverage, out-of-training-range counts and the limitations of external validity remain visible. Technical details retain the mean raw output and explain that unrestricted linear regression can predict outside the original scale.

The distribution displays backend-assigned individual categories with counts and percentages among available predictions. Individual attempt details emphasize the backend-provided display score and category, while preserving raw output and available features. The attempt-list API supplies a category but not an individual numerical score; the detail view supplies the latter when available. No backend calculation, model, interpretation policy or saved prediction was changed. A targeted browser check used synthetic UI-only responses to verify boundary labels, gauge placement, unavailable states, raw and bounded presentation, distribution, extrapolation, four responsive widths and the three affected portal views. Its ignored screenshots illustrate the interface and are not research results.

Final integrated browser verification passed with an isolated database and temporary portal build. One software-fixture attempt (10,114 ms, 6 clicks, 15 keypresses) returned raw prediction 1.6473490109620585, display score 1.65 and Low. Two of four attempts had predictions; their mean bounded score was 1.6596476129781468 and one used an out-of-range input. Dashboard values matched authorized API responses. Withdrawal removed the four attempts, 58 events and three analytics records, leaving the score unavailable. Selected interface edge cases used mocked responses. These checks are not human research or a new model evaluation.

## Step 18 — Independent Client Website and Local Integration

DeskSpace is a separate Vite and TypeScript client with its own origin, package lock, visual identity and locally drawn workspace illustrations. It provides a searchable fictional catalogue, filters, details, simulated reservation and review, confirmation, cancellation and optional analytics preferences. Reservations are held only in the page session; there is no real booking, payment or customer database. The site remains usable when analytics are declined, unavailable or withdrawn. It uses the existing versioned SDK through its public configuration and consent, task, semantic hook, finalization and withdrawal methods. The exact task and element registration manifest and local setup are in `client_demo/README.md`.

The two registered tasks are `workspace_discovery`, from catalogue entry to selecting a workspace, and `workspace_booking`, from starting a reservation to confirming it. The booking task records supported validation, submission and ordered-step transitions; leaving an active task uses the supported abandoned outcome. Catalogue selection controls share one static semantic identifier rather than sending workspace or input content. The client does not send typed values, key identities, page text, full URLs or developer credentials as SDK events. The visitor credential remains in memory; reload or tab closure can prevent later withdrawal, and server deletion does not guarantee removal of backups.

An isolated real-browser integration registered DeskSpace through the actual developer portal, configured both tasks and used the delivered SDK. A discovery attempt produced 9,836 ms, 4 clicks and 16 keypresses; all three were within the observed Eyenalyzer training ranges and direct frozen-model inference matched the raw prediction 1.6405006852482882, displayed as 1.64 and Low. A booking attempt produced 568 ms, 8 clicks and 0 keypresses, raw prediction 1.6668819582441654 and display 1.67, Low. Its duration was below the observed 8,655 ms training minimum, so the existing extrapolation warning applied. These are fictional software interactions and estimates, not human ratings or external scientific validation.

The booking example produced R01, R02, R03, R04, R05 and R08 findings and REC01 through REC05 investigation suggestions. A separate configuration without keydown correctly reported an unavailable keypress predictor while retaining supported click analysis. The test checked actual dashboard values, recommendation denominators and evidence links, task filtering, project isolation and unauthorized access. Before withdrawal the first software session contained two completed attempts, 77 events and two analytics records. A separate visitor session was withdrawn without deleting those attempts; after the first session was withdrawn, no attempts remained. An interrupted withdrawal was reported as unconfirmed until a retry was acknowledged. SDK delivery timeout did not prevent a fictional booking or cancellation.

The client dependency installation, TypeScript check, production build, dependency tree and isolated browser integration passed. Browser checks covered representative 320–1440 pixel layouts, keyboard navigation, validation and recovery; screenshots are generated under the ignored `client_demo/test-results/screenshots` directory. These checks do not establish formal accessibility conformance or independent usability findings. The prepared-data and handoff manifests matched 34 and 17 hashes respectively, and the historical database, frozen models and selection lock matched their trusted hashes. Existing backend, SDK and historical analytical tests were credited without repeating unaffected suites. No model was retrained or evaluated again on the locked test set.

The local prototype still needs separate consideration of HTTPS, persistent hosted storage, access controls, secrets, approved origins, research permissions, retention and backup policies, and independent evaluation before deployment or genuine research. The historical study database and private test outputs must not be deployed. The local SDK artifact and frozen model are ignored by Git and require a trusted transfer or reproducible build as documented in the handoff.

## Final Responsive Interface Audit

The developer portal and the independent DeskSpace client were inspected using Chromium and disposable software-test data. The audit exercised 37 application states, including authentication and errors, read-only sessions and confirmation dialogs, project setup and long identifiers, SDK installation, populated analytics and evidence, attempt details, withdrawal, and the DeskSpace discovery, reservation, validation, cancellation and privacy journeys. The complete viewport matrix was 320 x 568, 360 x 800, 375 x 812, 390 x 844, 430 x 932, 768 x 1024, 1024 x 768, 1280 x 720, 1366 x 768, 1440 x 900, 1920 x 1080 and 2560 x 1440 pixels. Landscape, a 320 x 320 short viewport and additional widths around the 650, 760, 768 and 1000 pixel breakpoints were also checked.

The review found that the project-creation progress strip concealed later steps horizontally on narrow mobile screens, and that a fixed progress column left the adjacent form unnecessarily narrow on tablets. The shared setup styles now wrap the steps on mobile and place them above the form between 761 and 900 pixels. The permanent isolated browser regression reports 985 responsive assertions with no failures, including document overflow, setup-step visibility, field width, dialog fit and mobile navigation. It also verifies the existing client-to-SDK-to-dashboard workflow. The SDK installation and difficulty-presentation checks, client typecheck and production builds passed. The 34 prepared-data hashes and 17 handoff hashes matched, and the historical database, frozen model artifacts and selection lock retained their trusted hashes.

These checks used emulated viewports and fictional interactions, not human research or scientific model validation. Firefox and WebKit were not installed, and actual browser zoom and physical devices were not verified. Representative screenshots are kept in the ignored `client_demo/test-results/screenshots/responsive/` directory. This practical interface review does not constitute accessibility certification.

## Deployment preparation — local implementation and verification

The selected academic demonstration architecture uses a single Render Free product service and a separate Vercel Hobby DeskSpace site, with fictional interactions only. Render Free's ephemeral filesystem loses the product database on restart, redeployment and idle spin-down; accounts, projects, public integration IDs and recorded analytics must then be recreated. Free instances provide 512 MB memory and 0.1 CPU. Render documents an approximately one-minute wake-up after idle spin-down, which exceeds DeskSpace's existing four-second SDK-loading and configuration timeouts. A manual warm-up is a possible operational mitigation, not proof of reliable cold-start capture.

The multi-stage Linux container builds the portal and SDK, serves them with the product API, and loads the hash-verified frozen model and its metadata without including research datasets. Hosted startup requires explicitly selected temporary storage or an actual persistent mount and rejects incompatible databases. A readiness route checks the database, model, metadata and assets. The existing local development path and full research-side model verification remain available. A Render Free-specific mode relies on Render's documented managed HTTPS ingress and prohibition on incoming private-network connections to Free services. It requires the exact service origin, disables forwarded-header processing and uses shared authentication and ingestion rate-limit buckets. Secure cookies, CSRF and origin checks remain in place. This mode is not suitable for a directly exposed container or other hosting environments; the independently configured trusted-proxy mode remains available separately. Actual Render HTTPS and cold-start behavior remain to be verified during live deployment.

The original Eyenalyzer source was identified as Lisa Grabinger, Empirical data on the usability of eyenalyzer, version 1 (2024), DOI `10.5281/zenodo.14287285`, licensed under CC BY 4.0. The source archive's published checksum and all five workbook SHA-256 values matched the project's recorded original-source manifest. FrictionMap adapted the dataset into participant-separated task predictors and seven-level difficulty ratings and trained the frozen StandardScaler–Linear Regression pipeline. With the project owner's approval, only the hash-matching trained inference artifact and required metadata are provided for deployment; `deployment/MODEL_NOTICE.md` records attribution and adaptations.

In isolated Linux containers limited to 512 MB and 0.1 CPU, the verified HTTPS software-fixture run sampled a 140.4 MiB memory peak across 95 samples, and a separate DeskSpace browser workflow sampled a 164.1 MiB peak across 96 samples; neither observed an out-of-memory termination. Initial readiness took approximately 117 and 109 seconds respectively on this machine. The browser run used the actual built portal, SDK and DeskSpace with a loopback proxy that simulated the HTTPS scheme and portal Origin; it did not verify browser TLS against a live hosted origin. It completed both tasks, displayed actual predictions and evidence, and verified withdrawal. The separate HTTPS API run verified its local test certificate and passed prediction, rule, recommendation, developer-isolation and withdrawal checks. A mounted disposable database retained the same developer, project and attempt counts after container replacement; an independent explicitly temporary database startup also passed. Observed dashboard requests in the browser run reached approximately five seconds. These observations are not measurements of live Render, a sustained-load test or proof that unsampled memory peaks cannot exceed the recorded values. The operational guide records remaining proxy and hosting checks. The historical study database, frozen models, selection lock and training datasets were not changed, and the model has not been independently validated on DeskSpace.

An additional isolated, read-only profile of the fictional API fixtures at the same resource limits measured model verification and deserialization at 41.6 seconds after imports. On two small fixtures, feature extraction ranged from 2.4 to 81.4 ms, prediction from 0.1 to 672.7 ms, detection from 0.1 to 0.4 ms and recommendation generation from 1.7 to 3.7 ms. The larger fixture yielded two findings and one recommendation; its unavailable predictor remained unavailable. A 156.8 MiB process high-water mark and output parity with the retained fictional analytics were observed. A separate container used 121.3 MiB after ten quiet seconds. These are single runs, not latency distributions or evidence about real users.

After the full constrained workflows, a narrow frontend-fallback correction ensured `/api` returned 404. The rebuilt final image passed a targeted HTTPS route check at 0.5 CPU and 512 MB, with readiness in 21.7 seconds; the full 0.1-CPU browser workflow was not repeated after this route-only correction. A separate final-image test used a disposable named Docker volume at 0.5 CPU and 512 MB; a fictional developer record remained present after container replacement. This does not establish Render disk behavior. No paid hosting was selected or purchased.

Following the Render Free hosting correction, a rebuilt image ran with 0.1 CPU and 512 MB using a fictional disposable database and a certificate-verified local HTTPS proxy. Readiness took 62.8 seconds; peak sampled container memory was 150.4 MiB across 27 samples, without an observed out-of-memory termination. The portal and SDK were available, `/api` returned 404, and normal, friction and missing-predictor fixtures produced their expected inference and analytics results. The focused hosted security, authentication, ingestion and prediction tests passed 74 tests with one non-blocking TestClient deprecation warning. Simulated platform variables and a local proxy do not verify actual Render ingress or browser HTTPS; these remain live-deployment checks.
