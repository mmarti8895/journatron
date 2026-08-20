## Purpose

Define local diagnostic case lifecycle, artifact organization, triage overview, and support-engineer workspace navigation.

## Requirements

### Requirement: Local case lifecycle
The system SHALL allow a support engineer to create, reopen, rename, and delete diagnostic cases stored on the local machine.

#### Scenario: Create a diagnostic case
- **WHEN** a support engineer creates a case with a name and optional customer reference
- **THEN** the system creates a local case record with a stable case ID, timestamps, and a case-scoped storage location

#### Scenario: Reopen an existing case
- **WHEN** a support engineer selects an existing local case
- **THEN** the system loads the case metadata, uploaded artifacts, analysis summaries, and chat history for that case

### Requirement: Case-scoped artifact management
The system SHALL attach uploaded diagnostic artifacts to a selected case and display each artifact's name, size, detected type, ingestion status, and parser status.

#### Scenario: Upload artifact to active case
- **WHEN** a support engineer uploads one or more files into an active case
- **THEN** the system stores the raw files locally and shows the artifacts in that case without affecting other cases

#### Scenario: Artifact ingestion fails
- **WHEN** an uploaded artifact cannot be parsed by the selected adapter
- **THEN** the system keeps the raw artifact, records the failure reason, and shows the artifact as requiring attention

### Requirement: Diagnostic triage overview
The system SHALL provide a case overview that summarizes uploaded artifacts, ingestion progress, detected time windows, top services or sources, severity counts, repeated errors, and analysis status.

#### Scenario: View overview after journal ingestion
- **WHEN** systemd journal evidence has been ingested for a case
- **THEN** the overview shows journal-derived service names, severity counts, first and last event timestamps, and top repeated error groups

#### Scenario: View overview before analysis
- **WHEN** a case has ingested evidence but no LLM analysis result
- **THEN** the overview shows deterministic diagnostics and clearly marks LLM analysis as not yet run

### Requirement: Local workspace operation
The system SHALL run as a local workspace and MUST NOT require hosted application services for case creation, artifact upload, ingestion, deterministic analysis, or review of previously saved cases.

#### Scenario: Use workspace without internet access
- **WHEN** the machine has no internet connection
- **THEN** the support engineer can create cases, upload systemd journal logs, ingest evidence, review deterministic diagnostics, and reopen saved cases locally

### Requirement: Support-engineer navigation
The system SHALL provide navigation between case list, case overview, artifact detail, analysis results, timeline, and chat without losing the active case context.

#### Scenario: Move between case views
- **WHEN** a support engineer navigates from a case overview to chat and back to artifact detail
- **THEN** the system preserves the active case, selected artifacts, and current analysis state
