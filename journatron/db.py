from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any, Iterable

from journatron.models import Evidence, EvidenceChunk, make_id, utc_now


def _json_dump(value: Any) -> str:
    return json.dumps(value, sort_keys=True)


def _json_load(value: str | None, default: Any) -> Any:
    if value is None or value == "":
        return default
    return json.loads(value)


class Database:
    def __init__(self, path: Path):
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def init_schema(self) -> None:
        with self.connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS cases (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    customer_ref TEXT,
                    storage_path TEXT NOT NULL,
                    remote_consent_provider TEXT,
                    remote_consent_at TEXT,
                    redaction_policy_version TEXT NOT NULL DEFAULT 'default-v1',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS artifacts (
                    id TEXT PRIMARY KEY,
                    case_id TEXT NOT NULL REFERENCES cases(id) ON DELETE CASCADE,
                    name TEXT NOT NULL,
                    size INTEGER NOT NULL,
                    path TEXT NOT NULL,
                    detected_type TEXT NOT NULL DEFAULT 'unknown',
                    adapter TEXT,
                    ingestion_status TEXT NOT NULL DEFAULT 'stored',
                    parser_status TEXT NOT NULL DEFAULT 'pending',
                    parser_message TEXT,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS evidence (
                    id TEXT PRIMARY KEY,
                    case_id TEXT NOT NULL REFERENCES cases(id) ON DELETE CASCADE,
                    artifact_id TEXT NOT NULL REFERENCES artifacts(id) ON DELETE CASCADE,
                    evidence_type TEXT NOT NULL,
                    timestamp TEXT,
                    timestamp_end TEXT,
                    source TEXT,
                    severity TEXT,
                    display_text TEXT NOT NULL,
                    structured_fields TEXT NOT NULL,
                    raw_pointer TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS chunks (
                    id TEXT PRIMARY KEY,
                    case_id TEXT NOT NULL REFERENCES cases(id) ON DELETE CASCADE,
                    artifact_id TEXT NOT NULL REFERENCES artifacts(id) ON DELETE CASCADE,
                    text TEXT NOT NULL,
                    evidence_ids TEXT NOT NULL,
                    raw_pointers TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS diagnostics (
                    case_id TEXT PRIMARY KEY REFERENCES cases(id) ON DELETE CASCADE,
                    summary_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS provider_settings (
                    provider TEXT PRIMARY KEY,
                    endpoint TEXT NOT NULL,
                    model TEXT NOT NULL,
                    api_key_env TEXT,
                    enabled INTEGER NOT NULL DEFAULT 1,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS provider_credentials (
                    provider TEXT PRIMARY KEY REFERENCES provider_settings(provider) ON DELETE CASCADE,
                    api_key TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS provider_audit (
                    id TEXT PRIMARY KEY,
                    case_id TEXT NOT NULL REFERENCES cases(id) ON DELETE CASCADE,
                    provider TEXT NOT NULL,
                    model TEXT,
                    called_at TEXT NOT NULL,
                    redaction_policy_version TEXT NOT NULL,
                    evidence_ids TEXT NOT NULL,
                    status TEXT NOT NULL,
                    error TEXT
                );

                CREATE TABLE IF NOT EXISTS analysis_jobs (
                    id TEXT PRIMARY KEY,
                    case_id TEXT NOT NULL REFERENCES cases(id) ON DELETE CASCADE,
                    provider TEXT,
                    model TEXT,
                    status TEXT NOT NULL,
                    status_message TEXT NOT NULL,
                    result_json TEXT,
                    evidence_ids TEXT NOT NULL DEFAULT '[]',
                    created_at TEXT NOT NULL,
                    completed_at TEXT
                );

                CREATE TABLE IF NOT EXISTS chat_turns (
                    id TEXT PRIMARY KEY,
                    case_id TEXT NOT NULL REFERENCES cases(id) ON DELETE CASCADE,
                    role TEXT NOT NULL,
                    content TEXT NOT NULL,
                    provider TEXT,
                    model TEXT,
                    cited_evidence_ids TEXT NOT NULL DEFAULT '[]',
                    redaction_status TEXT NOT NULL DEFAULT 'not_required',
                    created_at TEXT NOT NULL
                );
                """
            )

    def create_case(self, name: str, customer_ref: str | None, storage_path: Path) -> dict[str, Any]:
        case_id = make_id("case")
        now = utc_now()
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO cases (id, name, customer_ref, storage_path, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (case_id, name.strip(), customer_ref or None, str(storage_path), now, now),
            )
        return self.get_case(case_id)

    def list_cases(self) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute("SELECT * FROM cases ORDER BY updated_at DESC, created_at DESC").fetchall()
        return [dict(row) for row in rows]

    def get_case(self, case_id: str) -> dict[str, Any]:
        with self.connect() as conn:
            row = conn.execute("SELECT * FROM cases WHERE id = ?", (case_id,)).fetchone()
        if row is None:
            raise KeyError(f"Case not found: {case_id}")
        return dict(row)

    def update_case(self, case_id: str, name: str, customer_ref: str | None) -> dict[str, Any]:
        now = utc_now()
        with self.connect() as conn:
            cur = conn.execute(
                "UPDATE cases SET name = ?, customer_ref = ?, updated_at = ? WHERE id = ?",
                (name.strip(), customer_ref or None, now, case_id),
            )
        if cur.rowcount == 0:
            raise KeyError(f"Case not found: {case_id}")
        return self.get_case(case_id)

    def delete_case(self, case_id: str) -> None:
        with self.connect() as conn:
            cur = conn.execute("DELETE FROM cases WHERE id = ?", (case_id,))
        if cur.rowcount == 0:
            raise KeyError(f"Case not found: {case_id}")

    def grant_remote_consent(self, case_id: str, provider: str | None, granted: bool) -> dict[str, Any]:
        now = utc_now() if granted and provider else None
        with self.connect() as conn:
            cur = conn.execute(
                """
                UPDATE cases
                SET remote_consent_provider = ?, remote_consent_at = ?, updated_at = ?
                WHERE id = ?
                """,
                (provider if granted else None, now, utc_now(), case_id),
            )
        if cur.rowcount == 0:
            raise KeyError(f"Case not found: {case_id}")
        return self.get_case(case_id)

    def upsert_provider_setting(
        self,
        provider: str,
        endpoint: str,
        model: str,
        api_key_env: str | None,
        enabled: bool = True,
    ) -> dict[str, Any]:
        now = utc_now()
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO provider_settings (provider, endpoint, model, api_key_env, enabled, updated_at)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(provider) DO UPDATE SET
                    endpoint = excluded.endpoint,
                    model = excluded.model,
                    api_key_env = excluded.api_key_env,
                    enabled = excluded.enabled,
                    updated_at = excluded.updated_at
                """,
                (provider, endpoint, model, api_key_env, int(enabled), now),
            )
        return self.get_provider_setting(provider)

    def get_provider_setting(self, provider: str) -> dict[str, Any]:
        with self.connect() as conn:
            row = conn.execute("SELECT * FROM provider_settings WHERE provider = ?", (provider,)).fetchone()
        if row is None:
            raise KeyError(f"Provider not configured: {provider}")
        result = dict(row)
        result["enabled"] = bool(result["enabled"])
        return result

    def list_provider_settings(self) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute("SELECT * FROM provider_settings ORDER BY provider").fetchall()
        return [{**dict(row), "enabled": bool(row["enabled"])} for row in rows]

    def set_provider_credential(self, provider: str, api_key: str) -> dict[str, Any]:
        now = utc_now()
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO provider_credentials (provider, api_key, updated_at)
                VALUES (?, ?, ?)
                ON CONFLICT(provider) DO UPDATE SET
                    api_key = excluded.api_key,
                    updated_at = excluded.updated_at
                """,
                (provider, api_key, now),
            )
        return {"provider": provider, "updated_at": now}

    def get_provider_credential(self, provider: str) -> str | None:
        with self.connect() as conn:
            row = conn.execute("SELECT api_key FROM provider_credentials WHERE provider = ?", (provider,)).fetchone()
        return None if row is None else str(row["api_key"])

    def clear_provider_credential(self, provider: str) -> dict[str, Any]:
        now = utc_now()
        with self.connect() as conn:
            conn.execute("DELETE FROM provider_credentials WHERE provider = ?", (provider,))
        return {"provider": provider, "updated_at": now}

    def create_artifact(
        self,
        case_id: str,
        name: str,
        size: int,
        path: Path,
        artifact_id: str | None = None,
    ) -> dict[str, Any]:
        artifact_id = artifact_id or make_id("artifact")
        now = utc_now()
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO artifacts (id, case_id, name, size, path, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (artifact_id, case_id, name, size, str(path), now),
            )
        return self.get_artifact(case_id, artifact_id)

    def update_artifact_status(
        self,
        artifact_id: str,
        detected_type: str,
        adapter: str | None,
        ingestion_status: str,
        parser_status: str,
        parser_message: str | None,
    ) -> None:
        with self.connect() as conn:
            conn.execute(
                """
                UPDATE artifacts
                SET detected_type = ?, adapter = ?, ingestion_status = ?, parser_status = ?, parser_message = ?
                WHERE id = ?
                """,
                (detected_type, adapter, ingestion_status, parser_status, parser_message, artifact_id),
            )

    def list_artifacts(self, case_id: str) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM artifacts WHERE case_id = ? ORDER BY created_at DESC",
                (case_id,),
            ).fetchall()
        return [dict(row) for row in rows]

    def get_artifact(self, case_id: str, artifact_id: str) -> dict[str, Any]:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT * FROM artifacts WHERE case_id = ? AND id = ?",
                (case_id, artifact_id),
            ).fetchone()
        if row is None:
            raise KeyError(f"Artifact not found: {artifact_id}")
        return dict(row)

    def add_evidence_many(self, evidence: Iterable[Evidence]) -> None:
        rows = [
            (
                item.id,
                item.case_id,
                item.artifact_id,
                item.evidence_type,
                item.timestamp,
                item.timestamp_end,
                item.source,
                item.severity,
                item.display_text,
                _json_dump(item.structured_fields),
                _json_dump(item.raw_pointer),
                utc_now(),
            )
            for item in evidence
        ]
        with self.connect() as conn:
            conn.executemany(
                """
                INSERT INTO evidence (
                    id, case_id, artifact_id, evidence_type, timestamp, timestamp_end,
                    source, severity, display_text, structured_fields, raw_pointer, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                rows,
            )

    def list_evidence(self, case_id: str, limit: int = 200) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute(
                """
                SELECT * FROM evidence
                WHERE case_id = ?
                ORDER BY COALESCE(timestamp, created_at), id
                LIMIT ?
                """,
                (case_id, limit),
            ).fetchall()
        return [self._evidence_row(row) for row in rows]

    def get_evidence(self, case_id: str, evidence_id: str) -> dict[str, Any]:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT * FROM evidence WHERE case_id = ? AND id = ?",
                (case_id, evidence_id),
            ).fetchone()
        if row is None:
            raise KeyError(f"Evidence not found: {evidence_id}")
        return self._evidence_row(row)

    def add_chunks(self, chunks: Iterable[EvidenceChunk]) -> None:
        rows = [
            (
                chunk.id,
                chunk.case_id,
                chunk.artifact_id,
                chunk.text,
                _json_dump(chunk.evidence_ids),
                _json_dump(chunk.raw_pointers),
            )
            for chunk in chunks
        ]
        with self.connect() as conn:
            conn.executemany(
                "INSERT INTO chunks (id, case_id, artifact_id, text, evidence_ids, raw_pointers) VALUES (?, ?, ?, ?, ?, ?)",
                rows,
            )

    def search_chunks(self, case_id: str, query: str, limit: int = 8) -> list[dict[str, Any]]:
        tokens = [token.lower() for token in query.split() if len(token) > 2]
        with self.connect() as conn:
            rows = conn.execute("SELECT * FROM chunks WHERE case_id = ?", (case_id,)).fetchall()
        scored = []
        for row in rows:
            text = row["text"].lower()
            score = sum(text.count(token) for token in tokens) if tokens else 1
            if score > 0:
                scored.append((score, row))
        scored.sort(key=lambda item: (-item[0], item[1]["id"]))
        return [self._chunk_row(row) for _, row in scored[:limit]]

    def timeline(self, case_id: str, around: str | None = None, limit: int = 50) -> list[dict[str, Any]]:
        with self.connect() as conn:
            if around:
                rows = conn.execute(
                    """
                    SELECT * FROM evidence
                    WHERE case_id = ? AND timestamp IS NOT NULL
                    ORDER BY ABS(strftime('%s', timestamp) - strftime('%s', ?)), timestamp
                    LIMIT ?
                    """,
                    (case_id, around, limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    """
                    SELECT * FROM evidence
                    WHERE case_id = ?
                    ORDER BY COALESCE(timestamp, created_at), id
                    LIMIT ?
                    """,
                    (case_id, limit),
                ).fetchall()
        return [self._evidence_row(row) for row in rows]

    def save_diagnostics(self, case_id: str, summary: dict[str, Any]) -> dict[str, Any]:
        now = utc_now()
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO diagnostics (case_id, summary_json, created_at)
                VALUES (?, ?, ?)
                ON CONFLICT(case_id) DO UPDATE SET
                    summary_json = excluded.summary_json,
                    created_at = excluded.created_at
                """,
                (case_id, _json_dump(summary), now),
            )
        return self.get_diagnostics(case_id)

    def get_diagnostics(self, case_id: str) -> dict[str, Any] | None:
        with self.connect() as conn:
            row = conn.execute("SELECT * FROM diagnostics WHERE case_id = ?", (case_id,)).fetchone()
        if row is None:
            return None
        return {"case_id": row["case_id"], "summary": _json_load(row["summary_json"], {}), "created_at": row["created_at"]}

    def create_analysis_job(self, case_id: str, provider: str | None, model: str | None) -> dict[str, Any]:
        job_id = make_id("analysis")
        now = utc_now()
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO analysis_jobs (id, case_id, provider, model, status, status_message, created_at)
                VALUES (?, ?, ?, ?, 'pending', 'Pending', ?)
                """,
                (job_id, case_id, provider, model, now),
            )
        return self.get_analysis_job(case_id, job_id)

    def update_analysis_job(
        self,
        case_id: str,
        job_id: str,
        status: str,
        status_message: str,
        result: dict[str, Any] | None = None,
        evidence_ids: list[str] | None = None,
    ) -> dict[str, Any]:
        completed_at = utc_now() if status in {"completed", "failed", "cancelled"} else None
        with self.connect() as conn:
            conn.execute(
                """
                UPDATE analysis_jobs
                SET status = ?, status_message = ?, result_json = ?, evidence_ids = ?, completed_at = ?
                WHERE case_id = ? AND id = ?
                """,
                (
                    status,
                    status_message,
                    _json_dump(result) if result is not None else None,
                    _json_dump(evidence_ids or []),
                    completed_at,
                    case_id,
                    job_id,
                ),
            )
        return self.get_analysis_job(case_id, job_id)

    def get_analysis_job(self, case_id: str, job_id: str) -> dict[str, Any]:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT * FROM analysis_jobs WHERE case_id = ? AND id = ?",
                (case_id, job_id),
            ).fetchone()
        if row is None:
            raise KeyError(f"Analysis job not found: {job_id}")
        return self._analysis_row(row)

    def latest_analysis_jobs(self, case_id: str, limit: int = 5) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM analysis_jobs WHERE case_id = ? ORDER BY created_at DESC LIMIT ?",
                (case_id, limit),
            ).fetchall()
        return [self._analysis_row(row) for row in rows]

    def add_provider_audit(
        self,
        case_id: str,
        provider: str,
        model: str | None,
        redaction_policy_version: str,
        evidence_ids: list[str],
        status: str,
        error: str | None = None,
    ) -> dict[str, Any]:
        audit_id = make_id("audit")
        now = utc_now()
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO provider_audit (
                    id, case_id, provider, model, called_at, redaction_policy_version,
                    evidence_ids, status, error
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    audit_id,
                    case_id,
                    provider,
                    model,
                    now,
                    redaction_policy_version,
                    _json_dump(evidence_ids),
                    status,
                    error,
                ),
            )
        return {
            "id": audit_id,
            "case_id": case_id,
            "provider": provider,
            "model": model,
            "called_at": now,
            "redaction_policy_version": redaction_policy_version,
            "evidence_ids": evidence_ids,
            "status": status,
            "error": error,
        }

    def list_provider_audit(self, case_id: str) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM provider_audit WHERE case_id = ? ORDER BY called_at DESC",
                (case_id,),
            ).fetchall()
        return [
            {
                **dict(row),
                "evidence_ids": _json_load(row["evidence_ids"], []),
            }
            for row in rows
        ]

    def add_chat_turn(
        self,
        case_id: str,
        role: str,
        content: str,
        provider: str | None = None,
        model: str | None = None,
        cited_evidence_ids: list[str] | None = None,
        redaction_status: str = "not_required",
    ) -> dict[str, Any]:
        turn_id = make_id("turn")
        now = utc_now()
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO chat_turns (
                    id, case_id, role, content, provider, model, cited_evidence_ids,
                    redaction_status, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    turn_id,
                    case_id,
                    role,
                    content,
                    provider,
                    model,
                    _json_dump(cited_evidence_ids or []),
                    redaction_status,
                    now,
                ),
            )
        return {
            "id": turn_id,
            "case_id": case_id,
            "role": role,
            "content": content,
            "provider": provider,
            "model": model,
            "cited_evidence_ids": cited_evidence_ids or [],
            "redaction_status": redaction_status,
            "created_at": now,
        }

    def list_chat_turns(self, case_id: str) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM chat_turns WHERE case_id = ? ORDER BY created_at, id",
                (case_id,),
            ).fetchall()
        return [
            {
                **dict(row),
                "cited_evidence_ids": _json_load(row["cited_evidence_ids"], []),
            }
            for row in rows
        ]

    def _evidence_row(self, row: sqlite3.Row) -> dict[str, Any]:
        result = dict(row)
        result["structured_fields"] = _json_load(row["structured_fields"], {})
        result["raw_pointer"] = _json_load(row["raw_pointer"], {})
        return result

    def _chunk_row(self, row: sqlite3.Row) -> dict[str, Any]:
        return {
            "id": row["id"],
            "case_id": row["case_id"],
            "artifact_id": row["artifact_id"],
            "text": row["text"],
            "evidence_ids": _json_load(row["evidence_ids"], []),
            "raw_pointers": _json_load(row["raw_pointers"], []),
        }

    def _analysis_row(self, row: sqlite3.Row) -> dict[str, Any]:
        result = dict(row)
        result["result"] = _json_load(row["result_json"], None)
        result["evidence_ids"] = _json_load(row["evidence_ids"], [])
        result.pop("result_json", None)
        return result
