# V4 service deployment and validation

The versioned API serves cited answers, ticket reads, agent runs, human reviews and asynchronous document imports. The owner selects a database and credentials at startup. The local validation used synthetic tickets, project fixtures and the existing public manuals.

## Architecture

```mermaid
flowchart LR
    Client --> API[FastAPI /api/v1]
    API --> Identity[Bearer or issuer-signed access token]
    Identity --> Q[Manual lookup or GitHub Docs QA]
    Q --> Cache[Per-user manual cache / Redis]
    Identity --> T[Ticket repository and approval transaction]
    T --> DB[PostgreSQL per-owner schema or local SQLite]
    Identity --> J[Durable document queue]
    J --> W[Single active worker per shared host volume]
    W --> K[Version history / FTS5 / optional BGE vectors]
    Identity --> K
    API --> Logs[Request IDs and JSON events]
    API --> Metrics[Prometheus metrics]
```

For a ticket, the authenticated subject selects the repository. A support reviewer selects an owner in their own department, inspects the draft, then explicitly submits a decision with its thread, action and content hash. The repository checks expiry and existing decisions under a transaction. Repeating the same approval returns the original ticket ID. The native agent has a draft tool; its tool registry contains no approval operation.

## Start on Windows

For a guided walkthrough in this prepared checkout, run
`.\.venv\Scripts\python.exe scripts/demo_local_service.py`. The script starts its own
loopback server and provisions an employee and support reviewer for one session.
Watch the same question return a 30-second retry delay, then 45 seconds, then
30 seconds again. Compare the displayed revision hashes. At the review prompt,
type `approve` to create and retrieve the synthetic ticket, `reject` to reject it,
or press Enter to leave the draft pending. Exiting removes the temporary data.
The following setup is for running a persistent local service.

From the project root, use the existing virtual environment and verified data files. A new checkout needs the reviewed documents and M7 manuals under `data/processed` before starting the default application. Their verification and acquisition procedures are in the corresponding corpus reports. Automated fixture tests use the checked-in small corpus.

```powershell
$py = '.\.venv\Scripts\python.exe'
& $py -m pip install -c requirements.service.constraints.txt -e '.[api,service]'
$token = & $py -c "import secrets; print(secrets.token_urlsafe(32))"
$hash = [System.Security.Cryptography.SHA256]::Create()
$digest = [BitConverter]::ToString($hash.ComputeHash([Text.Encoding]::UTF8.GetBytes($token))).Replace('-','').ToLowerInvariant()
$identity = @{subject='demo'; department='support'; role='support'; token_sha256=$digest; expires_at=[DateTimeOffset]::UtcNow.AddHours(4).ToUnixTimeSeconds()}
$env:SERVICE_IDENTITIES = ConvertTo-Json -Compress -InputObject @($identity)
& $py -m uvicorn enterprise_agent.api:app --host 127.0.0.1 --port 8000 --no-access-log
```

The token stays in the launching PowerShell session. For a local interactive client, run Uvicorn in a separate terminal inheriting the identity settings or launch it as a background process. Send `Authorization: Bearer <token>` to the API. OpenAPI is at `/docs`. The legacy manual lookup allows local anonymous use when no identities are configured and requires a valid bearer when service identities are active. With no accounts, `/ready` reports `manuals_only` and returns HTTP 503.

| Method and route | Example or behavior |
| --- | --- |
| POST /api/v1/chat | `{"question":"git status --short","collection":"manuals"}`. Collections are manuals, department and github_docs. Setting stream to true emits the completed answer as one SSE event. |
| POST /api/v1/agent/run | `{"question":"Show ticket SYN-0001"}` runs the fixed control. The native mode invokes the existing bounded tool loop. |
| GET /api/v1/tickets | Filters include ticket_id, keyword, category and status. Records are scoped to the caller. |
| POST /api/v1/tickets/drafts | Send a request ID, thread ID and validated draft. Returns a pending action for human review. |
| GET /api/v1/approvals/{action_id} | Supply the owner and thread_id to inspect the stored draft. |
| POST /api/v1/approvals | A human reviewer supplies owner, thread_id, action_id, draft_hash and an approve or reject decision. |
| POST /api/v1/documents | Send a document slug and up to 64,000 characters. The 202 response contains a task ID. |
| POST /api/v1/documents/{document}/pdf | Raw application/pdf body up to 2 MiB. A subprocess extracts page-tagged text and performs OCR where needed. Requires the documents extra and Poppler. |
| GET /api/v1/tasks/{task_id} | Poll with the submitting identity. Completed jobs expose the published revision. |
| DELETE /api/v1/documents/{document} | Queue retirement of the active passages and vectors. Historical content remains available for restoration. |
| POST /api/v1/documents/{document}/restore/{revision} | Republish an archived document revision within the department. |
| GET /health, /ready, /metrics | Manual-service liveness, business-service readiness, and metrics respectively. Metrics require an admin or a dedicated scrape credential. |

