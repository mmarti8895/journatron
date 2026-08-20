from __future__ import annotations

import re
from collections import Counter
from typing import Any

from journatron.db import Database


_HEX_RE = re.compile(r"0x[0-9a-fA-F]+")
_NUMBER_RE = re.compile(r"\b\d+\b")
_SPACE_RE = re.compile(r"\s+")


def fingerprint_message(message: str) -> str:
    text = _HEX_RE.sub("<hex>", message.lower())
    text = _NUMBER_RE.sub("<num>", text)
    return _SPACE_RE.sub(" ", text).strip()


def compute_diagnostics(db: Database, case_id: str) -> dict[str, Any]:
    evidence = db.list_evidence(case_id, limit=10000)
    artifacts = db.list_artifacts(case_id)
    severity_counts = Counter(item["severity"] or "unknown" for item in evidence)
    source_counts = Counter(item["source"] or "unknown" for item in evidence)
    fingerprints = Counter(fingerprint_message(item["display_text"]) for item in evidence if item["display_text"])
    timestamps = [item["timestamp"] for item in evidence if item["timestamp"]]
    parser_warning_count = sum(1 for artifact in artifacts if artifact["parser_status"] == "warning")
    repeated = [
        {"fingerprint": fingerprint, "count": count}
        for fingerprint, count in fingerprints.most_common(10)
        if count > 1
    ]
    top_error_evidence = [
        item["id"]
        for item in evidence
        if item["severity"] in {"critical", "error", "warning"}
    ][:20]
    summary = {
        "evidence_count": len(evidence),
        "artifact_count": len(artifacts),
        "severity_counts": dict(severity_counts),
        "source_counts": dict(source_counts.most_common(10)),
        "first_timestamp": min(timestamps) if timestamps else None,
        "last_timestamp": max(timestamps) if timestamps else None,
        "repeated_messages": repeated,
        "parser_warning_count": parser_warning_count,
        "top_error_evidence_ids": top_error_evidence,
        "llm_status": "not_run",
    }
    return db.save_diagnostics(case_id, summary)["summary"]


def retrieve_evidence(db: Database, case_id: str, query: str, limit: int = 8) -> list[dict[str, Any]]:
    chunks = db.search_chunks(case_id, query, limit=limit)
    if chunks:
        return chunks
    evidence = db.list_evidence(case_id, limit=limit)
    return [
        {
            "id": item["id"],
            "case_id": item["case_id"],
            "artifact_id": item["artifact_id"],
            "text": item["display_text"],
            "evidence_ids": [item["id"]],
            "raw_pointers": [item["raw_pointer"]],
        }
        for item in evidence
    ]
