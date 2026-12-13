# FrictionMap browser SDK 1.0.0

A local, framework-independent research prototype. The SDK loads public project configuration, waits for an affirmative choice, then sends explicitly scoped and allowlisted events to the existing product backend. It does not perform inference or analytics in the browser. This is not a production-security, legal-consent or external-validity claim.

## Build and distribution

The SDK reuses the existing `developer_portal/package-lock.json` toolchain (TypeScript 5.9.3 and esbuild 0.25.12); it has no additional runtime dependencies. From the repository root:

```powershell
Set-Location developer_portal
npm.cmd ci
Set-Location ..\frictionmap_sdk
npm.cmd run typecheck
npm.cmd run build
npm.cmd run test
```

The build creates the ignored `dist/frictionmap-sdk-1.0.0.js`. Start the product backend after building. It serves only `/sdk/frictionmap-sdk-1.0.0.js` with JavaScript content type and anonymous cross-origin access. A missing build returns 404 and the project configuration reports delivery as pending. This is a local artifact, not a production CDN. HTTP is accepted only for loopback development; use HTTPS for any future non-loopback deployment. Modern browsers need `fetch`, `AbortController`, `crypto.randomUUID`, and a secure context. Chrome on Windows is the verified environment.

The authenticated portal Integration page checks artifact delivery and generates an installation snippet for the selected project. It uses `<script crossorigin="anonymous" referrerpolicy="no-referrer" ...>` and the public project identifier; neither proves installation, website ownership or visitor identity. Preserve both attributes if loading the script manually. Use the generated snippet rather than inserting private developer credentials. Initialize the client and wait for its promise before presenting an optional consent choice. Run all lifecycle methods from your own website's explicit actions, handling errors without interrupting ordinary website use.

## Public API

`FrictionMapSDK.createClient({apiBase, integrationId})` returns one instance. `apiBase` is an HTTP(S) origin, not a full URL with a path or query; the integration ID is the public `fm_pub_...` value. Methods:

| Method | Purpose |
| --- | --- |
| `initialize()` | Retrieve and validate the public configuration without creating a session or attaching tracking listeners. |
| `getConfiguration()` / `getStatus()` | Return a configuration copy or safe state summary. Neither exposes the visitor credential. |
| `declineConsent()` | Decline without creating a session. A later explicit affirmative choice may call `grantConsent()`. |
| `grantConsent()` | Create the scoped visitor session using the backend's current consent-policy version. |
| `startTask(taskId, rootElement)` | Start one configured task in a connected, explicit task root. Only one attempt can be active at a time. Await successful task start before allowing task interaction; activity before the start response is not captured. |
| `recordValidationError(fieldId, cycle, rule)` | Explicit hook; rule is `required`, `format`, `range`, or `other`. |
| `recordSubmissionAttempt(id, cycle)` / `recordSubmissionResult(id, result)` | Explicit paired hooks; result is `success`, `failed`, or `validation_blocked`. |
| `recordStepChange(index)` | Explicit adjacent zero-based transition in the configured ordered steps. |
| `flush()` | Send queued batches; preserves event identities, ordering and identical payloads across retries. |
| `finalizeTask(outcome)` | Stop capture, add the declared `completed`, `failed`, `abandoned` or `timeout` boundary, flush, and request finalization. |
| `stopTracking()` | Stop locally and discard pending local events without claiming finalization or server deletion; retains the credential for withdrawal. |
| `withdrawConsent()` | Stop capture immediately and request server withdrawal; a failure is reported as unconfirmed and can be retried while the credential remains in memory. |
| `destroy()` | Remove listeners and local credential; it does **not** withdraw server records. |

An unavailable or archived project, bad origin, missing tasks, unsupported configuration, invalid lifecycle transition, expired credential or unsuccessful request produces a safe error. If the project configuration changes before consent, the backend rejects the old version; create a fresh client and load current configuration rather than silently changing an active session. `getStatus()` identifies an incomplete or uncertain state. Session creation is not retried after an ambiguous response because the backend cannot reissue its credential. Attempt creation, event batches and finalization use bounded retries with the same request identifiers or event payloads, as supported by the backend. A failed flush or a full buffer cannot be silently marked complete. No data is persisted to browser storage.

## Capabilities and instrumentation

