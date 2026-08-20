from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from typing import Protocol

from journatron.db import Database
from journatron.models import DetectionResult, Evidence, EvidenceChunk, ParserWarning, make_id


class DiagnosticAdapter(Protocol):
    name: str

    def detect(self, filename: str, content: bytes) -> DetectionResult:
        ...

    def parse(self, case_id: str, artifact_id: str, content: bytes) -> tuple[list[Evidence], list[ParserWarning]]:
        ...


class AdapterRegistry:
    def __init__(self, adapters: list[DiagnosticAdapter]):
        self.adapters = adapters

    def detect(self, filename: str, content: bytes) -> tuple[DetectionResult, DiagnosticAdapter | None]:
        best = (DetectionResult.unsupported(), None)
        for adapter in self.adapters:
            result = adapter.detect(filename, content)
            if result.confidence > best[0].confidence:
                best = (result, adapter)
        return best


_TEXT_RE = re.compile(
    r"^(?P<month>[A-Z][a-z]{2})\s+(?P<day>\d{1,2})\s+"
    r"(?P<clock>\d{2}:\d{2}:\d{2})\s+"
    r"(?P<host>\S+)\s+"
    r"(?P<process>[^\[:]+)"
    r"(?:\[(?P<pid>\d+)\])?:\s(?P<message>.*)$"
)

_MONTHS = {
    "Jan": 1,
    "Feb": 2,
    "Mar": 3,
    "Apr": 4,
    "May": 5,
    "Jun": 6,
    "Jul": 7,
    "Aug": 8,
    "Sep": 9,
    "Oct": 10,
    "Nov": 11,
    "Dec": 12,
}

_PRIORITIES = {
    "0": "emergency",
    "1": "alert",
    "2": "critical",
    "3": "error",
    "4": "warning",
    "5": "notice",
    "6": "info",
    "7": "debug",
}


class SystemdJournalAdapter:
    name = "systemd-journal"

    def detect(self, filename: str, content: bytes) -> DetectionResult:
        sample = content[:4096].decode("utf-8", errors="replace")
        first = next((line.strip() for line in sample.splitlines() if line.strip()), "")
        lowered_name = filename.lower()
        if first.startswith("{"):
            try:
                record = json.loads(first)
            except json.JSONDecodeError:
                return DetectionResult.unsupported("First JSON-looking line is invalid JSON")
            if "MESSAGE" in record or "__REALTIME_TIMESTAMP" in record:
                return DetectionResult(True, self.name, "systemd-journal-json", 0.95, "journal JSON fields detected")
        if _TEXT_RE.match(first):
            return DetectionResult(True, self.name, "systemd-journal-text", 0.85, "journalctl text line detected")
        if "journal" in lowered_name and ("MESSAGE=" in sample or "_SYSTEMD_UNIT" in sample):
            return DetectionResult(True, self.name, "systemd-journal-text", 0.55, "journal-like field names detected")
        return DetectionResult.unsupported()

    def parse(self, case_id: str, artifact_id: str, content: bytes) -> tuple[list[Evidence], list[ParserWarning]]:
        text = content.decode("utf-8", errors="replace")
        first = next((line.strip() for line in text.splitlines() if line.strip()), "")
        if first.startswith("{"):
            return self._parse_json_lines(case_id, artifact_id, text)
        return self._parse_text(case_id, artifact_id, text)

    def _parse_json_lines(self, case_id: str, artifact_id: str, text: str) -> tuple[list[Evidence], list[ParserWarning]]:
        evidence: list[Evidence] = []
        warnings: list[ParserWarning] = []
        for line_number, line in enumerate(text.splitlines(), start=1):
            if not line.strip():
                continue
            try:
                record = json.loads(line)
            except json.JSONDecodeError as exc:
                warnings.append(
                    ParserWarning(
                        "invalid-json",
                        f"Line {line_number} is not valid journal JSON: {exc.msg}",
                        {"line_start": line_number, "line_end": line_number, "excerpt": line[:200]},
                    )
                )
                continue
            missing = [key for key in ("MESSAGE", "__REALTIME_TIMESTAMP") if key not in record]
            if missing:
                warnings.append(
                    ParserWarning(
                        "partial-json-record",
                        f"Line {line_number} omits expected fields: {', '.join(missing)}",
                        {"line_start": line_number, "line_end": line_number, "excerpt": line[:200]},
                    )
                )
            message = str(record.get("MESSAGE", ""))
            timestamp = _journal_realtime_to_iso(record.get("__REALTIME_TIMESTAMP"))
            source = record.get("_SYSTEMD_UNIT") or record.get("_COMM") or record.get("SYSLOG_IDENTIFIER")
            evidence.append(
                Evidence(
                    id=make_id("evidence"),
                    case_id=case_id,
                    artifact_id=artifact_id,
                    evidence_type="log_event",
                    timestamp=timestamp,
                    timestamp_end=None,
                    source=str(source) if source else None,
                    severity=_PRIORITIES.get(str(record.get("PRIORITY", ""))) or _infer_severity(message),
                    display_text=message,
                    structured_fields={
                        "systemd_unit": record.get("_SYSTEMD_UNIT"),
                        "process": record.get("_COMM") or record.get("SYSLOG_IDENTIFIER"),
                        "pid": record.get("_PID"),
                        "hostname": record.get("_HOSTNAME"),
                        "priority": record.get("PRIORITY"),
                    },
                    raw_pointer={"line_start": line_number, "line_end": line_number, "excerpt": line[:500]},
                )
            )
        return evidence, warnings

    def _parse_text(self, case_id: str, artifact_id: str, text: str) -> tuple[list[Evidence], list[ParserWarning]]:
        evidence: list[Evidence] = []
        warnings: list[ParserWarning] = []
        lines = text.splitlines()
        for line_number, line in enumerate(lines, start=1):
            match = _TEXT_RE.match(line)
            if match:
                groups = match.groupdict()
                message = groups["message"]
                evidence.append(
                    Evidence(
                        id=make_id("evidence"),
                        case_id=case_id,
                        artifact_id=artifact_id,
                        evidence_type="log_event",
                        timestamp=_journal_text_to_iso(groups["month"], groups["day"], groups["clock"]),
                        timestamp_end=None,
                        source=groups["process"].strip(),
                        severity=_infer_severity(message),
                        display_text=message,
                        structured_fields={
                            "process": groups["process"].strip(),
                            "pid": groups.get("pid"),
                            "hostname": groups["host"],
                        },
                        raw_pointer={"line_start": line_number, "line_end": line_number, "excerpt": line[:500]},
                    )
                )
            elif evidence and (line.startswith(" ") or line.startswith("\t") or line.startswith("Traceback")):
                previous = evidence[-1]
                raw_pointer = dict(previous.raw_pointer)
                raw_pointer["line_end"] = line_number
                raw_pointer["excerpt"] = f"{raw_pointer.get('excerpt', '')}\n{line}"[:1000]
                evidence[-1] = Evidence(
                    id=previous.id,
                    case_id=previous.case_id,
                    artifact_id=previous.artifact_id,
                    evidence_type=previous.evidence_type,
                    timestamp=previous.timestamp,
                    timestamp_end=previous.timestamp_end,
                    source=previous.source,
                    severity=previous.severity,
                    display_text=f"{previous.display_text}\n{line}",
                    structured_fields=previous.structured_fields,
                    raw_pointer=raw_pointer,
                )
            elif line.strip():
                warnings.append(
                    ParserWarning(
                        "unparsed-line",
                        f"Line {line_number} did not match journal text format",
                        {"line_start": line_number, "line_end": line_number, "excerpt": line[:200]},
                    )
                )
        return evidence, warnings


