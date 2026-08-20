from __future__ import annotations

import unittest

from journatron.models import CancellationToken
from journatron.providers import StaticProvider
from journatron.services import resolve_citation
from tests.helpers import JOURNAL_TEXT, TempApp


class ServiceTests(unittest.TestCase):
    def test_case_validation_and_provider_disabled(self) -> None:
        with TempApp() as app:
            with self.assertRaises(ValueError):
                app.cases.create_case("")
            provider, setting = app.providers.get("ollama")
            self.assertEqual(provider.name, "ollama")
            self.assertEqual(setting["provider"], "ollama")
            app.db.upsert_provider_setting("ollama", "http://local", "llama", None, enabled=False)
            with self.assertRaises(RuntimeError):
                app.providers.get("ollama")

    def test_analysis_without_provider_and_with_static_provider(self) -> None:
        with TempApp() as app:
            case = app.cases.create_case("Case")
            app.artifacts.upload(case["id"], "journal.log", JOURNAL_TEXT.encode())
            failed = app.analysis.run(case["id"], None)
            self.assertEqual(failed["status"], "failed")
            app.providers._overrides["ollama"] = StaticProvider("ollama", "LLM says app failed")
            completed = app.analysis.run(case["id"], "ollama")
            self.assertEqual(completed["status"], "completed")
            self.assertEqual(completed["result"]["findings"][0]["status"], "cited")
            self.assertEqual(app.db.list_provider_audit(case["id"])[0]["status"], "success")

    def test_analysis_remote_consent_failure_and_cancel(self) -> None:
        with TempApp() as app:
            case = app.cases.create_case("Case")
            app.artifacts.upload(case["id"], "journal.log", JOURNAL_TEXT.encode())
            app.providers._overrides["openai"] = StaticProvider("openai", "remote")
            failed = app.analysis.run(case["id"], "openai")
            self.assertEqual(failed["status"], "failed")
            self.assertIn("consent", failed["status_message"].lower())
            app.db.grant_remote_consent(case["id"], "openai", True)
            cancelled = app.analysis.run(case["id"], "openai", token=CancellationToken(True))
            self.assertEqual(cancelled["status"], "cancelled")

    def test_remote_analysis_payload_is_redacted(self) -> None:
        with TempApp() as app:
            case = app.cases.create_case("Case")
            app.artifacts.upload(case["id"], "journal.log", JOURNAL_TEXT.encode())
            provider = StaticProvider("openai", "remote")
            app.providers._overrides["openai"] = provider
            app.db.grant_remote_consent(case["id"], "openai", True)
            completed = app.analysis.run(case["id"], "openai")
            self.assertEqual(completed["result"]["redaction_status"], "redacted")
            prompt = provider.requests[-1].messages[-1]["content"]
            self.assertIn("[REDACTED_URL_1]", prompt)
            self.assertNotIn("https://db.internal", prompt)

    def test_chat_deterministic_provider_and_insufficient_evidence(self) -> None:
        with TempApp() as app:
            empty_case = app.cases.create_case("Empty")
            empty = app.chat.ask(empty_case["id"], "what happened?")
            self.assertIn("insufficient", empty["answer"]["content"])
            case = app.cases.create_case("Case")
            app.artifacts.upload(case["id"], "journal.log", JOURNAL_TEXT.encode())
            deterministic = app.chat.ask(case["id"], "top errors")
            self.assertTrue(deterministic["citations"])
            app.providers._overrides["ollama"] = StaticProvider("ollama", "Grounded response")
            provider_answer = app.chat.ask(case["id"], "what failed?", "ollama")
            self.assertEqual(provider_answer["answer"]["content"], "Grounded response")
            self.assertEqual(app.db.list_provider_audit(case["id"])[0]["status"], "success")
            with self.assertRaises(ValueError):
                app.chat.ask(case["id"], "")

    def test_chat_remote_failure_summary_and_citation_resolution(self) -> None:
        with TempApp() as app:
            case = app.cases.create_case("Case")
            app.artifacts.upload(case["id"], "journal.log", JOURNAL_TEXT.encode())
            app.providers._overrides["openai"] = StaticProvider("openai", "remote")
            with self.assertRaises(PermissionError):
                app.chat.ask(case["id"], "what failed?", "openai")
            app.db.grant_remote_consent(case["id"], "openai", True)
            app.providers._overrides["openai"] = StaticProvider("openai", "remote")
            app.providers._overrides["openai"].complete = lambda request, token=None: (_ for _ in ()).throw(RuntimeError("boom"))
            with self.assertRaises(RuntimeError):
                app.chat.ask(case["id"], "what failed?", "openai")
            evidence_id = app.db.list_evidence(case["id"])[0]["id"]
            citation = resolve_citation(app.db, case["id"], evidence_id)
            self.assertEqual(citation["evidence"]["id"], evidence_id)
            summary = app.chat.support_summary(case["id"])
            self.assertIn("Issue summary", summary["summary"])
            other_answer = app.chat.ask(case["id"], "show related messages")
            self.assertIn("Relevant evidence", other_answer["answer"]["content"])


if __name__ == "__main__":
    unittest.main()
