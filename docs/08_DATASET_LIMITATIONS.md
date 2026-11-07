# Limitations, ethics and unresolved questions
Eyenalyzer has only 41 participant groups, 13 shared subtasks and 40 positive tasks (7.5%). Its seven-category original rating is not the custom five-point survey. The three baseline features omit richer interaction patterns. Holding out participants does not establish generalization to unseen websites/tasks.

DUX has 36 observed sessions, uncertain participant mapping and no instrumented task boundaries or independent difficulty labels. Mouse movement sampling, key press/release semantics and event-specific blanks prevent direct equivalence with SDK counts. Target revisits and position reversals remain proxies. Emotion and experiment context cannot substitute for reported difficulty.

Synthetic data measures scripted browser behavior. Fixed fictional values, repeated templates, simulation probabilities, native input methods and shared policy structure can create shortcuts. Profile/condition/variant/seed/outcome metadata is excluded from X, but task family remains inferable through typing and feature applicability. Descriptive overlap checks cannot rule out multivariate shortcuts. Hidden time is constant and visible duration redundant in this dataset. Abandonment and timeout are outcomes, not independent difficulty judgments.

Raw DUX may contain sensitive values; keep access limited, never inspect/export raw typed content, and use prepared content-free features. The custom SDK records approved element keys, event counts, elapsed timing and approved validation/navigation metadata. No passwords, actual typed text, field values, clipboard data, DOM snapshots, fingerprints or sensitive URLs enter its event database. Only fictional values are used for automation. Ratings are optional and stored after tracking ends.

Before human difficulty claims: conduct a consented pilot, confirm native-control and scroll semantics, preserve repeated-person grouping across enrollments, review accessibility and variant equivalence, then collect independent five-point ratings. Neither simulated-condition recognition nor synthetic holdout accuracy establishes human difficulty prediction. No predictive accuracy was calculated in preparation.

## Final physical migration

The physical cleanup supersedes earlier staged-retention decisions. Original workbooks are now in `datasets/original/eyenalyzer/`, DUX in `datasets/original/dux/v1.csv`, working app code in `demo_website/`, and actual research/generation implementations in `scripts/`. Final dataset values and locked splits are unchanged. Historical reports and run provenance are archived, not active compatibility trees. See the root `FINAL_CLEANUP_REPORT.md` and `docs/cleanup/` for fresh verification. Commands to regenerate data remain opt-in; no research data was regenerated during cleanup.

## Verified final cleanup

The legacy root directories have been physically removed. Post-removal verification passed: 29 backend tests, 10 browser tests, 40 immutable data hashes, all 19 synthetic features and the independently transferred handoff. The only filesystem exception is an OS-restricted generated test-cache ancestor preserved intact under archive; it is unused by the app and datasets. See root FINAL_CLEANUP_REPORT.md and docs/cleanup for complete evidence. No new research data or models were generated.
