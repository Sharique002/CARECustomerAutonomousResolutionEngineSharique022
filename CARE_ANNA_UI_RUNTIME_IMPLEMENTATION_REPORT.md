# CARE — Anna UI Runtime Bundle Implementation Report

**Repository:** `D:\files\OneDrive\Desktop\CARE-Agent` (`https://github.com/Sharique002/CARECustomerAutonomousResolutionEngineSharique022`)  
**Branch:** `feat/care-anna-ui-runtime-bundle` (created from `care-upstream/main` at `2c43415`; `main` and `test/care-phase3-production-acceptance` left untouched)  
**Target CARE Backend API:** `https://care-api-aytm.onrender.com/process` (`POST`)  
**Prepared Bundle Directory:** `D:\files\OneDrive\Desktop\CARE-Agent\anna-ui-bundle\bundle`  
**Anna App Manifest & Metadata:** `D:\files\OneDrive\Desktop\CARE-Agent\anna-ui-bundle\manifest.json`, `D:\files\OneDrive\Desktop\CARE-Agent\anna-ui-bundle\app.json`

---

## 1. Executive Summary

CARE's existing Next.js frontend (`frontend/`) was audited for static export compatibility, updated to support all four verified API fields (`input`, `email`, `customer_id`, `order_id`) and explicit visibility of decision/confidence/policy/reasoning/escalation/simulation state, and packaged into an Anna-compatible static SPA bundle rooted at `anna-ui-bundle/bundle/index.html` using strictly relative asset paths and zero inline scripts.

**Important Live-Deployment CORS Finding:** During real browser verification against live `https://care-api-aytm.onrender.com/process`, outbound cross-origin requests from embedded test origins (`http://127.0.0.1:4190` and `http://localhost:5180`) failed CORS preflight (`OPTIONS` -> `400`, missing `Access-Control-Allow-Origin`) because the currently deployed `main` branch configuration in Render restricts `CARE_CORS_ORIGINS` to `https://care-frontend-five.vercel.app`, `http://localhost:3000`, and `http://127.0.0.1:3000`. As required, no mock fallback activated; the UI displayed its honest error recovery state (`#care-error-card`) preserving all user inputs. Corresponding CORS support for Anna Cloud (`https://*.anna.ai`, `https://*.anna.partners`) and local Anna Dev (`http://localhost:5180`, `http://127.0.0.1:5180`) has been implemented on this branch in `server.py` and `render.yaml`, ready for deployment when authorized.

---

## 2. Next.js Static Export Inspection & Architectural Findings

1. **Direct Component Compatibility:**
   - `frontend/app/` contains no dynamic route parameters (`[id]`), no `next/image` usages, no `next/font/google` remote font loads, and no server actions or API routes. All UI components (`app/page.tsx`, `components/ChatInput.tsx`, `components/DecisionView.tsx`, `components/DetailsPanel.tsx`, `components/LoadingFlow.tsx`) are `"use client"` components backed by `frontend/lib/api.ts`.
   - Adding opt-in `CARE_EXPORT_TARGET=anna` (`output: "export"`, `images: { unoptimized: true }`) in `frontend/next.config.ts` compiles cleanly with `next build` (`.next` Vercel output remains default when `CARE_EXPORT_TARGET` is unset).

2. **Blockers Discovered in Raw `next build` (`output: "export"`) Output (`frontend/out/`):**
   - **Root-absolute URLs (`/_next/` & `/care-bg.jpg`):** Next.js `out/index.html`, emitted CSS, and Turbopack runtime chunks hardcode `/_next/static/...` root-absolute paths, and `frontend/app/globals.css:73` uses `background: url("/care-bg.jpg")`. Under an embedded subpath such as `/anna-apps/<slug>/dev/index.html`, root-absolute asset requests resolve against origin root `/` and return HTTP `404`.
   - **App Router Path Matching:** Next.js App Router matches `window.location.pathname` against `/` during client hydration; when loaded under an arbitrary subpath (e.g., `/anna-apps/anna-ui-bundle/dev/index.html?wid=...&t=...`), raw App Router hydrates into `_not-found` unless `location.pathname` is rewritten.
   - **Strict Anna CSP Incompatibility:** Anna's manifest validation (`ui.csp_overrides["script-src"]`) disallows `'unsafe-inline'`, whereas Next.js static export embeds inline `<script>` hydration blocks (`self.__next_f.push(...)`) inside `index.html`.

