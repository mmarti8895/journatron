## MODIFIED Requirements

### Requirement: Pluggable LLM providers
The system SHALL support OpenAI, Claude, and Ollama through a common provider interface for diagnostic analysis and chat completion operations.

#### Scenario: Configure provider
- **WHEN** a support engineer configures OpenAI, Claude, or Ollama with required endpoint, model, enabled state, and credential settings from Settings
- **THEN** the system validates the provider configuration locally and makes the provider available for case analysis and chat when enabled

#### Scenario: Use configured provider credentials
- **WHEN** a support engineer runs analysis or chat with OpenAI or Claude
- **THEN** the system resolves credentials using the saved local override first, then `.env` or process environment credentials, and fails actionably if no credential is available

#### Scenario: Provider request fails
- **WHEN** a provider call times out, is cancelled, or returns an error
- **THEN** the system records an actionable failure message and preserves the case state for retry or provider switching