## Configuration and persistence

- **Identity.** SERVICE_IDENTITIES is a JSON array of provisioned subjects, departments, roles and Unix expiry times. Supply a SHA-256 digest of a randomly generated token or an oidc_sub value. For signed access tokens configure SERVICE_OIDC_ISSUER, SERVICE_OIDC_AUDIENCE and SERVICE_OIDC_PUBLIC_KEY (a local RSA public PEM). RS256 access tokens require the at+jwt type, issuer, audience, expiry and issue time. The server maps the verified subject to the configured role. Restart after changing users or rotating the issuer key.
- **Tickets.** SERVICE_DATA_DIR defaults to data/runtime/service. Each account starts with the same 100 explicitly synthetic example tickets. User-created tickets are private to that account. SERVICE_POSTGRES_DSN enables a bounded connection pool. At first use, each fresh owner schema imports that owner's SQLite snapshot transactionally. Subsequently PostgreSQL is authoritative. Keep the original SQLite files for migration provenance; changing backends after accepting new writes requires an explicit data transfer.
- **Documents and tasks.** SQLite WAL stores pending work, content revisions and the active department index on one host volume. A file lock coordinates multiple API processes. Queue capacity is 64 and each department can have 4,096 active passages. Text processing uses FTS5 by default. Set SERVICE_KNOWLEDGE_MODE=hybrid on a fresh index with the reviewed local BGE assets and retrieval dependencies to maintain unit vectors alongside FTS5. Both indexes switch revisions in the same transaction. The service rejects a stored index-mode mismatch.
- **Manual cache.** SERVICE_REDIS_URL enables shared caching with a five-minute TTL. The key includes user, department, corpus digest, model mode and retrieval implementation. A lock coalesces concurrent misses. Runtime Redis failures fall back to a bounded process-local cache. Departmental answers always read the active index.
- **Providers.** GitHub Docs retrieval needs its reviewed local model and index. Generated GitHub Docs answers and native agent runs additionally require SERVICE_ALLOW_PROVIDER=1 and process-level LLM settings. The concurrency limit is two provider operations per API process. The local verification used zero paid calls.
- **Monitoring.** JSON events use generated request IDs, route templates, component names, timing, status and cache outcomes. Native tool/model timings and GitHub Docs stages are logged when available. Model pricing follows the existing measurement contract. The metrics endpoint exposes process-local counters; scrape processes individually when aggregating a multi-worker deployment.

## Container and server operation

The default image bundles both processed corpora from the build context. The runtime stage supports a clean-checkout image import check. Both stages run the service as UID 65534. The Compose stack exposes only the API on host loopback and persists PostgreSQL and knowledge data in separate volumes.

```sh
# Set SERVICE_IDENTITIES and POSTGRES_PASSWORD in the deployment environment first.
docker compose --env-file /dev/null config --quiet
docker compose --env-file /dev/null up --build -d
curl --fail http://127.0.0.1:8000/ready
```

The default container serves lexical retrieval and text imports. Set SERVICE_EXTRAS=api,service,documents at build time for PDF/OCR. Hybrid or generated QA also requires the retrieval extra and the pinned models and compatible index at their project-relative paths. For an authorized external deployment, the host TLS proxy example is in `deploy/nginx-service.conf`. Replace the hostname and certificate paths on that host. Only versioned API paths are forwarded.

To add Prometheus and Grafana, supply a randomly generated standalone metrics token in a read-only file readable by the Prometheus container. Set METRICS_TOKEN_FILE to its absolute path, SERVICE_METRICS_SHA256 to its token digest, and GRAFANA_ADMIN_PASSWORD in the environment. Use both Compose files with `-f compose.yaml -f compose.monitoring.yaml`. Prometheus evaluates scrape failures and repeated server errors. Grafana has a provisioned Prometheus data source. External alert delivery requires an operator-owned destination.

Back up PostgreSQL with pg_dump in custom format and restore with pg_restore into a **fresh database**. Back up the knowledge store using SQLite's online backup API. The recovery scripts below exercise both procedures and compare recovered application records. A coordinated full-service backup should quiesce new writes across both stores.

## Verification and outstanding evidence

### M28 local Linux deployment

Windows acts as a separate client of the WSL Linux deployment. Nginx listens on
127.0.0.1:18743 with TLS and forwards versioned API routes to two Uvicorn
workers on 127.0.0.1:18744. Two transient systemd user services supervise the
processes. The deployment keeps SQLite data, a support credential and a
30-day local certificate under the operator's private Linux directory
`~/.local/state/enterprise-agent-m28`. The clients trust that certificate
explicitly for the request. The machine-wide certificate stores are unchanged.

Run these commands from the project root in Windows PowerShell. The first
command starts a hidden WSL session so Windows can keep using the service
after the launching terminal returns.

