# FINAL_PRE_RELEASE_AUDIT — CARE × Anna Integration

- **Audit Date:** 2026-12-02
- **Repository Workspace:** `D:\files\OneDrive\Desktop\CARE-Agent`
- **Audited Branch / Commit:** `feature/care-anna-integration` @ `552d7b2` (`552d7b2 Remediate CARE audit defects, Anna app config, and standalone packaging`)
- **Comparison Baseline:** `main` @ `0a23fa12c5a7f13a5cbcbb7988f997b84fd9cfc8` (`origin/main` identical)
- **Configured Git Remote (`origin`):** `https://github.com/Sharique002/Agentic_AI_hackathon2026-Sharique.git`
- **Audit Posture:** Zero-trust independent pre-release verification. Zero edits to `main`, zero pushes, zero PRs created, zero Anna Cloud publications, zero remote mutations, and zero history rewrites.

---

## 1. Git Branch, History, Remotes & `main` Comparison

| Check | Command | Observed Result | Verdict |
|---|---|---|---|
| Branch & working tree | `git branch -a -vv`; `git status -s -uall` | Active branch `feature/care-anna-integration` at `552d7b2`; `main` intact at `0a23fa1` (`[origin/main]`); working tree clean prior to creating this report. | **PASS** |
| Commit ancestry vs `main` | `git rev-list --left-right --count main...HEAD`; `git log --oneline -n 4` | `0` commits behind `main`, `3` commits ahead (`9962a24`, `84ba0dd`, `552d7b2`). `main` is unmodified. | **PASS** |
| Diff footprint vs `main` | `git diff --stat main..HEAD`; `git diff --name-status main..HEAD -- data/` | `57` files changed (`5258 insertions(+), 367 deletions(-)`). `data/` diff exit code `0` (`0` changes to synthetic datasets). | **PASS** |
| Remote verification (read-only) | `git remote -v`; `git -c http.sslBackend=openssl ls-remote origin refs/heads/main refs/heads/feature/care-anna-integration` | `origin/main` matches local `main` (`0a23fa12...`); `feature/care-anna-integration` is **not** pushed to `origin`. **Discrepancy noted:** local `origin` points to `Agentic_AI_hackathon2026-Sharique.git`, whereas earlier specifications also named `CARECustomerAutonomousResolutionEngineSharique022`. | **WARN (Verify Target Remote)** |

---

## 2. Independent Reproduction of Automated Test Suite (42 Tests)

Command executed in `anna-integration/`:

```powershell
..\.venv\Scripts\python.exe -m pytest tests -v --tb=short
```

**Observed Output:** `42 passed, 1 warning in 43.62s` (`PYTEST_EXIT=0`; single non-blocking `StarletteDeprecationWarning` from `fastapi.testclient` regarding `httpx` vs `httpx2`; non-blocking `PytestDeprecationWarning` on `asyncio_default_fixture_loop_scope`). Zero skipped, xfailed, or relaxed tests.

