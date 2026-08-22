from __future__ import annotations

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from journatron.config import AppConfig, DotenvParseError, RedactionPolicy, default_dotenv_path, load_dotenv_values
from journatron.db import Database
from journatron.models import CancellationToken, Evidence, EvidenceChunk, ParserWarning
from journatron.storage import ArtifactStorage, sanitize_filename


class ConfigStorageDatabaseTests(unittest.TestCase):
    def test_config_from_env_and_dirs(self) -> None:
        with TemporaryDirectory() as tmp:
            config = AppConfig.from_env(
                {
                    "JOURNATRON_DATA_DIR": tmp,
                    "JOURNATRON_PORT": "9000",
                    "JOURNATRON_UPLOAD_LIMIT_BYTES": "1024",
                    "JOURNATRON_PROVIDER_TIMEOUT_SECONDS": "7",
                    "JOURNATRON_PROVIDER_MAX_RETRIES": "2",
                    "JOURNATRON_OPENAI_MODEL": "o-test",
                    "JOURNATRON_CLAUDE_MODEL": "c-test",
                    "JOURNATRON_OLLAMA_MODEL": "llama-test",
                }
            )
            self.assertEqual(config.port, 9000)
            self.assertEqual(config.upload_limit_bytes, 1024)
            self.assertEqual(config.provider_timeout_seconds, 7)
            self.assertEqual(config.provider_max_retries, 2)
            self.assertEqual(config.providers.openai_model, "o-test")
            self.assertEqual(config.redaction_policy.to_dict()["version"], RedactionPolicy().version)
            config.ensure_dirs()
            self.assertTrue(config.database_path.parent.exists())
            self.assertTrue(config.cases_dir.exists())

    def test_config_rejects_bad_integer(self) -> None:
        with self.assertRaises(ValueError):
            AppConfig.from_env({"JOURNATRON_PORT": "nope"})

    def test_dotenv_supported_syntax_and_config_values(self) -> None:
        with TemporaryDirectory() as tmp:
            dotenv = Path(tmp) / ".env"
            data_dir = Path(tmp) / "data"
            dotenv.write_text(
                "\n"
                "# comment\n"
                "export OPENAI_API_KEY=plain-openai\n"
                "ANTHROPIC_API_KEY='single quoted claude'\n"
                'JOURNATRON_PORT="9911"\n'
                f"JOURNATRON_DATA_DIR={data_dir}\n"
                "JOURNATRON_OPENAI_MODEL=gpt-dotenv\n",
                encoding="utf-8",
            )

            values = load_dotenv_values(dotenv)

            self.assertEqual(values["OPENAI_API_KEY"], "plain-openai")
            self.assertEqual(values["ANTHROPIC_API_KEY"], "single quoted claude")
            self.assertEqual(values["JOURNATRON_PORT"], "9911")
            config = AppConfig.from_env({}, dotenv_path=dotenv)
            self.assertEqual(config.port, 9911)
            self.assertEqual(config.data_dir, data_dir)
            self.assertEqual(config.providers.openai_model, "gpt-dotenv")

    def test_dotenv_malformed_line_reports_location_without_secret(self) -> None:
        with TemporaryDirectory() as tmp:
            dotenv = Path(tmp) / ".env"
            dotenv.write_text("OPENAI_API_KEY=secret-from-file\nMALFORMED secret-from-file\n", encoding="utf-8")

            with self.assertRaises(DotenvParseError) as ctx:
                load_dotenv_values(dotenv)

            message = str(ctx.exception)
            self.assertIn(str(dotenv), message)
            self.assertIn(":2", message)
            self.assertNotIn("secret-from-file", message)

    def test_dotenv_rejects_invalid_keys_and_unmatched_quotes(self) -> None:
        with TemporaryDirectory() as tmp:
            invalid_key = Path(tmp) / "invalid-key.env"
            invalid_key.write_text("BAD-KEY=value\n", encoding="utf-8")
            unmatched_quote = Path(tmp) / "unmatched.env"
            unmatched_quote.write_text('OPENAI_API_KEY="secret\n', encoding="utf-8")

            with self.assertRaises(DotenvParseError):
                load_dotenv_values(invalid_key)
            with self.assertRaises(DotenvParseError):
                load_dotenv_values(unmatched_quote)

    def test_dotenv_missing_file_is_optional_and_default_path_is_project_root(self) -> None:
        with TemporaryDirectory() as tmp:
            config = AppConfig.from_env({}, dotenv_path=Path(tmp) / "missing.env")

            self.assertEqual(config.port, 8765)
            self.assertEqual(config.providers.openai_model, "gpt-4.1-mini")
            self.assertEqual(default_dotenv_path().name, ".env")
            self.assertTrue((default_dotenv_path().parent / "journatron").is_dir())

    def test_environment_values_override_dotenv_values(self) -> None:
        with TemporaryDirectory() as tmp:
            dotenv = Path(tmp) / ".env"
            dotenv.write_text(
                "JOURNATRON_PORT=7000\n"
                "JOURNATRON_OPENAI_MODEL=gpt-dotenv\n"
                "OPENAI_API_KEY=dotenv-key\n",
                encoding="utf-8",
            )

            config = AppConfig.from_env(
                {"JOURNATRON_PORT": "8000", "OPENAI_API_KEY": "process-key"},
                dotenv_path=dotenv,
            )

            self.assertEqual(config.port, 8000)
            self.assertEqual(config.providers.openai_model, "gpt-dotenv")
            self.assertEqual(config.environment["OPENAI_API_KEY"], "process-key")

    def test_storage_sanitizes_and_saves_artifact(self) -> None:
        with TemporaryDirectory() as tmp:
            storage = ArtifactStorage(Path(tmp))
            artifact_id, path = storage.save_artifact("case_1", "../bad name.log", b"hello")
            self.assertTrue(artifact_id.startswith("artifact_"))
            self.assertEqual(path.read_bytes(), b"hello")
            self.assertEqual(sanitize_filename("../bad name.log"), "bad_name.log")
            storage.delete_case("case_1")
            self.assertFalse((Path(tmp) / "case_1").exists())

    def test_database_case_artifact_provider_and_chat_lifecycle(self) -> None:
        with TemporaryDirectory() as tmp:
            db = Database(Path(tmp) / "app.sqlite3")
            db.init_schema()
            case = db.create_case("Case A", "cust-1", Path(tmp) / "cases" / "case-a")
            self.assertEqual(db.get_case(case["id"])["name"], "Case A")
            self.assertEqual(len(db.list_cases()), 1)
            updated = db.update_case(case["id"], "Case B", None)
            self.assertEqual(updated["name"], "Case B")
            consent = db.grant_remote_consent(case["id"], "openai", True)
            self.assertEqual(consent["remote_consent_provider"], "openai")
            consent = db.grant_remote_consent(case["id"], None, False)
            self.assertIsNone(consent["remote_consent_provider"])
            setting = db.upsert_provider_setting("ollama", "http://local", "llama", None)
            self.assertTrue(setting["enabled"])
            self.assertEqual(db.list_provider_settings()[0]["provider"], "ollama")
            db.set_provider_credential("ollama", "local-provider-key")
            self.assertEqual(db.get_provider_credential("ollama"), "local-provider-key")
            db.clear_provider_credential("ollama")
            self.assertIsNone(db.get_provider_credential("ollama"))
            artifact = db.create_artifact(case["id"], "journal.log", 3, Path(tmp) / "journal.log", "artifact_known")
            self.assertEqual(artifact["id"], "artifact_known")
            db.update_artifact_status(artifact["id"], "unsupported", None, "unsupported", "unsupported", "no")
            self.assertEqual(db.get_artifact(case["id"], artifact["id"])["ingestion_status"], "unsupported")
            audit = db.add_provider_audit(case["id"], "ollama", "llama", "v1", ["ev1"], "success")
            self.assertEqual(audit["evidence_ids"], ["ev1"])
            self.assertEqual(db.list_provider_audit(case["id"])[0]["status"], "success")
            turn = db.add_chat_turn(case["id"], "assistant", "hello", cited_evidence_ids=["ev1"])
            self.assertEqual(turn["role"], "assistant")
            self.assertEqual(db.list_chat_turns(case["id"])[0]["cited_evidence_ids"], ["ev1"])
            job = db.create_analysis_job(case["id"], "ollama", "llama")
            job = db.update_analysis_job(case["id"], job["id"], "completed", "done", {"ok": True}, ["ev1"])
            self.assertEqual(job["result"], {"ok": True})
            self.assertEqual(db.latest_analysis_jobs(case["id"])[0]["status"], "completed")
            db.delete_case(case["id"])
            with self.assertRaises(KeyError):
                db.get_case(case["id"])

    def test_database_missing_records_and_model_helpers(self) -> None:
        with TemporaryDirectory() as tmp:
            db = Database(Path(tmp) / "app.sqlite3")
            db.init_schema()
            self.assertIsNone(db.get_diagnostics("missing"))
            with self.assertRaises(KeyError):
                db.update_case("missing", "Nope", None)
            with self.assertRaises(KeyError):
                db.delete_case("missing")
            with self.assertRaises(KeyError):
                db.grant_remote_consent("missing", "openai", True)
            with self.assertRaises(KeyError):
                db.get_artifact("missing", "artifact")
            with self.assertRaises(KeyError):
                db.get_evidence("missing", "evidence")
            with self.assertRaises(KeyError):
                db.get_analysis_job("missing", "analysis")
            warning = ParserWarning("code", "message", {"line": 1})
            self.assertEqual(warning.to_dict()["code"], "code")
            evidence = Evidence(
                "ev",
                "case",
                "artifact",
                "log_event",
                None,
                None,
                "source",
                "error",
                "display",
                {"a": 1},
                {"line": 1},
            )
            self.assertEqual(evidence.to_dict()["structured_fields"], {"a": 1})
            chunk = EvidenceChunk("chunk", "case", "artifact", "text", ["ev"], [{"line": 1}])
            self.assertEqual(chunk.to_dict()["evidence_ids"], ["ev"])
            token = CancellationToken()
            token.cancel()
            with self.assertRaises(RuntimeError):
                token.throw_if_cancelled()


if __name__ == "__main__":
    unittest.main()
