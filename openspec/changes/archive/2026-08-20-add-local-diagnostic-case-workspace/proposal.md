## Why

Support engineers need a local-first workspace for analyzing customer diagnostic uploads without immediately sending sensitive logs to a hosted service. Starting with systemd journal logs solves the immediate support workflow while establishing an adapter-based architecture that can later ingest audit logs, network logs, packet captures, and other debugging artifacts.

## What Changes

- Add a standalone local diagnostic case workspace for uploading, organizing, and reviewing customer diagnostic files.
- Add systemd journal ingestion as the first diagnostic artifact adapter, with normalized evidence records that do not make journal logs the permanent core model.
- Add local privacy controls and redaction review before any remote LLM provider receives log-derived content.
- Add pluggable LLM provider support for OpenAI, Claude, and Ollama, with Ollama enabling fully local inference.
- Add automated diagnostic analysis that identifies errors, affected services, time windows, repeated failures, and likely next questions.
- Add an evidence-grounded chat interface where answers cite source events or raw excerpts from the uploaded diagnostics.
- Leave room for future adapters for audit logs, network logs, pcaps, and other support bundle artifacts.

## Capabilities

### New Capabilities

- `diagnostic-case-workspace`: Local case lifecycle, uploaded artifact organization, workspace navigation, and support-engineer triage surfaces.
- `diagnostic-artifact-ingestion`: Adapter-based ingestion and normalization, including systemd journal logs as the first supported adapter.
- `diagnostic-privacy-controls`: Local redaction, provider disclosure, and remote-inference consent controls for sensitive customer diagnostics.
- `diagnostic-llm-analysis`: Provider-pluggable diagnostic analysis using OpenAI, Claude, and Ollama.
- `diagnostic-evidence-chat`: Retrieval-grounded chat over normalized diagnostic evidence with citations back to uploaded source material.

### Modified Capabilities

- None.

## Impact

- Adds a new local standalone application surface with upload, case review, analysis, and chat workflows.
- Adds persistent local storage for cases, uploaded artifacts, normalized evidence, analysis results, provider settings, and chat history.
- Adds parser/indexing infrastructure for systemd journal logs and future diagnostic artifact adapters.
- Adds configurable LLM provider integrations for OpenAI, Claude, and Ollama, with provider-specific runtime validation and error handling.
- Adds test, coverage, README, and API/documentation obligations for all new behavior per `AGENTS.md`.
