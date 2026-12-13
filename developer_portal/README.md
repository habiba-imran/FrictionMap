# FrictionMap developer portal

Step 17.1 is a separate React/TypeScript/Vite application for the existing product backend. It provides account access, project setup, origins, versioned task instrumentation and integration readiness. The browser SDK (Step 17.2) and analytics dashboard (Step 17.3) are not implemented here. No domain ownership verification or production readiness is claimed.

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
npm.cmd run test:e2e
```

The browser smoke uses a fresh temporary schema-v2 database, loopback ports, disposable accounts and only its own backend and Vite preview processes. It needs the repository `.venv`, Node, and Chrome at `C:\Program Files\Google\Chrome\Application\chrome.exe` (or `CHROME_PATH`). It deliberately injects one configuration failure to check recovery. Safe screenshots are written to the Git-ignored `test-results/screenshots` folder; no passwords or credentials are captured. Its temporary database is removed when it finishes. The smoke builds with a temporary API URL; run `npm.cmd run build` afterward to restore the default output.

Tests exercise local prototype behavior; they do not establish formal WCAG compliance, production security or external ML validity. The project must not be used for genuine research enrollment without its separately pending permissions and policies.

## UI and HCI refinement

The landing page includes a five-stage, keyboard-operable Friction Journey. It is an educational example, not live analytics or SDK installation. It explains how repeated clicks may support R01/R02 findings and an REC01 investigation suggestion when the necessary evidence is available.

The workspace uses a three-step first-project guide, explicit setup progress, contextual instrumentation hints, configuration version information and an integration next-action prompt. Task removal requires confirmation before the draft changes; saving applies the configuration. The compact read-only notice and focused password dialog preserve the backend cookie and CSRF rules.

The browser smoke checks cancellation, invalid-password feedback, focus restoration, one CSRF-protected mutation after reconfirmation, logout, keyboard journey and navigation, reduced-motion behavior, and responsive overflow. Its browser screenshots use disposable accounts and are kept in `test-results/screenshots`. A deliberately injected setup failure and expected authentication errors are identified test cases. The startup helper captures bounded backend stderr only for diagnosing a startup failure. Tests are not a formal accessibility audit or independent usability study.
