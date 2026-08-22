from __future__ import annotations

import http.client
import io
import json
import unittest
from email import message_from_string
from pathlib import Path
from tempfile import TemporaryDirectory

from journatron.app import JournatronApp
from journatron.config import AppConfig
from journatron.web import make_handler
from tests.helpers import JOURNAL_TEXT


class WebServer:
    def __init__(self) -> None:
        self.tmp = TemporaryDirectory()
        self.app = JournatronApp(AppConfig.from_env({"JOURNATRON_DATA_DIR": self.tmp.name}))

    def __enter__(self) -> "WebServer":
        return self

    def __exit__(self, exc_type: object, exc: object, tb: object) -> None:
        self.tmp.cleanup()

    def request(
        self,
        method: str,
        path: str,
        body: bytes | str | None = None,
        headers: dict[str, str] | None = None,
    ) -> tuple[int, dict[str, str], bytes]:
        payload = body.encode("utf-8") if isinstance(body, str) else body
        payload = payload or b""
        header_values = dict(headers or {})
        header_values.setdefault("Content-Length", str(len(payload)))
        raw_headers = "".join(f"{key}: {value}\n" for key, value in header_values.items())
        handler_class = make_handler(self.app)
        handler = object.__new__(handler_class)
        handler.rfile = io.BytesIO(payload)
        handler.wfile = io.BytesIO()
        handler.headers = message_from_string(raw_headers)
        handler.path = path
        handler.command = method
        handler.request_version = "HTTP/1.1"
        handler.requestline = f"{method} {path} HTTP/1.1"
        handler.client_address = ("127.0.0.1", 0)
        getattr(handler, f"do_{method}")()
        raw = handler.wfile.getvalue()
        response = http.client.HTTPResponse(_BytesSocket(raw))
        response.begin()
        data = response.read()
        result_headers = {key: value for key, value in response.getheaders()}
        return response.status, result_headers, data

    def json_request(self, method: str, path: str, payload: dict[str, object] | None = None) -> tuple[int, dict[str, object]]:
        body = json.dumps(payload or {})
        status, _, data = self.request(method, path, body, {"Content-Type": "application/json"})
        return status, json.loads(data.decode("utf-8"))


