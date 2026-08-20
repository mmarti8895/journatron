from __future__ import annotations

import unittest

from journatron.diagnostics import compute_diagnostics, fingerprint_message, retrieve_evidence
from journatron.ingestion import AdapterRegistry, SystemdJournalAdapter, build_chunks, default_registry
from journatron.models import make_id
from tests.helpers import JOURNAL_JSON, JOURNAL_TEXT, TempApp


class IngestionDiagnosticsTests(unittest.TestCase):
    def test_systemd_text_detection_parse_and_chunks(self) -> None:
        adapter = SystemdJournalAdapter()
        detection = adapter.detect("journal.log", JOURNAL_TEXT.encode())
        self.assertTrue(detection.supported)
        evidence, warnings = adapter.parse("case_1", "artifact_1", JOURNAL_TEXT.encode())
        self.assertEqual(len(evidence), 3)
        self.assertEqual(warnings, [])
        self.assertIn("Traceback line one", evidence[1].display_text)
        self.assertEqual(evidence[1].raw_pointer["line_end"], 3)
        chunks = build_chunks(evidence, size=2)
        self.assertEqual(len(chunks), 2)
        self.assertEqual(chunks[0].evidence_ids, [evidence[0].id, evidence[1].id])

    def test_systemd_json_detection_partial_and_invalid_records(self) -> None:
        adapter = SystemdJournalAdapter()
        content = (JOURNAL_JSON + "{bad json\n").encode()
        detection = adapter.detect("journal.json", content)
        self.assertEqual(detection.artifact_type, "systemd-journal-json")
        evidence, warnings = adapter.parse("case_1", "artifact_1", content)
        self.assertEqual(len(evidence), 2)
        self.assertEqual(evidence[0].severity, "error")
        self.assertEqual(evidence[0].source, "app.service")
        self.assertEqual({warning.code for warning in warnings}, {"partial-json-record", "invalid-json"})

    def test_registry_unsupported_and_ingestion_service(self) -> None:
        with TempApp() as app:
            case = app.cases.create_case("Case")
            unsupported = app.artifacts.upload(case["id"], "notes.txt", b"not a journal")
            self.assertEqual(unsupported["artifact"]["ingestion_status"], "unsupported")
            uploaded = app.artifacts.upload(case["id"], "journal.log", JOURNAL_TEXT.encode())
            self.assertEqual(uploaded["artifact"]["ingestion_status"], "ingested")
            self.assertGreater(uploaded["diagnostics"]["evidence_count"], 0)
            chunks = retrieve_evidence(app.db, case["id"], "failed connect")
            self.assertTrue(chunks)
            other = app.cases.create_case("Other")
            self.assertEqual(retrieve_evidence(app.db, other["id"], "failed connect"), [])

    def test_registry_uses_best_detection_and_fingerprint(self) -> None:
        registry = default_registry()
        detection, adapter = registry.detect("journal.log", JOURNAL_TEXT.encode())
        self.assertTrue(detection.supported)
        self.assertEqual(adapter.name, "systemd-journal")
        invalid_json, _ = registry.detect("journal.json", b"{not-json}\n")
        self.assertFalse(invalid_json.supported)
        journalish, _ = registry.detect("my-journal.log", b"MESSAGE=hello _SYSTEMD_UNIT=app.service")
        self.assertTrue(journalish.supported)
        empty = AdapterRegistry([]).detect("x", b"")
        self.assertFalse(empty[0].supported)
        self.assertEqual(fingerprint_message("Failed 123 at 0xabc"), "failed <num> at <hex>")

    def test_compute_diagnostics_and_timeline(self) -> None:
        with TempApp() as app:
            case = app.cases.create_case("Case")
            repeated = (
                "Aug 19 12:00:05 host-a app[202]: Failed to connect to database 1\n"
                "Aug 19 12:00:07 host-a app[202]: Failed to connect to database 2\n"
            )
            app.artifacts.upload(case["id"], "journal.log", repeated.encode())
            summary = compute_diagnostics(app.db, case["id"])
            self.assertEqual(summary["artifact_count"], 1)
            self.assertEqual(summary["severity_counts"]["error"], 2)
            self.assertTrue(summary["repeated_messages"])
            timeline = app.db.timeline(case["id"], around=summary["first_timestamp"])
            self.assertTrue(timeline)
            evidence_id = timeline[0]["id"]
            self.assertEqual(app.db.get_evidence(case["id"], evidence_id)["id"], evidence_id)

    def test_parser_edge_cases_and_ingestion_error(self) -> None:
        adapter = SystemdJournalAdapter()
        edge_text = (
            "not parseable\n"
            "Aug 19 12:00:01 host-a app[1]: fatal panic\n"
            "Aug 19 12:00:02 host-a app[1]: degraded warning\n"
            "Aug 19 12:00:03 host-a app[1]: ordinary message\n"
            "Foo 19 12:00:04 host-a app[1]: bad month\n"
        )
        evidence, warnings = adapter.parse("case", "artifact", edge_text.encode())
        self.assertEqual(len(warnings), 1)
        self.assertEqual([item.severity for item in evidence], ["critical", "warning", None, None])
        self.assertIsNone(evidence[-1].timestamp)
        json_evidence, _ = adapter.parse(
            "case",
            "artifact",
            b'{"__REALTIME_TIMESTAMP":"not-int","MESSAGE":"bad timestamp"}\n\n',
        )
        self.assertIsNone(json_evidence[0].timestamp)
        self.assertEqual(build_chunks([], size=2), [])

        class ExplodingAdapter:
            name = "explode"

            def detect(self, filename: str, content: bytes):
                return type(
                    "Detection",
                    (),
                    {
                        "supported": True,
                        "adapter": "explode",
                        "artifact_type": "explode",
                        "confidence": 1.0,
                        "reason": "boom",
                    },
                )()

            def parse(self, case_id: str, artifact_id: str, content: bytes):
                raise RuntimeError("parse exploded")

        with TempApp() as app:
            app.ingestion.registry = AdapterRegistry([ExplodingAdapter()])
            case = app.cases.create_case("Case")
            result = app.artifacts.upload(case["id"], "explode.log", b"x")
            self.assertEqual(result["artifact"]["ingestion_status"], "error")


if __name__ == "__main__":
    unittest.main()
