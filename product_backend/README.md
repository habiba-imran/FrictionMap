# FrictionMap product backend foundation

The Step 16.3 project-wide analytics contracts, cohort definitions, owner API
routes and Step 17 frontend handoff are documented in [STEP17_INTEGRATION.md](STEP17_INTEGRATION.md).
The isolated real-server project analytics demonstration is
`python -B -m product_backend.smoke_dashboard`. The browser SDK and developer
portal are not implemented by these backend routes.

This separate FastAPI/SQLite prototype supports developer accounts, consent-acknowledged product event ingestion and automatic attempt-level experimental analytics. Eligible finalization runs feature extraction, the frozen regression pipeline, versioned product struggle rules and validated product recommendations. It never trains a model or imports the study database. The experimental study website remains separate and genuine research enrollment remains disabled there. Product predictions are research-only and have not been externally validated. This is not a production-ready service.

## Requirements and configuration

Use Python 3.11.0 and the project virtual environment; the trusted-model loader checks the exact recorded runtime versions. The product's pinned dependencies are listed in `product_backend/requirements.txt`; install them if needed with `python -m pip install -r product_backend/requirements.txt`. The frozen model binary is Git-ignored and must already be provided through a trusted local source; if it is absent or fails verification, predictions are unavailable while eligible behavioral analysis remains available. Passwords use the maintained OpenSSL-backed `hashlib.scrypt` in Python's standard library (N=16384, r=8, p=1, 16-byte random salt, 32-byte derived key). Argon2 is not installed in this project environment. Review password-hashing cost and deployment guidance before real deployment.

The application reads process environment variables; `.env.example` is documentation and is **not automatically loaded**. In PowerShell from the repository root, for a local product database and a future frontend using the same host:

```powershell
$env:FRICTIONMAP_PRODUCT_ENV = 'development'
$env:FRICTIONMAP_PRODUCT_HOST = '127.0.0.1'
$env:FRICTIONMAP_PRODUCT_PORT = '8010'
$env:FRICTIONMAP_PRODUCT_DB = 'product_backend/data/product.sqlite'
$env:FRICTIONMAP_PRODUCT_FRONTEND_ORIGINS = 'http://127.0.0.1:5174'
```

Defaults are also shown in `.env.example`. Port 8010 is distinct from the study backend's 8000. Check availability before startup; if occupied, choose another product port. The configured database file is Git-ignored. Use a new private database for tests and never point product configuration at study or research data.

Production mode fails closed unless an explicit database, HTTPS frontend origins, TLS certificate and key are configured. It requires HTTPS and Secure cookies. The launch command serves direct TLS in production and does not trust proxy headers. The prototype has not received an independent security review or a production deployment hardening exercise; direct TLS settings are not a complete deployment architecture. Do not expose this service publicly until deployment security, abuse prevention and data policies are reviewed.

## Initialize, start and test

From the repository root, initialize schema 1 and start the server:

```powershell
.\.venv\Scripts\python.exe -B -m product_backend.manage init
.\.venv\Scripts\python.exe -B -m product_backend.run
```

Initialization is repeatable and does not reset existing records. It refuses unmarked existing SQLite files and unknown schema versions. Schema 1 remains the normal initialization; ingestion requires schema 2. Existing-database migration remains restricted to the test environment: **do not migrate an existing persistent product database**. The schema-v2 migration is transactional, preserves existing foundation records and is repeatable. Its rollback and restart behavior were tested only using isolated temporary databases. Foreign keys are enabled for every product connection. The historical study database is explicitly protected.

For a future reviewed migration, stop the product service; create a private, verified backup using SQLite's backup API; check its integrity and ability to restore on a separate test copy; run and validate the reviewed migration on a copy, including `PRAGMA integrity_check`, `PRAGMA foreign_key_check`, schema version and preserved account/project counts. A failed transaction leaves the version marker at 1. If recovery is needed, stop the service and restore the verified backup under a controlled, separately reviewed procedure. No production migration or backup-deletion claim is made here.

For a **new disposable** schema-v2 local development database, use a new unique path; the command refuses an existing path and does not migrate an existing database:

```powershell
$env:FRICTIONMAP_PRODUCT_ENV = 'development'
$env:FRICTIONMAP_PRODUCT_HOST = '127.0.0.1'
$env:FRICTIONMAP_PRODUCT_PORT = '8010'
$env:FRICTIONMAP_PRODUCT_FRONTEND_ORIGINS = 'http://127.0.0.1:5174'
$env:FRICTIONMAP_PRODUCT_DB = Join-Path $env:TEMP ('frictionmap-v2-test-' + [guid]::NewGuid().ToString('N') + '.sqlite')
.\.venv\Scripts\python.exe -B -m product_backend.manage init-ingestion-v2-fresh
.\.venv\Scripts\python.exe -B -m product_backend.run
```

