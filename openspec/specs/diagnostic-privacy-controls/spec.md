## Purpose

Define local redaction, remote provider consent, disclosure, minimal payload handling, and provider-call audit metadata for customer diagnostics.

## Requirements

### Requirement: Sensitive data detection and redaction
The system SHALL detect and redact common sensitive values in diagnostic evidence before content is eligible for remote LLM submission.

#### Scenario: Redact common secrets
- **WHEN** evidence text contains API keys, bearer tokens, email addresses, internal URLs, usernames, hostnames, or IP addresses that match configured redaction rules
- **THEN** the system replaces those values with stable redaction placeholders before remote provider submission

#### Scenario: Preserve local raw source
- **WHEN** evidence is redacted for provider use
- **THEN** the system preserves the original raw artifact locally and stores the redacted representation separately

### Requirement: Remote provider consent gate
The system SHALL require explicit per-case confirmation before sending log-derived content to OpenAI or Claude.

#### Scenario: Block remote analysis without consent
- **WHEN** a support engineer selects OpenAI or Claude for a case that has not granted remote-provider consent
- **THEN** the system prevents analysis or chat submission and presents the required provider disclosure and redaction review

#### Scenario: Allow local Ollama without remote consent
- **WHEN** a support engineer selects Ollama as the provider
- **THEN** the system allows local analysis or chat without remote-provider consent while still allowing optional redaction

### Requirement: Provider disclosure
The system SHALL disclose whether the selected provider runs locally or remotely and SHALL summarize what log-derived content can be sent before the user confirms.

#### Scenario: Switch provider
- **WHEN** a support engineer switches from Ollama to OpenAI or Claude
- **THEN** the system updates the disclosure to indicate remote processing and requires confirmation before any new provider call

### Requirement: Minimal remote payloads
The system SHALL send only the redacted retrieved snippets, deterministic summaries, and prompt instructions needed for a remote LLM call and MUST NOT send entire raw uploaded artifacts by default.

#### Scenario: Ask a chat question with remote provider
- **WHEN** a support engineer asks a question using OpenAI or Claude
- **THEN** the system retrieves relevant evidence, applies redaction, sends only the redacted prompt payload, and keeps raw artifacts local

### Requirement: Local provider-call audit trail
The system SHALL store local audit metadata for provider calls, including case ID, provider, model when available, timestamp, redaction policy version, referenced evidence IDs, and success or failure status.

#### Scenario: Review provider call history
- **WHEN** a support engineer opens the provider audit view for a case
- **THEN** the system shows provider-call metadata without exposing unredacted sensitive prompt content
