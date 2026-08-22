## 1. Provider Settings Data And Service Tests

- [x] 1.1 Add unit tests for storing, reading, and clearing explicit local provider credential overrides without returning secret values.
- [x] 1.2 Add unit tests for credential source reporting: local override, environment configuration, and missing credential.
- [x] 1.3 Add unit tests for credential resolution order: local override before `.env` or process environment.
- [x] 1.4 Add unit tests proving blank API key updates preserve an existing local credential override.
- [x] 1.5 Add unit tests proving provider settings, audit records, analysis jobs, chat turns, and serialized responses omit saved API key values.

## 2. Provider Settings Data And Service Implementation

- [x] 2.1 Add migration-safe local storage for explicit provider credential overrides.
- [x] 2.2 Add provider settings service methods to list sanitized provider settings with credential status/source metadata.
- [x] 2.3 Add provider settings service methods to update provider endpoint, model, enabled state, save key overrides, and clear key overrides.
- [x] 2.4 Update provider credential resolution to use saved local override first, then effective environment, then missing.
- [x] 2.5 Preserve existing provider defaults and `.env` behavior for users who do not save Settings credentials.

## 3. API Tests And Implementation

- [x] 3.1 Add web/API tests for listing provider settings with sanitized credential metadata.
- [x] 3.2 Add web/API tests for updating provider model, endpoint, enabled state, and API key override.
- [x] 3.3 Add web/API tests for clearing a provider key override.
- [x] 3.4 Implement provider settings update and clear routes.
- [x] 3.5 Ensure provider settings JSON responses never include raw or masked API key values.

## 4. Settings UI Tests And Implementation

- [x] 4.1 Add web rendering tests that the header exposes a gear-accessed Settings link or button.
- [x] 4.2 Add web rendering tests that Settings shows OpenAI, Claude, and Ollama provider controls.
- [x] 4.3 Add web rendering tests that Settings displays credential source/status without rendering saved API key values.
- [x] 4.4 Implement the gear-accessed Settings section or route.
- [x] 4.5 Move global provider configuration controls out of the case workspace Provider section.
- [x] 4.6 Keep per-case remote provider consent available near remote analysis/chat workflows and separate from Settings credentials.

## 5. Documentation

- [x] 5.1 Update `README.md` with Settings-based provider setup, credential precedence, local-secret handling, and clear-key behavior.
- [x] 5.2 Update `docs/openapi.yaml` for provider settings list, update, and clear operations.
- [x] 5.3 Confirm `.env.example` remains placeholder-only and no secret material is added to docs.

## 6. Verification

- [x] 6.1 Run targeted provider settings unit and web tests.
- [x] 6.2 Run `make test`.
- [x] 6.3 Run `make coverage` and confirm 100% coverage for changed code.
- [x] 6.4 Run `make lint` and `make build`.
