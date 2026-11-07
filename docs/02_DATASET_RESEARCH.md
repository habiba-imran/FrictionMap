# Dataset selection and evidence
| Source | Original format and grain | Final observations | Label meaning | Appropriate use |
| --- | --- | --- | --- | --- |
| Eyenalyzer | Five Excel workbooks; performance grain participant/subtask | 533 tasks, 41 people, 13 subtasks | Seven ordered verbal difficulty categories | Limited supervised baseline with three predictors |
| DUX | Tab-delimited `v1.csv`, 590,738 rows and 41 columns | 36 observed sessions; 3,695 session-element rows; 1,163 transition rows | Emotion/experimental context is not verified difficulty | Behavioral, sequence and feature analysis |
| Custom synthetic | SDK events from the real React/FastAPI study | 500 tasks, 250 seeded contexts, 60,922 events | Optional preassigned simulation condition; all human ratings missing | Collection validation and simulated-condition experiments |

Eyenalyzer was selected because its performance table links durations and interaction counts to independently reported difficulty. Its weakness is limited behavior detail and only 40 positive labels. DUX was selected because timestamped UI interactions support richer sequence and timing logic; it has no independently reported task difficulty or reliable task boundaries. Neither alone supports both the rich task-level SDK features and the intended human target.

Synthetic data supplements software validation and controlled behavior research while recruitment is limited. It does not replace real participants. No public label was transferred to simulated observations, and no unified difficulty target was constructed. Sources: archived original dataset report, Eyenalyzer/DUX analyses, handoff quality report, and synthetic quality report. No predictive accuracy has been measured.

## Final physical migration

The physical cleanup supersedes earlier staged-retention decisions. Original workbooks are now in `datasets/original/eyenalyzer/`, DUX in `datasets/original/dux/v1.csv`, working app code in `demo_website/`, and actual research/generation implementations in `scripts/`. Final dataset values and locked splits are unchanged. Historical reports and run provenance are archived, not active compatibility trees. See the root `FINAL_CLEANUP_REPORT.md` and `docs/cleanup/` for fresh verification. Commands to regenerate data remain opt-in; no research data was regenerated during cleanup.

## Verified final cleanup

The legacy root directories have been physically removed. Post-removal verification passed: 29 backend tests, 10 browser tests, 40 immutable data hashes, all 19 synthetic features and the independently transferred handoff. The only filesystem exception is an OS-restricted generated test-cache ancestor preserved intact under archive; it is unused by the app and datasets. See root FINAL_CLEANUP_REPORT.md and docs/cleanup for complete evidence. No new research data or models were generated.
