# Project overview
FrictionMap studies whether behavioral interaction features can help identify reported task difficulty. The proposed system combines a browser tracker, task-level feature extraction, classical classification and developer-facing findings. This preparation phase delivers data and a collection prototype; model fitting remains Zainab's responsibility.

The contribution comprises source inspection, privacy-conscious cleaning, explicit feature semantics, a frozen participant split, a controlled form experiment, real browser automation, independent event replay checks and a portable handoff. Three populations and observational grains remain separate. Eyenalyzer supplies real reported task difficulty; DUX supplies unlabeled interaction sequences; the custom dataset supplies automated experimental interactions with a separate assigned condition.

Start with `docs/FINAL_DATA_PREPARATION_REPORT.md`. Zainab starts with `handoff/zainab/README.md`. Historical reports are indexed under `archive/previous_reports/`; their earlier counts are not current final statistics.

## Final physical migration

The physical cleanup supersedes earlier staged-retention decisions. Original workbooks are now in `datasets/original/eyenalyzer/`, DUX in `datasets/original/dux/v1.csv`, working app code in `demo_website/`, and actual research/generation implementations in `scripts/`. Final dataset values and locked splits are unchanged. Historical reports and run provenance are archived, not active compatibility trees. See the root `FINAL_CLEANUP_REPORT.md` and `docs/cleanup/` for fresh verification. Commands to regenerate data remain opt-in; no research data was regenerated during cleanup.

## Verified final cleanup

The legacy root directories have been physically removed. Post-removal verification passed: 29 backend tests, 10 browser tests, 40 immutable data hashes, all 19 synthetic features and the independently transferred handoff. The only filesystem exception is an OS-restricted generated test-cache ancestor preserved intact under archive; it is unused by the app and datasets. See root FINAL_CLEANUP_REPORT.md and docs/cleanup for complete evidence. No new research data or models were generated.