Stop the foreground server with **Ctrl+C** in its own terminal. `GET http://127.0.0.1:8010/health` is a non-sensitive health check; `/docs` and `/openapi.json` provide API documentation. Do not start a second server on an occupied port.

The self-contained smoke command starts and stops its own real server on a separate loopback port using an isolated temporary database, disposable accounts and no printed tokens:

```powershell
.\.venv\Scripts\python.exe -B -m product_backend.smoke
.\.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider product_backend/tests/test_product_backend.py
.\.venv\Scripts\python.exe -B -m product_backend.smoke_ingestion
.\.venv\Scripts\python.exe -B -m product_backend.smoke_analytics
.\.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider product_backend/tests
```

## Authentication contract

Register with email and password, then log in. Email is normalized but **not verified**. Passwords accept 12–256 characters and up to 1,024 UTF-8 bytes; whitespace-only passwords are rejected. Duplicate registration returns a generic 409, which still reveals that registration could not be completed; this is not an email-verification or anti-enumeration system. Password reset and email delivery are not implemented.

Login sets an opaque `fm_product_session` cookie: HttpOnly, SameSite=Strict and Secure in production. The database stores only a SHA-256 digest of the random session token. Login JSON returns a separate CSRF token; keep it in application memory and do not log it. Every authenticated POST, PUT or PATCH requires it in the `X-CSRF-Token` header. Requests with an Origin must match a configured developer frontend origin. Future browser requests must use `credentials: 'include'`; if the in-memory CSRF token is lost on reload, log in again. Use a same-site frontend/API arrangement: SameSite=Strict does not support arbitrary cross-site cookies. Logout revokes the server-side session, and expired/revoked credentials are rejected. Neither cookie nor CSRF token should be printed or stored in tracked files.

Login and registration share a bounded per-client-IP in-memory rate limit, including invalid request bodies. It is per process and resets on restart; it is not distributed rate limiting, account-recovery protection, or sufficient internet-facing abuse prevention. The server disables access logs and redacts validation errors, but operators must also configure reverse proxies and infrastructure not to log credentials or tokens. CORS and Origin checks are browser controls, not caller authentication.

## Project and SDK configuration

All project endpoints require a developer session and enforce ownership server-side. The internal project UUID is separate from the `fm_pub_...` public integration identifier. The public identifier is not an administrative credential, does not authenticate visitor data and does not verify ownership of an external domain. Adding a website URL or origin makes no network request. Origins are exact normalized HTTP/HTTPS scheme, host and port; wildcards, credentials, paths and queries are rejected in origins. Updating a project URL does not silently change approved origins: manage them explicitly.

Instrumentation is explicit and bounded: static task IDs, static element IDs and supported event-type names. Do not put visitor names, form values, dynamic IDs, secrets or arbitrary DOM contents into identifiers. The format checks reject many unsafe values but cannot prove that a developer-chosen identifier is non-identifying. Free-text task/element labels and descriptions are intentionally not accepted in this foundation. Each instrumentation update writes a new immutable numbered configuration; owned historical versions can be read using `?version=N`.

Archived projects remain readable and can be reactivated with `PATCH`; origin and instrumentation updates are blocked while archived. Project deletion is not provided. Owner-side SDK configuration reports ingestion as available only on schema 2. SDK delivery is available when the versioned local artifact has been built; the portal provides a project-specific installation snippet but does not claim it has been installed.

## Product telemetry contract: Step 16.2A

These endpoints operate only on schema 2. They are separate from developer-cookie authentication and do not create or read study sessions. `/docs` describes the strict request and response schemas. Every public request needs an exact `Origin`; CORS permits only registered active project origins, without credentialed wildcard CORS. For preflight, an origin may be accepted if it belongs to any active project, but the actual request is checked against its own project/session. A withdrawal preflight also accepts that session's original origin after archival or origin removal. An Origin header can be forged and is not proof of visitor identity.

