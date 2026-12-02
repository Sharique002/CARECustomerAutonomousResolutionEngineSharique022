# CARE × Anna AI Integration

Official Python Executa and Anna App package bridging **Anna AI** with **CARE (Customer Autonomous Resolution Engine)**.

## Overview

- **Executa Tool ID:** `tool-dev-care-support`
- **Exposed Tool:** `care_support`
- **Protocol:** JSON-RPC 2.0 over `stdio` (v2 `initialize` + `describe` + `health` + `invoke`)
- **CARE Integration:** Reuses CARE's actual `input_parser`, `dynamic_helpers`, `AgentBrain`, `DecisionEngine`, `ResultFormatter`, and `Logger` (with `stderr` isolation so `stdout` never carries non-protocol output).

## Quick Verification

From `D:\files\OneDrive\Desktop\CARE-Agent\anna-integration`:

```powershell
# Run automated test suite
..\.venv\Scripts\python.exe -m pytest tests -v

# Validate Anna App manifest and bundle
..\.tools\anna-cli\node_modules\.bin\anna-app.cmd validate --strict

# Inspect Executa manifest / health / invoke via Anna CLI
..\.tools\anna-cli\node_modules\.bin\anna-app.cmd executa dev --dir executas\care_support --describe --json
..\.tools\anna-cli\node_modules\.bin\anna-app.cmd executa dev --dir executas\care_support --health --json
..\.tools\anna-cli\node_modules\.bin\anna-app.cmd executa dev --dir executas\care_support --invoke care_support --args '{"message":"My headphones stopped working. I purchased them recently. Can I get a refund?","customer_email":"alice.turner@email.com"}' --json
```

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md), [docs/SETUP.md](docs/SETUP.md), and [docs/VERIFICATION.md](docs/VERIFICATION.md).
