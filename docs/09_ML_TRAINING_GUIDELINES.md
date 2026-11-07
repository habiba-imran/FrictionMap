# Training handoff and label definitions
## Eyenalyzer
Use duration_ms, click_count and keypress_count as initial X. The original categories in increasing difficulty are very easy, easy, rather easy, indecisive, rather difficult, difficult, very difficult. Primary y=1 for the last three; y=0 for the first four. Thus the neutral/indecisive category is included in the lower class by the documented operational threshold, not proven ease. Totals are 493/40. A strict alternative exists historically but must not silently replace this target.

Preserve the locked 429/104 split and use participant-grouped validation within training. The test set has only eight positive observations, so accuracy alone is misleading. Zainab should assess recall, precision, F1, balanced accuracy and precision-recall behavior with group-aware uncertainty. These are recommendations, not reported results. Fit scaling, imputation, resampling and feature selection on training folds only.

## DUX
Load its three grains separately. No verified difficulty y exists. Session features support descriptive behavior analysis; element tables and transition counts must not be treated as independently labeled tasks. Keep source/session/element hashes/from_type/to_type as grouping or identity metadata. The full dictionary identifies numerical candidates and quality diagnostics. Do not use emotion labels as difficulty.

## Custom synthetic
The 19 predictors are explicitly listed in `FEATURE_DICTIONARY.md` and the loader's PREDICTORS allowlist. Keep difficulty_rating_1_5 and difficulty_binary null. If an explicit simulated-condition experiment is chosen, use the separately joined simulated_friction_condition as y, group by participant_id and report the task as simulated-condition recognition. There is no real human difficulty target. Both tasks per seeded participant belong in the same fold.

Exclude identifiers, profiles, seeds, parameters, scenario, variant, task/order, outcome, event-count/quality flags, versions, condition names and every label from X. Check task/variant held-out generalization; null backtracking and mandatory typing reveal task structure. Drop constant/redundant candidates only through a documented training-side choice. Do not merge sources or build a unified difficulty label.

Loading utilities return X, y (human Eyenalyzer or explicitly synthetic condition), groups and metadata as separate objects. No loader trains, scales or imputes values. Final human collection would use independent 1–5 ratings, with 4–5 mapped high and skipped ratings missing; that mapping does not reinterpret Eyenalyzer's original scale.

## Final physical migration

The physical cleanup supersedes earlier staged-retention decisions. Original workbooks are now in `datasets/original/eyenalyzer/`, DUX in `datasets/original/dux/v1.csv`, working app code in `demo_website/`, and actual research/generation implementations in `scripts/`. Final dataset values and locked splits are unchanged. Historical reports and run provenance are archived, not active compatibility trees. See the root `FINAL_CLEANUP_REPORT.md` and `docs/cleanup/` for fresh verification. Commands to regenerate data remain opt-in; no research data was regenerated during cleanup.

## Verified final cleanup

The legacy root directories have been physically removed. Post-removal verification passed: 29 backend tests, 10 browser tests, 40 immutable data hashes, all 19 synthetic features and the independently transferred handoff. The only filesystem exception is an OS-restricted generated test-cache ancestor preserved intact under archive; it is unused by the app and datasets. See root FINAL_CLEANUP_REPORT.md and docs/cleanup for complete evidence. No new research data or models were generated.
