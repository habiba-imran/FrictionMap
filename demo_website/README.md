# Local experimental website
This directory contains the actual frontend, backend, tracker, tests and dependency manifests. No compatibility wrapper points to an older app tree. Run commands from this directory, or use `run.ps1` from the project root.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
npm.cmd ci
node node_modules/playwright/cli.js install chromium
```
In two terminals: `.venv/Scripts/python.exe -B -m backend.run` and `npm.cmd run dev`. Open http://127.0.0.1:5173. Build: `npm.cmd run build`. Tests: `.venv/Scripts/python.exe -B -m pytest tests/test_backend.py` and `node node_modules/playwright/cli.js test`.

The backend imports the shared burst primitive from `../scripts/feature_engineering/feature_extraction.py`. The browser suite creates isolated SQLite test data and never modifies final research CSVs. The task clock starts at first eligible task interaction; survey events are excluded. Synthetic enrollment disables numeric human ratings. Default database is `data/study.sqlite`, default export is `exports/` inside this app. APIs remain loopback-only. Required endpoints and event definitions are documented in the archived original collection-system report, with migrated source paths in the root README. Schema 1.0 and feature rules custom-1.0 are unchanged.
