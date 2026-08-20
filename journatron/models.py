from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def make_id(prefix: str) -> str:
    return f"{prefix}_{uuid4().hex}"


@dataclass(frozen=True)
class ParserWarning:
    code: str
    message: str
    raw_pointer: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "code": self.code,
            "message": self.message,
            "raw_pointer": self.raw_pointer,
        }


@dataclass(frozen=True)
class DetectionResult:
    supported: bool
    adapter: str | None
    artifact_type: str
    confidence: float
    reason: str

    @classmethod
    def unsupported(cls, reason: str = "No registered adapter matched this artifact") -> "DetectionResult":
        return cls(False, None, "unsupported", 0.0, reason)


@dataclass(frozen=True)
class Evidence:
    id: str
    case_id: str
    artifact_id: str
    evidence_type: str
    timestamp: str | None
    timestamp_end: str | None
    source: str | None
    severity: str | None
    display_text: str
    structured_fields: dict[str, Any]
    raw_pointer: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "case_id": self.case_id,
            "artifact_id": self.artifact_id,
            "evidence_type": self.evidence_type,
            "timestamp": self.timestamp,
            "timestamp_end": self.timestamp_end,
            "source": self.source,
            "severity": self.severity,
            "display_text": self.display_text,
            "structured_fields": self.structured_fields,
            "raw_pointer": self.raw_pointer,
        }


@dataclass(frozen=True)
class EvidenceChunk:
    id: str
    case_id: str
    artifact_id: str
    text: str
    evidence_ids: list[str]
    raw_pointers: list[dict[str, Any]]

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "case_id": self.case_id,
            "artifact_id": self.artifact_id,
            "text": self.text,
            "evidence_ids": self.evidence_ids,
            "raw_pointers": self.raw_pointers,
        }


@dataclass(frozen=True)
class ProviderRequest:
    provider: str
    model: str
    messages: list[dict[str, str]]
    timeout_seconds: float
    max_retries: int


@dataclass(frozen=True)
class ProviderResponse:
    provider: str
    model: str
    text: str


@dataclass
class CancellationToken:
    cancelled: bool = False

    def cancel(self) -> None:
        self.cancelled = True

    def throw_if_cancelled(self) -> None:
        if self.cancelled:
            raise RuntimeError("Operation cancelled")
