# ANNA_INTEGRATION_SETUP — Installation & Local Development

## 1. Environment & Prerequisites

Verified local environment:
- **OS:** Windows 11 (PowerShell)
- **Python:** 3.11.9 (requires Python 3.10+ for Anna Executa)
- **Node.js:** v24.14.0 (requires Node 22+ for `@anna-ai/cli`)
- **Isolated Python Environment:** `D:\files\OneDrive\Desktop\CARE-Agent\.venv`
  - `uv` (`0.13.12`)
  - `anna-executa-test` (`0.1.1`)
  - `pytest` (`9.2.0`), `pytest-asyncio` (`1.5.0`), `httpx` (`0.29.0`)
  - `fastapi` (`0.165.0`), `uvicorn` (`0.55.0`), `pydantic` (`2.14.4`)
- **Isolated Anna CLI Installation:** `D:\files\OneDrive\Desktop\CARE-Agent\.tools\anna-cli`
  - `@anna-ai/cli` (`0.1.71`) providing `anna-app.cmd`

> Both `.venv/` and `.tools/` reside on `D:\` and are ignored by `.gitignore` so global Python/Node environments and `C:\` disk space are not unnecessarily modified.

## 2. Environment Configuration

Before running `uv` or `anna-app` commands in PowerShell, keep caches and temporary directories on `D:\`:

```powershell
$env:TEMP = "D:\files\OneDrive\Desktop\CARE-Agent\.tools\tmp"
$env:TMP = "D:\files\OneDrive\Desktop\CARE-Agent\.tools\tmp"
$env:UV_CACHE_DIR = "D:\files\OneDrive\Desktop\CARE-Agent\.tools\uv-cache"
$env:UV_TOOL_DIR = "D:\files\OneDrive\Desktop\CARE-Agent\.tools\uv-tool"
$env:UV_PYTHON_INSTALL_DIR = "D:\files\OneDrive\Desktop\CARE-Agent\.tools\uv-python"
$env:PATH = "D:\files\OneDrive\Desktop\CARE-Agent\.venv\Scripts;$env:PATH"
```

Optional environment variables:
- `CARE_PROJECT_ROOT`: Explicit path to the CARE root directory (auto-discovered when omitted).
- `CARE_CORS_ORIGINS`: Comma-separated allowed origins for `server.py` (defaults to `http://localhost:3000,http://127.0.0.1:3000,http://localhost:5180,http://127.0.0.1:5180`).

## 3. Setup & Sync

Sync the standalone Python Executa project:

```powershell
cd D:\files\OneDrive\Desktop\CARE-Agent\anna-integration
uv sync --project executas\care_support --python D:\files\OneDrive\Desktop\CARE-Agent\.venv\Scripts\python.exe
```

Note: `executas/care_support/pyproject.toml` declares `dependencies = []` (Python stdlib only), keeping runtime startup fast and self-contained.

## 4. Startup & Validation Commands

### Anna Validation & Doctor

```powershell
cd D:\files\OneDrive\Desktop\CARE-Agent\anna-integration
..\.tools\anna-cli\node_modules\.bin\anna-app.cmd doctor
..\.tools\anna-cli\node_modules\.bin\anna-app.cmd validate
..\.tools\anna-cli\node_modules\.bin\anna-app.cmd validate --strict
```

### Standalone Anna Python Executa

```powershell
cd D:\files\OneDrive\Desktop\CARE-Agent\anna-integration
..\.tools\anna-cli\node_modules\.bin\anna-app.cmd executa dev --dir executas\care_support --describe --json
..\.tools\anna-cli\node_modules\.bin\anna-app.cmd executa dev --dir executas\care_support --health --json
..\.tools\anna-cli\node_modules\.bin\anna-app.cmd executa dev --dir executas\care_support
```

One-shot invocation (PowerShell double-quote escaping for `.cmd` wrapper):

```powershell
$argsJson = '{"message":"My headphones stopped working. I purchased them recently. Can I get a refund?","customer_email":"alice.turner@email.com"}'
..\.tools\anna-cli\node_modules\.bin\anna-app.cmd executa dev --dir executas\care_support --invoke care_support --args ($argsJson.Replace('"', '\"')) --json
```

### Anna App Local Harness (Offline `--no-llm`)

```powershell
cd D:\files\OneDrive\Desktop\CARE-Agent\anna-integration
..\.tools\anna-cli\node_modules\.bin\anna-app.cmd dev --no-llm --port 5180
```

### Existing CARE Services (Preserved)

```powershell
# CLI (20 predefined tickets)
cd D:\files\OneDrive\Desktop\CARE-Agent
.\.venv\Scripts\python.exe main.py

# CLI (single request)
.\.venv\Scripts\python.exe main.py --input "My headphones stopped working" --email "alice.turner@email.com"

# FastAPI backend
.\.venv\Scripts\python.exe -m uvicorn server:app --host 127.0.0.1 --port 8000

# Next.js frontend
cd D:\files\OneDrive\Desktop\CARE-Agent\frontend
npm run dev
```

## 5. Troubleshooting

- **`schannel: SEC_E_UNTRUSTED_ROOT` with Git on Windows:** Use `git -c http.sslBackend=openssl ...` for read-only remote inspection against GitHub.
- **First `anna-app dev` cold start timeout (8s):** On a clean cache, `uvx` downloads `anna-app-runtime-local@0.2.0a41`; re-running `anna-app dev` after the cache is populated succeeds immediately.
- **PowerShell JSON `--args` parse error:** PowerShell strips unescaped double quotes when calling `.cmd` scripts; escape quotes with `.Replace('"', '\"')` or pass JSON via Python/`anna-executa-test`.