class WebTests(unittest.TestCase):
    def test_api_case_upload_overview_chat_and_delete(self) -> None:
        with WebServer() as server:
            status, html_headers, body = server.request("GET", "/")
            self.assertEqual(status, 200)
            self.assertIn("text/html", html_headers["Content-Type"])
            self.assertIn("Journatron", body.decode())
            status, created = server.json_request("POST", "/api/cases", {"name": "Case", "customer_ref": "cust"})
            self.assertEqual(status, 201)
            case_id = created["id"]
            status, updated = server.json_request("PUT", f"/api/cases/{case_id}", {"name": "Case 2"})
            self.assertEqual(status, 200)
            self.assertEqual(updated["name"], "Case 2")
            blank_case_status, blank_case = server.json_request("POST", "/api/cases", {})
            self.assertEqual(blank_case_status, 400)
            self.assertIn("error", blank_case)
            multipart = _multipart("file", "journal.log", JOURNAL_TEXT.encode())
            status, _, uploaded = server.request(
                "POST",
                f"/api/cases/{case_id}/artifacts",
                multipart["body"],
                {"Content-Type": multipart["content_type"], "Content-Length": str(len(multipart["body"]))},
            )
            self.assertEqual(status, 201)
            upload_payload = json.loads(uploaded.decode())
            self.assertEqual(upload_payload["artifact"]["ingestion_status"], "ingested")
            status, overview = server.json_request("GET", f"/api/cases/{case_id}/overview")
            self.assertEqual(status, 200)
            self.assertGreater(overview["diagnostics"]["summary"]["evidence_count"], 0)
            status, _, empty_body_analysis = server.request(
                "POST",
                f"/api/cases/{case_id}/analysis",
                b"",
                {"Content-Type": "application/json", "Content-Length": "0"},
            )
            self.assertEqual(status, 200)
            self.assertIn("failed", empty_body_analysis.decode())
            self.assertEqual(server.json_request("GET", "/api/cases")[0], 200)
            self.assertEqual(server.json_request("GET", f"/api/cases/{case_id}")[0], 200)
            self.assertEqual(server.json_request("GET", f"/api/cases/{case_id}/artifacts")[0], 200)
            self.assertEqual(server.json_request("GET", f"/api/cases/{case_id}/timeline?around=x")[0], 200)
            self.assertEqual(server.json_request("GET", f"/api/cases/{case_id}/analysis")[0], 200)
            self.assertEqual(server.json_request("GET", f"/api/cases/{case_id}/chat")[0], 200)
            self.assertEqual(server.json_request("GET", f"/api/cases/{case_id}/audit")[0], 200)
            status, chat = server.json_request("POST", f"/api/cases/{case_id}/chat", {"question": "top errors"})
            self.assertEqual(status, 200)
            evidence_id = chat["citations"][0]
            status, citation = server.json_request("GET", f"/api/cases/{case_id}/evidence/{evidence_id}")
            self.assertEqual(status, 200)
            self.assertEqual(citation["evidence"]["id"], evidence_id)
            status, summary = server.json_request("POST", f"/api/cases/{case_id}/summary")
            self.assertEqual(status, 200)
            self.assertIn("Issue summary", summary["summary"])
            status, consent = server.json_request(
                "POST",
                f"/api/cases/{case_id}/consent",
                {"provider": "openai", "granted": True},
            )
            self.assertEqual(status, 200)
            self.assertEqual(consent["remote_consent_provider"], "openai")
            no_evidence_status, no_evidence_case = server.json_request("POST", "/api/cases", {"name": "No evidence"})
            self.assertEqual(no_evidence_status, 201)
            self.assertEqual(server.json_request("GET", f"/api/cases/{no_evidence_case['id']}/overview")[0], 200)
            status, _, empty_html = server.request("GET", f"/?case={no_evidence_case['id']}")
            self.assertEqual(status, 200)
            self.assertIn("No timeline evidence", empty_html.decode())
            forbidden_case = server.json_request("POST", "/api/cases", {"name": "Forbidden"})[1]
            forbidden_upload = _multipart("file", "journal.log", JOURNAL_TEXT.encode())
            self.assertEqual(
                server.request(
                    "POST",
                    f"/api/cases/{forbidden_case['id']}/artifacts",
                    forbidden_upload["body"],
                    {
                        "Content-Type": forbidden_upload["content_type"],
                        "Content-Length": str(len(forbidden_upload["body"])),
                    },
                )[0],
                201,
            )
            forbidden_status, forbidden = server.json_request(
                "POST",
                f"/api/cases/{forbidden_case['id']}/chat",
                {"question": "top errors", "provider": "openai"},
            )
            self.assertEqual(forbidden_status, 403)
            self.assertIn("consent", forbidden["error"].lower())
            repeated_case = server.json_request("POST", "/api/cases", {"name": "Repeated"})[1]
            repeated_body = _multipart(
                "file",
                "journal.log",
                (
                    "Aug 19 12:00:01 host-a app[1]: Failed database 1\n"
                    "Aug 19 12:00:02 host-a app[1]: Failed database 2\n"
                ).encode(),
            )
            server.request(
                "POST",
                f"/api/cases/{repeated_case['id']}/artifacts",
                repeated_body["body"],
                {"Content-Type": repeated_body["content_type"], "Content-Length": str(len(repeated_body["body"]))},
            )
            status, _, repeated_html = server.request("GET", f"/?case={repeated_case['id']}")
            self.assertEqual(status, 200)
            self.assertIn("failed database", repeated_html.decode())
            status, providers = server.json_request("GET", "/api/providers")
            self.assertEqual(status, 200)
            self.assertEqual({item["provider"] for item in providers["providers"]}, {"claude", "ollama", "openai"})
            self.assertTrue(all("api_key" not in item for item in providers["providers"]))
            status, _ = server.json_request("DELETE", f"/api/cases/{case_id}")
            self.assertEqual(status, 200)
            status, missing = server.json_request("GET", f"/api/cases/{case_id}")
            self.assertEqual(status, 404)
            self.assertIn("error", missing)
            status, missing_delete = server.json_request("DELETE", "/api/nope")
            self.assertEqual(status, 404)
            self.assertIn("error", missing_delete)
            status, missing_put = server.json_request("PUT", "/api/nope", {})
            self.assertEqual(status, 404)
            self.assertIn("error", missing_put)
            status, put_missing_case = server.json_request("PUT", "/api/cases/missing", {"name": "x"})
            self.assertEqual(status, 404)
            status, delete_missing_case = server.json_request("DELETE", "/api/cases/missing")
            self.assertEqual(status, 404)
            status, post_missing = server.json_request("POST", "/api/nope", {})
            self.assertEqual(status, 404)

    def test_provider_settings_api_and_gear_accessed_ui(self) -> None:
        with WebServer() as server:
            status, _, body = server.request("GET", "/")
            self.assertEqual(status, 200)
            self.assertIn('aria-label="Settings"', body.decode())

            status, created = server.json_request("POST", "/api/cases", {"name": "Settings Case"})
            self.assertEqual(status, 201)
            case_id = created["id"]
            form = (
                "endpoint=https%3A%2F%2Fapi.openai.test%2Fv1%2Fchat%2Fcompletions"
                "&model=gpt-settings&enabled=yes&api_key=ui-secret"
                f"&return_case={case_id}"
            )
            status, headers, _ = server.request(
                "POST",
                "/settings/providers/openai",
                form,
                {"Content-Type": "application/x-www-form-urlencoded"},
            )
            self.assertEqual(status, 303)
            self.assertEqual(headers["Location"], f"/settings?case={case_id}")

            status, settings_payload = server.json_request("GET", "/api/providers")
            self.assertEqual(status, 200)
            openai = {item["provider"]: item for item in settings_payload["providers"]}["openai"]
            self.assertEqual(openai["credential_source"], "local_override")
            self.assertEqual(openai["endpoint"], "https://api.openai.test/v1/chat/completions")
            self.assertEqual(openai["model"], "gpt-settings")
            self.assertNotIn("ui-secret", json.dumps(settings_payload, sort_keys=True))

            status, _, settings_html = server.request("GET", f"/settings?case={case_id}")
            decoded_settings = settings_html.decode()
            self.assertEqual(status, 200)
            self.assertIn("Provider Settings", decoded_settings)
            self.assertIn("openai", decoded_settings)
            self.assertIn("claude", decoded_settings)
            self.assertIn("ollama", decoded_settings)
            self.assertIn("local override", decoded_settings)
            self.assertNotIn("ui-secret", decoded_settings)

            status, updated = server.json_request(
                "PUT",
                "/api/providers/openai",
                {
                    "endpoint": "https://api.openai.test/v2/chat/completions",
                    "model": "gpt-api",
                    "enabled": False,
                    "api_key": "api-secret",
                },
            )
            self.assertEqual(status, 200)
            self.assertFalse(updated["enabled"])
            self.assertEqual(updated["credential_source"], "local_override")
            self.assertNotIn("api-secret", json.dumps(updated, sort_keys=True))

            status, _, workspace_html = server.request("GET", f"/?case={case_id}")
            decoded_workspace = workspace_html.decode()
            self.assertEqual(status, 200)
            self.assertIn("Consent:", decoded_workspace)
            self.assertNotIn("<h3>Provider</h3>", decoded_workspace)
            self.assertNotIn("<option value='openai'>openai</option>", decoded_workspace)

            status, cleared = server.json_request("DELETE", "/api/providers/openai/credential")
            self.assertEqual(status, 200)
            self.assertEqual(cleared["credential_source"], "missing")
            self.assertNotIn("api-secret", json.dumps(cleared, sort_keys=True))

    def test_form_routes_openapi_and_errors(self) -> None:
        with WebServer() as server:
            status, headers, _ = server.request(
                "POST",
                "/cases",
                "name=Form+Case&customer_ref=form",
                {"Content-Type": "application/x-www-form-urlencoded"},
            )
            self.assertEqual(status, 303)
            case_id = headers["Location"].split("case=")[1]
            multipart = _multipart("file", "journal.log", JOURNAL_TEXT.encode())
            status, _, _ = server.request(
                "POST",
                f"/cases/{case_id}/upload",
                multipart["body"],
                {"Content-Type": multipart["content_type"], "Content-Length": str(len(multipart["body"]))},
            )
            self.assertEqual(status, 303)
            status, _, early_html = server.request("GET", f"/?case={case_id}")
            self.assertEqual(status, 200)
            self.assertIn("No analysis jobs", early_html.decode())
            self.assertIn("No chat yet", early_html.decode())
            status, _, _ = server.request(
                "POST",
                f"/cases/{case_id}/consent",
                "provider=openai&granted=yes",
                {"Content-Type": "application/x-www-form-urlencoded"},
            )
            self.assertEqual(status, 303)
            status, _, _ = server.request(
                "POST",
                f"/cases/{case_id}/analysis",
                "provider=&model=",
                {"Content-Type": "application/x-www-form-urlencoded"},
            )
            self.assertEqual(status, 303)
            status, api_analysis = server.json_request(
                "POST",
                f"/api/cases/{case_id}/analysis",
                {"provider": None, "model": None},
            )
            self.assertEqual(status, 200)
            self.assertEqual(api_analysis["status"], "failed")
            status, _, _ = server.request(
                "POST",
                f"/cases/{case_id}/chat",
                "question=top+errors&provider=&model=",
                {"Content-Type": "application/x-www-form-urlencoded"},
            )
            self.assertEqual(status, 303)
            status, _, html = server.request("GET", f"/?case={case_id}")
            self.assertEqual(status, 200)
            self.assertIn("Form Case", html.decode())
            self.assertIn("<option value=''>No LLM</option>", html.decode())
            status, openapi_headers, openapi = server.request("GET", "/openapi.yaml")
            self.assertEqual(status, 200)
            self.assertIn("application/yaml", openapi_headers["Content-Type"])
            self.assertIn("openapi: 3.1.0", openapi.decode())
            original_exists = Path.exists
            try:
                Path.exists = lambda self: False if str(self) == "docs/openapi.yaml" else original_exists(self)
                status, _, missing_doc = server.request("GET", "/openapi.yaml")
                self.assertEqual(status, 404)
                self.assertIn("error", missing_doc.decode())
            finally:
                Path.exists = original_exists
            status, error = server.json_request("GET", "/missing")
            self.assertEqual(status, 404)
            self.assertIn("error", error)
            status, oversize = server.request(
                "POST",
                f"/api/cases/{case_id}/artifacts",
                b"x",
                {"Content-Type": "multipart/form-data; boundary=x", "Content-Length": str(server.app.config.upload_limit_bytes + 1)},
            )[0:2]
            self.assertEqual(status, 400)
            wrong_upload = server.request(
                "POST",
                f"/api/cases/{case_id}/artifacts",
                b"x",
                {"Content-Type": "text/plain", "Content-Length": "1"},
            )[0]
            self.assertEqual(wrong_upload, 400)
            status, _, _ = server.request("POST", f"/cases/{case_id}/delete", "")
            self.assertEqual(status, 303)


def _multipart(field_name: str, filename: str, content: bytes) -> dict[str, bytes | str]:
    boundary = "----journatron-test"
    body = (
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="{field_name}"; filename="{filename}"\r\n'
        "Content-Type: text/plain\r\n\r\n"
    ).encode("utf-8") + content + f"\r\n--{boundary}--\r\n".encode("utf-8")
    return {"body": body, "content_type": f"multipart/form-data; boundary={boundary}"}


class _BytesSocket:
    def __init__(self, payload: bytes):
        self.payload = io.BytesIO(payload)

    def makefile(self, mode: str) -> io.BytesIO:
        return self.payload


if __name__ == "__main__":
    unittest.main()
