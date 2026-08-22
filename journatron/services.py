from __future__ import annotations

from pathlib import Path
from typing import Any

from journatron.config import AppConfig
from journatron.db import Database
from journatron.diagnostics import compute_diagnostics, retrieve_evidence
from journatron.ingestion import IngestionService
from journatron.models import CancellationToken, ProviderRequest
from journatron.privacy import PrivacyService
from journatron.providers import LLMProvider, ProviderSettings, provider_from_settings
from journatron.storage import ArtifactStorage


class CaseService:
    def __init__(self, db: Database, storage: ArtifactStorage):
        self.db = db
        self.storage = storage

    def create_case(self, name: str, customer_ref: str | None = None) -> dict[str, Any]:
        if not name.strip():
            raise ValueError("Case name is required")
        case_id = "pending"
        storage_path = self.storage.case_storage_path(case_id)
        case = self.db.create_case(name, customer_ref, storage_path)
        pending = Path(case["storage_path"])
        actual = self.storage.case_storage_path(case["id"])
        if pending.exists() and pending.name == "pending":
            pending.rmdir()
        self.db.update_case(case["id"], case["name"], case.get("customer_ref"))
        with self.db.connect() as conn:
            conn.execute("UPDATE cases SET storage_path = ? WHERE id = ?", (str(actual), case["id"]))
        return self.db.get_case(case["id"])

    def delete_case(self, case_id: str) -> None:
        self.db.delete_case(case_id)
        self.storage.delete_case(case_id)


class ArtifactService:
    def __init__(self, db: Database, storage: ArtifactStorage, ingestion: IngestionService):
        self.db = db
        self.storage = storage
        self.ingestion = ingestion

    def upload(self, case_id: str, filename: str, content: bytes) -> dict[str, Any]:
        self.db.get_case(case_id)
        artifact_id, path = self.storage.save_artifact(case_id, filename, content)
        artifact = self.db.create_artifact(case_id, filename, len(content), path, artifact_id=artifact_id)
        result = self.ingestion.ingest_artifact(case_id, artifact_id, filename, content)
        diagnostics = compute_diagnostics(self.db, case_id)
        return {"artifact": self.db.get_artifact(case_id, artifact["id"]), "ingestion": result, "diagnostics": diagnostics}


class ProviderService:
    def __init__(self, db: Database, config: AppConfig, providers: dict[str, LLMProvider] | None = None):
        self.db = db
        self.config = config
        self._overrides = providers or {}

    def ensure_defaults(self) -> None:
        defaults = [
            ("openai", self.config.providers.openai_endpoint, self.config.providers.openai_model, "OPENAI_API_KEY"),
            ("claude", self.config.providers.claude_endpoint, self.config.providers.claude_model, "ANTHROPIC_API_KEY"),
            ("ollama", self.config.providers.ollama_endpoint, self.config.providers.ollama_model, None),
        ]
        for provider, endpoint, model, api_key_env in defaults:
            try:
                self.db.get_provider_setting(provider)
            except KeyError:
                self.db.upsert_provider_setting(provider, endpoint, model, api_key_env)

    def list_settings(self) -> list[dict[str, Any]]:
        return [self._sanitized_setting(setting) for setting in self.db.list_provider_settings()]

    def update_settings(
        self,
        provider: str,
        endpoint: str | None = None,
        model: str | None = None,
        enabled: bool | None = None,
        api_key: str | None = None,
        clear_api_key: bool = False,
    ) -> dict[str, Any]:
        setting = self.db.get_provider_setting(provider.lower())
        new_endpoint = setting["endpoint"] if endpoint is None else endpoint.strip()
        new_model = setting["model"] if model is None else model.strip()
        if not new_endpoint:
            raise ValueError("Provider endpoint is required")
        if not new_model:
            raise ValueError("Provider model is required")
        updated = self.db.upsert_provider_setting(
            setting["provider"],
            new_endpoint,
            new_model,
            setting["api_key_env"],
            setting["enabled"] if enabled is None else enabled,
        )
        if clear_api_key:
            self.db.clear_provider_credential(setting["provider"])
        elif api_key is not None and api_key.strip():
            self.db.set_provider_credential(setting["provider"], api_key.strip())
        return self._sanitized_setting(updated)

    def clear_api_key(self, provider: str) -> dict[str, Any]:
        setting = self.db.get_provider_setting(provider.lower())
        self.db.clear_provider_credential(setting["provider"])
        return self._sanitized_setting(setting)

    def get(self, provider: str) -> tuple[LLMProvider, dict[str, Any]]:
        setting = self.db.get_provider_setting(provider.lower())
        if not setting["enabled"]:
            raise RuntimeError(f"Provider disabled: {provider}")
        if setting["provider"] in self._overrides:
            return self._overrides[setting["provider"]], setting
        api_key_override = self.db.get_provider_credential(setting["provider"])
        provider_settings = ProviderSettings(
            setting["provider"],
            setting["endpoint"],
            setting["model"],
            setting["api_key_env"],
            self.config.environment,
            api_key_override,
        )
        return provider_from_settings(provider_settings), setting

    def _sanitized_setting(self, setting: dict[str, Any]) -> dict[str, Any]:
        source = self._credential_source(setting)
        return {
            "provider": setting["provider"],
            "endpoint": setting["endpoint"],
            "model": setting["model"],
            "api_key_env": setting["api_key_env"],
            "enabled": setting["enabled"],
            "updated_at": setting["updated_at"],
            "requires_api_key": setting["api_key_env"] is not None,
            "has_api_key": source in {"local_override", "environment"},
            "credential_source": source,
        }

    def _credential_source(self, setting: dict[str, Any]) -> str:
        if self.db.get_provider_credential(setting["provider"]):
            return "local_override"
        if setting["api_key_env"] is None:
            return "not_required"
        if self.config.environment.get(setting["api_key_env"]):
            return "environment"
        return "missing"