| Method and path | Request and response |
| --- | --- |
| `GET /api/v1/sdk/{integration_id}/config` | Active public ID and approved `Origin`; returns versioned tasks, capabilities, paths, policy and limits. Creates no session. |
| `POST /api/v1/ingest/sessions` | JSON `integration_id`, canonical UUID `request_id`, current `instrumentation_version`, boolean `consent: true`, and `consent_policy_version: "product-consent-ack-v1"`. Returns pseudonymous session ID, a bearer credential, version and expiries. |
| `POST /api/v1/ingest/attempts` | Bearer credential; JSON canonical UUID `request_id`, registered `task_id`, and matching `instrumentation_version`. Returns attempt ID and status. |
| `POST /api/v1/ingest/events` | Bearer credential; JSON `attempt_id`, `instrumentation_version`, and `events` array using the `product-events-1.0` schema. Returns `accepted` and `replayed` counts. |
| `POST /api/v1/ingest/attempts/{attempt_id}/finalize` | Bearer credential; uses explicit recorded boundaries and returns status and processing status. |
| `POST /api/v1/ingest/sessions/{session_id}/withdraw` | Original session bearer credential and origin; returns withdrawal/replay status. |

Send the visitor credential in `Authorization: Bearer <credential>`; never put it in a URL or application logs. A client acknowledgment is not independently verified informed consent or proof of a human participant. The public ID is not an authentication secret. Registration of a URL does not verify domain ownership. Session credentials cannot authorize developer endpoints, and developer cookies do not provide visitor consent. The prototype uses a per-process per-IP limit of 120 public requests per 60 seconds, a default 65,536-byte request limit, 500 active sessions per project, 20 attempts per session, 50 events per batch, 1,000 events per attempt, and 5,000 per session. These limits are local prototype controls, not production-grade abuse protection.

An attempt is bound to its session's immutable instrumentation version. Creating a new version affects new sessions; existing sessions continue using their recorded version. Removing an origin or archiving the project immediately blocks further collection, but withdrawal remains available from the original origin using the original credential. Task IDs and element IDs must be registered, and form focus/change/error targets must be in the configured `fields` list. Optional `ordered_steps` declares an ordered flow; step transitions must use adjacent indices and continue from the previous transition, starting at index 0. A declared event type without events is different from an unsupported event type. Developer-chosen static IDs must not contain visitor identity or form content; format checks cannot guarantee this.

For example, a disposable session request body, sent with the project's approved `Origin`, has this shape. Replace the public ID and generate a new UUID for each new request; this example contains no usable credential:

```json
{"integration_id":"fm_pub_example_only","request_id":"11111111-1111-4111-8111-111111111111","instrumentation_version":2,"consent":true,"consent_policy_version":"product-consent-ack-v1"}
```

An event in a later authorized batch can be `{"event_id":"22222222-2222-4222-8222-222222222222","event_type":"click","sequence_no":2,"elapsed_ms":100,"element_id":"checkout.submit"}` after a valid start event, if that element and click capability were registered. These are software examples, not visitor evidence.

The first event must be `task_start`, sequence 1 and elapsed time 0, with `visibility` set to `visible` or `hidden`. New events must have contiguous sequence numbers and nondecreasing integer elapsed milliseconds; gaps, regressions, a second start or new events after `task_end` are rejected. `task_end` explicitly records `completed`, `failed`, `abandoned` or `timeout`; a click or inactivity never implies business completion. Click, keydown, focus, input-change, visibility, scroll, validation, submission and ordered-step metadata have individual strict schemas; typed characters, values, raw HTML, selectors, URLs and unrecognized fields are rejected. A batch is transactional. Identical event IDs with identical validated payloads are replayed without another record; conflicting payloads, reused sequence numbers or invalid events roll back the batch. A partially repeated batch may add only valid contiguous new events.

Attempt request UUIDs are idempotent within a session; a conflicting task/version is rejected. Repeating finalization returns the existing status and cannot add events. Completed, failed and abandoned captures with valid explicit boundaries and paired submission IDs enter `pending` and are processed synchronously; incomplete, invalid and timed-out attempts become `unavailable`. While active they are `not_ready`. An active attempt is lazily marked timed out after 30 minutes of server-observed inactivity on the next event or finalization request. Ingestion credentials expire after one hour; after expiry no events or finalization are accepted, and an untouched active attempt remains active/not-ready until a future retention process. There is no automatic timeout or retention cleanup. A concurrent finalization and event batch serialize; whichever commits first determines whether the batch is accepted.

Session creation uses a client UUID idempotency key per project. Repeating an identical key returns 409 without creating another session or reissuing its credential because only the credential digest is stored. If the first response was lost, start a new session with a new key; the inaccessible old session remains subject to the retention limitation below. Conflicting key reuse also returns 409. Other errors include 401 for invalid/expired visitor credentials, 403 for disallowed origin, 404 for unavailable integrations or cross-session attempts, 409 for state/order/version conflicts, 413 for oversized bodies, 422 for invalid schemas or unregistered capabilities, 429 for limits, and 503 when schema 2 is unavailable.

