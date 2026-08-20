## Context

Journatron is a local Python application started with `python3 -m journatron` through `make dev`. Runtime configuration is currently read by `AppConfig.from_env()` from a mapping, defaulting to `os.environ`. Provider rows store API key environment variable names such as `OPENAI_API_KEY` and `ANTHROPIC_API_KEY`, and `ProviderSettings.api_key()` reads those names from `os.environ` at request time.

Support engineers need a low-friction local setup where API keys and `JOURNATRON_*` settings can live in a project-root `.env` file. The implementation must keep real environment variables authoritative, avoid committing secrets, avoid storing secret values in SQLite, and preserve deterministic tests with 100% coverage for changed code.

## Goals / Non-Goals

**Goals:**
- Load configuration and provider credential values from either process environment variables or a top-level project `.env` file.
- Preserve precedence where explicit process environment values override `.env` values.
- Keep secret values out of database records, provider setting API responses, README examples, and committed files.
- Keep the implementation dependency-free unless an explicit approval is requested before adding a production dependency.
- Add focused unit tests for `.env` parsing, precedence, provider credential lookup, malformed file handling, missing file behavior, and docs hygiene.

**Non-Goals:**
- No new web endpoints, OpenAPI schema changes, database schema changes, or UI credential editor.
- No support for recursive directory searching, shell expansion, command substitution, multiline values, or loading arbitrary secret managers.
- No automatic creation or modification of a developer's local `.env` file.

## Decisions

1. Use a small stdlib dotenv parser.

   Rationale: The repo currently has no production dependencies, and `AGENTS.md` requires asking before adding one. A narrow parser for `KEY=VALUE`, optional leading `export`, blank lines, comments, and simple quoted values is enough for the supported local setup.

   Alternative considered: Add `python-dotenv`. This would be familiar but introduces a new production dependency for a very small parsing surface.

2. Resolve startup configuration from an effective environment mapping.

   Rationale: `AppConfig.from_env()` already accepts a mapping, so implementation can merge `.env` values with the provided/process environment and then read the existing config keys from the merged result. Values from the provided/process environment should win over values from `.env`.

   Alternative considered: Mutate `os.environ` during startup. That is simple, but makes tests leakier and hides precedence behavior in global process state.

3. Make provider credential lookup use the same effective environment.

   Rationale: Provider settings store the environment variable name, not the secret. Passing the effective environment through provider construction lets `.env` credentials work without inserting secret values into SQLite.

   Alternative considered: Store resolved keys in provider settings. That would make runtime calls simple but violates the privacy boundary and risks exposing secrets through `/api/providers` or audit/debug surfaces.

4. Treat the project root `.env` as a fixed local app configuration file.

   Rationale: The user asked for a `.env` file at the top level of the project folder and file structure. The default path should be the repository/project root that contains the `journatron/` package, with tests able to pass an explicit env file path.

   Alternative considered: Search upward from the current working directory. That is convenient in some tools, but can load surprising parent-directory secrets.

## Risks / Trade-offs

- Dotenv syntax expectations exceed the supported subset -> Document the supported syntax in README and fail malformed lines with path and line number.
- Secret values accidentally appear in persistent state -> Keep DB provider settings as env-var names only, add tests that provider listing/audit paths do not contain key values.
- Existing tests rely on custom mappings -> Preserve `AppConfig.from_env(environ=...)` behavior and add optional env-file injection for tests.
- A local `.env` is accidentally committed -> Add `.env` to `.gitignore` and commit only `.env.example` with placeholders.

## Migration Plan

1. Add the parser and effective-environment configuration path.
2. Thread the effective environment into provider credential lookup without changing stored provider rows.
3. Add `.env.example`, update `.gitignore`, and document precedence.
4. Run targeted tests, coverage, lint, and build.

Rollback is deleting the parser/credential-environment plumbing and reverting README, `.env.example`, and `.gitignore` changes. Existing process environment configuration continues to work throughout the change.

## Open Questions

None.