class AnalysisService:
    def __init__(self, db: Database, config: AppConfig, privacy: PrivacyService, providers: ProviderService):
        self.db = db
        self.config = config
        self.privacy = privacy
        self.providers = providers

    def run(
        self,
        case_id: str,
        provider_name: str | None,
        model: str | None = None,
        token: CancellationToken | None = None,
    ) -> dict[str, Any]:
        diagnostics = compute_diagnostics(self.db, case_id)
        job = self.db.create_analysis_job(case_id, provider_name, model)
        if not provider_name:
            return self.db.update_analysis_job(
                case_id,
                job["id"],
                "failed",
                "No LLM provider configured; deterministic diagnostics are available.",
                {"diagnostics": diagnostics, "findings": []},
                [],
            )
        try:
            provider, setting = self.providers.get(provider_name)
            selected_model = model or setting["model"]
            self.privacy.ensure_allowed(case_id, provider_name)
            self.db.update_analysis_job(case_id, job["id"], "running", "Running provider analysis")
            chunks = retrieve_evidence(self.db, case_id, "error failed warning critical service", limit=6)
            evidence_ids = _evidence_ids_from_chunks(chunks)
            prompt, redaction_status = self._analysis_prompt(provider_name, diagnostics, chunks)
            request = ProviderRequest(
                provider=provider_name,
                model=selected_model,
                messages=[
                    {"role": "system", "content": "You analyze customer diagnostics. Cite evidence IDs when making factual claims."},
                    {"role": "user", "content": prompt},
                ],
                timeout_seconds=self.config.provider_timeout_seconds,
                max_retries=self.config.provider_max_retries,
            )
            response = provider.complete(request, token=token)
            result = self._result_from_response(response.text, evidence_ids, diagnostics)
            self.db.add_provider_audit(
                case_id,
                provider_name,
                selected_model,
                self.config.redaction_policy.version,
                evidence_ids,
                "success",
            )
            return self.db.update_analysis_job(
                case_id,
                job["id"],
                "completed",
                f"Completed with {provider_name}",
                {**result, "redaction_status": redaction_status},
                evidence_ids,
            )
        except Exception as exc:
            self.db.add_provider_audit(
                case_id,
                provider_name or "unknown",
                model,
                self.config.redaction_policy.version,
                [],
                "failed",
                str(exc),
            )
            status = "cancelled" if "cancelled" in str(exc).lower() else "failed"
            return self.db.update_analysis_job(case_id, job["id"], status, str(exc), None, [])

    def _analysis_prompt(self, provider: str, diagnostics: dict[str, Any], chunks: list[dict[str, Any]]) -> tuple[str, str]:
        snippet_text = "\n\n".join(_chunk_prompt(chunk) for chunk in chunks)
        prompt = (
            "Deterministic diagnostics:\n"
            f"{diagnostics}\n\n"
            "Retrieved evidence snippets:\n"
            f"{snippet_text}\n\n"
            "Return likely issue areas, affected services, notable windows, repeated errors, and follow-up questions."
        )
        return self.privacy.redact_for_provider(prompt, provider)

    def _result_from_response(self, text: str, evidence_ids: list[str], diagnostics: dict[str, Any]) -> dict[str, Any]:
        finding = {
            "text": text,
            "evidence_ids": evidence_ids,
            "status": "cited" if evidence_ids else "insufficiently_evidenced",
        }
        return {"summary": text, "findings": [finding], "diagnostics": diagnostics}


