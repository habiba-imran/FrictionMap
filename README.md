# FrictionMap
Website interaction difficulty research: preserved public datasets, a privacy-conscious form experiment, and independently verified synthetic browser data. Model training belongs to Zainab.

Start with [the academic report](docs/FINAL_DATA_PREPARATION_REPORT.md), [final cleanup verification](FINAL_CLEANUP_REPORT.md), or [Zainab's handoff](handoff/zainab/README.md).

| Folder | Authoritative content |
| --- | --- |
| datasets/original | Five Eyenalyzer workbooks and DUX TSV, one working copy each |
| datasets/final | Locked Eyenalyzer split, DUX tables and 500 synthetic attempts |
| datasets/research/processed | Supporting original research diagnostics |
| scripts | Actual inspection, preparation, feature extraction, generation and validation code |
| demo_website | Working React frontend, FastAPI backend, tracker and tests |
| docs | Current academic documentation and cleanup evidence |
| handoff/zainab | Independently usable final data, loaders, dictionary and oracle |
| archive | Historical reports, frozen synthetic provenance and reversible checkpoint |

## Research setup and validation

The GitHub checkout includes code, current documentation, prepared content-free features, the synthetic dataset and the standalone handoff. Raw public-data files and local recovery archives are excluded. Their expected checksums are in `datasets/source_manifest.json`. Obtain originals separately subject to their source terms and place them under `datasets/original/` to reproduce research inspection. `validate_project.py` verifies distributed datasets without the raw files; add `--require-originals` to require and verify the complete local source collection. No backup archive is required for checkout validation.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe scripts/validation/validate_project.py
.\.venv\Scripts\python.exe handoff/zainab/scripts/load_datasets.py
```
On this workstation `demo_website/.venv/Scripts/python.exe` supports final CSV checks. Excel inspection additionally requires openpyxl from root requirements. To inspect or extract in a new scratch folder, use the actual scripts under `scripts/dataset_inspection` and `scripts/feature_engineering` with `--input-root datasets/original --output-root scratch/research`. Preparation rebuilding requires `scripts/preprocessing/prepare_datasets.py --output scratch/new-preparation`; never overwrite the locked split.

## Demo setup
```powershell
Push-Location demo_website
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
npm.cmd ci
node node_modules/playwright/cli.js install chromium
Pop-Location
```
Two terminals from the root:
```powershell
.\demo_website\run.ps1 backend
.\demo_website\run.ps1 frontend
```
Open http://127.0.0.1:5173. Use fictional information. Local data defaults to `demo_website/data/study.sqlite`, exports to `demo_website/exports`; override FRICTIONMAP_DB/FRICTIONMAP_EXPORT_DIR for isolated testing. Build with `run.ps1 build`; run the 10 browser tests with `run.ps1 test` and backend tests from demo_website using `.venv/Scripts/python.exe -B -m pytest tests/test_backend.py`.

## Optional future synthetic generation
See [the actual generator instructions](scripts/synthetic_generation/README.md). Existing 500-task research data stays immutable. Future runs use `datasets/simulation_runs/` and require a new validated pilot for relocated generator code. No model training or research-data regeneration was performed during cleanup. Eyenalyzer real difficulty, DUX unlabeled behavior and assigned synthetic conditions remain separate.
