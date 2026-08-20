## Purpose

Define adapter-based diagnostic artifact ingestion and normalization, with systemd journal text and JSON as the first supported formats.

## Requirements

### Requirement: Adapter-based artifact ingestion
The system SHALL ingest diagnostic artifacts through registered adapters that detect supported formats and emit normalized diagnostic evidence.

#### Scenario: Select systemd journal adapter
- **WHEN** an uploaded artifact matches a supported systemd journal text or JSON export format
- **THEN** the system routes the artifact to the systemd journal adapter and records the selected adapter on the artifact

#### Scenario: Preserve unsupported artifact
- **WHEN** an uploaded artifact does not match a supported adapter
- **THEN** the system preserves the raw artifact, records it as unsupported, and does not drop it from the case

### Requirement: Systemd journal text ingestion
The system SHALL ingest plain text systemd journal exports and extract event timestamps, severity when available, unit or source, process name, process ID when available, hostname when available, message text, and raw line references.

#### Scenario: Parse journalctl text line
- **WHEN** a plain text journal line contains a timestamp, hostname, process, and message
- **THEN** the system emits a normalized evidence record with parsed fields and a pointer to the raw line

#### Scenario: Preserve multiline message context
- **WHEN** adjacent journal lines belong to the same stack trace or multiline message
- **THEN** the system links the related lines into citation-ready evidence context without losing raw line references

### Requirement: Systemd journal JSON ingestion
The system SHALL ingest JSON or JSON-lines systemd journal exports and map journal fields into normalized evidence records.

#### Scenario: Parse journal JSON record
- **WHEN** a JSON journal record contains `__REALTIME_TIMESTAMP`, `PRIORITY`, `_SYSTEMD_UNIT`, `_COMM`, `_PID`, `_HOSTNAME`, and `MESSAGE`
- **THEN** the system emits a normalized evidence record with timestamp, severity, source, process, host, message, structured fields, and raw record reference

#### Scenario: Handle partial journal JSON record
- **WHEN** a JSON journal record omits optional source fields
- **THEN** the system emits a normalized evidence record with available fields and records a non-fatal parser warning

### Requirement: Normalized diagnostic evidence model
The system SHALL persist each parsed item as normalized diagnostic evidence with a stable evidence ID, case ID, artifact ID, evidence type, timestamp or timestamp range, source identity, severity, display text, structured fields, and raw-source pointer.

#### Scenario: Store journal event as generic evidence
- **WHEN** the systemd journal adapter parses an event
- **THEN** the stored record uses a generic diagnostic evidence schema and does not require downstream analysis or chat code to depend on journal-specific storage tables

### Requirement: Citation-ready chunking
The system SHALL create retrieval chunks that reference one or more normalized evidence records and preserve enough raw-source location data to display cited excerpts.

#### Scenario: Build chunk for repeated errors
- **WHEN** multiple related journal events are grouped into a retrieval chunk
- **THEN** the chunk references the contributing evidence IDs and the raw locations needed to display each cited event

### Requirement: Extensible adapter contract
The system SHALL define an adapter contract that future audit log, network log, pcap, and diagnostic bundle adapters can implement without changing the case, analysis, or chat capability contracts.

#### Scenario: Register future adapter
- **WHEN** a future adapter declares supported file signatures and emits normalized diagnostic evidence
- **THEN** the ingestion pipeline can route matching artifacts through that adapter without changing the chat or case overview contracts