```powershell
Start-Process wsl.exe -WindowStyle Hidden -ArgumentList 'bash','/mnt/d/RAG_Agent/deploy/m28-local.sh','serve'
wsl.exe bash /mnt/d/RAG_Agent/deploy/m28-local.sh status
.\.venv\Scripts\python.exe scripts/check_m28_windows.py
wsl.exe bash /mnt/d/RAG_Agent/deploy/m28-local.sh stop
```

Allow the workers to finish loading the corpus before running the Windows
check. On this machine Nginx came from a project-local Ubuntu package and
Python from the existing WSL virtual environment. On another Linux host set
M28_NGINX and M28_PYTHON to compatible installed executables and run the
launcher with Bash. Start the session again after Windows reboot or WSL
shutdown. Stopping the units preserves the data. For credential renewal,
stop and start the deployment to load a new seven-day validity window. An
expired TLS certificate must be replaced before starting.

The Windows HTTPS probe observed 401 anonymously and 200 with the local
support credential, retrieving SYN-0001. The Linux probe also verified cited
chat and a 404 for the non-forwarded documentation route. A separate restart
exercise indexed a synthetic document, restarted the API supervisor, verified
its invocation ID changed, retrieved the same answer and content hash through
the same TLS proxy, and retired the test document. To repeat the exercise:

```sh
cd /mnt/d/RAG_Agent
.venv-wsl/bin/python scripts/check_m28_https.py ~/.local/state/enterprise-agent-m28 --restart-check
```

These checks cover client access across the Windows/WSL boundary. Public
DNS, a publicly trusted certificate and access from another machine still
require an authorized deployment target.

| Check | Observed result |
| --- | --- |
| Windows full offline pytest | See the latest dated entry in PROGRESS.md. Signed JWT checks and role/department isolation are covered. |
| PostgreSQL 18.6 and Redis 8, private WSL sockets | Concurrent double approval produced one ticket; user-scoped Redis hits were observed. A pg_dump/pg_restore round trip preserved the committed ID. |
| Local BGE and PDF | The project PDF yielded the expected evidence, including the 35-second value. The hybrid index survived SQLite backup, deletion and revision restoration. |
| Two real Uvicorn processes | Windows and WSL Linux both passed cross-process approval and restart checks. A temporary missing ticket DB returned 503 and the service recovered when the file returned. Disabled native generation returned 503. |
| Compose and CI | Base and monitoring Compose configurations passed the standalone Compose CLI. Container execution needs a Docker engine. The GitHub workflow is in the working tree and awaits a hosted run. |
| External deployment | Pending an authorized server, DNS/TLS details and access scope. Real identity-provider login, cloud routing, paid-model capacity and external alert delivery have no live receipt. |

```powershell
.\.venv\Scripts\python.exe -m pytest -q -m "not live and not network"
.\.venv\Scripts\python.exe scripts/check_service_knowledge.py
.\.venv\Scripts\python.exe scripts/check_service_recovery.py
.\.venv\Scripts\python.exe scripts/benchmark_service.py
```

On Linux, run `python scripts/check_service_backends.py` as an unprivileged user with initdb, pg_ctl, pg_dump, pg_restore, createdb and redis-server on PATH, plus the api, service and dev extras and HTTPX. The script creates a private temporary cluster, restores into a fresh database, verifies the result, then stops both services. CI sets SERVICE_FIXTURE_CORPUS=1 to use checked-in fixtures.

## Performance report

Windows, CPython 3.11.15, one Uvicorn process over HTTP loopback, SQLite, lexical retrieval and four warmed public-manual questions. Each client request opens a connection. Mixed traffic adds ticket reads and document submissions. Success for submissions means HTTP 202 and a task ID. Percentiles use nearest rank over successful requests. Provider calls and cost were zero.

| Workload | Client threads | Requests | Errors | P50 ms after | P95 ms before / after | Successful requests/s after |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Chat | 1 | 40 | 0 | 20.27 | 32.37 / 33.07 | 52.78 |
| Chat | 10 | 40 | 0 | 35.91 | 67.93 / 51.83 | 244.91 |
| Chat | 50 | 100 | 0 | 248.60 | 249.82 / 312.11 | 168.56 |
| Chat | 100 | 200 | 0 | 273.59 | 448.52 / 315.32 | 300.12 |
| Mixed | 50 | 100 | 0 | 164.50 | 287.08 / 180.48 | 255.76 |

Repeated calls previously reselected and copied a line neighborhood from every hit. A bounded user-scoped cache now reuses those exact excerpts. In the isolated lookup benchmark (five batches of 400 calls), median mean latency fell from 0.4876 to 0.0027 ms with identical passages and offsets. Run `scripts/benchmark_compact_lookup.py` to reproduce the current measurement.

Each HTTP run completed 480 requests with zero errors. P95 moved in both directions across the single before/after sweeps; the HTTP results include scheduling, serialization and loopback overhead. The largest tested burst used 100 client threads. Sustained saturation, long-duration stability and live-provider throughput remain unmeasured.
