## Purpose

Define deterministic diagnostics, pluggable LLM provider execution, analysis job lifecycle, and evidence-linked diagnostic findings.

## Requirements

### Requirement: Pluggable LLM providers
The system SHALL support OpenAI, Claude, and Ollama through a common provider interface for diagnostic analysis and chat completion operations.

#### Scenario: Configure provider
- **WHEN** a support engineer configures OpenAI, Claude, or Ollama with required endpoint and credential settings
- **THEN** the system validates the provider configuration locally and makes the provider available for case analysis

#### Scenario: Provider request fails
- **WHEN** a provider call times out, is cancelled, or returns an error
- **THEN** the system records an actionable failure message and preserves the case state for retry or provider switching

### Requirement: Bounded provider execution
The system SHALL execute provider calls with cancellation, timeout handling, and bounded retries.

#### Scenario: Cancel running analysis
- **WHEN** a support engineer cancels an in-progress LLM analysis job
- **THEN** the system stops scheduling further provider requests for that job and marks the job as cancelled

### Requirement: Deterministic diagnostic pre-analysis
The system SHALL compute deterministic diagnostics from normalized evidence before requesting LLM interpretation.

#### Scenario: Compute journal diagnostics
- **WHEN** systemd journal evidence has been ingested
- **THEN** the system computes severity counts, affected units or sources, repeated message fingerprints, first and last occurrence timestamps, and parser warning counts without requiring an LLM provider

#### Scenario: Provider unavailable
- **WHEN** no LLM provider is configured
- **THEN** the system still presents deterministic diagnostics and marks LLM interpretation as unavailable

### Requirement: LLM diagnostic summary
The system SHALL produce an LLM-assisted diagnostic summary for a case using deterministic diagnostics, retrieved evidence snippets, and provider-specific responses.

#### Scenario: Run diagnostic analysis
- **WHEN** a support engineer runs analysis on a case with ingested journal evidence and an available provider
- **THEN** the system produces a summary of likely issue areas, affected services, notable time windows, repeated errors, and suggested follow-up questions

### Requirement: Evidence-linked findings
The system SHALL link each LLM-assisted factual finding to normalized evidence IDs or mark the finding as uncited.

#### Scenario: Show cited analysis finding
- **WHEN** an analysis finding references a repeated service failure
- **THEN** the system displays citations that resolve to the contributing journal evidence records

#### Scenario: Model returns unsupported claim
- **WHEN** a provider response includes a factual claim that cannot be linked to retrieved evidence
- **THEN** the system marks the claim as uncited or insufficiently evidenced instead of presenting it as verified

### Requirement: Analysis job lifecycle
The system SHALL track analysis job status as pending, running, completed, failed, or cancelled with timestamps and user-visible status messages.

#### Scenario: Complete analysis job
- **WHEN** an analysis job finishes successfully
- **THEN** the system stores the result, completion timestamp, provider metadata, and referenced evidence IDs in the local case
