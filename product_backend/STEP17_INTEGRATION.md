# Step 17 product backend integration handoff

The product backend is a local research prototype. Step 17.1 supplies a separate
developer portal foundation; see `../developer_portal/README.md`. Step 17.2 adds a separate consent-aware browser SDK and a versioned local artifact. Step 17.3 presents the existing owner-only analytics in that portal. An independent human study and external validation remain future work. A project identifier, consent acknowledgment or Origin header does not
prove domain ownership, informed consent, installation, or visitor identity.

## Startup and trusted model

Use the exact Python and pinned dependencies documented in `README.md`. From
the repository root, select an unused port and create a new disposable schema-2
database; never point this command at a persistent database:

```powershell
$env:FRICTIONMAP_PRODUCT_ENV = 'development'
$env:FRICTIONMAP_PRODUCT_HOST = '127.0.0.1'
$env:FRICTIONMAP_PRODUCT_PORT = '8010'
$env:FRICTIONMAP_PRODUCT_FRONTEND_ORIGINS = 'http://127.0.0.1:5174'
$env:FRICTIONMAP_PRODUCT_DB = Join-Path $env:TEMP ('frictionmap-v2-' + [guid]::NewGuid().ToString('N') + '.sqlite')
.\.venv\Scripts\python.exe -B -m product_backend.manage init-ingestion-v2-fresh
.\.venv\Scripts\python.exe -B -m product_backend.run
```

Inspect `http://127.0.0.1:8010/health` and `/docs`. Stop the owned foreground
server with Ctrl+C. The frozen model binary is Git-ignored; another environment
needs a trusted copy at the recorded artifact path and the exact compatible
runtime. Hash and lock checks precede deserialization. Missing or invalid model
artifacts make prediction unavailable; behavioral analytics may remain available.

## Developer and visitor flows

`POST /api/v1/auth/register` then `POST /api/v1/auth/login` creates a developer
session. The login response supplies the CSRF value. Send the server-managed
HttpOnly cookie with developer requests and send `X-CSRF-Token` for authenticated
state-changing requests. Development cookies are not Secure on loopback;
production requires HTTPS and Secure cookies. SameSite and exact configured
frontend origins constrain browser deployment. The frontend must use credentials
with the appropriate same-site configuration. See the existing auth and project
routes and `/docs` for fields and error responses.

Use owner-only `POST /api/v1/projects`, the origin and instrumentation endpoints,
then `GET /api/v1/projects/{project_id}/sdk-config` to inspect the public project
identifier and current version. Static task, element and field identifiers must
not contain personal information. Project-specific configuration is owner-only.

The SDK requests public `GET /api/v1/sdk/{integration_id}/config`
with an approved exact Origin, explicitly acknowledges the current prototype
consent policy, then calls `POST /api/v1/ingest/sessions`. The returned visitor
credential is scoped, sensitive and distinct from the developer cookie. It is
used as `Authorization: Bearer <credential>` with the registered Origin for
`POST /api/v1/ingest/attempts`, `/api/v1/ingest/events`,
`/api/v1/ingest/attempts/{attempt_id}/finalize` and
`/api/v1/ingest/sessions/{session_id}/withdraw`. Do not record form values,
typed keys, DOM content or URLs. The event schema and event-specific examples
are in `README.md` and `/docs`. Identical event retries are idempotent;
conflicting retries fail. A repeated session-creation key returns 409 because
the original bearer credential cannot be reissued. Attempt and finalization
retries follow the existing contracts.

The original visitor credential can request withdrawal for seven days; the
collection credential expires after one hour. Withdrawal deletes linked
attempts, events and analytics from the live store, but does not erase copies,
backups or storage remnants. No automatic retention cleanup exists.

## Developer analytics

All following `GET` routes require the authenticated project owner:

| Route suffix under `/api/v1/projects/{project_id}` | Result |
| --- | --- |
| `/analytics/overview` | Sessions, terminal and processing dimensions, capture, prediction and completion counts. |
| `/analytics/difficulty` | Raw and bounded prediction summaries, categories, coverage and extrapolation. |
| `/analytics/trends` | UTC day or week buckets. |
| `/analytics/tasks` | Task and instrumentation-version summaries. |
| `/analytics/elements` | Findings on safely registered elements. |
| `/attempts` | Paginated safe attempt summaries. |
| `/findings` | Grouped rule evidence and eligible task-cohort denominators. |
| `/recommendations` | Grouped recommendations, recurrence, priority and bounded evidence references. |
| `/integration-status` | Retained activity and configuration; SDK installation remains unknown. |
| `/attempts/{attempt_id}/analytics` | Existing stored attempt-level result. |

`POST /attempts/{attempt_id}/analytics/retry` is owner-only and requires CSRF.
Unknown and withdrawn attempt IDs both return 404; do not infer withdrawal.
The project analytics schema is `product-project-analytics-1.0`. The API docs
expose Pydantic response models and validated query parameters. Examples:

