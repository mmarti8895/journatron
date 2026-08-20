## 1. Project Setup and Implementation Plan

- [x] 1.1 Confirm the implementation stack, local app packaging target, and production dependencies before adding any new dependencies.
- [x] 1.2 Scaffold the local backend API, frontend UI, shared types, test directories, and developer commands.
- [x] 1.3 Define local configuration conventions for data directory, provider settings, upload limits, timeouts, and redaction policy.
- [x] 1.4 Add initial API documentation structure if the backend exposes HTTP endpoints.

## 2. Local Case Workspace Foundation

- [x] 2.1 Design and implement the SQLite schema for cases, artifacts, evidence, chunks, diagnostics, provider audit records, analysis jobs, and chat history.
- [x] 2.2 Implement case create, reopen, rename, list, and delete services with deterministic unit tests.
- [x] 2.3 Implement case-scoped raw artifact file storage with path validation, metadata persistence, and unit tests.
- [x] 2.4 Implement backend APIs for case lifecycle and artifact listing with request validation and API tests.

## 3. Diagnostic Artifact Ingestion

- [x] 3.1 Define the diagnostic adapter interface, adapter registry, detection result model, parser warning model, and normalized evidence model.
- [x] 3.2 Implement systemd journal text detection and parsing for representative `journalctl` text exports with fixtures and unit tests.
- [x] 3.3 Implement systemd journal JSON and JSON-lines parsing for representative `journalctl -o json` exports with fixtures and unit tests.
- [x] 3.4 Implement unsupported-artifact preservation and parser failure reporting with tests.
- [x] 3.5 Implement citation-ready chunk creation with evidence IDs and raw-source pointers with tests.

## 4. Deterministic Diagnostics and Indexing

- [x] 4.1 Implement deterministic severity counts, affected source or unit counts, first and last timestamps, repeated message fingerprints, and parser warning summaries.
- [x] 4.2 Implement case-scoped full-text or hybrid retrieval over normalized evidence and chunks with tests proving no cross-case retrieval.
- [x] 4.3 Implement timeline query support for evidence around selected timestamps or grouped findings.
- [x] 4.4 Expose deterministic diagnostics and timeline data through backend APIs with tests.

## 5. Privacy Controls and Provider Abstraction

- [x] 5.1 Implement configurable sensitive-data detection and stable redaction placeholders with unit tests for tokens, emails, URLs, usernames, hostnames, and IP addresses.
- [x] 5.2 Implement per-case remote-provider consent state, disclosure text, redaction review state, and audit metadata persistence.
- [x] 5.3 Define and implement the common LLM provider interface with cancellation, timeouts, bounded retries, and actionable error handling.
- [x] 5.4 Implement OpenAI, Claude, and Ollama provider adapters behind mocked unit tests that avoid real network calls.
- [x] 5.5 Enforce minimal redacted prompt payloads for OpenAI and Claude and local-only allowance for Ollama with tests.

## 6. LLM Diagnostic Analysis

- [x] 6.1 Implement analysis job lifecycle states, cancellation, status messages, result persistence, and retry-safe failure handling.
- [x] 6.2 Build diagnostic analysis prompts from deterministic diagnostics and retrieved evidence snippets.
- [x] 6.3 Implement LLM diagnostic summary generation with provider metadata and cited evidence IDs.
- [x] 6.4 Implement unsupported or uncited claim handling so unverifiable findings are marked as uncited or insufficiently evidenced.
- [x] 6.5 Add tests for analysis without a configured provider, provider failure, cancellation, and cited findings.

## 7. Evidence-Grounded Chat

- [x] 7.1 Implement case-scoped chat sessions and persisted chat turns with provider metadata, redaction status, and cited evidence IDs.
- [x] 7.2 Implement retrieval-grounded chat prompt construction using active-case evidence, deterministic diagnostics, and prior chat context.
- [x] 7.3 Implement citation resolution APIs that return artifact name, timestamp, parsed fields, and raw excerpt location.
- [x] 7.4 Implement insufficient-evidence responses for questions that cannot be answered from active-case evidence.
- [x] 7.5 Implement support summary generation from analysis and chat findings with citations.

## 8. Frontend Workspace Experience

- [x] 8.1 Build case list, case creation, case deletion, and active-case navigation views.
- [x] 8.2 Build upload, artifact detail, ingestion status, parser warning, and unsupported-artifact UI states.
- [x] 8.3 Build triage overview with artifact status, severity counts, source counts, repeated errors, analysis status, and timeline entry points.
- [x] 8.4 Build provider configuration, provider disclosure, redaction review, and consent gate UI.
- [x] 8.5 Build analysis result, evidence citation, chat, and support summary UI flows.
- [x] 8.6 Add frontend unit or component tests for the new user workflows and state transitions.

## 9. Documentation, Verification, and Review

- [x] 9.1 Update README with local setup, run commands, data storage behavior, supported journal formats, provider configuration, privacy behavior, and troubleshooting.
- [x] 9.2 Update or create OpenAPI documentation for all backend endpoints, schemas, errors, and auth assumptions.
- [x] 9.3 Run formatters and linters for the selected stack and fix all reported issues.
- [x] 9.4 Run targeted unit tests and verify 100% unit coverage for all new or changed code.
- [x] 9.5 Run the full relevant test suite and record the command output needed for PR review.
- [x] 9.6 Self-review correctness, security, edge cases, readability, maintainability, and consistency with `AGENTS.md`.
- [x] 9.7 Prepare a PR description with what changed, how to test, coverage evidence, and documentation paths.
