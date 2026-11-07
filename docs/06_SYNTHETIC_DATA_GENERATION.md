# Synthetic generation methodology
The unchanged experimental website has fictional profile registration and a three-step appointment task. Both have clear A and confusing B interfaces with equivalent valid inputs and success conditions. Consent/setup precedes instructions. The task clock begins on first eligible form interaction; survey events are excluded. Each simulated participant receives both families, one A and one B, with backend four-block order counterbalancing.

Playwright policies are experienced, average, careful, impatient, confused and recovering. These names describe simulation policies, not measured psychological or demographic categories. Bounded nonuniform delays vary typing, pauses, reading, clicking, revisits, validation cycles, repeated help clicks, scrolling, backtracking and outcomes. Wide attempt-level pace variation overlaps policies. Native date/select actions have different keydown semantics from text typing. Real browser actions trigger the existing SDK; no event rows or predictor values are invented.

The selected 50-attempt pilot contains 25 seeded contexts and 6,572 events. It passed all gates before a final fresh database run with seed 20261219, six concurrent contexts and an actual 120,000 ms timeout. Final output has 500 valid attempts from 250 seeded contexts, 60,922 events, 456 completions, 34 abandonments and 10 planned timeouts. Pilot seed is 20261107. UUIDs and measured timing are not byte-reproducible; saved parameters, task seeds, code snapshots and logs reproduce the planned policies and actions.

Optional conditions are assigned before execution: 0 routine; 1 review_pressure. The latter increases error/revisit probabilities by 0.08 and backtracking by 0.06 while sharing overlapping ranges. Conditions are balanced 250/250 and stored in `simulation_conditions.csv`, outside predictors. They are not Eyenalyzer difficulty or custom human ratings. All human difficulty columns are null.

An earlier run stalled at the survey transition after a durable completion. It was stopped and retained separately. The runner was changed to retry saving or recover the UI only after confirming a terminal task, then re-piloted. One selected-run POST reported net::ERR_NO_BUFFER_SPACE; subsequent completion and independent sequence checks passed. OS cause was not established.

Eyenalyzer and DUX numeric ranges informed plausibility review, not distribution fitting. Policy probabilities and timing bounds remain assumptions. Native controls, fixed text, limited task templates, headless execution and machine load limit human realism. Detailed distributions, correlations and provenance remain in `archive/synthetic_provenance.zip (reports/ member)`.

Generation is optional and was not executed during organization:
```powershell
node scripts/synthetic_generation/run_generation.ts --stage pilot --attempts 50 --seed 20261107 --concurrency 4
node scripts/synthetic_generation/run_generation.ts --stage final --attempts 500 --seed 20261219 --concurrency 6
```
Use the canonical generator README for dependencies and isolated database rules. Final generation refuses an unvalidated or changed-generator pilot.

## Final physical migration

The physical cleanup supersedes earlier staged-retention decisions. Original workbooks are now in `datasets/original/eyenalyzer/`, DUX in `datasets/original/dux/v1.csv`, working app code in `demo_website/`, and actual research/generation implementations in `scripts/`. Final dataset values and locked splits are unchanged. Historical reports and run provenance are archived, not active compatibility trees. See the root `FINAL_CLEANUP_REPORT.md` and `docs/cleanup/` for fresh verification. Commands to regenerate data remain opt-in; no research data was regenerated during cleanup.

## Verified final cleanup

The legacy root directories have been physically removed. Post-removal verification passed: 29 backend tests, 10 browser tests, 40 immutable data hashes, all 19 synthetic features and the independently transferred handoff. The only filesystem exception is an OS-restricted generated test-cache ancestor preserved intact under archive; it is unused by the app and datasets. See root FINAL_CLEANUP_REPORT.md and docs/cleanup for complete evidence. No new research data or models were generated.
