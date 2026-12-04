# CARE Phase 3 — Security Audit Report

- **Target API:** `https://care-api-aytm.onrender.com`
- **Target Frontend:** `https://care-frontend-five.vercel.app/`
- **Audited Codebase:** `2c43415579634f5250745b74afdf012445dbae3d`
- **Test Mode:** Non-destructive black-box HTTP probes, live browser verification, and static source review

---

## 1. Security Verification Matrix

| Security Control | Test Vectors Executed | Observed Result | Status |
| :--- | :--- | :--- | :--- |
| Cross-Customer Ownership (`HTTP 403`) | 4 authenticated vectors targeting Alice Turner's `ORD-1001` from Henry Marsh (`henry.marsh@email.com` / `C008`): natural-language mention, `order_id="ORD-1001"`, lowercase `order_id="ord-1001"`, and `customer_id="C008"` | All 4 returned **`HTTP 403`** (`status="access_denied"`, `policy_applied="order_ownership_validation"`, `decision_type="reject"`, `result_state="error"`). Verified live via API and live in Vercel browser UI (`Request rejected (HTTP 403)`). | **PASS** |
| Zero PII & Order Detail Leakage | Automated scan across `403`, `400`, `422`, `404`, and `identity_validation` bodies for `alice`, `turner`, `c001`, `p001`, `headphones`, `129.99`, `2024-02-14`, tracebacks, and local filesystem paths | `0` leaked substrings across all responses (`leaked=[]`). | **PASS** |
| Malformed `order_id` Validation | `' OR 1=1 --`, `../ORD-1001`, `<script>alert(1)</script>`, plus conflicting body/message IDs (`ORD-1014` vs `ORD-1008`) | All malformed IDs rejected cleanly with **`HTTP 400`** (`"Invalid order_id format. Expected format such as ORD-1008."`); conflict returned `HTTP 400` (`status="order_conflict"`). | **PASS** |
| Identity Bypass Resistance | Missing `email`/`customer_id`, `email=""`, unknown email, and mismatching `email` + `customer_id` (`henry.marsh@email.com` + `C001`) | Never falls back to default `C001`; missing/empty/unknown returns `identity_validation` (`ask`, `conf=0.35`); mismatched identity rejected at **`HTTP 400`** (`identity_mismatch`). | **PASS** |
| CORS Allowlist Enforcement | `OPTIONS /process` with `Origin: https://care-frontend-five.vercel.app`, `https://evil.example.com`, `http://localhost:3000`, `null` | Only `https://care-frontend-five.vercel.app` received `HTTP 200` + `access-control-allow-origin`. Untrusted/dev/null origins received `HTTP 400` with no `access-control-allow-origin` header. | **PASS** |
| Production Demo/Mock Disabled | Inspected live Vercel HTML & JS chunks + live UI `HTTP 403` state | `isDemoMockEnabled()` is gated strictly off `NODE_ENV === "production"`; `#care-demo-banner` and `#care-demo-fallback-button` stayed `0` in production browser testing. | **PASS** |
| Error Non-Disclosure | Raw invalid JSON `{not-json`, nonexistent route `/phase3-nonexistent-check`, `/nonexistent-phase3-endpoint` | FastAPI returned clean JSON (`422 json_invalid`, `404 Not Found`); Vercel returned `404`; zero Python tracebacks, env secrets, or file paths exposed. | **PASS** |

---

## 2. Authentication & Authorization Boundary Notes (Critical Clarification)

- **Identity Check (`HTTP 200`, `identity_validation`) vs Ownership Enforcement (`HTTP 403`, `order_ownership_validation`):**
  When no `email` or `customer_id` is supplied, `server.py` cannot verify caller identity and returns `HTTP 200` `decision_type="ask"`, `policy_applied="identity_validation"`. Once a customer account is authenticated (`email` or `customer_id`), any reference to an order owned by a different customer strictly returns **`HTTP 403`** (`access_denied`).
- **Account Authentication Limitation (Architectural Note):** CARE authenticates requests via email/customer ID lookup against demo customer records without password/JWT/session tokens (`ProcessRequest` accepts `email` or `customer_id` directly), which is expected for this simulated autonomous support engine but would require real user authentication tokens/session proofs before handling live external customer accounts.

---

## 3. Hardening Gaps & Security Recommendations

| Priority | Observation | Recommended Remediation |
| :--- | :--- | :--- |
| Medium | Render API responses (`uvicorn`/`cloudflare`) and Vercel frontend responses lacked `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY` (or CSP `frame-ancestors`), `Referrer-Policy`, and `Content-Security-Policy` headers (Vercel currently emits `Strict-Transport-Security` only). | Add FastAPI response security header middleware (`X-Content-Type-Options: nosniff`, `Cache-Control: no-store` on `/process`) and configure `headers` in [vercel.json](file:///d:/files/OneDrive/Desktop/CARE-Agent/frontend/vercel.json) or [next.config.ts](file:///d:/files/OneDrive/Desktop/CARE-Agent/frontend/next.config.ts). |
| Low | In `server.py`, `order_conflict` HTTP `400` still carries `confidence: 0.5` while `identity_validation` / `order_validation` use `0.35`–`0.40`. | Align `order_conflict` payload `confidence` to `0.35`. |
| Info | CARE uses synthetic local JSON customer/order datasets and no external secrets or payment keys live in the repo; production should restrict `/process` behind authenticated sessions if promoted beyond demo/simulation use. | Add bearer/session auth middleware prior to connecting live OMS/payment APIs. |
