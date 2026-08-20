from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Mapping


_DOTENV_KEY = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")


class DotenvParseError(ValueError):
    pass


def default_dotenv_path() -> Path:
    return Path(__file__).resolve().parents[1] / ".env"


def load_dotenv_values(path: Path) -> dict[str, str]:
    if not path.exists():
        return {}
    values: dict[str, str] = {}
    for line_number, raw_line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[7:].lstrip()
        if "=" not in line:
            _raise_dotenv_error(path, line_number)
        key, value = line.split("=", 1)
        key = key.strip()
        if not _DOTENV_KEY.fullmatch(key):
            _raise_dotenv_error(path, line_number)
        values[key] = _parse_dotenv_value(path, line_number, value.strip())
    return values


def _parse_dotenv_value(path: Path, line_number: int, value: str) -> str:
    if value.startswith(("'", '"')) or value.endswith(("'", '"')):
        if len(value) < 2 or value[0] != value[-1] or value[0] not in {"'", '"'}:
            _raise_dotenv_error(path, line_number)
        return value[1:-1]
    return value


def _raise_dotenv_error(path: Path, line_number: int) -> None:
    raise DotenvParseError(f"{path}:{line_number}: invalid .env assignment")


def _int_env(environ: Mapping[str, str], name: str, default: int) -> int:
    raw = environ.get(name)
    if raw is None or raw == "":
        return default
    try:
        return int(raw)
    except ValueError as exc:
        raise ValueError(f"{name} must be an integer") from exc


@dataclass(frozen=True)
class RedactionPolicy:
    version: str = "default-v1"
    redact_tokens: bool = True
    redact_emails: bool = True
    redact_urls: bool = True
    redact_usernames: bool = True
    redact_hostnames: bool = True
    redact_ips: bool = True

    def to_dict(self) -> dict[str, bool | str]:
        return {
            "version": self.version,
            "redact_tokens": self.redact_tokens,
            "redact_emails": self.redact_emails,
            "redact_urls": self.redact_urls,
            "redact_usernames": self.redact_usernames,
            "redact_hostnames": self.redact_hostnames,
            "redact_ips": self.redact_ips,
        }


@dataclass(frozen=True)
class ProviderDefaults:
    openai_model: str = "gpt-4.1-mini"
    claude_model: str = "claude-3-5-sonnet-latest"
    ollama_model: str = "llama3.1"
    openai_endpoint: str = "https://api.openai.com/v1/chat/completions"
    claude_endpoint: str = "https://api.anthropic.com/v1/messages"
    ollama_endpoint: str = "http://127.0.0.1:11434/api/chat"


@dataclass(frozen=True)
class AppConfig:
    data_dir: Path
    host: str = "127.0.0.1"
    port: int = 8765
    upload_limit_bytes: int = 25 * 1024 * 1024
    provider_timeout_seconds: int = 30
    provider_max_retries: int = 1
    redaction_policy: RedactionPolicy = field(default_factory=RedactionPolicy)
    providers: ProviderDefaults = field(default_factory=ProviderDefaults)
    environment: Mapping[str, str] = field(default_factory=dict, repr=False, compare=False)

    @property
    def database_path(self) -> Path:
        return self.data_dir / "journatron.sqlite3"

    @property
    def cases_dir(self) -> Path:
        return self.data_dir / "cases"

    def ensure_dirs(self) -> None:
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.cases_dir.mkdir(parents=True, exist_ok=True)

    @classmethod
    def from_env(cls, environ: Mapping[str, str] | None = None, dotenv_path: Path | None = None) -> "AppConfig":
        env = _effective_environment(environ, dotenv_path)
        data_dir = Path(env.get("JOURNATRON_DATA_DIR", "~/.journatron")).expanduser()
        providers = ProviderDefaults(
            openai_model=env.get("JOURNATRON_OPENAI_MODEL", "gpt-4.1-mini"),
            claude_model=env.get("JOURNATRON_CLAUDE_MODEL", "claude-3-5-sonnet-latest"),
            ollama_model=env.get("JOURNATRON_OLLAMA_MODEL", "llama3.1"),
            openai_endpoint=env.get(
                "JOURNATRON_OPENAI_ENDPOINT",
                "https://api.openai.com/v1/chat/completions",
            ),
            claude_endpoint=env.get(
                "JOURNATRON_CLAUDE_ENDPOINT",
                "https://api.anthropic.com/v1/messages",
            ),
            ollama_endpoint=env.get("JOURNATRON_OLLAMA_ENDPOINT", "http://127.0.0.1:11434/api/chat"),
        )
        return cls(
            data_dir=data_dir,
            host=env.get("JOURNATRON_HOST", "127.0.0.1"),
            port=_int_env(env, "JOURNATRON_PORT", 8765),
            upload_limit_bytes=_int_env(env, "JOURNATRON_UPLOAD_LIMIT_BYTES", 25 * 1024 * 1024),
            provider_timeout_seconds=_int_env(env, "JOURNATRON_PROVIDER_TIMEOUT_SECONDS", 30),
            provider_max_retries=_int_env(env, "JOURNATRON_PROVIDER_MAX_RETRIES", 1),
            providers=providers,
            environment=env,
        )


def _effective_environment(environ: Mapping[str, str] | None, dotenv_path: Path | None) -> dict[str, str]:
    selected_dotenv = default_dotenv_path() if environ is None and dotenv_path is None else dotenv_path
    dotenv_values = load_dotenv_values(selected_dotenv) if selected_dotenv is not None else {}
    base_environment = os.environ if environ is None else environ
    return {**dotenv_values, **dict(base_environment)}
