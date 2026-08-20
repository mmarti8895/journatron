# PR Description: Local Diagnostic Case Workspace

## What Changed and Why

- Added a dependency-free local Python application for diagnostic case workspaces.
- Added local SQLite and artifact-file storage for cases, uploads, normalized evidence, diagnostics, provider audit records, analysis jobs, and chat history.
- Added systemd journal text and JSON ingestion as the first adapter while preserving a generic diagnostic evidence model for future audit, network, pcap, and bundle adapters.
- Added deterministic diagnostics, case-scoped retrieval, timeline queries, privacy redaction, OpenAI/Claude/Ollama provider adapters, LLM analysis jobs, evidence-grounded chat, support summaries, and citation resolution.
- Added a server-rendered local UI plus JSON APIs documented in OpenAPI.

## How To Test

```bash
make lint
make test
make coverage
make build
```

## Coverage Evidence

```text
python3 tools/check_coverage.py
25 tests OK
Coverage: 860/860 executable lines (100.00%)
```

## Docs Updated

- `README.md`
- `docs/openapi.yaml`
- `docs/pr-description.md`

## Review Notes

- No production dependencies were added.
- Unit tests mock provider behavior and make no real OpenAI, Claude, Ollama, AWS, or external network calls.
- The app binds to `127.0.0.1` by default and requires per-case consent before remote provider calls.
