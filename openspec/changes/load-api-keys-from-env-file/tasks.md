## 1. Configuration Tests

- [x] 1.1 Add unit tests for supported `.env` syntax: blank lines, comments, optional `export`, unquoted values, single-quoted values, and double-quoted values.
- [x] 1.2 Add unit tests that malformed `.env` lines raise an actionable error with file path and line number but without printing the secret value.
- [x] 1.3 Add unit tests that a missing `.env` file is optional and preserves existing built-in defaults.
- [x] 1.4 Add unit tests that process environment values override duplicate keys from `.env`.

## 2. Provider Credential Tests

- [x] 2.1 Add unit tests proving `OPENAI_API_KEY` can be resolved from the `.env`-backed effective environment.
- [x] 2.2 Add unit tests proving `ANTHROPIC_API_KEY` can be resolved from the `.env`-backed effective environment.
- [x] 2.3 Add unit tests proving provider settings, provider listing responses, and audit records do not expose resolved API key values.

## 3. Core Implementation

- [x] 3.1 Implement a dependency-free dotenv parser and project-root `.env` discovery in `journatron/config.py`.
- [x] 3.2 Update `AppConfig.from_env()` to merge dotenv values with the provided/process environment while preserving process-environment precedence.
- [x] 3.3 Thread the effective environment into provider credential resolution without storing secret values in SQLite.
- [x] 3.4 Preserve existing behavior for callers that pass an explicit environment mapping in tests or embedded app setup.

## 4. Documentation And Repository Hygiene

- [x] 4.1 Add `.env` to `.gitignore` without ignoring `.env.example`.
- [x] 4.2 Add a committed `.env.example` with placeholder values for supported `JOURNATRON_*`, `OPENAI_API_KEY`, and `ANTHROPIC_API_KEY` settings.
- [x] 4.3 Update `README.md` with `.env` setup, supported syntax, and process-environment-over-`.env` precedence.
- [x] 4.4 Confirm `docs/openapi.yaml` does not need changes because no API surface changes are introduced.

## 5. Verification

- [x] 5.1 Run targeted unit tests covering configuration and provider credential behavior.
- [x] 5.2 Run `make test`.
- [x] 5.3 Run `make coverage` and confirm 100% coverage for changed code.
- [x] 5.4 Run `make lint` and `make build`.