```text
GET /api/v1/projects/{project_id}/analytics/overview
GET /api/v1/projects/{project_id}/analytics/trends?bucket=week
GET /api/v1/projects/{project_id}/attempts?limit=20&offset=0&sort=newest
GET /api/v1/projects/{project_id}/recommendations?rule=R01&priority=High
```

An empty overview includes `attempts: 0` and completion
`{"numerator":0,"denominator":0,"rate":null}`. A recommendation includes
`eligible_attempts`, `affected_attempts` and `priority.recurrence`; its
references are capped at 20 and report full reference counts. For real fixture
responses run `python -B -m product_backend.smoke_dashboard`.
Recommendation groups report `partial_evidence_affected_attempts` and
`partial_evidence_eligible_attempts`. When an affected attempt has partial
evidence, the priority also contains a cautionary `partial_evidence_note` and
the corresponding `partial_evidence_attempts` count. A completed task can have
partial overall processing for unrelated missing capabilities; that is not the
same as a partial terminal outcome.

The default attempt cohort is the previous 30 days, maximum 366 days, based on
attempt creation time in UTC, inclusive start and exclusive end. `start` and
`end` require timezone offsets. Session creation counts use session consent time
and are not narrowed by attempt-level filters; represented sessions are distinct
sessions in the selected attempt cohort. Frontends perform local-time display.
For more than 5,000 attempts in the unfiltered date range, the server rejects
the request rather than returning truncated aggregates; select a shorter range.
Pages use a maximum of 100 rows and stable ties. Attempts support `newest` and
`oldest`; recommendations support `identity`, `priority` and `recurrence`.

Common cohort filters are `task_id`, `instrumentation_version`,
`terminal_status`, `processing_status`, `capture_valid`,
`prediction_available` and `difficulty_level`. Findings and recommendation
output filters apply after cohort construction, so they do not remove eligible
no-finding attempts from recurrence denominators. Unsupported parameters return
422. A capability-unavailable rule is not a negative result. REC01 requires
both R01 and R02 availability for its comparable denominator. Groups are kept
separate by task, instrumentation, safe element, rule configuration and template
version. Recurrence is task-scope, not a measured element-exposure rate.

Predictions are experimental estimates, not human ratings, probabilities or
accuracy scores. Raw predictions and bounded display values have separate means;
extrapolated values are counted, not silently discarded. All counts reflect the
current retained non-withdrawn store, not verified unique human participants.
The backend does not itself implement the React analytics dashboard, external study,
production security certification or automatic backup/retention erasure.

## Step 17.2 SDK delivery and Step 18 handoff

Build `frictionmap_sdk` first; the backend serves only `/sdk/frictionmap-sdk-1.0.0.js`. A missing build is reported as pending, and a built file as available for delivery; neither state proves browser installation. The Integration page checks the artifact and supplies project-specific public configuration. See `../frictionmap_sdk/README.md` for exact build, public API, consent, supported capabilities, retries, withdrawal and the isolated fixture.

The portal displays retained project analytics, grouped findings, recommendations, supporting references and individual attempts from the owner-only routes above. The fixture can create normal and rapid-click software attempts through the SDK. A configuration without `keydown` produces an unavailable keypress predictor rather than an invented zero; supported click/visibility analysis can remain available. Withdrawal removes linked retained records, so subsequent project aggregates change after refresh. These are software fixtures, not independent participant observations.

For a separate Step 18 client, build the SDK using `../frictionmap_sdk/README.md`, start the backend and portal as documented there, register the new website and its exact origin, and configure its own static task, element, field and capability identifiers. Copy the generated project-specific installation snippet; provide an optional affirmative consent interface, explicitly start and finish tasks, and use the documented semantic validation, submission and navigation hooks. Keep sensitive controls outside measured task roots. Open the portal analytics pages to inspect retained results. The fixture is not the independent client website.

The ignored frozen model must be transferred separately from a trusted source. Before running it, verify the SHA-256 of `artifacts/regression_step11/initial_v1/linear_pipeline.joblib` is `37670ee93df16d25dc0e7ac786c4eee90d2ab2f280fc3c731937fe396035e15b` and the selection-lock JSON hash is `2defd9ba7588194802856d61a29de9c092df33bed248e5f0a5b98033f20dd1ff`; use `Get-FileHash -Algorithm SHA256` in PowerShell. Transfer the existing manifest and compatible environment as well. Never load an untrusted joblib file. Loss of the SDK's in-memory visitor credential may prevent later withdrawal; live-store deletion does not cover backups.

The separate DeskSpace client, its exact project instrumentation manifest, reproducible local startup and deployment-readiness limitations are documented in `../client_demo/README.md`. DeskSpace uses the public SDK from a distinct browser origin and contains fictional bookings only. It does not provide independent human validation or establish production readiness.
