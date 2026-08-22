## Context

Journatron currently renders a case-level Provider card, reads provider defaults from configuration, and exposes provider settings through a read-only `GET /api/providers` endpoint. OpenAI and Claude credentials are resolved from environment variables, including the top-level `.env` support from the active `load-api-keys-from-env-file` change, while Ollama is treated as local and does not require an API key.

The requested change makes provider setup a global application setting accessed from a gear icon. It also introduces explicit user-entered provider credentials for cases where `.env` is not configured or a support engineer wants to use different credentials. This creates a deliberate local-secret persistence surface, so the design needs clear masking, source reporting, and clearing behavior.

## Goals / Non-Goals

**Goals:**
- Add a gear-accessed Settings section for provider configuration.
- Let users edit provider model, endpoint, enabled state, and OpenAI/Claude API keys from the local UI.
- Persist explicit in-app credential overrides locally so they survive restart.
- Keep provider credential values write-only after save: never echo them in HTML, JSON API responses, audit records, analysis jobs, or chat turns.
- Preserve process environment and `.env` support; do not copy those secret values into storage.
- Keep per-case remote consent separate from global provider credentials.
- Update README and OpenAPI documentation.

**Non-Goals:**
- No hosted auth, multi-user account system, cloud secret manager, or OS keychain integration.
- No encrypted-at-rest secret store unless a separate dependency/OS integration is explicitly approved.
- No change to the redaction rules or to the per-case remote consent requirement.
- No support for arbitrary custom provider types beyond the existing OpenAI, Claude, and Ollama providers.

## Decisions

1. Use a global Settings route opened by a gear icon.

   Rationale: Provider configuration is not case-specific, and moving it behind a header gear keeps the case workspace focused on uploads, triage, analysis, timeline, and chat. The implementation can use a local `/settings` page or equivalent query-view while preserving the active case link.

   Alternative considered: Keep provider configuration in each case panel. That repeats global controls and makes credentials feel case-scoped.

2. Store only explicit in-app API key overrides, separate from environment-derived keys.

   Rationale: Users need a way to enter credentials when `.env` is unavailable or when they want alternate credentials. Process environment and `.env` values should remain runtime inputs and MUST NOT be copied into SQLite. Explicit Settings saves are user intent to persist a local override.

   Alternative considered: Mutate `.env` from the web UI. That edits project files, risks formatting/secrets churn, and makes settings behavior depend on the current checkout.

3. Resolve credentials with local override first, then effective environment, then unconfigured.

   Rationale: The user explicitly asked to use different credentials than `.env` when needed. Provider status can show the source as `local_override`, `environment`, or `missing` without revealing the key.

   Alternative considered: Environment always wins. That protects shell configuration, but prevents the requested alternate-credentials workflow.

4. Return provider settings with credential metadata only.

   Rationale: The settings UI needs to know whether a key exists and where it comes from, but API keys must be write-only after save. JSON responses should include fields such as `credential_source` and `has_api_key`, never the secret value.

   Alternative considered: Return masked key fragments. That can help recognition, but even partial key display increases accidental disclosure surface and is not required for the first version.

5. Use additive local database changes for provider credentials.

   Rationale: The app already uses SQLite for provider settings. A separate provider credential record or additive nullable provider-settings field keeps implementation local and testable. Values are local secrets protected by the user's filesystem permissions, not cloud-managed secrets.

   Alternative considered: Session-only credentials. That avoids persistence risk but fails the expected local app workflow after restart.

## Risks / Trade-offs

- [Risk] API keys are stored locally without encryption-at-rest -> Mitigation: document local-data sensitivity, store only explicit user-entered overrides, never expose values through UI/API/audit, and provide clear delete behavior.
- [Risk] Users confuse provider credentials with per-case remote consent -> Mitigation: Settings shows credential status only; analysis/chat still require case-specific remote consent before OpenAI or Claude calls.
- [Risk] Blank API key field accidentally clears an existing key -> Mitigation: blank key input leaves the stored override unchanged; clearing requires an explicit clear action.
- [Risk] Provider settings API leaks secrets in tests or future UI rendering -> Mitigation: add tests that serialize provider settings, HTML, provider audits, jobs, and chat turns and assert saved keys are absent.
- [Risk] Existing provider rows lack new credential fields -> Mitigation: use additive schema initialization/migration that preserves existing provider settings and defaults.

## Migration Plan

1. Add local provider credential storage and migration-safe initialization.
2. Add provider settings service methods for listing sanitized settings, updating model/endpoint/enabled values, saving key overrides, and clearing overrides.
3. Update credential resolution to use local override before effective environment.
4. Replace the case-level Provider card with a gear-accessed Settings section and keep per-case remote consent near analysis/chat workflows.
5. Extend API routes and OpenAPI docs for provider settings updates.
6. Add README guidance for Settings credentials, `.env` credentials, precedence, and local-secret handling.

Rollback is removing the Settings routes/UI, credential storage/migration, and credential override resolution while leaving existing provider defaults and `.env` behavior intact.

## Open Questions

None.