class ChatService:
    def __init__(self, db: Database, config: AppConfig, privacy: PrivacyService, providers: ProviderService):
        self.db = db
        self.config = config
        self.privacy = privacy
        self.providers = providers

    def ask(
        self,
        case_id: str,
        question: str,
        provider_name: str | None = None,
        model: str | None = None,
    ) -> dict[str, Any]:
        if not question.strip():
            raise ValueError("Question is required")
        self.db.add_chat_turn(case_id, "user", question)
        chunks = retrieve_evidence(self.db, case_id, question, limit=6)
        evidence_ids = _evidence_ids_from_chunks(chunks)
        if not chunks:
            answer = "The available evidence is insufficient to answer that question. Additional diagnostic artifacts may help."
            assistant = self.db.add_chat_turn(case_id, "assistant", answer, cited_evidence_ids=[])
            return {"answer": assistant, "citations": []}
        if not provider_name:
            answer = self._deterministic_answer(question, chunks)
            assistant = self.db.add_chat_turn(case_id, "assistant", answer, cited_evidence_ids=evidence_ids)
            return {"answer": assistant, "citations": evidence_ids}
        provider, setting = self.providers.get(provider_name)
        selected_model = model or setting["model"]
        self.privacy.ensure_allowed(case_id, provider_name)
        prompt, redaction_status = self._chat_prompt(provider_name, question, chunks)
        request = ProviderRequest(
            provider=provider_name,
            model=selected_model,
            messages=[
                {"role": "system", "content": "Answer only from retrieved diagnostic evidence. Cite evidence IDs."},
                {"role": "user", "content": prompt},
            ],
            timeout_seconds=self.config.provider_timeout_seconds,
            max_retries=self.config.provider_max_retries,
        )
        try:
            response = provider.complete(request)
            self.db.add_provider_audit(
                case_id,
                provider_name,
                selected_model,
                self.config.redaction_policy.version,
                evidence_ids,
                "success",
            )
            assistant = self.db.add_chat_turn(
                case_id,
                "assistant",
                response.text,
                provider_name,
                selected_model,
                evidence_ids,
                redaction_status,
            )
            return {"answer": assistant, "citations": evidence_ids}
        except Exception as exc:
            self.db.add_provider_audit(
                case_id,
                provider_name,
                selected_model,
                self.config.redaction_policy.version,
                evidence_ids,
                "failed",
                str(exc),
            )
            raise

    def _chat_prompt(self, provider: str, question: str, chunks: list[dict[str, Any]]) -> tuple[str, str]:
        prompt = f"Question: {question}\n\nRetrieved evidence:\n" + "\n\n".join(_chunk_prompt(chunk) for chunk in chunks)
        return self.privacy.redact_for_provider(prompt, provider)

    def _deterministic_answer(self, question: str, chunks: list[dict[str, Any]]) -> str:
        lines = [f"- {chunk['text'].splitlines()[0]} [evidence: {', '.join(chunk['evidence_ids'])}]" for chunk in chunks[:5]]
        if "top" in question.lower() or "error" in question.lower():
            return "Top matching evidence:\n" + "\n".join(lines)
        return "Relevant evidence:\n" + "\n".join(lines)

    def support_summary(self, case_id: str) -> dict[str, Any]:
        diagnostics = self.db.get_diagnostics(case_id) or {"summary": compute_diagnostics(self.db, case_id)}
        jobs = self.db.latest_analysis_jobs(case_id, limit=1)
        cited = jobs[0]["evidence_ids"] if jobs else diagnostics["summary"].get("top_error_evidence_ids", [])
        text = (
            "Issue summary\n"
            f"Evidence records: {diagnostics['summary'].get('evidence_count', 0)}\n"
            f"Severity counts: {diagnostics['summary'].get('severity_counts', {})}\n"
            f"Open questions: review additional audit or network artifacts if the cited logs do not explain the failure."
        )
        return {"summary": text, "citations": cited}


def resolve_citation(db: Database, case_id: str, evidence_id: str) -> dict[str, Any]:
    evidence = db.get_evidence(case_id, evidence_id)
    artifact = db.get_artifact(case_id, evidence["artifact_id"])
    return {
        "evidence": evidence,
        "artifact_name": artifact["name"],
        "timestamp": evidence["timestamp"],
        "source": evidence["source"],
        "raw_pointer": evidence["raw_pointer"],
    }


def _chunk_prompt(chunk: dict[str, Any]) -> str:
    return f"Evidence IDs: {', '.join(chunk['evidence_ids'])}\n{chunk['text']}"


def _evidence_ids_from_chunks(chunks: list[dict[str, Any]]) -> list[str]:
    ids: list[str] = []
    for chunk in chunks:
        for evidence_id in chunk["evidence_ids"]:
            if evidence_id not in ids:
                ids.append(evidence_id)
    return ids
