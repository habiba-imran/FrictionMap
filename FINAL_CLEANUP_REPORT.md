# FrictionMap final workspace cleanup

The migration is physical and complete. The root now contains only `datasets/`, `scripts/`, `demo_website/`, `docs/`, `handoff/`, `archive/`, `README.md`, `requirements.txt` and this report. No permanent compatibility directories or source-delegation wrappers remain. No datasets were regenerated, relabeled or merged; no model was trained.

## Reversible checkpoint

Before relocation, 9,100 readable workspace files were saved in `archive/checkpoints/complete-before-cleanup.zip`, including code, data, reports, dependencies and test evidence. ZIP contents passed integrity checking and the archive SHA-256 is `e04850fb0e9395584df2d3b4fdb4a616b63d58de7896a2ca464a2a0360e482a2`. `archive/checkpoints/restorepoint.json` records every included file hash. A redundant second checkpoint with identical entry checksums/sizes was removed; one verified checkpoint remains.

One OS-ACL-restricted generated test subtree could not be enumerated or deleted, including outside the execution sandbox. It was **not discarded or permission-reset**. Its intact remaining ancestor was renamed to `archive/restricted_test_cache/legacy_synthetic_remainder/`; original restricted relative subtree: `test_runs/unit-25b2b9f1-5a3b-4039-ba71-1d372965c443`. This is the explicit checkpoint exception: unreadable cache contents are preserved by a reversible directory rename, while the ZIP covers readable files. No research dataset or runtime dependency is blocked by it. See `docs/cleanup/restricted_cache.json`.

To restore into a new empty destination, use `python scripts/organization/restore_checkpoint.py --destination <new-directory>`. Add `--include-restricted-cache` to reverse the intact quarantine by moving that ancestor into the restored tree before ZIP extraction. Existing destinations are rejected and every extracted readable file is verified. Restore execution was not performed because it would recreate a redundant original workspace; archive integrity and hashes were verified.

## Actual relocations and canonical implementations

| Before | Now |
| --- | --- |
| data/data/*.xlsx | datasets/original/eyenalyzer/*.xlsx |
| root v1.csv | datasets/original/dux/v1.csv |
| frictionmap/collection-app | demo_website (frontend, backend, tracker, tests, locks and installed dependencies) |
| frictionmap/analysis/common.py | scripts/research_common.py |
| frictionmap/analysis/inspect_*.py | scripts/dataset_inspection/ (actual implementations) |
| frictionmap/analysis/feature_extraction.py | scripts/feature_engineering/feature_extraction.py |
| frictionmap/analysis/verify_outputs.py | scripts/validation/verify_outputs.py |
| ml_data_preparation preparation/verifier | scripts/preprocessing/prepare_datasets.py and verify_prepared.py |
| synthetic_dataset/generator policies, scenarios, runner, quality and tests | scripts/synthetic_generation/ |
| frictionmap/processed | datasets/research/processed, with four byte-identical final-table duplicates removed |
| historical collection exports/reports | archive/collection_prototype_exports and archive/research_reports |
| previous organization evidence | archive/previous_organization |
| full original synthetic run history | archive/synthetic_provenance.zip |

The 49 initial file/folder relocations are enumerated in `docs/cleanup/relocations.json`. `complete_file_audit.json` classifies all 9,100 checkpoint entries, recording original/current hashes for retained or patched source and canonical targets for duplicate data. The audit summary is `{"retired_or_archived_snapshot": 219, "updated_source_or_test_evidence": 57, "relocated": 8699, "unchanged": 64, "removed_byte_identical_working_duplicate": 57, "removed_generated_cache": 4}`. These categories include installed dependencies and test evidence, not only project source. Current source hashes can change intentionally during import/path migration; immutable dataset hashes must not.

## Deletion and archive decisions

All five old roots and both obsolete root reports were removed only after the pre-removal gates passed. Unique pending historical files were archived and checked member-by-member before removal; byte-identical data copies were matched to canonical files. The final removal log records 165 historical files archived before deletion and four redundant research CSVs removed. The complete checkpoint audit additionally identifies 57 original byte-identical working duplicates and four generated-cache files. These are distinct audit scopes, not additive deletion totals. Full lists are `file_classification_and_deletions.json` and `complete_file_audit.json`.

Retired preparation/package builders and report-generation helpers remain in `archive/legacy_precleanup.zip`, `retired_helpers.zip` and `migration_tools.zip`; original reports remain in historical archives. Frozen generator source snapshots and failed-run evidence remain unchanged inside synthetic provenance. There is one active implementation of inspection, feature extraction, preprocessing and browser generation. The independently transferable handoff necessarily includes its own loader, schema and independent validator; it does not depend on source-tree imports.

## Imports, storage and configuration

The API now imports the shared burst primitive through `scripts/feature_engineering`; frontend/tracker relationships remain inside the app. Research scripts import `scripts/research_common.py` with explicit relocated paths. Preparation requires a new `--output` directory and does not default to writing frozen final CSVs. Future generation uses `datasets/simulation_runs/`, with a new validated pilot required for relocated generator hashes. Historical pilot fingerprints were not falsified or rewritten. Generator execution was not performed during cleanup.

The app's default database is `demo_website/data/study.sqlite`; its default export is `demo_website/exports/`. Environment overrides still isolate software tests. Existing raw-data and feature preservation baselines retain the original expected data hashes under their new logical paths. CSV values, including historical provenance strings, are not rewritten merely to change paths; verification resolves historical inventory names to canonical sources.

## Final verification after old-directory removal

| Check | Actual result |
| --- | --- |
| Canonical raw/final/handoff hashes | 40 immutable file hashes match the checkpoint |
| Eyenalyzer locked split | 429 train / 104 test; 33 / 8 groups; zero participant overlap |
| DUX prepared tables | 36 session / 3,695 element / 1,163 transition rows unchanged |
| Synthetic task data | 500 valid attempts, 250 seeded contexts, 60,922 events unchanged |
| Feature verification | All 19 independently recalculated against canonical events |
| Human-label separation | No numeric synthetic human difficulty ratings |
| Python/research checks | Backend imports, script entry points, source reconciliation and safe-column DUX reread passed |
| Generator static checks | Deterministic plan tests and strict TypeScript compilation passed; no generation |
| Demo build from relocated directory | TypeScript/Vite production build passed |
| Backend suite after old roots removed | 29 passed in 7.08 seconds |
| Playwright suite after old roots removed | 10 passed; 0 failed, 0 skipped, 0 flaky |
| Handoff independence | Loader/oracle passed from temporary transferred folder with cleared PYTHONPATH |
| Current documentation links | No broken local Markdown links |

Full commands/results are in `docs/cleanup/execution_results.json`, `post_removal_playwright.json`, `research_verification.json`, `transfer_test.json` and `validation.json`. Backend tests emit a Starlette/httpx deprecation warning; Node emits a color-environment warning. Both suites passed using authorized loopback networking. Existing app Python does not include openpyxl; Excel checks used the installed research interpreter. No unresolved functional dependency remains.

## Remaining intentional content

The raw dataset has one authoritative working copy. Required final datasets appear once in the main project and once in the independent handoff. ZIP backups/historical evidence are immutable recovery/provenance, not alternate working versions. App dependencies (`.venv`, `node_modules`) and build assets remain because the local app uses them. Supporting research diagnostics have different purposes from final training tables. The restricted generated test cache remains quarantined under archive because OS permissions prevent safe deletion. It is not on any runtime or data-loading path.
