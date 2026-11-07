# Preprocessing and reproducibility
## Loading and grouping
Eyenalyzer sheets are loaded using pandas/openpyxl, with participant and subtask keys checked before reshaping performance measures into one task row. Durations and counts become numerical measurements; original ratings remain text metadata. DUX is read in chunks with only permitted feature fields, timestamps converted to numbers, then ordered stably within session. Session IDs are observed groups, not independently verified people. Exact full target hierarchies become SHA-256 identity keys; no semantic DOM or field-content analysis is performed.

Custom events use task_attempt_id as the aggregation key, contiguous sequence_no and elapsed milliseconds from task start. Exactly one start/end and paired submission cycles are verified. Ratings join after feature calculation through a one-to-one attempt key. Features never receive a rating as an input.

## Frozen Eyenalyzer split
The existing split is preserved byte-for-byte: 429 train rows from 33 participants (397 low, 32 high), and 104 test rows from eight participants (96 low, eight high). No participant overlaps. The test participants are P01, P08, P10, P33, P34, P37, P39 and P41. The prior deterministic SHA-256 seed-42 policy selected positive-bearing and all-negative groups to preserve proportional rare-positive support; no model performance selected the split. Row numbers in `eyenalyzer_split_metadata.csv` align each model CSV to source attempt/rating/group metadata. Do not resplit or tune on the locked test set.

## Safe research commands
From the project root, after installing requirements:
```powershell
python scripts/dataset_inspection/inspect_eyenalyzer.py --input-root datasets/original/eyenalyzer --output-root scratch/research
python scripts/dataset_inspection/inspect_dux.py --input-root . --output-root scratch/research --chunksize 17000
python scripts/feature_engineering/feature_extraction.py --source eyenalyzer --input-root datasets/original/eyenalyzer --output-root scratch/research
python handoff/zainab/scripts/load_datasets.py
python scripts/validation/validate_project.py
```
Inspection creates scratch folders; use a new scratch path so historical reports are not overwritten. The DUX inspection performs its feature aggregation using the existing adapter. These commands document reproduction; full public extraction and full synthetic generation were not rerun during organization. Wrapper `--help` paths and final loading/validation are tested separately.

No fitted scaling, learned imputation, PCA, feature selection, class balancing or model training was performed. Such transformations belong inside training folds. Keep valid zeros, preserve non-applicable nulls, quarantine invalid streams, and group evaluation by participant. Historical preparation implementations remain under `archive/legacy_precleanup.zip` and `scripts/preprocessing/`; no duplicate competing preprocessing implementation was introduced.

## Final physical migration

The physical cleanup supersedes earlier staged-retention decisions. Original workbooks are now in `datasets/original/eyenalyzer/`, DUX in `datasets/original/dux/v1.csv`, working app code in `demo_website/`, and actual research/generation implementations in `scripts/`. Final dataset values and locked splits are unchanged. Historical reports and run provenance are archived, not active compatibility trees. See the root `FINAL_CLEANUP_REPORT.md` and `docs/cleanup/` for fresh verification. Commands to regenerate data remain opt-in; no research data was regenerated during cleanup.

## Verified final cleanup

The legacy root directories have been physically removed. Post-removal verification passed: 29 backend tests, 10 browser tests, 40 immutable data hashes, all 19 synthetic features and the independently transferred handoff. The only filesystem exception is an OS-restricted generated test-cache ancestor preserved intact under archive; it is unused by the app and datasets. See root FINAL_CLEANUP_REPORT.md and docs/cleanup for complete evidence. No new research data or models were generated.
