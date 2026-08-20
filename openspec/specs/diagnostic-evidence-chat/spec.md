## Purpose

Define case-scoped evidence-grounded chat, citation fidelity, insufficient-evidence behavior, local chat history, and support summaries.

## Requirements

### Requirement: Case-scoped diagnostic chat
The system SHALL provide a chat interface scoped to the active diagnostic case and MUST NOT retrieve evidence from other cases.

#### Scenario: Ask question in active case
- **WHEN** a support engineer asks a question while case A is active
- **THEN** the system retrieves evidence only from case A and stores the chat turn under case A

### Requirement: Retrieval-grounded answers
The system SHALL answer diagnostic questions using retrieved normalized evidence, deterministic diagnostics, and prior chat context from the active case.

#### Scenario: Ask about top errors
- **WHEN** a support engineer asks "What are the top errors?"
- **THEN** the system retrieves relevant error evidence and returns an answer grounded in the active case's evidence

#### Scenario: Ask about failure timeline
- **WHEN** a support engineer asks what happened before a service failure
- **THEN** the system retrieves evidence around the relevant timestamp window and uses it to answer the question

### Requirement: Citation fidelity
The system SHALL include citations for factual chat answers, and each citation SHALL resolve to a raw source excerpt or parsed evidence detail in the local case.

#### Scenario: Open chat citation
- **WHEN** a support engineer selects a citation in a chat answer
- **THEN** the system displays the cited evidence with artifact name, timestamp when available, source fields, and raw excerpt location

### Requirement: Insufficient evidence handling
The system SHALL state when the available evidence is insufficient to answer a diagnostic question and MUST NOT invent unsupported facts.

#### Scenario: Ask unsupported question
- **WHEN** a support engineer asks a question that cannot be answered from the active case evidence
- **THEN** the system responds that the evidence is insufficient and suggests what additional diagnostic artifact could help when possible

### Requirement: Local chat history
The system SHALL persist chat history locally with provider metadata, prompt timestamp, answer text, cited evidence IDs, and redaction status.

#### Scenario: Reopen chat session
- **WHEN** a support engineer reopens a saved case with prior chat activity
- **THEN** the system restores the chat history and preserves links from answers to cited evidence

### Requirement: Exportable support summary
The system SHALL allow a support engineer to generate a concise support summary from analysis and chat findings with citations.

#### Scenario: Generate customer-facing summary
- **WHEN** a support engineer requests a support summary
- **THEN** the system produces a summary that includes issue description, evidence-backed observations, open questions, and citations to local evidence records
