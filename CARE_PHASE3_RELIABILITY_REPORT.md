# CARE Phase 3 — Reliability & Performance Report

- **Audited Targets:** Render API (`https://care-api-aytm.onrender.com`) & Vercel Frontend (`https://care-frontend-five.vercel.app/`)
- **Codebase Reference:** `2c43415579634f5250745b74afdf012445dbae3d` ([server.py](file:///d:/files/OneDrive/Desktop/CARE-Agent/server.py), [utils/logger.py](file:///d:/files/OneDrive/Desktop/CARE-Agent/utils/logger.py), [frontend/lib/api.ts](file:///d:/files/OneDrive/Desktop/CARE-Agent/frontend/lib/api.ts), [frontend/app/error.tsx](file:///d:/files/OneDrive/Desktop/CARE-Agent/frontend/app/error.tsx))

---

## 1. Access Scope & Audit Transparency (Task 4)

- **Render Dashboard Logs:** **NOT ACCESSIBLE** (`render` CLI is not installed locally; no Render API key/dashboard access in this environment).
- **Vercel Deployment & Runtime Logs:** **NOT ACCESSIBLE** (`vercel whoami` returned `No existing credentials found`).
- **GitHub Deployments REST API:** Unauthenticated read returned HTTP `403` (IP rate-limit exceeded).
- Every observation below is strictly grounded in direct HTTP probes, live browser telemetry, and inspected source code — never inferred from inaccessible dashboard logs.

---

## 2. Cold-Start, Error Recovery & Observability Audit

### Cold-Start Behaviour & Timeout Resilience
- First live probe (`GET /health`) measured **`999.56ms`**, compared with **`288.53ms`–`460.18ms`** (median **`308.14ms`**) on subsequent warm requests — indicating ~700ms initial TLS/edge warmup while the Render instance was already awake.
- **Limitation:** Because Render runs on `plan: free` ([render.yaml](file:///d:/files/OneDrive/Desktop/CARE-Agent/render.yaml)), an idle spin-down after 15+ minutes (`~30–50s` cold start) could not be forced during this active probe window.
- **Mitigation Verified Live:** In live Chromium testing of `https://care-frontend-five.vercel.app/`, `HomePage` issued a non-blocking `GET https://care-api-aytm.onrender.com/health` (`200`) immediately on mount (`warmUpBackend()`), and [frontend/lib/api.ts](file:///d:/files/OneDrive/Desktop/CARE-Agent/frontend/lib/api.ts) configures a `45000ms` request timeout alongside explicit `502`/`503`/`504` gateway retry messaging.

### Frontend Recovery & Runtime Stability
- Verified `error.tsx` & `global-error.tsx` chunk-mismatch recovery bundles are compiled into the live Vercel deployment (`bundle_has_error_boundary_copy: true`) and live loads produced `0` console/hydration/asset errors.
- Previously verified locally (`9/9` Node unit tests + local Next.js browser offline check): API network/timeout/HTTP errors preserve user inputs (`submittedText`, `email`, `orderId`), expose `#care-retry-button` and `#care-edit-button`, and never show silent mock decisions.

### Correlation IDs, Logging & Monitoring Gaps
- **What Exists:**
  - Every successful `/process` decision returns a unique `ticket_id` (`dynamic_YYYYMMDDHHMMSSffffff`), and Render Cloudflare edge injects `rndr-id`.
  - [utils/logger.py](file:///d:/files/OneDrive/Desktop/CARE-Agent/utils/logger.py) emits stdout structured timestamps and appends JSONL entries (`audit_log.jsonl`) using a thread lock.
- **Identified Gaps:**
  1. **No end-to-end `X-Request-ID` / `correlation_id` middleware in [server.py](file:///d:/files/OneDrive/Desktop/CARE-Agent/server.py):** Client `400`, `403`, `500`, and `identity_validation` responses have `ticket_id: null` and no request correlation ID echoed in headers or logs (`anna-integration` supports `correlation_id` via `invoke_id`, whereas FastAPI does not).
  2. **Ephemeral File-Based Audit Logs:** `audit_log.jsonl` and `failed_cases_log.json` write to local container disk (`resolve_logs_dir()`), which resets across Render restarts/redeploys rather than shipping to durable centralized log storage.
  3. **No `/version` or Build Metadata Endpoint:** `/health` returns `{"status": "healthy"}` with no deployed Git SHA or build timestamp.
  4. **Missing External Monitoring & Alerting:** No uptime monitor (e.g., Better Stack / Pingdom), error tracker (e.g., Sentry), latency histogram metrics (`/metrics`), or alert threshold notifications exist in repository configuration.

---

## 3. Controlled Performance Benchmark (Task 5)

Executed carefully against `https://care-api-aytm.onrender.com` without disruptive load generation:

| Benchmark | Samples | Min (ms) | Median (ms) | Max (ms) | Server `processing_time_ms` | HTTP Statuses |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `GET /health` (warm sequential) | `5` | `288.53` | `308.14` | `460.18` | N/A | `5/5` (`200`) |
| `POST /process` (`ORD-1008` status) | `5` | `285.64` | `303.51` | `377.26` | `1.0`–`2.0ms` | `5/5` (`200`) |
| `POST /process` (repeated 5x check) | `5` | `301.94` | `358.69` | `552.03` | `1.0`–`36.0ms` | `5/5` (`200`) |
| `POST /process` (`"I need some help..."`) | `3` | `300.00` | `321.59` | `372.51` | `0.0`–`1.0ms` (observed across 6 functional vague probes) | `3/3` (`200`) |
| Controlled Concurrency (`2x /health` + `2x /process`) | `4` parallel | `303.76` | — | `395.54` (`413.68ms` total wall) | — | `4/4` (`200`) |
| `GET https://care-frontend-five.vercel.app/` (root + 9 chunks) | `1 + 9` | `415.15` (chunk) | `585.34` (chunk) | `2156.03` (initial root doc) | Static/CDN HIT | `10/10` (`200`) |

### Performance & Redundancy Findings
- **Backend compute latency is trivial (`1–36ms`)**: virtually all API latency (`~300–550ms`) is TLS + cross-region internet RTT + Render free-tier single-worker handling.
- **Sync JSON Disk Reloading Per Request (`tools/customer.py`, `tools/order.py`, `tools/product.py`):** Each `/process` request reads and deep-copies local JSON dataset files synchronously (`customers.json`, `orders.json`, `products.json`), causing occasional `~36ms` server spikes and limiting scalability if datasets grow.
- **No Unnecessary Frontend Requests Observed:** Live browser check confirmed Vercel loaded `10` static assets (`200`) + `1` non-blocking `/health` pre-warm (`200`) with zero polling loops or duplicate font requests.
- **Retry / Timeout Assessment:** Client `45000ms` timeout avoids false failures on Render cold starts, with manual `Retry request` (never auto-retrying POST mutations on `4xx`/`5xx`, preventing unintended duplicate work).