Withdrawal serializes with ingestion, revokes the session credential for collection, and logically deletes its attempts, events and linked analytics rows through foreign-key cascades, including pending work. Repeating withdrawal is safe. The original credential remains usable **only for withdrawal** for seven days from session creation, including after its one-hour ingestion expiry; after that no withdrawal API or account-recovery mechanism is available. The database retains minimal revoked session metadata and credential digest. There is no automatic retention cleanup, and logical SQLite deletion does not promise forensic erasure or deletion from backups, exports or copies. These rules apply only to the product prototype, not the historical study.

## Automatic attempt analytics

Finalization commits an immutable source attempt and pending state, then synchronously processes it from authorized, persisted events. Processing validates event hashes and scope, uses the recorded instrumentation version, and atomically persists one result and its state. A crash rolls the processing transaction back to pending; no in-memory-only job is required. A developer can retry pending, interrupted or failed processing using the protected retry endpoint. A transient model-load/inference failure produces a partial result with independent behavioral findings; the owner can retry that specific model failure. Reads return stored results and never rerun inference. A concurrent withdrawal and processing transaction serialize, and withdrawal deletes linked results.

| Method and path | Purpose |
| --- | --- |
| `GET /api/v1/projects/{project_id}/attempts/{attempt_id}/analytics` | Owner-only stored status, capture/features, prediction, detector and recommendations; no raw event bodies or visitor credentials. |
| `POST /api/v1/projects/{project_id}/attempts/{attempt_id}/analytics/retry` | Owner-only recovery for pending, interrupted, failed or transient model-failure work; requires the developer CSRF header. |

States are `not_ready`, `pending`, `processing`, `completed`, `partial`, `unavailable` and `failed`. `partial` includes unavailable predictors or features; a supported zero is not a missing measurement. Prediction requires a valid completed capture with all three finite `duration_ms`, `click_count`, `keypress_count` inputs. Abandoned, failed, timed-out, incomplete and invalid attempts receive no model prediction; valid abandoned/failed captures can still have partial-evidence behavioral findings. The locally frozen model hash and selection lock are checked before loading; it is cached per process. Inputs are not clipped; training-range extrapolation is flagged. Raw scores and display interpretation are separate. Product click/key capture may differ from Eyenalyzer, and successful inference is not external validation.

The generalized product detector uses versioned R01, R02, R03, R04, R05 and ordered-flow R08 rules. It explicitly reports missing capabilities and does not infer emotions or a causal defect. Product recommendation validation recomputes the detector from authorized validated source events and checks the full result, including rule/configuration version, finding identities, attribution, evidence, severity, scope and overlap. It reuses the Step 15 category knowledge base without changing the historical study validator or pretending generalized task IDs are study tasks. R01/R02 evidence consolidates under REC01; REC02 through REC05 remain separate. Recommendations are hypotheses, not validated effectiveness claims.

`product_backend.ingestion.load_finalized_evidence(db, project_id, session_id, attempt_id)` is an internal source-evidence interface; its caller must authorize project ownership. The owner analytics endpoint is the minimal handoff for Step 16.3, not a dashboard aggregation API. The browser SDK and developer frontend remain future work.

## API routes

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/health` | Non-sensitive service health |
| POST | `/api/v1/auth/register` | Register an unverified developer account |
| POST | `/api/v1/auth/login` | Issue session cookie and separate CSRF token |
| GET | `/api/v1/auth/me` | Read current account |
| POST | `/api/v1/auth/logout` | Revoke current session |
| GET, POST | `/api/v1/projects` | List owned projects or create one |
| GET, PATCH | `/api/v1/projects/{id}` | Read or update an owned project |
| POST | `/api/v1/projects/{id}/archive` | Archive an owned project |
| GET, PUT | `/api/v1/projects/{id}/origins` | Read or replace approved origins |
| GET, PUT | `/api/v1/projects/{id}/instrumentation` | Read a version or append a new one |
| GET | `/api/v1/projects/{id}/sdk-config` | Read owned project integration configuration |

Non-owned project IDs return 404. `owned_project` in `product_backend.projects` is the reusable ownership check for future private routes. Step 16.2 must implement consent-aware ingestion, bounded event/session handling, privacy validation and abuse controls before accepting public SDK data; Step 16.3 and Step 17 remain future work.


### Local browser SDK delivery (Step 17.2)

Build the separate `frictionmap_sdk` package before starting this service. The fixed `/sdk/frictionmap-sdk-1.0.0.js` route serves only the generated local artifact; a missing file returns 404. Project and public SDK configuration report `sdk_status` as `available` only when that artifact exists, and `pending` otherwise. Delivery availability does not prove installation, ownership, consent or visitor identity. See `../frictionmap_sdk/README.md` for the consent-aware API, browser limitations and isolated fixture.
