## Context

The repository currently contains OpenSpec scaffolding and `AGENTS.md` but no application implementation. The requested product is a standalone local diagnostic case workspace for support engineers analyzing customer uploads. The first supported artifact type is systemd journal logs, but the architecture must not make journal-specific fields the permanent system model because later adapters should cover audit logs, network logs, pcaps, and other diagnostic bundles.

The application must run locally. Ollama can keep inference local, while OpenAI and Claude require explicit remote-provider disclosure and redacted payload handling before any log-derived content leaves the machine.

## Goals / Non-Goals

**Goals:**

- Provide a local case workspace for organizing customer diagnostic uploads.
- Implement an adapter-based ingestion layer with systemd journal as the first adapter.
- Normalize parsed diagnostics into a common evidence model that can support logs, events, packet-derived summaries, and future artifact types.
- Provide local storage for raw artifacts, normalized evidence, analysis outputs, chat sessions, and provider settings.
- Support OpenAI, Claude, and Ollama through a provider abstraction.
- Require local privacy controls and explicit remote-provider consent before remote LLM calls.
- Ground analysis and chat responses in retrievable evidence with citations back to raw source material.
- Reflect `AGENTS.md` implementation gates in downstream tasks: focused tests, 100% unit coverage for changed code, lint/format, README updates, and OpenAPI docs if HTTP APIs are introduced.

**Non-Goals:**

- Building hosted multi-user collaboration, cloud sync, or shared case storage.
- Ingesting audit logs, network logs, pcaps, or arbitrary support bundles in the initial implementation.
- Training or fine-tuning models.
- Sending whole raw customer uploads to remote providers by default.
- Implementing production identity, billing, or organization administration.

## Decisions

### Decision 1: Use a local web application boundary

Implement the product as a local application with a backend API process and a browser-based UI. The backend owns file access, parsing, indexing, provider calls, and local persistence. The UI owns upload flows, case navigation, triage views, provider disclosure, redaction review, and chat interaction.

Rationale: this fits the repository's web/API domain, supports a rich support-engineer interface, keeps diagnostic files local, and leaves packaging choices open.

Alternatives considered:

- Desktop shell first: stronger standalone feel, but adds packaging complexity before the core diagnostic workflow is proven.
- CLI first: easier to build, but does not satisfy the workspace and chat interface requirement.

### Decision 2: Store cases locally with SQLite plus an artifact file store

Use SQLite for case metadata, normalized evidence, indexes, analysis results, provider settings, redaction audit records, and chat history. Store uploaded raw artifacts as files under a case-scoped local storage directory and reference them from SQLite.

Rationale: SQLite is local, reliable, easy to back up, and supports transactional metadata. Keeping raw files outside relational tables avoids bloating the database and prepares for large future artifacts such as pcaps.

Alternatives considered:

- Store everything in SQLite: simpler backups, but poor fit for large diagnostic files.
- Use Postgres: unnecessary operational overhead for a local single-user app.

### Decision 3: Normalize all ingested data as diagnostic evidence

Each adapter emits normalized evidence records with stable IDs, artifact IDs, evidence type, timestamp range, source identity, severity, display text, structured fields, and raw-source pointers. The systemd journal adapter maps journal fields into this evidence model without requiring the rest of the app to speak journal-specific concepts.

Rationale: this keeps the first implementation useful while preserving a clean expansion path for audit events, firewall logs, packet-derived flow summaries, and other diagnostics.

Alternatives considered:

- Build around journal entries directly: faster initially, but would make future artifact types harder to add.
- Use unstructured text chunks only: simpler for chat, but weak for timelines, filtering, severity grouping, and citation fidelity.

### Decision 4: Split deterministic analysis from LLM interpretation

The backend first computes deterministic diagnostics: counts by severity, affected services, first and last occurrence windows, repeated message fingerprints, restart markers, and parser warnings. LLM analysis then interprets those facts plus selected evidence snippets through the configured provider.

Rationale: deterministic analysis still works when remote providers are unavailable, gives tests stable behavior, and reduces model hallucination by anchoring prompts in computed facts.

Alternatives considered:

- LLM-only analysis: quicker to prototype, but harder to test and less trustworthy for support workflows.
- Rules-only analysis: safer but misses summarization and investigative question-answering value.

### Decision 5: Make provider calls explicit, bounded, and pluggable

Define a provider interface for chat completion and optional summarization operations. Implement OpenAI, Claude, and Ollama providers behind this interface. All provider calls must support cancellation, timeouts, bounded retries, actionable errors, and local audit metadata.

Rationale: support engineers need provider choice and predictable failure behavior. Ollama enables fully local workflows; OpenAI and Claude support stronger remote models when policy allows.

Alternatives considered:

- One provider first: faster, but conflicts with the requested provider set.
- Provider SDK calls in UI: simpler wiring, but exposes secrets and weakens privacy controls.

### Decision 6: Gate remote inference through privacy controls

Before OpenAI or Claude receive any log-derived content, the user must see provider disclosure, selected redaction policy, and confirmation that only redacted retrieved snippets or summaries will be sent. Ollama may run without remote consent because it is local, but redaction remains available.

Rationale: customer diagnostics commonly contain tokens, hostnames, usernames, IPs, internal URLs, and customer identifiers. Privacy must be part of the core workflow, not a later setting.

Alternatives considered:

- Always redact silently: safer, but support engineers need to understand what was removed and why answers might lose context.
- Ask once globally: too easy to forget case-specific sensitivity.

### Decision 7: Use retrieval and citations as the chat contract

Chat answers are generated from case-scoped retrieved evidence plus prior chat context. Every factual answer about uploaded diagnostics must cite evidence IDs that resolve to source excerpts. Unsupported claims must be labeled as insufficiently evidenced.

Rationale: support workflows require auditability. Citations also provide a concrete acceptance-test target for the chat system.

Alternatives considered:

- Free-form chat over uploaded text: easier, but not trustworthy enough for customer-facing diagnostics.
- Require manual evidence selection for every chat turn: safer, but too slow for investigation.

## Risks / Trade-offs

- Sensitive data leakage through remote providers -> Mitigate with local redaction, explicit remote consent, minimal prompt payloads, provider disclosure, and local audit records.
- LLM hallucination or overconfident root-cause claims -> Mitigate with deterministic pre-analysis, evidence retrieval, citation requirements, and insufficient-evidence responses.
- Systemd journal format variation -> Mitigate by supporting both text and JSON journal exports, recording parser warnings, preserving raw excerpts, and testing representative samples.
- Large customer uploads causing slow ingestion or UI freezes -> Mitigate with background jobs, progress states, bounded chunk sizes, cancellation, and streaming status updates.
- Future artifact types forcing model changes -> Mitigate by normalizing to diagnostic evidence with generic evidence types and structured fields rather than journal-specific records.
- Provider SDK behavior changing over time -> Mitigate with provider interfaces, mocked unit tests, timeouts, and minimal provider-specific code paths.

## Migration Plan

This is a new application, so there is no data migration from an existing implementation. Implementation should proceed in vertical slices: local case storage, upload and systemd ingestion, deterministic analysis, privacy gates, provider abstraction, chat retrieval, then UI polish and documentation.

Rollback for early development is to remove the new application files and OpenSpec change before archival. After release, cases remain local on disk; any destructive reset flow must require explicit user confirmation.

## Open Questions

- Which local app packaging target should be chosen after the MVP local web app works: browser-only local server, desktop shell, or installable binary bundle?
- Should remote providers be disabled by default until a user explicitly adds API keys?
- Which systemd export formats are mandatory for the first release beyond plain `journalctl` text and `journalctl -o json` output?
