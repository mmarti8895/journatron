## ADDED Requirements

### Requirement: Gear-accessed provider settings
The system SHALL provide a Settings section for provider configuration that is accessible from a gear icon in the application header.

#### Scenario: Open settings from header
- **WHEN** a support engineer activates the gear icon
- **THEN** the system displays provider settings without requiring a selected case

#### Scenario: Return to active case
- **WHEN** a support engineer leaves Settings after arriving from an active case
- **THEN** the system preserves the active case context when returning to the workspace

### Requirement: Editable provider configuration
The system SHALL allow a support engineer to edit supported provider configuration for OpenAI, Claude, and Ollama from Settings.

#### Scenario: Update provider defaults
- **WHEN** a support engineer saves a provider endpoint, model, or enabled state in Settings
- **THEN** the system persists the updated provider configuration locally and uses it for subsequent analysis and chat requests

#### Scenario: Disable provider
- **WHEN** a support engineer disables a provider in Settings
- **THEN** the provider remains visible in Settings and is unavailable for new analysis or chat provider selection

### Requirement: Local credential override entry
The system SHALL allow a support engineer to enter API keys for providers that require credentials and persist those keys as explicit local overrides.

#### Scenario: Save OpenAI key override
- **WHEN** a support engineer enters and saves an OpenAI API key in Settings
- **THEN** the system stores the key as a local OpenAI credential override and uses it before any `.env` or process environment key for OpenAI requests

#### Scenario: Save Claude key override
- **WHEN** a support engineer enters and saves a Claude API key in Settings
- **THEN** the system stores the key as a local Claude credential override and uses it before any `.env` or process environment key for Claude requests

#### Scenario: Blank key leaves existing override unchanged
- **WHEN** a provider already has a local credential override and the support engineer saves other provider settings with a blank key field
- **THEN** the system keeps the existing credential override unchanged

### Requirement: Clear local credential overrides
The system SHALL allow a support engineer to clear a saved local credential override for each credentialed provider.

#### Scenario: Clear saved key
- **WHEN** a support engineer clears a provider's saved key override in Settings
- **THEN** the system deletes the local override and falls back to `.env` or process environment credential resolution for that provider

### Requirement: Credential values are write-only after save
The system MUST NOT expose saved API key values through Settings HTML, provider settings JSON responses, provider audit records, analysis jobs, chat turns, or documentation.

#### Scenario: Settings displays masked credential state
- **WHEN** a provider has a saved local credential override
- **THEN** Settings shows that a local credential is configured without rendering the API key value

#### Scenario: Provider API omits credential value
- **WHEN** a client reads provider settings through the local API
- **THEN** the response includes credential source/status metadata and does not include the API key value

#### Scenario: Provider call records omit credential value
- **WHEN** an analysis or chat request uses a saved local credential override
- **THEN** audit records, analysis job records, chat turns, and error responses do not include the API key value

### Requirement: Credential source reporting
The system SHALL report each provider's credential source without revealing credential values.

#### Scenario: Local override source
- **WHEN** a provider has a saved local credential override
- **THEN** Settings reports the credential source as a local override

#### Scenario: Environment source
- **WHEN** a provider has no saved local credential override but has a credential available from `.env` or process environment
- **THEN** Settings reports the credential source as environment configuration

#### Scenario: Missing source
- **WHEN** a credentialed provider has no saved local override and no `.env` or process environment credential
- **THEN** Settings reports the credential source as missing