def _journal_realtime_to_iso(value: object) -> str | None:
    if value in (None, ""):
        return None
    try:
        micros = int(str(value))
    except ValueError:
        return None
    return datetime.fromtimestamp(micros / 1_000_000, tz=timezone.utc).replace(microsecond=0).isoformat()


def _journal_text_to_iso(month: str, day: str, clock: str) -> str | None:
    year = datetime.now(timezone.utc).year
    month_number = _MONTHS.get(month)
    if month_number is None:
        return None
    hour, minute, second = (int(part) for part in clock.split(":"))
    return datetime(year, month_number, int(day), hour, minute, second, tzinfo=timezone.utc).isoformat()


def _infer_severity(message: str) -> str | None:
    lowered = message.lower()
    if any(word in lowered for word in ("panic", "critical", "fatal")):
        return "critical"
    if any(word in lowered for word in ("error", "failed", "failure", "denied")):
        return "error"
    if any(word in lowered for word in ("warn", "degraded")):
        return "warning"
    return None


def build_chunks(evidence: list[Evidence], size: int = 8) -> list[EvidenceChunk]:
    chunks: list[EvidenceChunk] = []
    for index in range(0, len(evidence), size):
        group = evidence[index : index + size]
        chunks.append(
            EvidenceChunk(
                id=make_id("chunk"),
                case_id=group[0].case_id,
                artifact_id=group[0].artifact_id,
                text="\n".join(_evidence_line(item) for item in group),
                evidence_ids=[item.id for item in group],
                raw_pointers=[item.raw_pointer for item in group],
            )
        )
    return chunks


def _evidence_line(item: Evidence) -> str:
    pieces = [piece for piece in (item.timestamp, item.severity, item.source) if piece]
    prefix = " ".join(pieces)
    return f"{prefix} {item.display_text}".strip()


class IngestionService:
    def __init__(self, db: Database, registry: AdapterRegistry):
        self.db = db
        self.registry = registry

    def ingest_artifact(self, case_id: str, artifact_id: str, filename: str, content: bytes) -> dict[str, object]:
        detection, adapter = self.registry.detect(filename, content)
        if not detection.supported or adapter is None:
            self.db.update_artifact_status(
                artifact_id,
                detection.artifact_type,
                detection.adapter,
                "unsupported",
                "unsupported",
                detection.reason,
            )
            return {"status": "unsupported", "evidence": 0, "warnings": [], "reason": detection.reason}
        try:
            evidence, warnings = adapter.parse(case_id, artifact_id, content)
            chunks = build_chunks(evidence)
            self.db.add_evidence_many(evidence)
            self.db.add_chunks(chunks)
            parser_status = "warning" if warnings else "ok"
            message = "; ".join(warning.message for warning in warnings[:3]) if warnings else None
            self.db.update_artifact_status(
                artifact_id,
                detection.artifact_type,
                detection.adapter,
                "ingested",
                parser_status,
                message,
            )
            return {
                "status": "ingested",
                "evidence": len(evidence),
                "warnings": [warning.to_dict() for warning in warnings],
            }
        except Exception as exc:
            self.db.update_artifact_status(
                artifact_id,
                detection.artifact_type,
                detection.adapter,
                "error",
                "error",
                str(exc),
            )
            return {"status": "error", "evidence": 0, "warnings": [], "reason": str(exc)}


def default_registry() -> AdapterRegistry:
    return AdapterRegistry([SystemdJournalAdapter()])
