# DeskSpace — independent client demonstration

DeskSpace is a separate, fictional workspace discovery and reservation website. It has its own Vite build, browser origin and UI; bookings and prices are simulated, and reservation state stays in the page's memory. It does not import the FrictionMap portal or backend. Its only FrictionMap integration is the public browser SDK. The software fixture is not an independent human study or evidence of model generalization.

## Local setup

The verified environment uses Node 24.15.0 and Python 3.11.0. From the repository root, install the portal and client dependencies if needed and build the SDK:

```powershell
npm.cmd --prefix developer_portal ci
npm.cmd --prefix client_demo ci
npm.cmd --prefix frictionmap_sdk run build
```

Start a fresh disposable product backend in a separate terminal:

```powershell
$env:FRICTIONMAP_PRODUCT_ENV = 'development'
$env:FRICTIONMAP_PRODUCT_HOST = '127.0.0.1'
$env:FRICTIONMAP_PRODUCT_PORT = '8010'
$env:FRICTIONMAP_PRODUCT_FRONTEND_ORIGINS = 'http://127.0.0.1:5174'
$env:FRICTIONMAP_PRODUCT_DB = Join-Path $env:TEMP ('deskspace-product-' + [guid]::NewGuid().ToString('N') + '.sqlite')
$env:FRICTIONMAP_PRODUCT_DB
.\.venv\Scripts\python.exe -B -m product_backend.manage init-ingestion-v2-fresh
.\.venv\Scripts\python.exe -B -m product_backend.run
```

Start the portal in another terminal using `npm.cmd --prefix developer_portal run dev`. Create a disposable DeskSpace project with website and approved origin `http://127.0.0.1:5176`; configure the tasks below and copy the public integration ID from its Integration page. Copy `.env.example` to `.env.local`, set `VITE_FRICTIONMAP_INTEGRATION_ID` to that public ID, and keep the backend origin `http://127.0.0.1:8010`. The local file is ignored. Do not put passwords, bearer credentials or CSRF values in frontend configuration.

```powershell
Copy-Item client_demo/.env.example client_demo/.env.local
notepad client_demo/.env.local
npm.cmd --prefix client_demo run dev
```

Open `http://127.0.0.1:5176`. Vite uses a strict port; if occupied, stop only your own process or explicitly select another port and register that exact origin. Restart Vite after changing the local environment file. Stop owned servers with Ctrl+C. The SDK script is loaded from `/sdk/frictionmap-sdk-1.0.0.js` with anonymous cross-origin and no-referrer attributes. If configuration or delivery is unavailable, the site remains usable.

## Instrumentation manifest

Register these **static identifiers** using the existing portal task form; the names below are explanations, not additional backend fields. Enable `click`, `keydown`, `visibility_change`, `focusin` and `input_change` on both tasks. Enable `validation_error`, `submit_attempt`, `submit_result` and `page_step_change` on booking. `scroll` is not enabled and scroll features remain unavailable.

| Task / connected root | Approved elements | Fields | Ordered steps |
| --- | --- | --- | --- |
| `workspace_discovery` / `#discovery-root` | `workspace_search`, `workspace_type`, `workspace_capacity`, `workspace_sort`, `apply_filters`, `select_workspace` | `workspace_search`, `workspace_type`, `workspace_capacity`, `workspace_sort` | None |
| `workspace_booking` / `#booking-root` | `booking_date`, `booking_time`, `booking_duration`, `booking_capacity`, `booking_continue`, `booking_back`, `booking_confirm` | `booking_date`, `booking_time`, `booking_duration`, `booking_capacity` | `details`, `review` |

The discovery task starts when the visitor enters the catalogue after consent and completes when a workspace is selected. All catalogue selection buttons deliberately share `select_workspace` because they represent the same action; individual workspace identities are not sent. The booking task begins when the visitor chooses to plan a reservation and completes after confirmation. Leaving an active task uses the SDK's supported `abandoned` outcome. The host invokes explicit validation, paired submission and adjacent step-change hooks where configured. Failed or uncertain capture is reported and is never presented as successful tracking. A timed-out SDK operation may destroy the in-memory credential, so later withdrawal might be impossible.

No tracking session is created before affirmative choice. The site can be used with analytics declined or unavailable. Typed input values, key identities, page text, URLs and developer credentials are not part of SDK events. The visitor credential is held only in memory: reload or closing the tab can prevent later withdrawal. A confirmed withdrawal applies to the live product store, not backups. These controls are not institutional ethics approval or legal compliance. Do not collect genuine participant research until requirements are settled.

## Verification

`npm.cmd run typecheck` and `npm.cmd run build` run from `client_demo`. `npm.cmd run test:e2e` uses a fresh temporary schema-v2 backend, isolated ports, the actual portal, the real SDK artifact and fictional browser interactions; it requires Chrome and the root `.venv`. It removes its temporary database and saves safe screenshots in ignored `client_demo/test-results/screenshots`. Build the SDK before running the test. The test intentionally uses a second instrumentation version without keydown to check an unavailable predictor, and two separate browser sessions for withdrawal isolation. Do not treat its results as human observations.

The model artifact is ignored by Git. Transfer it only from a trusted source and verify the SHA-256 values and compatible runtime documented in `product_backend/STEP17_INTEGRATION.md`. The backend `/health` route is the local health check. Future hosting needs HTTPS, appropriately scoped cookies and CSRF configuration, exact approved origins, persistent SQLite storage or a separately designed migration, secrets and access controls, retention and backup policies, and hosted testing. Do not deploy the historical research database or private test evidence.

## Responsive regression

From `client_demo`, run `npm.cmd run test:responsive`. This extends the isolated browser-to-dashboard integration with viewport, setup-step, dialog and mobile-navigation checks and writes disposable screenshots under the ignored `test-results/screenshots/responsive/` directory. The test requires the existing root Python environment, portal dependencies, the built SDK and Chrome. It uses fictional software-test interactions and a fresh temporary database. To focus a diagnostic run on named states, set `FRICTIONMAP_RESPONSIVE_STATES` to comma-separated state names; unset it for the complete matrix. Browser-device emulation is not physical-device testing or accessibility certification.
