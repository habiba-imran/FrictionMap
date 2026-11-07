# Synthetic browser generation
Actual implementations live here. From the project root:
```powershell
node scripts/synthetic_generation/test_plans.ts
node demo_website/node_modules/typescript/bin/tsc -p scripts/synthetic_generation/tsconfig.json
node scripts/synthetic_generation/run_generation.ts --stage pilot --attempts 50 --seed 20261107 --concurrency 4
```
Generation is opt-in and was not executed during cleanup. New runs go to `datasets/simulation_runs/`, each with isolated SQLite, plans, logs and source snapshots. A final run requires a fresh unchanged-generator passing pilot there. Relocated code is not falsely assigned historical pilot fingerprints. The existing immutable 500 rows remain in `datasets/final/synthetic`. All original synthetic run provenance, failed runs, frozen code snapshots and prior reports remain in `archive/synthetic_provenance.zip`. Check finished data with `python scripts/validation/validate_project.py`.
