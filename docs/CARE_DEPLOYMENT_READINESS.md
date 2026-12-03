# CARE Deployment Readiness Report

- **Branch:** `fix/order-status-intent-and-api-fallback` (targeting `care-upstream/main`)
- **Backend Blueprint:** [render.yaml](file:///d:/files/OneDrive/Desktop/CARE-Agent/render.yaml)
- **Frontend Deployment Target:** Vercel (`https://care-frontend-five.vercel.app`)
- **Backend Deployment Target:** Render (`https://care-api-aytm.onrender.com`)

---

## 1. Environment & Configuration Alignment

| Component | Setting / Config | Value / State Verified | Notes |
| :--- | :--- | :--- | :--- |
| Render API (`render.yaml`) | `CARE_CORS_ORIGINS` | `https://care-frontend-five.vercel.app,http://localhost:3000,http://127.0.0.1:3000` | Explicitly configured; no wildcard `*` |
| Backend CORS Fallback (`server.py`) | `_DEFAULT_CORS_ORIGINS` | Includes `https://care-frontend-five.vercel.app` + local dev origins | Trailing slashes normalized; wildcard entries filtered out |
| Frontend API Base (`frontend/lib/api.ts`) | `NEXT_PUBLIC_API_URL` | Defaults to `http://localhost:8000` when unset; Vercel prod bundle points to `https://care-api-aytm.onrender.com` | Verified `getApiBaseUrl()` strips trailing `/` |
| Demo Fallback Gate (`frontend/lib/api.ts`) | `NEXT_PUBLIC_CARE_DEMO_MODE` | Must stay unset (`false`) in Vercel production; `NODE_ENV === "production"` enforces `isDemoMockEnabled() === false` | Zero offline mock fallback occurs in production |

---

## 2. Verification of Target Services & Tooling Boundaries

- **Verified via HTTP + Browser:**
  - `https://care-api-aytm.onrender.com/health` (`200`), `/` (`200`), and `OPTIONS /process` CORS preflight for `https://care-frontend-five.vercel.app` (`200`) were observed live before code edits.
  - `https://care-frontend-five.vercel.app/` (`200`) was confirmed to point at `https://care-api-aytm.onrender.com`.
  - Updated CORS allowlist/blocking (`https://care-frontend-five.vercel.app` allowed, `https://evil.example.com` denied) and production `next build` + live `next start` + `uvicorn` E2E behavior were verified locally after repairs.
- **Not Executed Automatically (by constraint / missing cloud credentials):**
  - No automatic deployment to Render or Vercel was performed.
  - Cloud deployment dashboards cannot be inspected automatically because `gh` and `render` CLIs are absent, `vercel` CLI is unauthenticated, and unauthenticated GitHub `/deployments` requests hit rate limits (`403`).

---

## 3. Go-Live Checklist (Post-Merge Operator Actions)

1. Merge Pull Request from `fix/order-status-intent-and-api-fallback` into `main` on `Sharique002/CARECustomerAutonomousResolutionEngineSharique022`.
2. Confirm Render `care-api` auto-deploys from `main` (or manually trigger Deploy Latest Commit) and verify environment variables include:
   - `PYTHON_VERSION=3.11`
   - `CARE_CORS_ORIGINS=https://care-frontend-five.vercel.app`
3. Confirm Vercel frontend project (`care-frontend-five`) deploys from `main` (`frontend/` root directory) with:
   - `NEXT_PUBLIC_API_URL=https://care-api-aytm.onrender.com`
   - `NEXT_PUBLIC_CARE_DEMO_MODE` unset (do NOT enable in production).
4. Run smoke checks against production after deploy:
   - `GET https://care-api-aytm.onrender.com/health` -> `200 {"status": "healthy"}`
   - `POST https://care-api-aytm.onrender.com/process` with `{"input": "What is the current status of my order ORD-1008?", "email": "henry.marsh@email.com"}` -> `reply` (`order_status_check`, `delivered`)
   - Cross-customer `ORD-1001` as `henry.marsh@email.com` -> HTTP `403` `access_denied`.

---

## 4. Rollback Plan

- **Git:** `git revert <merge-commit-sha>` on `main` (reverts back cleanly to prior baseline commit `af49ffddcc5e82a30786654f28fb436b35898863`).
- **Render:** Select the previous successful deployment (`af49ffd`) in Render Dashboard -> **Rollback / Redeploy**.
- **Vercel:** Open Vercel Dashboard -> **Deployments** -> **Promote / Instant Rollback** to the prior production deployment.