| Test Module | Observed Count | Status | Scope Verified |
|---|---|---|---|
| `tests/test_care_adapter.py` | 7 | **PASSED** | Warranty escalation (`alice.turner@email.com` / `ORD-1001`), damaged refund (`ORD-1008`, `44.99`), processing vs shipped cancel, expired/VIP change-of-mind, `customer_id` lookup & missing order fallback, low-confidence ambiguity, missing product fallback |
| `tests/test_decision_engine_audit_regressions.py` | 10 | **PASSED** | Post-audit core & formatter regressions (`BUG-010` & `BUG-011`) across Executa adapter, `DecisionEngine`, `ResultFormatter`, and FastAPI `/process` |
| `tests/test_error_handling.py` | 7 | **PASSED** | Invalid messages, unknown args, invalid/conflicting email & ID, unknown customer (`UNKNOWN_CUSTOMER`), missing explicit `order_id`, invalid `CARE_PROJECT_ROOT` readiness failure in unit & live subprocess, `ACTION_EXECUTION_FAILED` propagation |
| `tests/test_manifest.py` | 3 | **PASSED** | `MANIFEST` fields (`tool-dev-care-support`, `care_support`, `order_id`), simulation disclosures, consistency across `executa.json`, `protocol_manifest.json`, `pyproject.toml`, `manifest.json`, `app.json`, and `bundle/*` |
| `tests/test_packaging.py` | 1 | **PASSED** | Dual wheel builds (`care-engine` & `tool-dev-care-support`), zero JSON dataset bundling, `--no-deps` missing dependency error, outside-repo import without data, missing `CARE_DATA_DIR` check, external synthetic dataset execution |
| `tests/test_protocol.py` | 4 | **PASSED** | `anna-executa-test` live `uv` spawn (`initialize`, `describe`, `health`, `invoke`), `wire_format`, contract capture, multi-frame stdio loop, LF-only framing, `stderr` log isolation, error codes & notification silence |
| `tests/test_regression.py` | 3 | **PASSED** | FastAPI `/`, `/health`, `/process`; 20 predefined tickets (`18` completed, `2` expected failures `TKT-016`/`TKT-017`); core `DecisionEngine` fixes |
| `tests/test_safety.py` | 7 | **PASSED** | No `C001` demo substitution, cross-customer order block (`ORDER_NOT_FOUND`), PII stripping, fraud/tier-mismatch scoring (`>= 0.50`), truthful action statuses, deep-copy data immutability |

---

## 3. Audit of BUG-010, BUG-011, BUG-012, and BUG-013 Against Source & Tests

