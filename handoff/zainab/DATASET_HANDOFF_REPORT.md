# Final dataset handoff
| Source | Ready content | Label/use |
| --- | --- | --- |
| Eyenalyzer | 429 training and 104 test tasks; row-aligned split metadata and 533-row provenance table | Real verbal difficulty mapped to binary; three baseline predictors |
| DUX | 36 session, 3,695 session-element, 1,163 transition rows | Unlabeled behavioral/sequence analysis |
| Synthetic | 500 valid attempts, 250 seeded contexts, 60,922 events, metadata and separate 250/250 conditions | Simulated-condition experiments/system tests; no human difficulty ratings |

Outcomes: 456 completed, 34 abandoned, 10 planned timeouts. All 19 features are independently replay-verified where applicable; profile backtracking has 250 expected nulls. Hidden time is constant zero. No missing core feature cells or invalid final captures exist. An earlier interrupted run and the 50-task pilot are excluded from the handoff. No new labels, model training or learned transformations were created during organization.

Files are under `datasets/eyenalyzer`, `datasets/dux`, `datasets/synthetic`; full documentation is in `documentation`. `manifest.json` records every dataset CSV hash. `scripts/validate_package.py` checks hashes, locked split, labels, no participant overlap, DUX shape, synthetic separation and independent 19-feature replay. `validation/package_validation.json` records the actual execution result. `provenance` preserves source quality summaries.

Use participant grouping and keep the Eyenalyzer test set locked. Keep sources separate. Fit scaling/imputation/resampling inside training folds. Exclude IDs, all labels, variants, scenarios, seeds, profiles, parameters, outcomes and quality metadata from predictors. Synthetic conditions cannot establish human difficulty prediction. A future consented human study with independent ratings is still required.