3. **Chosen Architecture (`frontend/scripts/build-anna-bundle.mjs`):**
   - Compiles a **single-source-of-truth React 19 SPA bundle** directly from `frontend/app/page.tsx`, `frontend/components/*`, `frontend/lib/api.ts`, and `frontend/app/globals.css` (`@tailwindcss/postcss` + TypeScript + Next's bundled `webpack` and `terser`, requiring zero new runtime npm dependencies).
   - Bakes `NODE_ENV="production"`, `NEXT_PUBLIC_API_URL="https://care-api-aytm.onrender.com"`, and `NEXT_PUBLIC_CARE_DEMO_MODE="false"` at build time (`isDemoMockEnabled()` always evaluates `false` in production).
   - Emits strictly relative paths (`./assets/app.css`, `./assets/app.js`, `./favicon.ico`, and rewritten CSS `url("../care-bg.jpg")`), zero `/_next/` references, zero `eval` / `new Function`, and zero inline `<script>` or `<style>` blocks.
   - Preserves `frontend/`'s standard `npm run build` (`outputDirectory: ".next"`) and `frontend/vercel.json` completely untouched, while leaving `anna-integration/` (the Executa-backed Anna integration) intact.

---

## 3. Code & Bundle Changes Implemented

| File | Purpose |
| :--- | :--- |
| `frontend/lib/api.ts` | Added `customer_id?: string` to `CareRequest`, forwarded `customer_id` in `POST /process` JSON body alongside `input`, `email`, and `order_id`; added optional `window.__CARE_API_URL__` override support inside `getApiBaseUrl()`. |
| `frontend/components/ChatInput.tsx` | Added `Customer ID (optional)` field (`#care-customer-id-input`, placeholder `C001`) alongside `Registered email` and `Order ID (optional)` in a responsive 3-column grid (`grid-cols-1 sm:grid-cols-3`) suitable for desktop and Anna pane sizes (`360px`+). |
| `frontend/app/page.tsx` | Wired `customerIdInput` and `lastSubmitted.customerId` through submission, retry, edit-inputs, and preserved error display (`#care-error-card`). |
| `frontend/components/DecisionView.tsx` | Added visible metadata summary strip (`#care-decision-metadata`) displaying `Decision`, `Policy`, `State`, `Simulated` / `Live Action`, `Escalation Required` / `No Escalation`, and `ticket_id`, plus rendered `alternatives` when returned. |
| `frontend/components/DetailsPanel.tsx` | Added `type="button"`, `aria-expanded`, `focus-visible` focus rings, and an `Actions Evaluated` section rendering `data.actions`. |
| `frontend/app/globals.css` | Adjusted `--color-text-secondary` (`#9d9db5`) and `--color-text-muted` (`#8a8aa6`) for >= 4.5:1 WCAG AA contrast on dark obsidian surfaces. |
| `frontend/next.config.ts` | Added opt-in static export configuration gated by `CARE_EXPORT_TARGET=anna`. |
| `frontend/package.json` | Added `"build:anna": "node scripts/build-anna-bundle.mjs"`. |
| `frontend/scripts/anna-entry.tsx` | Pure React 19 SPA entry mounting CARE's background layers and `HomePage` inside an error boundary. |
| `frontend/scripts/build-anna-bundle.mjs` | Automated builder producing CSS, minified JS, static media, `index.html`, and post-build invariant assertions. |
| `frontend/tests/api.test.ts` | Updated payload assertion test to verify trimmed `customer_id` forwarding. |
| `anna-ui-bundle/app.json` | Anna app slug/version metadata (`care-customer-support-ui`, `1.0.0`). |
| `anna-ui-bundle/manifest.json` | Schema 4 manifest with `static-spa`, `entry: "index.html"`, `form_factors: ["desktop", "mobile"]`, `external_origins: ["https://care-api-aytm.onrender.com"]`, `csp_overrides.connect-src: ["https://care-api-aytm.onrender.com"]`. |
| `anna-ui-bundle/bundle/` | Generated Anna-ready static bundle (`index.html`, `assets/app.css`, `assets/app.js`, `care-bg.jpg`, `care-logo.png`, `favicon.ico`). |
| `server.py`, `render.yaml`, `tests/test_care_repairs.py` | Added RFC-1123 guarded Anna origin regex (`^https://(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)*(?:anna\.ai|anna\.partners)$`), env override wildcard rejection (`_resolve_cors_origin_regex`), and `localhost:5180` / `127.0.0.1:5180` to `CARE_CORS_ORIGINS` plus CORS preflight regression assertions. |
| `tests/test_anna_ui_bundle.py` | Automated tests verifying manifest schema, relative URLs, zero inline scripts/styles, zero `/_next/`, media presence, Render endpoint, and verified request fields. |

---

## 4. Anna UI Bundle File Inventory (`anna-ui-bundle/bundle/`)

| Artifact Path | Size (bytes) | Role |
| :--- | ---: | :--- |
| `index.html` | 640 | Clean SPA entry (`./favicon.ico`, `./assets/app.css`, `./assets/app.js`, zero inline script/style) |
| `assets/app.css` | 49,466 | Compiled Tailwind CSS v4 + glass/animations (`url("../care-bg.jpg")`) |
| `assets/app.js` | 233,753 | Minified React 19 CARE UI + API client targeting `https://care-api-aytm.onrender.com/process` |
| `care-bg.jpg` | 241,014 | Hero backdrop texture referenced relatively from CSS |
| `care-logo.png` | 236,313 | CARE brand graphic asset |
| `favicon.ico` | 25,931 | Application icon referenced relatively from `index.html` |

Total bundle size: ~787 KB across 6 files (well within Anna's 50 MB per-file and 1 GB total limits).

---

## 5. Verification & Test Evidence

### Automated Builds, Unit Tests, & Strict Manifest Validation (Run After Final Code Edits)

| Check Command | Observed Result |
| :--- | :--- |
| `frontend`: `npm run build:anna` | Passed (exit `0`; emitted 6-file bundle targeting `https://care-api-aytm.onrender.com/process`) |
| `frontend`: `npm test` (`node --test tests/api.test.ts`) | **9 passed, 0 failed** (confirms `input`, `email`, `customer_id`, `order_id` payload forwarding and zero mock fallback) |
| `frontend`: `npm run lint` (`eslint`) | Passed (exit `0`) |
| `frontend`: `npx tsc --noEmit` | Passed (exit `0`) |
| `frontend`: `npm run build` (`next build`) | Passed (exit `0`; standard Vercel `.next` output preserved) |
| Root: `.venv\Scripts\python.exe -m pytest tests anna-integration/tests -q` | **59 passed, 0 failed** (includes new `tests/test_anna_ui_bundle.py` and updated `tests/test_care_repairs.py`; 1 pre-existing `StarletteDeprecationWarning`) |
| `anna-ui-bundle`: `anna-app validate --strict` | Passed (`✓ validate passed`, `@anna-ai/app-schema dispatcher_version=0.38.0`) |
| `anna-integration`: `anna-app validate --strict` | Passed (`✓ validate passed`, existing Executa integration preserved) |

### Live Browser Runtime & Subpath Verification (Run Before Final `manifest.json` `form_factors` & Pytest Additions)

- **Strict Subpath + CSP Harness (`http://127.0.0.1:4190/embedded/anna/care-v1/index.html`):**
  - Mounted `anna-ui-bundle/bundle/` under a nested subpath that returned `404` on any root-path access and enforced `default-src 'self' data: blob:; script-src 'self'; connect-src 'self' https://care-api-aytm.onrender.com`.
  - Observed `GET .../index.html`, `.../assets/app.css`, `.../assets/app.js`, and `.../care-bg.jpg` all returned HTTP `200`, with `0` root requests and `0` CSP violations.
  - Submitting `"My item arrived damaged"` (`alice.turner@email.com`, `C001`, `ORD-1001`) sent `OPTIONS`/`POST` to `https://care-api-aytm.onrender.com/process`; Render rejected CORS preflight (`400`, missing `Access-Control-Allow-Origin`). UI cleanly transitioned to `#care-error-card` (`"Backend service unavailable"`, preserved inputs displayed, `Retry request` & `Edit inputs` buttons visible, no mock fallback).
- **End-to-End Local Backend via Subpath (`http://127.0.0.1:4191/subpath/care-local/ui/index.html` -> `http://127.0.0.1:8000`):**
  - Confirmed `POST /process` JSON `{ input, email, customer_id, order_id }` (`200 OK`, 16-21ms) and `0` console/CSP errors across:
    1. **Damaged Refund** (`C001`, `alice.turner@email.com`, `ORD-1001`): `Refund Eligible (Simulated)`, `95% • High Confidence`, `Decision: refund`, `Policy: damaged item policy`, `State: simulated`, `Simulated`, `No Escalation`, expanded `Reasoning Steps`, `Confidence Breakdown`, and `Actions Evaluated`.
    2. **Customer ID Only Order Status** (`C001`, blank email, blank order ID): `Information Provided`, `90% • High Confidence`, `Decision: reply`, `Policy: order status check`, `State: completed`, `ORD-1001 · delivered`.
    3. **Vague / Unidentified Request** (`"I need some help with something."`, blank email/IDs): `More Info Needed`, `35% • Low Confidence`, `Decision: ask`, `Policy: identity validation`, `State: needs info`.
    4. **Inferred Order Clarification** (`bob.mendes@email.com`, `C002`, blank order ID): `Clarification Needed`, `40% • Low Confidence`, `Decision: ask_clarification`, `Policy: return policy`, `State: needs info`, `ORD-1002 · delivered` inferred notice, expanded `ask clarification` action.
- **Official Anna Dev Harness (`anna-app dev --no-llm --port 5180` inside `anna-ui-bundle/`):**
  - Harness started with `@anna-ai/app-runtime` (`uvx anna-app-runtime-local@0.2.0a41`) and mounted `/anna-apps/anna-ui-bundle/dev/index.html?...` inside `<iframe id="app">` (`connected`, `760×720`).
  - Observed `index.html`, `assets/app.css`, `assets/app.js`, and `care-bg.jpg` all loaded HTTP `200` with `0` 404s and `0` CSP violations. Observed live Render CORS block from `http://localhost:5180` handled cleanly by `#care-error-card`. *(Note: after this harness run, `"form_factors": ["desktop", "mobile"]` was added to `anna-ui-bundle/manifest.json` and verified via `anna-app validate --strict` so Anna's mobile toggle is enabled in future runs.)*

---

## 6. Anna Developer Console & Deployment Instructions

1. **Ensure CARE Render Backend Permits Anna Origins (Required Before Live Anna Cloud Calls):**
   - Either deploy this branch (`server.py` + `render.yaml`) to the Render `care-api` service, **or** in the Render Dashboard (`care-api` -> **Environment**), add the hosted Anna UI origin(s) (and `http://localhost:5180,http://127.0.0.1:5180` for local Anna Dev testing) to `CARE_CORS_ORIGINS`.
   - Do **not** set `CARE_CORS_ORIGINS` to `*`.
2. **Rebuilding the Static Bundle Locally (When Needed):**
   ```powershell
   cd D:\files\OneDrive\Desktop\CARE-Agent\frontend
   npm run build:anna
   ```
   Output is written to `D:\files\OneDrive\Desktop\CARE-Agent\anna-ui-bundle\bundle`.
3. **Uploading via Anna Developer Console (Web UI):**
   - Package/upload the contents of **`D:\files\OneDrive\Desktop\CARE-Agent\anna-ui-bundle\bundle`** (making sure `index.html`, `assets/app.css`, `assets/app.js`, `care-bg.jpg`, `care-logo.png`, and `favicon.ico` sit at the bundle root).
   - Set **Format** to `static-spa` and **Entry point** to `index.html`.
   - Under **External Origins / CSP `connect-src`**, configure:
     `https://care-api-aytm.onrender.com`
   - Configure view dimensions matching `anna-ui-bundle/manifest.json` (`default_size`: `760 x 720`, `min_size`: `360 x 340`, form factors: `desktop`, `mobile`).
4. **Uploading via Anna CLI (Alternative):**
   - Run `anna-app validate --strict` inside `anna-ui-bundle/`, authenticate with `anna-app login`, and publish only when explicitly authorized.
