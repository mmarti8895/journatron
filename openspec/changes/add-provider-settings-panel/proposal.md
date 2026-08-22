## Why

Provider setup is currently split between `.env` files and a case-level Provider card, which makes credential setup feel tied to the active case and leaves users stuck when `.env` is missing or they need alternate credentials. A gear-accessed Settings area gives support engineers one predictable place to configure LLM providers before running analysis or chat.

## What Changes

- Move provider configuration controls out of the case workspace Provider section and into a Settings section opened from a gear icon in the app header.
- Add provider settings UI for OpenAI, Claude, and Ollama that can edit model, endpoint, enabled state, and credential source.
- Allow users to enter OpenAI and Claude API keys in Settings as explicit local overrides when `.env` is not configured or different credentials are needed.
- Keep entered API keys local, masked after save, never returned by provider-list APIs, never written to docs/examples, and clearable from Settings.
- Preserve `.env`/process environment support and avoid copying `.env` secrets into persistent storage unless the user explicitly enters a key in Settings.
- Keep per-case remote provider consent separate from global provider credentials.
- Update README and OpenAPI documentation for provider settings and credential behavior.

## Capabilities

### New Capabilities
- `provider-settings-management`: Covers gear-accessed provider settings, editable provider defaults, local credential overrides, masking, clearing, and credential-source reporting.

### Modified Capabilities
- `diagnostic-case-workspace`: Add settings navigation to the support-engineer workspace and remove provider configuration from the case-focused panel.
- `diagnostic-llm-analysis`: Ensure analysis/chat provider selection uses the saved provider settings and credential resolution order from Settings.

## Impact

- Affected code: `journatron/web.py`, `journatron/services.py`, `journatron/providers.py`, `journatron/db.py`, `journatron/config.py`, and related tests.
- Affected API: extend provider settings endpoints beyond read-only listing; update `docs/openapi.yaml`.
- Affected data model: additive local storage for explicit user-entered provider credential overrides, with masking and clear behavior.
- Affected docs: README configuration and provider setup sections.
- Security/privacy: API keys are sensitive local secrets; they must not appear in HTML after save, JSON responses, provider audit, logs, analysis jobs, or chat turns.
