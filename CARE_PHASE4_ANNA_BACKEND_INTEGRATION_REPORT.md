# CARE Phase 4 — Anna Backend Integration & Deployment Report

- **Repository:** `https://github.com/Sharique002/CARECustomerAutonomousResolutionEngineSharique022` (`care-upstream` remote)
- **Local Repository:** `D:\files\OneDrive\Desktop\CARE-Agent`
- **Feature Branch:** `feat/care-anna-ui-runtime-bundle`
- **Branch Commits (ahead of `care-upstream/main` `2c43415`):**
  - `05c0a84dc38990d0024fe4ba2732e7a75f39b849` — `feat(anna-ui): build CSP-safe static SPA bundle with customer_id and subpath support`
  - `19ff84642b2014b89b43a380e35699085fbd6709` — `fix(cors): harden Anna origin label validation and env override guard`
- **Remote Baseline Note:** Local `main` is at `0a23fa12c5a7f13a5cbcbb7988f997b84fd9cfc8`, while `care-upstream/main` (the GitHub base branch onto which PRs #1–#3 were merged) is at `2c43415579634f5250745b74afdf012445dbae3d`. `feat/care-anna-ui-runtime-bundle` branches cleanly from `2c43415`.

**Phase 4 Pre-Merge Status:** **TASKS 1–7 VERIFIED LOCALLY | TASKS 8–9 BLOCKED BY OUTBOUND GITHUB CONNECTIVITY | TASKS 12–15 PENDING PR MERGE & DEPLOY**

---

## 1. Deliverables & Status Matrix

| Deliverable / Milestone | Current Value / Status |
| :--- | :--- |
| **PR URL** | **Not yet created (Blocked at Task 8)** — outbound connections to `github.com` failed from both CLI (`HTTP 502` / `EOF (tunnel github.com:443)`, SSH timeout) and browser (`net::ERR_CONNECTION_CLOSED`). |
| **Merge Commit SHA** | **Pending** — PR has not been pushed, approved, or merged (`Task 11`: do not merge automatically). |
| **Render Deployment Status** | **Pending Merge** — `https://care-api-aytm.onrender.com` was also unreachable (`HTTP 502` via proxy) during Phase 4 network probes and has not been redeployed with `feat/care-anna-ui-runtime-bundle`. |
| **Live CORS Verification Results** | **Pending Merge & Deploy** — Verified locally via FastAPI `TestClient`; live post-deploy verification (`Task 14`) awaits PR merge and Render redeploy. |

---

## 2. Diff, Vercel Preservation, Bundle & CORS Security Audit (Tasks 1–6)

1. **Diff Inspection Against Baseline:**
   - Across `care-upstream/main..19ff846` (`24` files), changes cover:
     - Shared frontend `customer_id` + visible metadata/actions/contrast updates (`frontend/lib/api.ts`, `frontend/components/ChatInput.tsx`, `frontend/app/page.tsx`, `frontend/components/DecisionView.tsx`, `frontend/components/DetailsPanel.tsx`, `frontend/app/globals.css`, `frontend/tests/api.test.ts`).
     - Static SPA builder and opt-in static export (`frontend/next.config.ts`, `frontend/package.json`, `frontend/scripts/anna-entry.tsx`, `frontend/scripts/build-anna-bundle.mjs`).
     - Standalone Anna UI package (`anna-ui-bundle/app.json`, `anna-ui-bundle/manifest.json`, `anna-ui-bundle/bundle/{index.html,assets/app.css,assets/app.js,care-bg.jpg,care-logo.png,favicon.ico}`) + automated bundle regression tests (`tests/test_anna_ui_bundle.py`).
     - Backend CORS hardening and tests (`server.py`, `render.yaml`, `tests/test_care_repairs.py`).
     - Implementation documentation (`CARE_ANNA_UI_RUNTIME_IMPLEMENTATION_REPORT.md`).
2. **Vercel Deployment Preservation (`Task 3`):**
   - `git diff care-upstream/main..19ff846 -- frontend/vercel.json` and `git diff 0a23fa12..19ff846 -- frontend/vercel.json` are both empty.
   - `frontend/vercel.json` (`framework: "nextjs"`, `buildCommand: "npm run build"`, `outputDirectory: ".next"`) and default `npm run build` remain untouched (`CARE_EXPORT_TARGET=anna` is strictly opt-in in `frontend/next.config.ts`).
3. **CORS Configuration & Wildcard Safety Review (`Tasks 5–6`):**
   - `render.yaml` appends `http://localhost:5180,http://127.0.0.1:5180` to `CARE_CORS_ORIGINS` alongside `https://care-frontend-five.vercel.app`, `http://localhost:3000`, and `http://127.0.0.1:3000` (no `*` wildcard).
   - `server.py` keeps `allow_credentials=False`, restricts methods to `["GET", "POST", "OPTIONS"]`, filters `"*"` out of `CARE_CORS_ORIGINS`, and enforces `_DEFAULT_CORS_ORIGIN_REGEX`:
     ```python
     r"^https://(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)*(?:anna\.ai|anna\.partners)$"
     ```
   - Added `_resolve_cors_origin_regex()` in `server.py` (`19ff846`) to reject catch-all regex overrides (`*`, `.*`, `.+`), malformed patterns, or any regex matching untrusted/opaque origins (`https://evil.example.com`, `http://evil.example.com`, `null`, `""`), falling back to `_DEFAULT_CORS_ORIGIN_REGEX`.
   - Verified in `tests/test_care_repairs.py` against `TestClient(care_server.app)` (`OPTIONS /process`):
     - Allowed: `https://care-frontend-five.vercel.app`, `https://anna.ai`, `https://anna.partners`, `https://apps.anna.partners`, `https://studio.app.anna.ai`.
     - Rejected (no `access-control-allow-origin` header): `https://evil.example.com`, `https://fakeanna.ai`, `https://evil-anna.partners`, `https://anna.ai.evil.com`, `https://-bad.anna.ai`, `https://bad-.anna.partners`, `http://apps.anna.ai`, `https://apps.anna.ai:8443`, `null`, `*`.

---

## 3. Verification Results (Task 7 — Run After Final Code Edits `19ff846`)

| Check | Result | Observed Details |
| :--- | :--- | :--- |
| Frontend tests (`npm test`) | **PASS** | `9 passed, 0 failed` (`tests/api.test.ts`, Node `v24.14.0`) |
| ESLint (`npm run lint`) | **PASS** | Exit `0` (`eslint`, 0 errors/warnings) |
| TypeScript (`npx tsc --noEmit`) | **PASS** | Exit `0` |
| Next.js production build (`npm run build`) | **PASS** | Exit `0` (`Next.js 16.2.4 Turbopack`, static routes `/` & `/_not-found`) |
| Anna static bundle build (`npm run build:anna`) | **PASS** | Exit `0` (`6` files in `anna-ui-bundle/bundle/`, targeting `https://care-api-aytm.onrender.com/process`) |
| Python pytest suite (`pytest tests anna-integration/tests -q`) | **PASS** | `59 passed, 0 failed` (`1` pre-existing Starlette `httpx` deprecation warning) |
| Anna strict validation (`anna-app validate --strict`) | **PASS** | Passed on both `anna-ui-bundle/` and `anna-integration/` (`@anna-ai/app-schema dispatcher_version=0.38.0`) |

---

## 4. Network Blocker Observed During Push / PR Creation (Tasks 8–9)

When attempting remote verification and push using sanctioned transport paths:
- `git -c http.sslBackend=openssl ls-remote care-upstream HEAD` -> `remote: Backend error: EOF (tunnel github.com:443)` -> HTTP `502` (exit `128`).
- `git -c http.sslBackend=openssl push -u care-upstream feat/care-anna-ui-runtime-bundle` -> `remote: Backend error: EOF (tunnel github.com:443)` -> HTTP `502` (`PUSH_EXIT=128`).
- `python urllib.request.urlopen(...)` to `github.com` and `care-api-aytm.onrender.com/health` -> `HTTP Error 502: Bad Gateway`; `ssh -T git@github.com` -> `Connection timed out`.
- Browser check against `https://github.com/Sharique002/CARECustomerAutonomousResolutionEngineSharique022/pulls` and `/commits/main` -> `net::ERR_CONNECTION_CLOSED`.

---

## 5. Draft Pull Request Content & Operator Runbook

Once outbound GitHub connectivity is available, run from `D:\files\OneDrive\Desktop\CARE-Agent`:

```powershell
git push -u care-upstream feat/care-anna-ui-runtime-bundle
```

Then open a Pull Request targeting **`main`** (on `Sharique002/CARECustomerAutonomousResolutionEngineSharique022`) from **`feat/care-anna-ui-runtime-bundle`**:

- **Suggested Title:** `Phase 4: Anna UI Runtime Bundle Integration and Backend CORS Support`
- **PR Summary Points (Including Render CORS Requirement):**
  - Adds standalone, CSP-clean static SPA UI bundle (`anna-ui-bundle/bundle/index.html`) + Schema 4 manifest (`anna-ui-bundle/manifest.json`) calling `POST https://care-api-aytm.onrender.com/process` with verified fields (`input`, `email`, `customer_id`, `order_id`), relative assets, and explicit error states with zero mock fallback.
  - Preserves Vercel Next.js build (`frontend/vercel.json`, default `.next` output) and existing `anna-integration/` Executa integration unchanged.
  - **Render CORS Requirement:** Updates `server.py` (guarded RFC-1123 HTTPS origin regex for `*.anna.ai` and `*.anna.partners`) and `render.yaml` (`CARE_CORS_ORIGINS` adds `http://localhost:5180` and `http://127.0.0.1:5180`). **Note:** If Render `CARE_CORS_ORIGIN_REGEX` is set manually in Render Dashboard, ensure it is either unset (to use the built-in guarded Anna regex) or matches only trusted Anna origins without `*`/`.*`. After PR approval and merge into `main`, trigger/verify Render deployment of the merged `main` commit before running Tasks 12–15.