| Defect | Files Verified | Code Verification | Test & Live Verification | Status |
|---|---|---|---|---|
| **BUG-010** (`refund_status` shadowed by registered/VIP rules; greetings triggering VIP refund; unreturnable items & conflicting intents) | [decision_engine.py](file:///D:/files/OneDrive/Desktop/CARE-Agent/decision_engine.py#L152-L383), [decision_engine.py](file:///D:/files/OneDrive/Desktop/CARE-Agent/decision_engine.py#L474-L484), [input_parser.py](file:///D:/files/OneDrive/Desktop/CARE-Agent/utils/input_parser.py#L38-L178) | `refund_status` runs at lines 153–183 ahead of Priority 4 (`registered`, line 309) and Priority 6 (`vip` + `pre-approved`, line 367). `clarification`/`ask`/`other` branch runs at lines 208–217. Priority 4 requires `has_return_or_refund_claim`; Priority 6 & Priority 4 VIP overrides require `has_specific_return_reason`. `InputParser` catches greetings (`"hi"`) and conflict markers (`"should i cancel or..."`) and includes `"where is my shipment"`, `"shipment"`, `"package"`. | Verified in `test_decision_engine_audit_regressions.py` (`10/10` pass) + live FastAPI (`ORD-1008` `reply/drafted`; `C005` `"hi"` → `ask_clarification/pending`) + live stdio Executa invoke. | **VERIFIED FIXED** |
| **BUG-011** (Confidence downgrade leaving stale executable/drafted actions and mismatched `action_status`) | [result_formatter.py](file:///D:/files/OneDrive/Desktop/CARE-Agent/utils/result_formatter.py#L64-L99), [result_formatter.py](file:///D:/files/OneDrive/Desktop/CARE-Agent/utils/result_formatter.py#L135-L192) | On `inferred and min(confidence, calc_confidence) < 0.7` (non-escalations), `decision_type` becomes `"ask_clarification"`, `policy_applied` becomes `"standard_policy"`, `requires_escalation` is set `False` (line 137), stale `actions` are replaced via `execute_action` (`action_status: "pending"`), and `_derive_action_status` returns `"pending"` for `ask`/`ask_clarification` unless `ticket_status == "failed"`. Escalations are excluded from downgrade. | Verified in `test_low_confidence_inferred_refund_clears_stale_refund_actions`, `test_low_confidence_inferred_reply_clears_stale_reply_actions`, and `test_escalation_with_low_confidence_preserved` (`3/3` pass) + live FastAPI `"It is not what I wanted"` coverage. | **VERIFIED FIXED** |
| **BUG-012** (`app.json` missing `slug`/bundle map, dev-only `tool-dev-care-support`, missing `order_id` UI, notification edge case) | [app.json](file:///D:/files/OneDrive/Desktop/CARE-Agent/anna-integration/app.json), [manifest.json](file:///D:/files/OneDrive/Desktop/CARE-Agent/anna-integration/manifest.json), [executa.json](file:///D:/files/OneDrive/Desktop/CARE-Agent/anna-integration/executas/care_support/executa.json), [protocol_manifest.json](file:///D:/files/OneDrive/Desktop/CARE-Agent/anna-integration/executas/care_support/protocol_manifest.json), [index.html](file:///D:/files/OneDrive/Desktop/CARE-Agent/anna-integration/bundle/index.html#L77-L78), [app.js](file:///D:/files/OneDrive/Desktop/CARE-Agent/anna-integration/bundle/app.js#L6-L72), [main.py](file:///D:/files/OneDrive/Desktop/CARE-Agent/anna-integration/executas/care_support/main.py#L81-L115) | `app.json` declares `slug: "care-customer-support"`, `version: "1.0.0"`, `bundled_executas: {"care-support": ...}`; `manifest.json` declares `"bundled:care-support"` with `dev.fixtures` removed; `executa.json` declares `manifest_file: "protocol_manifest.json"` and `distribution` profiles (`local`, `uv`); UI exposes `#care-order-id` and resolves tools via `window.__ANNA_TOOL_IDS__` → `anna.tools.list({})`; `main.py` returns `None` when `!has_id` on invalid `jsonrpc`/`method`/`params`. | Verified by `test_manifest.py` (`3/3`), `test_protocol.py` (`4/4`), `anna-app validate --strict` (`✓ validate passed`, exit `0`), and live subprocess sending 3 silent notifications (valid + invalid `jsonrpc` + invalid `method`). | **VERIFIED FIXED** |
| **BUG-013** (Wheel excluded `care-engine` & assumed monorepo `data/` layout) | [pyproject.toml](file:///D:/files/OneDrive/Desktop/CARE-Agent/pyproject.toml), [care_support pyproject.toml](file:///D:/files/OneDrive/Desktop/CARE-Agent/anna-integration/executas/care_support/pyproject.toml), [runtime_paths.py](file:///D:/files/OneDrive/Desktop/CARE-Agent/utils/runtime_paths.py), [adapter.py](file:///D:/files/OneDrive/Desktop/CARE-Agent/anna-integration/executas/care_support/adapter.py#L98-L215), `tools/{customer,order,product}.py` | Root `care-engine==1.0.0` packages `decision_engine`, `agent`, `tools`, `utils` excluding `data/*.json`; `tool-dev-care-support` depends on `care-engine>=1.0.0`; `runtime_paths.py` enforces strict `CARE_DATA_DIR`/`CARE_PROJECT_ROOT`/`CARE_LOG_DIR` and avoids packaging-dir fallback inside `site-packages`; `adapter.py` cleanly separates missing dependency errors (`imports_ok: false`) from missing dataset config (`data_dir_configured: false`). | Verified by `test_packaging.py` AND independent outside-repo venv build/install checks in `C:\Users\shari\AppData\Local\...` (see Section 4). | **VERIFIED FIXED** |

---

## 4. Standalone Packaging & Outside-Repository Wheel Verification

Independently built both wheels via `uv build --wheel` and tested installation inside two fresh Python 3.11 virtual environments under `%LOCALAPPDATA%` completely outside `D:\files\OneDrive\Desktop\CARE-Agent`:

1. **Wheel Contents Inspection (`zipfile`):**
   - `care_engine-1.0.0-py3-none-any.whl`: `24` files (`decision_engine.py`, `agent/*`, `tools/*`, `utils/*`, `care_engine-1.0.0.dist-info/*`). `ANY_JSON_DATA=False` (zero customer datasets or `.tools/` artifacts included).
   - `tool_dev_care_support-1.0.0-py3-none-any.whl`: `11` files (`care_support/*`, `tool_dev_care_support-1.0.0.dist-info/*`). `ANY_JSON_DATA=False`.
2. **Core-Only Wheel Outside Repo (`venv_core_only` with `care-engine` alone):**
   - Imported `decision_engine`, `agent.brain`, `tools.customer`, `tools.actions`, `utils.result_formatter`, `utils.runtime_paths` from `...\venv_core_only\Lib\site-packages\decision_engine.py` with `CARE_DATA_DIR` / `CARE_PROJECT_ROOT` unset and `cwd` outside repo (`exit 0`, zero errors) ─► `CORE_ONLY_ENGINE: reply return_policy`.
3. **Full Executa Wheel Outside Repo without `CARE_DATA_DIR`:**
   - `tool-dev-care-support.exe` `health` cleanly returned exit `0` with `status: "error"`, `imports_ok: true`, `package_mode: "installed_package"`, `data_dir_configured: false`, prompting for `CARE_DATA_DIR` (zero hidden repo fallback).
4. **Full Executa Wheel Outside Repo with Synthetic External `CARE_DATA_DIR` + `CARE_LOG_DIR`:**
   - `health` ─► `status: "ready"`, `data_source: "env:CARE_DATA_DIR"`, `data_files_ok: true`.
   - `invoke` `"hi"` (`ext@example.org`, VIP pre-approved) ─► `ask_clarification` / `action_status: "pending"` / `standard_policy`.
   - `invoke` `"What is my refund status?"` (`ORD-EXT-1` on registered product) ─► `reply` / `action_status: "drafted"` / `return_policy`.

---

## 5. Security, Secrets, PII, Dependencies & Data Inclusion Audit

| Audit Dimension | Finding | Evidence |
|---|---|---|
| Hardcoded secrets / keys / unsafe execution | **PASS (`0` hits)** | Automated scan of all `103` Git-tracked files for private keys, AWS/GitHub/`sk-` tokens, hardcoded `api_key`/`password`/`secret_key`/`access_token` literals, `eval(...)`, `exec(...)`, and `shell=True`: `0` hits. |
| Private customer data / wheel isolation | **PASS** | `data/*.json` matches `main` (`0` changes) and is excluded from both built wheels (`ANY_JSON_DATA=False`). `care_support` responses strip `email`, `phone`, `address`, `total_spent`, `notes`, and fail with `UNKNOWN_CUSTOMER`/`INVALID_IDENTITY` instead of `C001` substitution. |
| Cross-customer order isolation & CORS | **PASS** | Explicit `order_id` ownership is enforced in `utils/dynamic_helpers.py` and `adapter.py`. `server.py` replaces wildcard CORS with explicit `CARE_CORS_ORIGINS` (defaulting to `localhost:3000/5180`), `allow_credentials=False`, sanitized `500` responses. |
| Dependencies & lockfiles | **WARN (Publication Scope)** | `care-engine` has `dependencies = []` (stdlib only); `tool-dev-care-support` depends solely on `care-engine>=1.0.0`, while `executas/care_support/uv.lock` records `editable = "../../../"`. Fine for local dev & bundled wheel builds; see Release Blockers (Section 9) for PyPI/remote `uv` publication. |
| Local developer paths in tracked text files | **LOW (Docs / Legacy Demo)** | Scan of tracked files found `D:\files\OneDrive\Desktop\CARE-Agent` path strings in developer setup/audit docs (`ANNA_INDEPENDENT_ACCEPTANCE_AUDIT.md`, `anna-integration/README.md`, `anna-integration/docs/SETUP.md`, `docs/ANNA_INTEGRATION_SETUP.md`, `docs/TEST_AND_VERIFICATION_REPORT.md`) and pre-existing `demo.py:449` (`Make sure you have data files in: d:/files/...`). No credentials leaked. |

---

## 6. Protocol (`stdout`/`stderr`), Truthfulness & Legacy Regression Verification

### JSON-RPC Protocol (`uv run --project executas/care_support tool-dev-care-support`)
- Executed single long-running process receiving `15` newline-delimited frames (`initialize`, `describe`, `health`, `4` tool invocations, `5` error cases, `3` notifications without `id`), closed on EOF:
  - `SUBPROC_RC: 0`, `CRLF_IN_STDOUT: False` (strict LF-only framing), `STDERR_BYTES: 1568` (all CARE logs redirected to `stderr`), `OUT_FRAME_COUNT: 12` (all `3` notifications—including invalid `jsonrpc` and non-string `method` without `id`—remained silent).
  - Exact error codes verified: `-32700` (parse error, `id=null`), `-32600` (`jsonrpc: "1.0"`, `id=8`), `-32601` (unknown method `id=9`, unknown tool `id=10`), `-32602` (`arguments: "bad"`, `id=11`).
  - `anna-app.cmd executa dev --dir executas\care_support --describe --json` & `--health --json` returned matching manifest (`4` parameters including `order_id`) and `"status": "ready"`.

### Simulated Action Truthfulness
Live outputs observed from `invoke`:
- **Refund (`ORD-1008`, damaged):** `decision="refund"`, `action_status="simulated"`, `simulated=True`, `actions[0].note="Simulated refund evaluation only; no external payment gateway was called."`
- **Cancellation (`ORD-1006`, processing):** `decision="cancel"`, `action_status="simulated"`, `simulated=True`, `actions[0].note="Simulated cancellation evaluation only; no order management API was called."` (`tools/actions.py` sets `reship_initiated=False`).
- **Reply (`ORD-1008`, `refund_status`):** `decision="reply"`, `action_status="drafted"`, `simulated=True`, `actions[0].note="Customer reply drafted only; no external notification service was called."`
- **Escalation (`ORD-1001`, defective):** `decision="escalate"`, `action_status="recommended"`, `simulated=True`, `recommended_queue="human_agent"`, `requires_review=True`, `actions[0].note="Human escalation recommended; no external ticketing system was contacted."` (`tools/actions.py` sets `assigned_to=None`).

### Legacy CARE Functionality Regressions
- **`python main.py` (predefined 20 tickets):** Exit `0`; `Total Tickets Processed: 20`, `Successful: 18`, `Failed: 2` (`logs/failed_cases_log.json` for `TKT-016` and `TKT-017`).
- **`python main.py --input "My headphones stopped working" --email "alice.turner@email.com"`:** Exit `0`; `Decision: escalate`, `Confidence: 88%`, `Policy: warranty_escalation_policy`, `Escalated: True`.
- **`python demo.py --ticket TKT-001 --verbose`:** Exit `0`; `Warranty Escalation Policy`, `Tools Used: get_customer, get_order, get_product`, `Iterations: 1`, `Processing Time: 24ms`.
- **Live FastAPI (`uvicorn server:app`):** `GET /health` `200 {"status":"healthy"}`; `POST /process`: `ORD-1008` `refund_status` → `200 reply drafted return_policy completed`; `C005` `"hi"` → `200 ask_clarification pending standard_policy completed`; `ORD-1001` → `200 escalate recommended warranty_escalation_policy completed`; `notreal@example.com` → `200 ask pending identity_validation customer_not_found`.
- **Next.js Frontend (`frontend/`):** `npx tsc --noEmit` (`exit 0`) and `npm run build` (`Next.js 16.2.4 (Turbopack)`, `exit 0`, static build cleanly succeeded).

---

## 7. Failed / Blocked Checks

| Check | Command | Observed Failure / Block | Scope |
|---|---|---|---|
| `anna-app doctor` | `anna-app.cmd doctor` (in `anna-integration/`) | **Exited with code `1` (`DOCTOR_EXIT=1`)**: `✗ key C:\Users\shari\.anna-app\dev.key mode 666 (expected 0600)` (Windows permission bit mismatch outside repository) and `runtimes: no host configured (set ANNA_APP_HOST or run anna-app login)`. `uv 0.13.12` check passed. | Host/CLI environment (not repository code) |
| `anna-app whoami --json` & Hosted LLM Chat | `anna-app.cmd whoami --json` | Returned `{"accounts":[],"current":null}`. Live Anna Cloud / Nexus authentication, hosted LLM tool-call routing, and remote `anna-app publish` / `apps push` could not run without credentials. | External Anna Cloud / Nexus publication |
| GitHub Remote Branch Check | `git ls-remote origin ...` | `feature/care-anna-integration` does not yet exist remotely, and configured `origin` (`Agentic_AI_hackathon2026-Sharique.git`) differs from the alternative repository URL referenced in prompt specs (`CARECustomerAutonomousResolutionEngineSharique022`). | GitHub push / PR target confirmation |

---

## 8. Remaining Risks (Severity & Technical Evidence)

1. **Medium — Non-PyPI `care-engine` Dependency for Remote `uv` Profile (`executas/care_support/pyproject.toml`, `uv.lock`):**
   `executa.json` sets `"active": "local"`, which runs locally cleanly, while `"uv"` profile expects `uv` to resolve `care-engine>=1.0.0`. Because `care-engine` is **not** published on PyPI and `uv.lock` points to `editable = "../../../"`, an external remote agent installing via `--profile uv` from PyPI alone cannot resolve `care-engine` unless both wheels are co-hosted/published on an accessible Python package index or distributed via pre-installed environment / binary bundle, and `CARE_DATA_DIR` must be set explicitly outside a repo checkout.
2. **Low — `bundle/index.html` Relies on Option-B `anna.tools.list({})` Without Option-A `<script src="./anna-tool-ids.js">`:**
   Inspected `@anna-ai/cli/dist/bundled-executas-bnT7EkVm.js` (`writeBundleToolIdSidecar`): `anna-app apps publish` generates `bundle/anna-tool-ids.js` setting `window.__ANNA_TOOL_IDS__`. Current `bundle/app.js` checks `window.__ANNA_TOOL_IDS__?.["care-support"]` first and falls back cleanly to `await anna.tools.list({})` (`t.tool_id.includes("care-support")`) without incurring HTTP 404s in local dev. However, `bundle/index.html` does not load `anna-tool-ids.js`, so if a workspace installed two tools containing `"care-support"` in their minted `tool_id`, `tools.list()` substring matching could pick the first one rather than exact handle mapping.
3. **Low — `DecisionEngine.reason` Declarative Wording (`decision_engine.py:171,276`):**
   Pre-existing reason strings (`"Order cancelled. Full refund will process in 5-7 business days."`, `"Refund confirmed. Your refund will appear in 5-7 business days."`) remain declarative rather than conditional. Truthfulness relies on the enclosing fields (`action_status: "simulated"`, `simulated: true`, `reship_initiated: false`, and explicit `"note"` strings) rather than the raw `reason` sentence alone.
4. **Low — `server.py` vs `adapter.py` Input/Order Guard Parity:**
   `server.py` `ProcessRequest` (`input`, `email`, `customer_id`) does not accept a top-level `order_id` body field (relies on `ORD-\d+` extraction via `order_id_hint`), falls through to `AgentBrain` `ask` (`order_validation`) on unmatched `ORD-9999` instead of `ORDER_NOT_FOUND`, and does not pre-guard missing catalog products before `AgentBrain` retries (unlike `adapter.py`). All existing tests and live `/process` checks pass without regression.
5. **Low — Pre-existing Static 2024 Datasets & Minor Parser/Detector Boundaries:**
   `data/orders.json` return deadlines are from 2024 (expired relative to 2026 wall-clock date without injected `reference_date`); standalone `"I will sue you"` scores `0.15` (`< 0.50` `FraudDetector` threshold); unknown product nouns outside `InputParser.PRODUCT_KEYWORDS` (e.g., `"toaster"`) set `product_hint=None` and trigger flagged order inference (`inferred: true`).
6. **Low — Workstation Paths in Documentation & Pre-existing `demo.py:449`:**
   Setup/verification docs mention `D:\files\OneDrive\Desktop\CARE-Agent` explicitly to document the test environment (`demo.py:449` inherited from `main`). Cleanly genericizable for OSS readers if desired.

---

## 9. Files Requiring Changes & Release Blockers

### Files Requiring Changes
- **Zero blocking code changes required to open the GitHub PR for source review** (`feature/care-anna-integration` @ `552d7b2`).
- **Pre-publication / optional follow-up files (if deploying remotely via Anna Cloud `uv` profile or cleaning OSS docs):**
  1. [executa.json](file:///D:/files/OneDrive/Desktop/CARE-Agent/anna-integration/executas/care_support/executa.json), [care_support pyproject.toml](file:///D:/files/OneDrive/Desktop/CARE-Agent/anna-integration/executas/care_support/pyproject.toml) (and/or publishing [pyproject.toml](file:///D:/files/OneDrive/Desktop/CARE-Agent/pyproject.toml) `care-engine`): Required before remote hosted `uv` profile execution unless distributing pre-built wheels locally with `CARE_DATA_DIR`.
  2. [bundle/index.html](file:///D:/files/OneDrive/Desktop/CARE-Agent/anna-integration/bundle/index.html) (optional): Dynamically probe/load `./anna-tool-ids.js` if present without 404 noise, or rely on Option-B `anna.tools.list({})`.
  3. [ANNA_INTEGRATION_SETUP.md](file:///D:/files/OneDrive/Desktop/CARE-Agent/docs/ANNA_INTEGRATION_SETUP.md), [SETUP.md](file:///D:/files/OneDrive/Desktop/CARE-Agent/anna-integration/docs/SETUP.md), [demo.py](file:///D:/files/OneDrive/Desktop/CARE-Agent/demo.py#L449) (optional cleanup): Replace local Windows path examples with repo-relative placeholders.
  4. [FINAL_PRE_RELEASE_AUDIT.md](file:///D:/files/OneDrive/Desktop/CARE-Agent/FINAL_PRE_RELEASE_AUDIT.md): Currently untracked on disk; either include in a docs commit or keep out of PR depending on release preference.

### Release Blockers
1. **GitHub Push / PR Blocker:** Confirm target remote repository (`Agentic_AI_hackathon2026-Sharique.git` vs `CARECustomerAutonomousResolutionEngineSharique022`) before pushing `feature/care-anna-integration` and creating a PR.
2. **Anna Cloud / Nexus Publication Blockers:**
   - Authenticate CLI (`anna-app login`) and resolve host runtime / Windows `dev.key` permissions (`anna-app doctor`).
   - Run live LLM-in-the-loop conversation check (`anna-app dev`) after signing in.
   - Address `care-engine` distribution visibility (PyPI/index publish or local/bundled deployment strategy) + external `CARE_DATA_DIR` provisioning before switching active profile from `local` to remote `uv` or running `anna-app publish`.

---

## 10. Recommended GitHub PR Title & Description

**Recommended PR Title:**
```text
Integrate CARE with Anna AI Python Executa, fix core policy/formatter defects, and package care-engine
```

**Recommended PR Description:**
```markdown
## Summary
Integrates CARE (Customer Autonomous Resolution Engine) into **Anna AI** through a stdio JSON-RPC 2.0 Python Executa (`tool-dev-care-support`, tool `care_support`) and schema-4 Anna App package (`anna-integration/`), while preserving CARE's existing CLI (`main.py`, `demo.py`), FastAPI REST server (`server.py`), Next.js frontend, and `data/*.json` datasets untouched.

Also resolves 13 verified defects (`BUG-001` through `BUG-013`) discovered during codebase and independent acceptance audits, packages CARE core cleanly as `care-engine` without bundling customer PII, and adds 42 automated tests across unit, safety, protocol, manifest, audit-regression, and isolated wheel verification.

## Key Changes
- **Anna Python Executa & Schema-4 App (`anna-integration/`):**
  - Long-running UTF-8 LF-only JSON-RPC 2.0 server (`initialize`, `describe`, `health`, `invoke`, notification silence, `stdout`/`stderr` isolation) wrapping real CARE `AgentBrain`, `DecisionEngine`, `InputParser`, `ConfidenceCalculator`, `ResultFormatter`, and `Logger`.
  - Schema-4 `manifest.json` (`bundled:care-support`), `app.json` (`slug: "care-customer-support"`, `bundled_executas`), `executa.json` (`distribution`, `protocol_manifest.json`), and bundle UI (`#care-order-id`, `window.__ANNA_TOOL_IDS__` / `anna.tools.list()` discovery).
- **CARE Core & Security Remediation (`decision_engine.py`, `utils/`, `tools/`, `agent/`, `server.py`):**
  - Eliminated `C001` demo customer fallback across `server.py` and `care_support`; enforced `email` + `customer_id` matching, cross-customer `order_id` isolation, and PII minimization.
  - Fixed `DecisionEngine` priority ordering (`refund_status` before registered/VIP rules, early fraud detection `>= 0.50`, `shipping_inquiry` before `inquiry`, VIP gating on explicit return reasons, `returnable=False` enforcement, `days_left=None` safety) and `InputParser` greeting/conflicting-intent clarification routing.
  - Synchronized `ResultFormatter` low-confidence downgrades so stale `refund`/`cancel`/`reject`/`reply` actions are replaced with `pending` `ask_clarification` actions.
  - Standardized truthful simulated action statuses (`simulated`, `recommended`, `drafted`, `pending`, `failed`) across `tools/actions.py` and `AgentBrain`.
- **Standalone Packaging (`pyproject.toml`, `utils/runtime_paths.py`):**
  - Added installable `care-engine==1.0.0` package excluding `data/*.json` customer datasets, with explicit `CARE_DATA_DIR`, `CARE_PROJECT_ROOT`, and writable `CARE_LOG_DIR` configuration.

## Independent Pre-Release Verification
- `pytest tests -v --tb=short` (`anna-integration/`): **42/42 passed** (including 10 post-audit regression tests and outside-repo wheel build/isolation verification).
- `anna-app.cmd validate --strict`: **Passed** (0 errors, 0 warnings).
- Live stdio JSON-RPC subprocess & `anna-app executa dev`: Verified `initialize`, `describe`, `health`, `invoke`, error codes (`-32700`..`-32602`), silent notifications, clean EOF, and `stderr` log isolation.
- Standalone wheels (`care_engine-1.0.0-py3-none-any.whl`, `tool_dev_care_support-1.0.0-py3-none-any.whl`): Verified `0` bundled JSON datasets and verified execution in fresh isolated venvs outside the repository.
- Legacy CARE verification: `main.py` (`20` tickets: `18` completed, `2` expected `TKT-016`/`TKT-017` failures), `demo.py`, live `uvicorn server:app` (`/health`, `/process`), and `frontend` (`tsc --noEmit` + `next build`) all passed.

## Known Conditions / Out of Scope for This PR
- GitHub remote push / merge target confirmation (`origin` currently points to `Agentic_AI_hackathon2026-Sharique.git`).
- Hosted Anna Nexus login (`anna-app login`), live LLM conversation testing, and cloud publishing remain external follow-up steps (requiring Nexus credentials and `care-engine` PyPI/index publishing if using remote `uv` profile).
```

---

## Final Pre-Release Verdict

**`READY WITH CONDITIONS`**
