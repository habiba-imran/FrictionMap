# FrictionMap developer portal

The React/TypeScript/Vite developer portal uses the existing product backend. It provides account access, project setup, origins, versioned task instrumentation, SDK integration guidance and the Step 17.3 analytics workspace. No domain ownership verification or production readiness is claimed.

## Local setup (Windows PowerShell)

From the repository root, start a **new disposable** product database in one terminal:

```powershell
$env:FRICTIONMAP_PRODUCT_ENV = 'development'
$env:FRICTIONMAP_PRODUCT_HOST = '127.0.0.1'
$env:FRICTIONMAP_PRODUCT_PORT = '8010'
$env:FRICTIONMAP_PRODUCT_FRONTEND_ORIGINS = 'http://127.0.0.1:5174'
$env:FRICTIONMAP_PRODUCT_DB = Join-Path $env:TEMP ('frictionmap-portal-' + [guid]::NewGuid().ToString('N') + '.sqlite')
.\.venv\Scripts\python.exe -B -m product_backend.manage init-ingestion-v2-fresh
.\.venv\Scripts\python.exe -B -m product_backend.run
```

In a second terminal:

```powershell
Set-Location developer_portal
npm.cmd ci
npm.cmd run dev
```

Open `http://127.0.0.1:5174`. The default API is `http://127.0.0.1:8010`; set `VITE_API_BASE_URL` before building to use a different backend. The backend must allow the exact portal origin. `npm run dev` builds and serves the local production bundle using Vite preview; `npm run dev:hmr` offers the usual Vite development server when its dependency optimizer is supported by the environment. Both bind only to loopback. Stop the owned servers with Ctrl+C. The disposable database remains at the path printed by `$env:FRICTIONMAP_PRODUCT_DB` in the backend terminal; do not confuse it with a research or persistent database.

## Authentication and configuration

The backend sends the developer session in an HttpOnly cookie. The login response's CSRF value stays in React memory and is sent on mutations; it is never stored in browser local/session storage. After refresh, the backend restores the account but does not reissue the CSRF value. The workspace shows a compact read-only notice. A protected change or logout opens a password-confirmation dialog; cancel leaves the action unexecuted, and successful confirmation resumes the original action once. Reauthentication creates a new session; older sessions remain subject to the backend's expiration and session limit. No authentication policies were relaxed.

Project names and URLs, origins, task IDs, element IDs, field IDs, ordered steps and telemetry capabilities use the existing backend contract. Use static identifiers without personal information. Saving configuration creates a new version; historical sessions retain their version. If configuration fails after creating a project, return to the existing project and resume setup rather than creating another. Retained activity is not proof of SDK installation, domain ownership or unique participants.

## Verification

```powershell
npm.cmd run typecheck
npm.cmd run build
node tests/sdk_install.mjs
npm.cmd run test:e2e
```

The focused SDK installation test checks field and button examples and horizontal code-block scrolling at mobile widths without starting the backend. It uses the existing portal toolchain and Chrome (or `CHROME_PATH`).

The browser smoke uses a fresh temporary schema-v2 database, loopback ports, disposable accounts and only its own backend and Vite preview processes. It needs the repository `.venv`, Node, and Chrome at `C:\Program Files\Google\Chrome\Application\chrome.exe` (or `CHROME_PATH`). It deliberately injects one configuration failure to check recovery. Safe screenshots are written to the Git-ignored `test-results/screenshots` folder; no passwords or credentials are captured. Its temporary database is removed when it finishes. The smoke builds with a temporary API URL; run `npm.cmd run build` afterward to restore the default output.

Tests exercise local prototype behavior; they do not establish formal WCAG compliance, production security or external ML validity. The project must not be used for genuine research enrollment without its separately pending permissions and policies.

## UI and HCI refinement

The landing page includes a five-stage, keyboard-operable Friction Journey. It is an educational example, not live analytics or SDK installation. It explains how repeated clicks may support R01/R02 findings and an REC01 investigation suggestion when the necessary evidence is available.

