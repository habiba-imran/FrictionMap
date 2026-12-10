# FrictionMap product backend foundation

This is a separate FastAPI/SQLite product service. It does not use the study database, collect visitor events, call the trained model or provide analytics. The experimental study website remains separate and genuine research enrollment remains disabled there. Developer accounts and projects are local prototype foundations, not a production-ready service.

## Requirements and configuration

Use Python 3.11 and the project virtual environment. The product's exact existing dependencies are listed in `product_backend/requirements.txt`; install them if needed with `python -m pip install -r product_backend/requirements.txt`. Passwords use the maintained OpenSSL-backed `hashlib.scrypt` in Python's standard library (N=16384, r=8, p=1, 16-byte random salt, 32-byte derived key). Argon2 is not installed in this project environment. Review password-hashing cost and deployment guidance before real deployment.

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

Initialization is repeatable and does not reset existing records. It refuses unmarked existing SQLite files and unknown schema versions. Schema 1 is the only implemented migration: for a future schema, back up the product database, implement and test a reviewed version-to-version migration on a copy, and run it deliberately; there is no automatic destructive upgrade. Foreign keys are enabled for every product connection. The historical study database is explicitly protected.

Stop the foreground server with **Ctrl+C** in its own terminal. `GET http://127.0.0.1:8010/health` is a non-sensitive health check; `/docs` and `/openapi.json` provide API documentation. Do not start a second server on an occupied port.

The self-contained smoke command starts and stops its own real server on a separate loopback port using an isolated temporary database, disposable accounts and no printed tokens:

```powershell
.\.venv\Scripts\python.exe -B -m product_backend.smoke
.\.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider product_backend/tests/test_product_backend.py
```

## Authentication contract

Register with email and password, then log in. Email is normalized but **not verified**. Passwords accept 12–256 characters and up to 1,024 UTF-8 bytes; whitespace-only passwords are rejected. Duplicate registration returns a generic 409, which still reveals that registration could not be completed; this is not an email-verification or anti-enumeration system. Password reset and email delivery are not implemented.

Login sets an opaque `fm_product_session` cookie: HttpOnly, SameSite=Strict and Secure in production. The database stores only a SHA-256 digest of the random session token. Login JSON returns a separate CSRF token; keep it in application memory and do not log it. Every authenticated POST, PUT or PATCH requires it in the `X-CSRF-Token` header. Requests with an Origin must match a configured developer frontend origin. Future browser requests must use `credentials: 'include'`; if the in-memory CSRF token is lost on reload, log in again. Use a same-site frontend/API arrangement: SameSite=Strict does not support arbitrary cross-site cookies. Logout revokes the server-side session, and expired/revoked credentials are rejected. Neither cookie nor CSRF token should be printed or stored in tracked files.

Login and registration share a bounded per-client-IP in-memory rate limit, including invalid request bodies. It is per process and resets on restart; it is not distributed rate limiting, account-recovery protection, or sufficient internet-facing abuse prevention. The server disables access logs and redacts validation errors, but operators must also configure reverse proxies and infrastructure not to log credentials or tokens. CORS and Origin checks are browser controls, not caller authentication.

## Project and SDK configuration

All project endpoints require a developer session and enforce ownership server-side. The internal project UUID is separate from the `fm_pub_...` public integration identifier. The public identifier is not an administrative credential, does not authenticate visitor data and does not verify ownership of an external domain. Adding a website URL or origin makes no network request. Origins are exact normalized HTTP/HTTPS scheme, host and port; wildcards, credentials, paths and queries are rejected in origins. Updating a project URL does not silently change approved origins: manage them explicitly.

Instrumentation is explicit and bounded: static task IDs, static element IDs and supported event-type names. Do not put visitor names, form values, dynamic IDs, secrets or arbitrary DOM contents into identifiers. The format checks reject many unsafe values but cannot prove that a developer-chosen identifier is non-identifying. Free-text task/element labels and descriptions are intentionally not accepted in this foundation. Each instrumentation update writes a new immutable numbered configuration; owned historical versions can be read using `?version=N`.

Archived projects remain readable and can be reactivated with `PATCH`; origin and instrumentation updates are blocked while archived. Project deletion is not provided. The SDK configuration returns approved origins and the current instrumentation, but marks both SDK delivery and ingestion as **pending** and does not provide an installation snippet or working ingestion endpoint.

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
