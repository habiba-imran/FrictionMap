# FrictionMap deployment guide — preparation and outstanding checks

This is a controlled, temporary academic software demonstration, not a production-certified service or an approved human study. Do not deploy the historical research website, participant databases or research datasets. Use only fictional interactions. The intended hosting is one Render Free Docker service and one separate Vercel Hobby DeskSpace site. Neither has been deployed during this preparation.

## Hosting limitations

Render Free has 0.1 CPU and 512 MB RAM. It spins down after 15 minutes without inbound traffic and its local filesystem is lost on spin-down, restart or redeployment. The platform estimates approximately one minute to wake. DeskSpace's four-second SDK script and initialization timeouts can expire during a cold start; the booking UI remains usable without analytics. Before a supervised demo, open FrictionMap, wait for `/readyz` and then open DeskSpace. This is an operational precaution, not a guarantee of live Render behavior. Do not create artificial keep-alive traffic.

Temporary SQLite is explicitly selected with `FRICTIONMAP_DB_MODE=temporary`; it is never a silent substitute for a failed persistent mount. All developer accounts, projects, instrumentation, public integration IDs and interaction records disappear when the filesystem is reset. An unattended DeskSpace link may then point to a nonexistent integration. Recover by: (1) wait for FrictionMap readiness, (2) recreate the developer account, (3) register DeskSpace with its exact HTTPS origin, (4) reconfigure its two tasks using `client_demo/README.md`, (5) copy the new public integration ID, (6) update `VITE_FRICTIONMAP_INTEGRATION_ID` in Vercel, (7) redeploy DeskSpace, and (8) repeat the fictional integration checks. Render Free does not offer a persistent disk. See https://render.com/docs/free and https://render.com/docs/compute-plans.

The persistent option requires `FRICTIONMAP_DB_MODE=persistent`, a real mounted directory in `FRICTIONMAP_PERSISTENT_MOUNT`, and the database file directly inside that mount. The mount must be writable by container UID 10001; Render disk ownership has not been verified. Startup refuses absent mounts, unsupported or foreign schemas and damaged databases; it never migrates or resets an existing database. A paid disk and an independently reviewed operations and backup plan would be required. A safe backup requires a consistent SQLite backup, integrity and restore checks, restricted access and an approved retention/deletion policy; the current Free service provides no durable backup facility. No paid service is recommended or purchased here.

## Image, source and model

The root `Dockerfile` builds the developer portal and SDK with locked Node dependencies, installs pinned Linux Python dependencies, and runs one non-root worker. It copies only the product runtime, selected analytics code, portal, SDK, frozen model and required metadata into the final image. The SDK artifact is built from source; no ignored local bundle is required. The original full research loader is preserved for local development. Hosted inference verifies fixed SHA-256 values for the frozen model, manifest and selection lock before deserialization, checks the pinned Python and ML package versions, feature order and pipeline parameters, and uses previously verified training-range extrema without distributing research rows.

The owner approved the minimal model copy `deployment/linear_pipeline.joblib` for the private repository and academic demo. SHA-256: `37670ee93df16d25dc0e7ac786c4eee90d2ab2f280fc3c731937fe396035e15b`. The tracked manifest SHA-256 is `df44e9c2e772fd9478ab964f8fc766e3e571e98804d9a484ea2b7c4eb8a7a884`; the selection lock is `2defd9ba7588194802856d61a29de9c092df33bed248e5f0a5b98033f20dd1ff`. Joblib deserialization is executable; never load an untrusted replacement. The Dummy model is not required for hosted inference.

Source attribution: Lisa Grabinger, *Empirical data on the usability of eyenalyzer*, v1 (2024), https://doi.org/10.5281/zenodo.14287285, CC BY 4.0, https://creativecommons.org/licenses/by/4.0/. The source archive MD5 and all five original workbook SHA-256 hashes matched the project's source manifest. FrictionMap adapted the data into three predictors and a seven-level target, split by participant, and trained a StandardScaler–Linear Regression model. See `deployment/MODEL_NOTICE.md`. The model is experimental and not externally validated on DeskSpace.

## Render Free settings — platform-specific HTTPS ingress

| Setting | Value |
| --- | --- |
| Repository / eventual production branch | `habiba-imran/FrictionMap` / `main`, after review and merge |
| Service / runtime | Web service / Docker |
| Repository root / build context | repository root / `.` |
| Dockerfile | `Dockerfile` |
| Compute | Free: 0.1 CPU, 512 MB |
| Instance / worker count | one / one |
| Start command | Dockerfile default |
| Health check | `/readyz` |
| Persistent disk | none for Free |

