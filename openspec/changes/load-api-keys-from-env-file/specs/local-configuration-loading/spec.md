## ADDED Requirements

### Requirement: Project dotenv file loading
The system SHALL load runtime configuration values from a `.env` file at the project root when the file exists.

#### Scenario: Dotenv values configure the app
- **WHEN** the project-root `.env` file contains supported `JOURNATRON_*` configuration keys and the process environment does not define those keys
- **THEN** the app uses the `.env` values when building runtime configuration

#### Scenario: Missing dotenv file is optional
- **WHEN** the project-root `.env` file does not exist
- **THEN** the app starts using process environment values and built-in defaults without raising a missing-file error

### Requirement: Environment variable precedence
The system SHALL treat explicit process environment variables as higher priority than values loaded from `.env`.

#### Scenario: Process environment overrides dotenv
- **WHEN** the same configuration key is present in both the process environment and the project-root `.env` file
- **THEN** the app uses the process environment value

### Requirement: Provider API key resolution
The system SHALL resolve provider API keys from the effective environment produced by process environment variables and `.env` loading.

#### Scenario: OpenAI key comes from dotenv
- **WHEN** `OPENAI_API_KEY` is present only in the project-root `.env` file
- **THEN** OpenAI provider requests can use that key without requiring the key in the process environment

#### Scenario: Claude key comes from dotenv
- **WHEN** `ANTHROPIC_API_KEY` is present only in the project-root `.env` file
- **THEN** Claude provider requests can use that key without requiring the key in the process environment

### Requirement: Secret values remain local and non-persistent
The system SHALL NOT store resolved provider API key values in SQLite records or expose them through provider listing, audit, diagnostics, chat, or analysis responses.

#### Scenario: Provider setting stores key name only
- **WHEN** provider defaults are created after `.env` loading
- **THEN** stored provider settings include the API key environment variable name and do not include the resolved key value

#### Scenario: Provider audit omits resolved key
- **WHEN** an LLM analysis or chat request runs with an API key loaded from `.env`
- **THEN** provider audit and response records do not include the resolved key value

### Requirement: Supported dotenv syntax
The system SHALL support a documented, deterministic subset of dotenv syntax: blank lines, comment lines beginning with `#`, optional leading `export`, and `KEY=VALUE` assignments with unquoted, single-quoted, or double-quoted values.

#### Scenario: Supported dotenv syntax is parsed
- **WHEN** `.env` contains blank lines, comments, `export KEY=VALUE`, unquoted values, single-quoted values, and double-quoted values
- **THEN** the parser returns the expected key/value mapping

#### Scenario: Malformed dotenv line fails clearly
- **WHEN** `.env` contains a malformed assignment line
- **THEN** startup fails with an actionable error that identifies the file path and line number without printing a secret value

### Requirement: Local secret file hygiene is documented
The system SHALL provide project documentation and repository hygiene for local `.env` usage.

#### Scenario: Example dotenv file is committed
- **WHEN** a developer inspects the repository
- **THEN** a committed `.env.example` lists supported local configuration keys with placeholder values only

#### Scenario: Local dotenv file is ignored
- **WHEN** a developer creates a top-level `.env` file
- **THEN** repository ignore rules prevent that local secret file from being committed by default

#### Scenario: README documents configuration sources
- **WHEN** a developer reads the README configuration section
- **THEN** it explains process environment variables, top-level `.env` usage, supported syntax, and process-environment-over-`.env` precedence
