## Why

Journatron currently reads provider credentials only from the process environment, which makes local setup fussy for a support engineer running the app from a project checkout. Loading a top-level `.env` file gives local users a copy/pasteable way to configure OpenAI and Claude keys while preserving direct environment variable support.

## What Changes

- Add startup configuration loading from a `.env` file located at the project root.
- Keep process environment variables authoritative when both the process environment and `.env` define the same key.
- Support provider API keys and existing `JOURNATRON_*` configuration values from `.env` without storing secret values in SQLite or emitting them in responses/logs.
- Add a committed `.env.example` showing supported keys with placeholder values.
- Update `.gitignore` so local `.env` files are not committed.
- Update README setup guidance for environment variables, `.env`, and precedence.

## Capabilities

### New Capabilities
- `local-configuration-loading`: Covers loading Journatron runtime configuration and provider credentials from either process environment variables or a project-root `.env` file.

### Modified Capabilities

## Impact

- Affected code: `journatron/config.py`, `journatron/providers.py` if credential lookup needs injected configuration, app startup paths, and related tests.
- Affected docs: `README.md` and `.env.example`.
- Affected repository hygiene: `.gitignore`.
- APIs and data model: no endpoint, schema, or database migration changes expected.
- Dependencies: no production dependency required; use a small stdlib parser unless implementation evidence justifies asking before adding one.