| Environment variable | Intended value and role |
| --- | --- |
| `FRICTIONMAP_PRODUCT_ENV` | `production` |
| `FRICTIONMAP_PRODUCT_TLS_MODE` | `render-free` |
| `FRICTIONMAP_PRODUCT_CANONICAL_ORIGIN` | Exact assigned `https://YOUR-SERVICE.onrender.com` origin; must match the frontend origin and Render's `RENDER_EXTERNAL_URL` |
| `FRICTIONMAP_PRODUCT_FRONTEND_ORIGINS` | Exact hosted portal HTTPS origin, such as `https://YOUR-SERVICE.onrender.com`; substitute the actual assigned origin |
| `FRICTIONMAP_PRODUCT_DB` | `/tmp/frictionmap.sqlite` for this temporary demonstration |
| `FRICTIONMAP_DB_MODE` | `temporary` |
| `FRICTIONMAP_HOSTED_INFERENCE` | `1` |
| `PORT` | Render supplies this; startup uses it, with 8010 as the backend fallback if neither product port nor `PORT` is set |
| `FRICTIONMAP_PRODUCT_HOST` | Image defaults to `0.0.0.0` |

Leave `FRICTIONMAP_PRODUCT_PORT` and `FRICTIONMAP_PRODUCT_TRUSTED_PROXIES` unset. Render supplies `PORT`, `RENDER=true`, `RENDER_SERVICE_TYPE=web` and `RENDER_EXTERNAL_URL`. Hosted startup rejects a missing or mismatched service origin or non-temporary storage. The exact canonical origin supplies the trusted Host and developer CSRF origin allowlist; use the assigned `onrender.com` URL, not a custom domain or another origin. The portal constructs its public SDK address from this same origin.

