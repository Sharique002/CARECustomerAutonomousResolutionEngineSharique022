# CARE × Anna Integration Setup

## Prerequisites

- **Python:** 3.10+ (verified with Python 3.11.9)
- **Node.js:** 22+ (verified with Node.js v24.14.0)
- **uv:** Astral `uv` (`uv 0.13.12` installed in `.venv`)
- **Anna CLI:** `@anna-ai/cli` (`0.1.71`) installed locally in `.tools/anna-cli`
- **Python Test Dependencies:** `pytest`, `pytest-asyncio`, `anna-executa-test`, `httpx`, `fastapi`, `uvicorn`, `pydantic` (installed in `.venv`)

> Note: On this workstation `C:\` has limited free space, so `.venv` and `.tools` (cache/temp/CLI) are kept on `D:\` inside the repository (`.gitignore` excludes `.venv/`, `.tools/`, `.pytest_cache/`, and `**/.anna/`).

## Environment Variables (D: Drive Cache Isolation)

```powershell
$env:TEMP = "D:\files\OneDrive\Desktop\CARE-Agent\.tools\tmp"
$env:TMP = "D:\files\OneDrive\Desktop\CARE-Agent\.tools\tmp"
$env:UV_CACHE_DIR = "D:\files\OneDrive\Desktop\CARE-Agent\.tools\uv-cache"
$env:UV_TOOL_DIR = "D:\files\OneDrive\Desktop\CARE-Agent\.tools\uv-tool"
$env:UV_PYTHON_INSTALL_DIR = "D:\files\OneDrive\Desktop\CARE-Agent\.tools\uv-python"
$env:PATH = "D:\files\OneDrive\Desktop\CARE-Agent\.venv\Scripts;$env:PATH"
```

## Setup Commands

1. Sync the standalone Python Executa environment:

```powershell
cd D:\files\OneDrive\Desktop\CARE-Agent\anna-integration
uv sync --project executas\care_support --python D:\files\OneDrive\Desktop\CARE-Agent\.venv\Scripts\python.exe
```

2. Validate the Anna App manifest and bundle:

```powershell
..\.tools\anna-cli\node_modules\.bin\anna-app.cmd validate --strict
```

3. Run the Executa via Anna CLI:

```powershell
..\.tools\anna-cli\node_modules\.bin\anna-app.cmd executa dev --dir executas\care_support --describe --json
..\.tools\anna-cli\node_modules\.bin\anna-app.cmd executa dev --dir executas\care_support --health --json
```

4. Run the Anna App local harness (offline `--no-llm` mode):

```powershell
..\.tools\anna-cli\node_modules\.bin\anna-app.cmd dev --no-llm --port 5180 --cwd D:\files\OneDrive\Desktop\CARE-Agent\anna-integration
```

5. Run existing CARE independently:

```powershell
cd D:\files\OneDrive\Desktop\CARE-Agent
.\.venv\Scripts\python.exe main.py
.\.venv\Scripts\python.exe -m uvicorn server:app --host 127.0.0.1 --port 8000
```

## Troubleshooting

- **First `uvx` cold start timeout in `anna-app dev`:** The first launch downloads `anna-app-runtime-local` (`lxml`, `primp`, etc.), which may exceed the 8-second bridge timeout once while populating `UV_CACHE_DIR`. Re-running `anna-app dev` uses the cached package and succeeds immediately.
- **PowerShell JSON quoting for `--args`:** Escape inner double quotes (`\"`) when invoking `.cmd` shims from PowerShell, or use the interactive REPL (`anna-app executa dev --dir executas\care_support`).
- **CARE data & log directory overrides:** Set `CARE_DATA_DIR` (required when running built `care-engine` + `tool-dev-care-support` wheels outside the repository, since wheels do not bundle `data/*.json` customer datasets), `CARE_LOG_DIR` (writable directory for `audit_log.jsonl`), or `CARE_PROJECT_ROOT` to override automatic repository discovery.
