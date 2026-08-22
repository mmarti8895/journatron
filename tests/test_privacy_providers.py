from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from journatron.app import JournatronApp
from journatron.config import AppConfig
from journatron.models import CancellationToken, ProviderRequest
from journatron.privacy import PrivacyService, Redactor
from journatron.providers import (
    ClaudeProvider,
    OllamaProvider,
    OpenAIProvider,
    ProviderSettings,
    StaticProvider,
    UrllibHTTPClient,
    provider_from_settings,
)
from tests.helpers import JOURNAL_TEXT, TempApp


class FakeHTTP:
    def __init__(self, response: dict[str, object] | None = None, fail_times: int = 0):
        self.response = response or {}
        self.fail_times = fail_times
        self.calls: list[dict[str, object]] = []

    def post_json(self, url: str, headers: dict[str, str], payload: dict[str, object], timeout: float) -> dict[str, object]:
        self.calls.append({"url": url, "headers": headers, "payload": payload, "timeout": timeout})
        if self.fail_times:
            self.fail_times -= 1
            raise RuntimeError("temporary")
        return self.response


class PrivacyProviderTests(unittest.TestCase):
    def test_redactor_replaces_sensitive_values_stably(self) -> None:
        redactor = Redactor()
        text = "Bearer abc.def user=alice alice@example.com https://db.internal 10.0.0.5 host.example"
        result = redactor.redact(text)
        self.assertIn("[REDACTED_SECRET_1]", result.text)
        self.assertIn("[REDACTED_EMAIL_1]", result.text)
        self.assertIn("[REDACTED_URL_1]", result.text)
        self.assertIn("[REDACTED_IP_1]", result.text)
        self.assertIn("[REDACTED_USER_1]", result.text)
        self.assertIn("[REDACTED_HOST_1]", redactor.redact("host.example").text)
        self.assertEqual(redactor.redact("user=alice").text, "user=[REDACTED_USER_1]")

    def test_privacy_consent_gate(self) -> None:
        with TempApp() as app:
            case = app.cases.create_case("Case")
            self.assertTrue(app.privacy.disclosure("openai")["remote"])
            self.assertFalse(app.privacy.disclosure("ollama")["remote"])
            with self.assertRaises(PermissionError):
                app.privacy.ensure_allowed(case["id"], "openai")
            app.db.grant_remote_consent(case["id"], "openai", True)
            app.privacy.ensure_allowed(case["id"], "openai")
            app.privacy.ensure_allowed(case["id"], "ollama")
            redacted, status = app.privacy.redact_for_provider("user=alice", "openai")
            self.assertEqual(status, "redacted")
            self.assertIn("REDACTED", redacted)
            local, status = app.privacy.redact_for_provider("user=alice", "ollama")
            self.assertEqual((local, status), ("user=alice", "not_required"))

    def test_provider_parsing_successes(self) -> None:
        request = ProviderRequest("openai", "model", [{"role": "user", "content": "hi"}], 5, 0)
        os.environ["OPENAI_API_KEY"] = "key"
        os.environ["ANTHROPIC_API_KEY"] = "key"
        try:
            openai = OpenAIProvider(
                ProviderSettings("openai", "https://example.test", "model", "OPENAI_API_KEY"),
                FakeHTTP({"choices": [{"message": {"content": "openai ok"}}]}),
            )
            self.assertEqual(openai.complete(request).text, "openai ok")
            claude = ClaudeProvider(
                ProviderSettings("claude", "https://example.test", "model", "ANTHROPIC_API_KEY"),
                FakeHTTP({"content": [{"text": "claude ok"}]}),
            )
            self.assertEqual(claude.complete(request).text, "claude ok")
            ollama = OllamaProvider(
                ProviderSettings("ollama", "http://127.0.0.1", "model", None),
                FakeHTTP({"message": {"content": "ollama ok"}}),
            )
            self.assertEqual(ollama.complete(request).text, "ollama ok")
        finally:
            os.environ.pop("OPENAI_API_KEY", None)
            os.environ.pop("ANTHROPIC_API_KEY", None)

    def test_provider_api_keys_resolve_from_effective_environment(self) -> None:
        request = ProviderRequest("openai", "model", [{"role": "user", "content": "hi"}], 5, 0)
        openai_http = FakeHTTP({"choices": [{"message": {"content": "openai ok"}}]})
        claude_http = FakeHTTP({"content": [{"text": "claude ok"}]})

        openai = OpenAIProvider(
            ProviderSettings(
                "openai",
                "https://example.test",
                "model",
                "OPENAI_API_KEY",
                environment={"OPENAI_API_KEY": "dotenv-openai"},
            ),
            openai_http,
        )
        claude = ClaudeProvider(
            ProviderSettings(
                "claude",
                "https://example.test",
                "model",
                "ANTHROPIC_API_KEY",
                environment={"ANTHROPIC_API_KEY": "dotenv-claude"},
            ),
            claude_http,
        )

        self.assertEqual(openai.complete(request).text, "openai ok")
        self.assertEqual(claude.complete(request).text, "claude ok")
        self.assertEqual(openai_http.calls[0]["headers"]["Authorization"], "Bearer dotenv-openai")
        self.assertEqual(claude_http.calls[0]["headers"]["x-api-key"], "dotenv-claude")
        self.assertIsNone(ProviderSettings("ollama", "http://127.0.0.1", "model", None).api_key())

    def test_provider_settings_sources_resolution_and_local_override(self) -> None:
        with TemporaryDirectory() as tmp:
            app = JournatronApp(
                AppConfig.from_env(
                    {
                        "JOURNATRON_DATA_DIR": str(Path(tmp) / "data"),
                        "OPENAI_API_KEY": "env-openai-secret",
                    }
                )
            )
            settings = {item["provider"]: item for item in app.providers.list_settings()}
            self.assertEqual(settings["openai"]["credential_source"], "environment")
            self.assertTrue(settings["openai"]["has_api_key"])
            self.assertEqual(settings["claude"]["credential_source"], "missing")
            self.assertFalse(settings["claude"]["has_api_key"])
            self.assertEqual(settings["ollama"]["credential_source"], "not_required")
            self.assertFalse(settings["ollama"]["requires_api_key"])

            local_secret = "local-openai-secret"
            updated = app.providers.update_settings(
                "openai",
                endpoint="https://api.openai.test/v1/chat/completions",
                model="gpt-local",
                enabled=True,
                api_key=local_secret,
            )
            provider, setting = app.providers.get("openai")
            self.assertEqual(updated["credential_source"], "local_override")
            self.assertEqual(setting["model"], "gpt-local")
            self.assertEqual(provider.settings.api_key(), local_secret)
            self.assertNotIn(local_secret, json.dumps(updated, sort_keys=True))

    def test_provider_settings_blank_key_preserves_and_clear_removes_override(self) -> None:
        with TemporaryDirectory() as tmp:
            app = JournatronApp(
                AppConfig.from_env(
                    {
                        "JOURNATRON_DATA_DIR": str(Path(tmp) / "data"),
                        "OPENAI_API_KEY": "env-openai-secret",
                    }
                )
            )
            app.providers.update_settings("openai", api_key="local-openai-secret")
            app.providers.update_settings("openai", model="gpt-blank-update", api_key="")
            provider, setting = app.providers.get("openai")
            self.assertEqual(setting["model"], "gpt-blank-update")
            self.assertEqual(provider.settings.api_key(), "local-openai-secret")

            cleared = app.providers.clear_api_key("openai")
            provider, _ = app.providers.get("openai")
            self.assertEqual(cleared["credential_source"], "environment")
            self.assertEqual(provider.settings.api_key(), "env-openai-secret")

            app.providers.update_settings("openai", api_key="replacement-local-secret")
            cleared_by_update = app.providers.update_settings("openai", clear_api_key=True)
            provider, _ = app.providers.get("openai")
            self.assertEqual(cleared_by_update["credential_source"], "environment")
            self.assertEqual(provider.settings.api_key(), "env-openai-secret")

            with self.assertRaises(ValueError):
                app.providers.update_settings("openai", endpoint="")
            with self.assertRaises(ValueError):
                app.providers.update_settings("openai", model=" ")

    def test_saved_provider_key_is_omitted_from_serialized_surfaces(self) -> None:
        with TempApp() as app:
            secret = "local-openai-secret"
            app.providers.update_settings("openai", api_key=secret)
            case = app.cases.create_case("Case")
            app.artifacts.upload(case["id"], "journal.log", JOURNAL_TEXT.encode())
            app.db.grant_remote_consent(case["id"], "openai", True)
            app.providers._overrides["openai"] = StaticProvider("openai", "remote response")
            job = app.analysis.run(case["id"], "openai")
            chat = app.chat.ask(case["id"], "database errors", "openai")

            serialized = json.dumps(
                {
                    "providers": app.providers.list_settings(),
                    "provider_settings": app.db.list_provider_settings(),
                    "audit": app.db.list_provider_audit(case["id"]),
                    "job": job,
                    "chat": chat,
                    "turns": app.db.list_chat_turns(case["id"]),
                },
                sort_keys=True,
            )
            self.assertIn("local_override", serialized)
            self.assertNotIn(secret, serialized)

    def test_app_provider_state_and_audit_do_not_expose_dotenv_secret(self) -> None:
        with TemporaryDirectory() as tmp:
            dotenv = Path(tmp) / ".env"
            secret = "dotenv-openai-secret"
            dotenv.write_text(
                f"JOURNATRON_DATA_DIR={Path(tmp) / 'data'}\nOPENAI_API_KEY={secret}\n",
                encoding="utf-8",
            )
            app = JournatronApp(AppConfig.from_env({}, dotenv_path=dotenv))
            case = app.cases.create_case("Case")
            app.artifacts.upload(case["id"], "journal.log", JOURNAL_TEXT.encode())
            app.db.grant_remote_consent(case["id"], "openai", True)
            app.providers._overrides["openai"] = StaticProvider("openai", "remote analysis")
            job = app.analysis.run(case["id"], "openai")

            provider_settings = json.dumps(app.db.list_provider_settings(), sort_keys=True)
            sanitized_settings = json.dumps(app.providers.list_settings(), sort_keys=True)
            audit_records = json.dumps(app.db.list_provider_audit(case["id"]), sort_keys=True)
            job_payload = json.dumps(job, sort_keys=True)
            self.assertIn("OPENAI_API_KEY", provider_settings)
            self.assertNotIn(secret, provider_settings)
            self.assertNotIn(secret, sanitized_settings)
            self.assertNotIn(secret, audit_records)
            self.assertNotIn(secret, job_payload)

    def test_provider_errors_retry_cancel_and_factory(self) -> None:
        request = ProviderRequest("openai", "model", [{"role": "user", "content": "hi"}], 5, 1)
        with self.assertRaises(RuntimeError):
            OpenAIProvider(ProviderSettings("openai", "x", "model", "OPENAI_API_KEY"), FakeHTTP()).complete(request)
        os.environ["OPENAI_API_KEY"] = "key"
        try:
            provider = OpenAIProvider(
                ProviderSettings("openai", "x", "model", "OPENAI_API_KEY"),
                FakeHTTP({"choices": [{"message": {"content": "ok"}}]}, fail_times=1),
            )
            self.assertEqual(provider.complete(request).text, "ok")
            with self.assertRaises(RuntimeError):
                OpenAIProvider(
                    ProviderSettings("openai", "x", "model", "OPENAI_API_KEY"),
                    FakeHTTP({"choices": [{"message": {"content": "ok"}}]}, fail_times=2),
                ).complete(request)
            cancelled = CancellationToken(True)
            with self.assertRaises(RuntimeError):
                provider.complete(request, cancelled)
            with self.assertRaises(RuntimeError):
                OpenAIProvider(
                    ProviderSettings("openai", "x", "model", "OPENAI_API_KEY"),
                    FakeHTTP({"choices": []}),
                ).complete(request)
            with self.assertRaises(RuntimeError):
                OpenAIProvider(
                    ProviderSettings("openai", "x", "model", "OPENAI_API_KEY"),
                    FakeHTTP({"choices": [{"message": {"content": 123}}]}),
                ).complete(request)
            self.assertEqual(provider_from_settings(ProviderSettings("ollama", "x", "m", None)).name, "ollama")
            self.assertEqual(provider_from_settings(ProviderSettings("openai", "x", "m", "OPENAI_API_KEY")).name, "openai")
            self.assertEqual(provider_from_settings(ProviderSettings("claude", "x", "m", "ANTHROPIC_API_KEY")).name, "claude")
            with self.assertRaises(KeyError):
                provider_from_settings(ProviderSettings("unknown", "x", "m", None))
        finally:
            os.environ.pop("OPENAI_API_KEY", None)

    def test_claude_ollama_and_urllib_errors(self) -> None:
        request = ProviderRequest("claude", "model", [{"role": "user", "content": "hi"}], 5, 0)
        with self.assertRaises(RuntimeError):
            ClaudeProvider(ProviderSettings("claude", "x", "m", "ANTHROPIC_API_KEY"), FakeHTTP()).complete(request)
        os.environ["ANTHROPIC_API_KEY"] = "key"
        try:
            with self.assertRaises(RuntimeError):
                ClaudeProvider(
                    ProviderSettings("claude", "x", "m", "ANTHROPIC_API_KEY"),
                    FakeHTTP({"content": []}),
                ).complete(request)
            with self.assertRaises(RuntimeError):
                ClaudeProvider(
                    ProviderSettings("claude", "x", "m", "ANTHROPIC_API_KEY"),
                    FakeHTTP({"content": [{"text": 123}]}),
                ).complete(request)
            with self.assertRaises(RuntimeError):
                OllamaProvider(ProviderSettings("ollama", "x", "m", None), FakeHTTP({"message": {}})).complete(
                    ProviderRequest("ollama", "m", [], 1, 0)
                )
        finally:
            os.environ.pop("ANTHROPIC_API_KEY", None)

        class Response:
            def __enter__(self):
                return self

            def __exit__(self, exc_type, exc, tb):
                return None

            def read(self):
                return b'{"ok": true}'

        original = urllib.request.urlopen
        try:
            urllib.request.urlopen = lambda request, timeout: Response()
            self.assertEqual(UrllibHTTPClient().post_json("http://x", {}, {"a": 1}, 1), {"ok": True})
            urllib.request.urlopen = lambda request, timeout: (_ for _ in ()).throw(urllib.error.URLError("nope"))
            with self.assertRaises(RuntimeError):
                UrllibHTTPClient().post_json("http://x", {}, {}, 1)
        finally:
            urllib.request.urlopen = original

    def test_static_provider_records_requests(self) -> None:
        provider = StaticProvider("ollama", "text")
        request = ProviderRequest("ollama", "m", [], 1, 0)
        self.assertEqual(provider.complete(request).text, "text")
        self.assertEqual(provider.requests, [request])


if __name__ == "__main__":
    unittest.main()