Use a task root covering the entire explicit task. Give each approved interactive element a stable `data-fm-element` equal to a configured identifier; field hooks must use configured field IDs. Nested clicks resolve to the nearest registered control. Dynamically inserted controls can be used if they carry a registered ID. Interacting with an unregistered control invalidates the capture rather than reporting misleading complete counts. No automatic DOM discovery or URL-based task inference occurs.

| Capability | Browser behavior |
| --- | --- |
| `click` | Primary click occurrences on registered controls. |
| `keydown` | Occurrence only; no key, code or typed character is read. |
| `focusin` | Focus on registered fields. |
| `input_change` | Browser `input` occurrence on registered fields; no value is read. |
| `scroll` | Root element scroll position only, bounded to the backend range; no page-wide capture or throttling. |
| `visibility_change` | Initial visibility in the start boundary and subsequent document visibility changes. |
| `validation_error`, `submit_attempt`, `submit_result` | Only explicit host hooks with the backend's allowlisted metadata. |
| `page_step_change` | Explicit adjacent transitions between configured ordered steps. |

Capabilities absent from the registered configuration remain unavailable; they are not measured zeroes. Counts cover the explicitly instrumented task and are not proven equivalent to Eyenalyzer measurements. The SDK rejects a task root containing obvious sensitive controls, including password, email, telephone, payment autocomplete, one-time-code or `data-fm-sensitive` controls. If such a control is added later, is encountered, or is still present when a hook or finalization is called, collection becomes incomplete. A disconnected task root also prevents completion. This is a conservative partial safeguard, not complete sensitive-data detection. Keep sensitive fields outside the root. Do not use user-entered data, text, DOM paths or personal identifiers as configured IDs.

The in-memory queue is bounded by the backend's attempt/session limits. Batches respect the server's event count and request-body limits. Finalization waits for acknowledged events, and repeated identical batches are safe under the server's idempotency rules. A request may fail after its server-side outcome became uncertain. The client reports this rather than guessing. Capture is not guaranteed on navigation, refresh, crash or tab closure; the SDK does not infer successful completion from those events.

## Privacy and withdrawal limits

Requests to public configuration and ingestion use `credentials: 'omit'` and `referrerPolicy: 'no-referrer'`; ingestion uses only the visitor bearer credential, never a developer cookie or CSRF token. The distributed script tag also requests no referrer. These settings do not control unrelated requests made by the host site. Typed values, individual key identities, arbitrary DOM content, full URLs and query strings are not part of the event payload. The browser SDK does not log raw event objects. No SDK credential is stored in local/session storage.

The backend collection credential lasts one hour; its withdrawal authority lasts seven days from session creation. This SDK keeps it only in memory. Reloading or closing the page loses that credential and can make later withdrawal impossible through that instance; there is no recovery API. Server acknowledgement means logical deletion from the live database, not guaranteed removal from backups or physical storage. No automatic retention cleanup is provided.

## Isolated fixture and verification

The controlled fixture is a software test, not a real admission form or participant study. With the built artifact, an isolated schema-2 backend on 8010 and portal on 5174, start:

```powershell
Set-Location "C:\Users\HP 840 G7\Desktop\ML Project FrictionMap\FrictionMap\frictionmap_sdk"
npm.cmd run fixture
```

Open `http://127.0.0.1:5175`. In the portal, create a disposable project for that origin, configure a task named `admission_application` and elements `application_name`, `programme_selection`, `continue_application`, `submit_application`, with the first two also registered as fields. Enable the desired capabilities. Add `details` and `review` as ordered steps when using the step hook. Copy the public ID from Integration to the fixture. Load configuration, decline or explicitly allow analytics, and use fictional inputs only. Complete or withdraw through the fixture controls. The extra unregistered test control intentionally invalidates an active capture if used. The sensitive test field is outside the task root.

Run the complete isolated browser demonstration from this directory:

```powershell
npm.cmd run test:e2e
```

Build the SDK first. The test verifies that the existing artifact matches the current source without overwriting it. It starts its own temporary schema-2 database and loopback servers and builds the portal in a temporary directory, leaving the ordinary portal output untouched. It uses a disposable developer and software fixture, removes its temporary files and inspects actual browser requests and analytics, including privacy sentinels and withdrawal. Screenshots normally go to the Git-ignored `test-results/screenshots`; set `$env:FRICTIONMAP_TEST_NO_SCREENSHOTS = '1'` before the command to skip them and remove the variable afterward. The fixture is not the later Step 18 client website.
