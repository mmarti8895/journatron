from __future__ import annotations

import re
from dataclasses import dataclass

from journatron.config import RedactionPolicy
from journatron.db import Database


_TOKEN_PATTERNS = [
    re.compile(r"\bBearer\s+[A-Za-z0-9._~+/=-]+", re.IGNORECASE),
    re.compile(r"\b(api[_-]?key|token|secret|password)=([A-Za-z0-9._~+/=-]+)", re.IGNORECASE),
]
_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_URL_RE = re.compile(r"https?://[^\s,'\")]+", re.IGNORECASE)
_IP_RE = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")
_USER_RE = re.compile(r"(?:(?<=\buser=)|(?<=\buid=)|(?<=/home/))[A-Za-z_][A-Za-z0-9_.-]*")
_HOST_RE = re.compile(r"\b(?:[a-zA-Z0-9-]+\.)+(?:local|lan|internal|corp|example|test)\b")


@dataclass(frozen=True)
class RedactionResult:
    text: str
    replacements: dict[str, str]


class Redactor:
    def __init__(self, policy: RedactionPolicy | None = None):
        self.policy = policy or RedactionPolicy()
        self._seen: dict[tuple[str, str], str] = {}
        self._counts: dict[str, int] = {}

    def redact(self, text: str) -> RedactionResult:
        redacted = text
        if self.policy.redact_tokens:
            for pattern in _TOKEN_PATTERNS:
                redacted = pattern.sub(lambda match: self._placeholder("SECRET", match.group(0)), redacted)
        if self.policy.redact_emails:
            redacted = _EMAIL_RE.sub(lambda match: self._placeholder("EMAIL", match.group(0)), redacted)
        if self.policy.redact_urls:
            redacted = _URL_RE.sub(lambda match: self._placeholder("URL", match.group(0)), redacted)
        if self.policy.redact_ips:
            redacted = _IP_RE.sub(lambda match: self._placeholder("IP", match.group(0)), redacted)
        if self.policy.redact_usernames:
            redacted = _USER_RE.sub(lambda match: self._placeholder("USER", match.group(0)), redacted)
        if self.policy.redact_hostnames:
            redacted = _HOST_RE.sub(lambda match: self._placeholder("HOST", match.group(0)), redacted)
        replacements = {value: placeholder for (_, value), placeholder in self._seen.items()}
        return RedactionResult(redacted, replacements)

    def _placeholder(self, kind: str, value: str) -> str:
        key = (kind, value)
        if key not in self._seen:
            self._counts[kind] = self._counts.get(kind, 0) + 1
            self._seen[key] = f"[REDACTED_{kind}_{self._counts[kind]}]"
        return self._seen[key]


class PrivacyService:
    REMOTE_PROVIDERS = {"openai", "claude"}

    def __init__(self, db: Database, redactor: Redactor):
        self.db = db
        self.redactor = redactor

    def disclosure(self, provider: str) -> dict[str, str | bool]:
        provider = provider.lower()
        remote = provider in self.REMOTE_PROVIDERS
        return {
            "provider": provider,
            "remote": remote,
            "message": (
                "Remote provider: only redacted retrieved snippets, deterministic summaries, and prompt instructions are sent."
                if remote
                else "Local provider: inference is expected to run on this machine."
            ),
        }

    def ensure_allowed(self, case_id: str, provider: str) -> None:
        provider = provider.lower()
        if provider not in self.REMOTE_PROVIDERS:
            return
        case = self.db.get_case(case_id)
        if case.get("remote_consent_provider") != provider:
            raise PermissionError(f"Remote provider consent required for {provider}")

    def redact_for_provider(self, text: str, provider: str) -> tuple[str, str]:
        if provider.lower() in self.REMOTE_PROVIDERS:
            return self.redactor.redact(text).text, "redacted"
        return text, "not_required"
