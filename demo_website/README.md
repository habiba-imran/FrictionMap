# Local experimental website
This directory contains the actual frontend, backend, tracker, tests and dependency manifests. No compatibility wrapper points to an older app tree. Run commands from this directory, or use `run.ps1` from the project root.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
npm.cmd ci
node node_modules/playwright/cli.js install chromium
```
In two terminals: `.venv/Scripts/python.exe -B -m backend.run` and `npm.cmd run dev`. Open http://127.0.0.1:5173. Build: `npm.cmd run build`. Tests: `.venv/Scripts/python.exe -B -m pytest tests/test_backend.py` and `node node_modules/playwright/cli.js test`.

The backend imports the shared burst primitive from `../scripts/feature_engineering/feature_extraction.py`. The browser suite creates isolated SQLite test data and never modifies final research CSVs. The task clock starts at first eligible task interaction; survey events are excluded. Synthetic enrollment disables numeric human ratings. Event schema 1.0 and feature rules custom-1.0 are unchanged.

## Step 13A: software QA only

Genuine pilot and main-study enrollment is **disabled on the server** while institutional requirements, researcher contact, retention, withdrawal deadline and final consent wording remain pending. The versioned consent-policy loader records development placeholders; even an apparently approved local policy file does not enable real enrollment. No permission to recruit is implied. The local device must be controlled by the researcher: Git ignore rules and loopback binding do not secure files against another user of the same operating-system account.

On this workstation, from the repository root, start an isolated QA backend in one PowerShell terminal:

```powershell
Set-Location demo_website
$env:FRICTIONMAP_PHASE = 'qa'
$env:FRICTIONMAP_DB = Join-Path (Get-Location).Path 'private_study\qa\study.sqlite'
..\.venv\Scripts\python.exe -B -m backend.run
```

In a second terminal, from `demo_website`, run `npm.cmd run dev` and open `http://127.0.0.1:5173/?mode=qa`. This is **software QA**, not a genuine human study. The unapproved default page does not enable research enrollment. For synthetic browser tests, use `?mode=synthetic&scenario=smooth`. Existing `run.ps1` expects the separate `demo_website/.venv`; the commands above use the already installed root environment on this workstation. Do not change either environment to load the model into the backend.

Use one tab per QA session. A running task has a server-checked 30-second ownership lease, renewed while the tab is active. A second tab sharing that session displays an active-task message and cannot interrupt the owner. If the original tab closes, reloads, or crashes, its unfinished capture is not reconstructed; choose **Check again** after the interruption is recorded or the lease expires. A very long browser suspension or network outage can also expire the lease and leave a capture incomplete. Ownership tokens are not interaction events or model predictors. The completion screen distinguishes completion of the procedure from interrupted or abandoned tasks; export validation remains necessary to establish capture integrity.

The new QA 1–7 rating has instrument version `eyenalyzer-style-1-7-v1`. Its fourth label, `Indecisive`, may be ambiguous and needs pilot comprehension review. Old 1–5 responses remain a separate historical instrument. Existing old databases are rejected for writable startup and may be exported read-only; the original `data/study.sqlite` is never migrated automatically.

HTTP export routes and the participant export link are disabled. A researcher may export an isolated QA database using the existing local exporter, with an output directory that does **not yet exist**:

```powershell
..\.venv\Scripts\python.exe -B -m backend.exporting --db private_study/qa/study.sqlite --output private_study/qa/export-example
..\.venv\Scripts\python.exe -B -m tests.validate_exports --root private_study/qa/export-example
```

Choose a new private output name each time; existing directories are rejected to prevent overwrites. The saved-CSV validator checks event references, boundaries, core feature arithmetic and rating separation; it writes a verification JSON in the private export directory. It does not prove participant provenance or evaluate model accuracy. Withdrawn QA sessions are excluded from future exports, but existing exports or backups are not automatically deleted. Final human withdrawal and retention policy is still pending.

An offline future evaluation program is at `../scripts/regression_website_validation.py`. It requires a frozen, hash-matched dataset and private coordinator registry plus explicit consent, institutional, analysis and feature-comparability attestations. The program cannot independently prove those attestations or measurement equivalence. No external human metrics exist yet. Keep registries, raw records and output JSON private and ignored by Git; never include names or contact details in the registry.
