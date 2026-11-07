# Data quality and cleaning decisions
## Eyenalyzer
The workbooks were inspected read-only. `performance.xlsx` contains a complete 41 × 13 participant/subtask grid. There were zero duplicated participant/task keys, missing pairs, missing baseline predictor cells, zero durations or invalid required baseline measurements in the prepared snapshot. All 533 rows were retained, including 283 zero-keypress tasks and numerical extremes. Checking for duplicates did not result in deleting any rows. The preparation guard can reject conflicting keys or invalid fields; those were not found here.

Original ordered text ratings were preserved in sidecar metadata. No unsupported clicks, keypresses or duration values were imputed. Supporting questionnaire, navigation, dialog and info-field workbooks remain at their own grains and were not blindly joined into task predictors. Their structural missingness is documented in the archived workbook inventory and column profiles; a blank supporting-study field is not an absent baseline measurement.

## DUX
The input has 590,738 events across 36 observed sessions. Five exact duplicates and 53 weaker session/timestamp/type/target collisions were reported and retained: equal rows can represent distinct logged interactions, and no reliable event ID proves a retry. Two within-session source-order timestamp regressions occurred, in sessions 17 and 31. Extraction stably sorts by session, numeric timestamp and original source order; timestamp ties retain source order. This is ordering, not deletion or clock reconstruction.

Source columns are event-specific. Keyboard-only or selection-only blanks on other event types are structural and were not globally imputed. Aggregate tables contain no missing cells in the current snapshot. Neither complete aggregate coverage nor emotion values imply difficulty labels. Full original per-column missing counts/percentages remain in `datasets/research/processed/dux_column_profile.csv` and archived inspection reports. No raw typed content, key text or selected values is used in feature extraction.

## Custom synthetic
The final selection retains all 500 attempts: 456 completed, 34 abandoned, 10 timed out. All captures are valid. Core missingness is zero; 250 profile backtracking values are deliberately null because that task has no steps. Other 18 features are populated for every final row. Hidden time is zero throughout and visible time equals elapsed duration. Human ratings are missing in all 500 rows. No outlier clipping, fabricated rating, post-hoc relabeling or row removal was applied.

An earlier interrupted scale-up retained 82 assigned attempts, including incomplete/unstarted streams, outside the selected final data. One transient browser POST buffer error in the selected final run was retained in logs; the affected participant completed both tasks, and independent replay found complete ordered streams. Detailed historical missingness and failed-run provenance are preserved, rather than substituted with final statistics.

## Final physical migration

The physical cleanup supersedes earlier staged-retention decisions. Original workbooks are now in `datasets/original/eyenalyzer/`, DUX in `datasets/original/dux/v1.csv`, working app code in `demo_website/`, and actual research/generation implementations in `scripts/`. Final dataset values and locked splits are unchanged. Historical reports and run provenance are archived, not active compatibility trees. See the root `FINAL_CLEANUP_REPORT.md` and `docs/cleanup/` for fresh verification. Commands to regenerate data remain opt-in; no research data was regenerated during cleanup.

## Verified final cleanup

The legacy root directories have been physically removed. Post-removal verification passed: 29 backend tests, 10 browser tests, 40 immutable data hashes, all 19 synthetic features and the independently transferred handoff. The only filesystem exception is an OS-restricted generated test-cache ancestor preserved intact under archive; it is unused by the app and datasets. See root FINAL_CLEANUP_REPORT.md and docs/cleanup for complete evidence. No new research data or models were generated.