The workspace uses a three-step first-project guide, explicit setup progress, contextual instrumentation hints, configuration version information and an integration next-action prompt. Task removal requires confirmation before the draft changes; saving applies the configuration. The compact read-only notice and focused password dialog preserve the backend cookie and CSRF rules.

The browser smoke checks cancellation, invalid-password feedback, focus restoration, one CSRF-protected mutation after reconfirmation, logout, keyboard journey and navigation, reduced-motion behavior, and responsive overflow. Its browser screenshots use disposable accounts and are kept in `test-results/screenshots`. A deliberately injected setup failure and expected authentication errors are identified test cases. The startup helper captures bounded backend stderr only for diagnosing a startup failure. Tests are not a formal accessibility audit or independent usability study.

## Browser SDK integration

Build `frictionmap_sdk` before starting the backend. The Integration page checks the versioned artifact and generates a public-ID installation snippet, optional-consent guidance and configured-task examples. A configured field is illustrated with a non-sensitive text input; an element that is not a field is illustrated with a button. Adapt the example to the actual control, and keep sensitive fields outside the task root. Copying the snippet does not verify installation. See `../frictionmap_sdk/README.md` for the SDK API, privacy boundaries, fixture and integrated browser test. Local snippets use the configured backend origin; future non-loopback use requires HTTPS.

## Analytics workspace

After selecting a project, use Overview, Tasks & Trends, Attempts, Difficulty, Struggle Insights and Recommendations. All values come from owner-authorized product APIs; refresh explicitly to see newly processed or withdrawn records. The shared filters use UTC date boundaries (end date inclusive in the form and exclusive in the API), with the backend's default 30-day cohort and 366-day maximum. Task and instrumentation versions are kept separate. Recommendation output filters are applied after the cohort so they do not change eligible-attempt denominators. Findings can overlap, and the grouped evidence table does not turn an absent group into an evaluated zero. Task and element tables show when the first 100 groups do not include every group; attempts, findings and recommendations have pagination.

Difficulty estimates are experimental: available predictions have separate raw and bounded means, while individual levels and display strings come directly from the backend. The 1–7 score is not a human observation, probability or accuracy measure. Attempt details show available features and rule evidence; an unknown or withdrawn attempt is reported as unavailable without distinguishing the two. A processing retry uses the existing password-reconfirmation and CSRF-protected mutation flow. Evidence references are capped by the backend, and recurrence is task-scope rather than an element-exposure rate.

The integrated software demonstration runs from `frictionmap_sdk` with `npm.cmd run test:e2e`. Build the SDK first; the test verifies that the existing artifact matches its source without overwriting it. It uses a temporary portal build, isolated schema-2 database and separate loopback ports, then removes the temporary files. The ordinary portal build is untouched. Set `$env:FRICTIONMAP_TEST_NO_SCREENSHOTS = '1'` to skip screenshots for a run, and remove that environment variable afterward. The admission fixture remains a software test and is not the independent Step 18 website.

The Overview and Difficulty pages emphasize the mean of the available individual bounded scores on the 1–7 scale. Their Low, Moderate or High **range** describes that unrounded mean, not a backend classification of the website. The gauge marks 3.5 and 4.5 on the scale; values that would round across a boundary are shown using an inequality. Individual categories and individual display scores come directly from the backend. The attempt-list API supplies a category but not a numeric score; open an attempt for its available score and raw prediction. Coverage is not accuracy and extrapolation is reported separately. Raw regression outputs are not modified.

To check this presentation with synthetic UI-only API responses, build the portal and run `node tests/difficulty_presentation.mjs` from `developer_portal`. The check covers thresholds, gauge positions, rounding, unavailable states, distribution, extrapolation, attempt details and responsive widths. It saves three ignored `difficulty-refinement-*.png` screenshots; their fixture values are not research results.
