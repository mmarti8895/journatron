# Journatron

Journatron is a local diagnostic case workspace for support engineers reviewing customer uploads. The first adapter ingests systemd journal text and JSON exports, normalizes them as diagnostic evidence, computes deterministic triage summaries, and supports evidence-grounded analysis and chat.

## Run Locally

```bash
make dev
```

The server binds to `127.0.0.1:8765` by default. Open `http://127.0.0.1:8765`.

## Configuration

Configure Journatron with process environment variables or a top-level `.env` file in this project folder. Process environment variables win when the same key is present in both places.

For local development, start from the example file:

```bash
cp .env.example .env
```

Then edit `.env` with local values:

```dotenv
JOURNATRON_DATA_DIR=~/.journatron
JOURNATRON_PORT=8765
JOURNATRON_UPLOAD_LIMIT_BYTES=26214400
JOURNATRON_PROVIDER_TIMEOUT_SECONDS=30
JOURNATRON_PROVIDER_MAX_RETRIES=1
OPENAI_API_KEY=replace-with-openai-api-key
ANTHROPIC_API_KEY=replace-with-anthropic-api-key
```

The `.env` parser supports blank lines, comment lines beginning with `#`, optional leading `export`, and `KEY=VALUE` assignments with unquoted, single-quoted, or double-quoted values. The local `.env` file is ignored by git; commit `.env.example` updates instead.

You can also set values directly in the shell before starting the app:

```bash
export JOURNATRON_DATA_DIR="$HOME/.journatron"
export JOURNATRON_PORT=8765
export JOURNATRON_UPLOAD_LIMIT_BYTES=26214400
export JOURNATRON_PROVIDER_TIMEOUT_SECONDS=30
export JOURNATRON_PROVIDER_MAX_RETRIES=1
export OPENAI_API_KEY="..."
export ANTHROPIC_API_KEY="..."
```

Provider defaults can be overridden with:

```bash
export JOURNATRON_OPENAI_MODEL=gpt-4.1-mini
export JOURNATRON_CLAUDE_MODEL=claude-3-5-sonnet-latest
export JOURNATRON_OLLAMA_MODEL=llama3.1
export JOURNATRON_OLLAMA_ENDPOINT=http://127.0.0.1:11434/api/chat
```

## Local Data

Journatron stores local data under `JOURNATRON_DATA_DIR`:

- `journatron.sqlite3`: cases, artifacts, normalized evidence, diagnostics, analysis jobs, audit records, and chat turns
- `cases/<case_id>/artifacts/`: raw uploaded diagnostic files

Raw artifacts stay local. OpenAI and Claude require per-case remote consent before log-derived content is sent. Remote payloads are built from redacted retrieved snippets and deterministic summaries, not whole raw uploads. Ollama is treated as a local provider.

## Supported Inputs

Initial supported formats:

- `journalctl` plain text exports
- `journalctl -o json` JSON or JSON-lines exports

Unsupported uploads are preserved in the case and marked as unsupported.

## Test and Verify

```bash
make lint
make test
make coverage
```

The coverage command uses the local stdlib-based coverage checker in `tools/check_coverage.py`.

## API Docs

OpenAPI documentation lives at `docs/openapi.yaml` and is served locally at `/openapi.yaml`.

## Troubleshooting

- If remote analysis is blocked, grant consent for the selected case and provider.
- If OpenAI or Claude fail, confirm `OPENAI_API_KEY` or `ANTHROPIC_API_KEY` is set in the process environment or top-level `.env`.
- If Ollama fails, confirm Ollama is running and `JOURNATRON_OLLAMA_ENDPOINT` points to the local API.
- If an upload is unsupported, confirm it is a systemd journal text or JSON export.