This mode is **only for a Render Free web service**: it relies on Render terminating TLS, redirecting public HTTP to HTTPS, and not permitting Free web services to receive private-network traffic (https://render.com/docs/tls, https://render.com/docs/private-network). Uvicorn does not interpret forwarded headers; the application does not use caller-provided forwarding headers for HTTPS trust or client identity. Requests reach the container over HTTP behind Render, so the application does not independently prove transport security. Do not use this mode on another platform, a paid service, a publicly reachable direct container port, or a private network. Never use `*`, a guessed ingress CIDR or wildcard proxy trust to simulate it. The separate `proxy` mode remains available for other deployments with independently verified trusted ingress peers.

In Render Free mode all login/registration requests share one bounded rate-limit bucket (default 10 per minute), and all public SDK configuration and ingestion requests share another (default 120 per minute), regardless of forwarded headers or network peer. This prevents spoofing extra per-IP allowances but means one user can temporarily throttle others; limits are per process, reset on restart and are not distributed or complete denial-of-service protection. One worker is required. Cookie security, CSRF, exact origins, ownership checks, body limits and consent remain enabled. Configuration values above are not passwords; keep developer passwords, session cookies, CSRF tokens and visitor bearer credentials out of frontend variables and logs. Public registration, limited recovery, privacy policies, the pinned Python 3.11.0 runtime and lack of independent security review remain limitations for a public demonstration.

The remaining backend settings are optional; leave them unset for the intended demonstration unless a configuration change is reviewed. The effective defaults are `FRICTIONMAP_PRODUCT_SESSION_SECONDS=28800`, `FRICTIONMAP_PRODUCT_MAX_BODY_BYTES=65536`, `FRICTIONMAP_PRODUCT_AUTH_ATTEMPTS=10`, `FRICTIONMAP_PRODUCT_AUTH_WINDOW_SECONDS=60`, `FRICTIONMAP_PRODUCT_MAX_PROJECTS=50` and `FRICTIONMAP_PRODUCT_LOG_LEVEL=warning`. `FRICTIONMAP_PRODUCT_PORT` overrides Render's `PORT` and should remain unset. `FRICTIONMAP_PRODUCT_TLS_CERT` and `FRICTIONMAP_PRODUCT_TLS_KEY` are for direct TLS and must remain unset in Render Free and proxy modes. `FRICTIONMAP_PERSISTENT_MOUNT` is only for explicitly selected persistent mode and must remain unset for the Free temporary database. The image sets `OPENBLAS_NUM_THREADS`, `OMP_NUM_THREADS` and `MKL_NUM_THREADS` to `1`, plus `PYTHONDONTWRITEBYTECODE=1` and `PYTHONUNBUFFERED=1`. The portal's build-time `VITE_API_BASE_URL=same-origin` is already set by the Dockerfile; it is not a Render runtime secret or a DeskSpace variable.

## Vercel DeskSpace settings

| Setting | Value |
| --- | --- |
| Repository / branch | same repository / `main`, after review and merge |
| Root directory | `client_demo` |
| Framework | Vite |
| Node version | 24.x; local test used 24.15.0 |
| Install / build | `npm ci` / `npm run build` |
| Output directory | `dist` |
| `VITE_FRICTIONMAP_API_BASE` | Actual FrictionMap HTTPS origin |
| `VITE_FRICTIONMAP_INTEGRATION_ID` | Empty for the first deployment; actual generated public integration ID after registration |

Vite variables are embedded in public browser code. Never put secrets in them. With no integration ID, DeskSpace works with analytics unavailable. Once both builds are reviewed, obtain the FrictionMap origin, deploy DeskSpace without an ID to obtain its origin, register the exact DeskSpace origin and instrumentation in FrictionMap, then set the actual public integration ID and redeploy. Consult current Vercel Hobby terms and limits: https://vercel.com/docs/plans/hobby.

## Local verification and remaining work

The image built successfully. In a disposable 512 MB / 0.1 CPU run, readiness took 117 seconds and sampled peak memory was 140.4 MiB across 95 samples. HTTPS API fixtures used an explicitly trusted local certificate and passed model inference, behavioral analysis, owner isolation and withdrawal. A mounted disposable database preserved developer, project and attempt counts after container replacement. Explicit temporary-mode startup passed separately.

A separate targeted check of the final image used a uniquely named Docker volume with persistent mode at 0.5 CPU and 512 MB. A fictional developer record remained present after replacing the container; both instances reached readiness. The test removed its own containers and volume afterward. This verifies the local Docker volume path, not a Render persistent disk or Render Free storage.

After the Render Free mode correction, the rebuilt image was run with 512 MB and 0.1 CPU using a disposable database and a certificate-verified local HTTPS proxy. Simulated Render environment variables and a fixed canonical host were used; caller-provided forwarded headers were not trusted. Readiness took 62.8 seconds, peak sampled memory was 150.4 MiB across 27 samples, and no OOM was observed. The portal and SDK returned 200, `/api` returned 404, and fictional normal, friction and missing-predictor attempts produced their expected actual inference and analytics outcomes. This is not a live Render ingress or browser HTTPS verification. The focused hosted, authentication, ingestion and prediction tests passed 74 tests with one existing TestClient deprecation warning. Run `node deployment/tests/render_free_container.mjs` from the repository root after building image `frictionmap-d2-render-free:verify` to repeat the Docker fixture.

A third disposable container at the same limits reported 121.3 MiB Docker memory usage after ten quiet seconds, with no observed OOM; its readiness took approximately 114 seconds. This is one idle sample, not a service-level guarantee.

After those runs, a narrow route correction prevented `/api` itself from receiving the portal fallback. The rebuilt final image passed a separate HTTPS smoke check at 0.5 CPU and 512 MB: `/` and the SDK returned 200, while `/api` and an unknown API path returned 404. Its observed readiness was 21.7 seconds. The full 0.1-CPU browser workflow was performed before that routing-only correction; it was not repeated on the final image. This comparison does not authorize or recommend a paid plan.

A second constrained run executed the existing real-browser DeskSpace integration with the actual portal, SDK and client. It passed both tasks, predictions, findings, recommendations, authorization and withdrawal. It used an HTTP loopback proxy that simulated the upstream HTTPS scheme and portal Origin; it did not verify browser TLS against a hosted service. It sampled a peak of 164.1 MiB across 96 samples, readiness took 109 seconds, and some dashboard responses took about five seconds. No OOM was observed. Sampling may miss peaks, and these are limited fictional fixtures, not a sustained-load or live-hosting test. The actual Render HTTPS and cold-start behavior must be verified during live deployment.

A separate read-only profiler used the retained fictional API fixtures at the same resource limits. Model deserialization and verification took 41.6 seconds after Python imports and reached a process high-water mark of 153.4 MiB. For the normal and missing-predictor fixtures respectively, feature extraction took 2.4 and 81.4 ms, prediction 672.7 and 0.1 ms, detection 0.1 and 0.4 ms, and recommendation generation 1.7 and 3.7 ms. The latter fixture had two findings and one recommendation. Process high-water memory reached 156.8 MiB. These are single-run timings in a separate process, not production percentiles; recommendation generation includes its existing validation work. The outputs matched the saved fictional analytics.

From the repository root on the verified Windows setup, after installing the documented portal/client dependencies and `.venv`, the reproducible checks are `docker build -t frictionmap-d2-local:verify .`, `node deployment/tests/https_container.mjs` and `node deployment/tests/browser_container.mjs`. They require Docker Desktop, Chrome, Git's OpenSSL and available local ports. Both use unique containers and disposable fictional databases in Git-ignored `scratch`; the browser helper deliberately uses a loopback scheme simulation. The profiler reads a chosen disposable fixture database and must be mounted read-only into a separate container. Do not substitute a real study or participant database.
