## MODIFIED Requirements

### Requirement: Support-engineer navigation
The system SHALL provide navigation between case list, case overview, artifact detail, analysis results, timeline, chat, and global Settings without losing the active case context.

#### Scenario: Move between case views
- **WHEN** a support engineer navigates from a case overview to chat and back to artifact detail
- **THEN** the system preserves the active case, selected artifacts, and current analysis state

#### Scenario: Open provider settings
- **WHEN** a support engineer activates the gear icon from the case workspace
- **THEN** the system opens Settings for provider configuration and preserves the previously active case for return navigation

#### Scenario: Case panel omits global provider configuration
- **WHEN** a support engineer views a case workspace
- **THEN** global provider configuration controls are not rendered as a case-scoped Provider section
