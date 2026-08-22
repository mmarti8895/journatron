from __future__ import annotations

import email
import email.policy
import html
import json
import urllib.parse
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from journatron.app import JournatronApp
from journatron.config import AppConfig
from journatron.diagnostics import compute_diagnostics
from journatron.services import resolve_citation


def run_server(config: AppConfig | None = None) -> None:  # no cover - blocking local dev entrypoint
    app = JournatronApp(config or AppConfig.from_env())
    server = ThreadingHTTPServer((app.config.host, app.config.port), make_handler(app))
    print(f"Journatron listening on http://{app.config.host}:{app.config.port}")
    server.serve_forever()


def make_handler(app: JournatronApp) -> type[BaseHTTPRequestHandler]:
    class Handler(JournatronHandler):
        local_app = app

    return Handler


class JournatronHandler(BaseHTTPRequestHandler):
    local_app: JournatronApp
    server_version = "Journatron/0.1"

    def do_GET(self) -> None:
        try:
            self._handle_get()
        except Exception as exc:
            self._error(exc)

    def do_POST(self) -> None:
        try:
            self._handle_post()
        except Exception as exc:
            self._error(exc)

    def do_PUT(self) -> None:
        try:
            path = self._segments()
            if len(path) == 3 and path[:2] == ["api", "cases"]:
                data = self._json_body()
                case = self.local_app.db.update_case(path[2], data.get("name", ""), data.get("customer_ref"))
                self._json(case)
                return
            if len(path) == 3 and path[:2] == ["api", "providers"]:
                data = self._json_body()
                setting = self.local_app.providers.update_settings(
                    path[2],
                    data.get("endpoint"),
                    data.get("model"),
                    data.get("enabled") if "enabled" in data else None,
                    data.get("api_key"),
                    bool(data.get("clear_api_key")),
                )
                self._json(setting)
                return
            self._json({"error": "Not found"}, HTTPStatus.NOT_FOUND)
        except Exception as exc:
            self._error(exc)

    def do_DELETE(self) -> None:
        try:
            path = self._segments()
            if len(path) == 3 and path[:2] == ["api", "cases"]:
                self.local_app.cases.delete_case(path[2])
                self._json({"deleted": True})
                return
            if len(path) == 4 and path[:2] == ["api", "providers"] and path[3] == "credential":
                self._json(self.local_app.providers.clear_api_key(path[2]))
                return
            self._json({"error": "Not found"}, HTTPStatus.NOT_FOUND)
        except Exception as exc:
            self._error(exc)

    def log_message(self, format: str, *args: object) -> None:
        return

    def _handle_get(self) -> None:
        path = self._segments()
        if path == []:
            self._html(render_workspace(self.local_app, self._query().get("case", [None])[0]))
            return
        if path == ["settings"]:
            self._html(render_settings(self.local_app, self._query().get("case", [None])[0]))
            return
        if path == ["openapi.yaml"]:
            self._serve_text(Path("docs/openapi.yaml"), "application/yaml")
            return
        if path == ["api", "cases"]:
            self._json({"cases": self.local_app.db.list_cases()})
            return
        if len(path) == 3 and path[:2] == ["api", "cases"]:
            self._json(case_payload(self.local_app, path[2]))
            return
        if len(path) == 4 and path[:2] == ["api", "cases"] and path[3] == "overview":
            self._json(overview_payload(self.local_app, path[2]))
            return
        if len(path) == 4 and path[:2] == ["api", "cases"] and path[3] == "artifacts":
            self._json({"artifacts": self.local_app.db.list_artifacts(path[2])})
            return
        if len(path) == 4 and path[:2] == ["api", "cases"] and path[3] == "timeline":
            around = self._query().get("around", [None])[0]
            self._json({"timeline": self.local_app.db.timeline(path[2], around=around)})
            return
        if len(path) == 4 and path[:2] == ["api", "cases"] and path[3] == "analysis":
            self._json({"jobs": self.local_app.db.latest_analysis_jobs(path[2])})
            return
        if len(path) == 4 and path[:2] == ["api", "cases"] and path[3] == "chat":
            self._json({"turns": self.local_app.db.list_chat_turns(path[2])})
            return
        if len(path) == 4 and path[:2] == ["api", "cases"] and path[3] == "audit":
            self._json({"audit": self.local_app.db.list_provider_audit(path[2])})
            return
        if len(path) == 5 and path[:2] == ["api", "cases"] and path[3] == "evidence":
            self._json(resolve_citation(self.local_app.db, path[2], path[4]))
            return
        if path == ["api", "providers"]:
            self._json({"providers": self.local_app.providers.list_settings()})
            return
        self._json({"error": "Not found"}, HTTPStatus.NOT_FOUND)

    def _handle_post(self) -> None:
        path = self._segments()
        if path == ["cases"]:
            form = self._form_body()
            case = self.local_app.cases.create_case(form.get("name", ""), form.get("customer_ref"))
            self._redirect(f"/?case={urllib.parse.quote(case['id'])}")
            return
        if len(path) == 3 and path[0] == "cases" and path[2] == "delete":
            self.local_app.cases.delete_case(path[1])
            self._redirect("/")
            return
        if len(path) == 3 and path[0] == "cases" and path[2] == "upload":
            parts = self._multipart_body()
            filename, content = parts.get("file", ("journal.log", b""))
            self.local_app.artifacts.upload(path[1], filename, content)
            self._redirect(f"/?case={urllib.parse.quote(path[1])}")
            return
        if len(path) == 3 and path[0] == "cases" and path[2] == "consent":
            form = self._form_body()
            self.local_app.db.grant_remote_consent(path[1], form.get("provider"), form.get("granted") == "yes")
            self._redirect(f"/?case={urllib.parse.quote(path[1])}")
            return
        if len(path) == 3 and path[0] == "cases" and path[2] == "analysis":
            form = self._form_body()
            self.local_app.analysis.run(path[1], _empty_to_none(form.get("provider")), _empty_to_none(form.get("model")))
            self._redirect(f"/?case={urllib.parse.quote(path[1])}")
            return
        if len(path) == 3 and path[0] == "cases" and path[2] == "chat":
            form = self._form_body()
            self.local_app.chat.ask(
                path[1],
                form.get("question", ""),
                _empty_to_none(form.get("provider")),
                _empty_to_none(form.get("model")),
            )
            self._redirect(f"/?case={urllib.parse.quote(path[1])}")
            return
        if len(path) == 3 and path[0] == "settings" and path[1] == "providers":
            form = self._form_body()
            self.local_app.providers.update_settings(
                path[2],
                form.get("endpoint"),
                form.get("model"),
                form.get("enabled") == "yes",
                form.get("api_key"),
                form.get("clear_api_key") == "yes",
            )
            self._redirect(_settings_path(_empty_to_none(form.get("return_case"))))
            return
        if path == ["api", "cases"]:
            data = self._json_body()
            self._json(self.local_app.cases.create_case(data.get("name", ""), data.get("customer_ref")), HTTPStatus.CREATED)
            return
        if len(path) == 4 and path[:2] == ["api", "cases"] and path[3] == "artifacts":
            parts = self._multipart_body()
            filename, content = parts.get("file", ("journal.log", b""))
            self._json(self.local_app.artifacts.upload(path[2], filename, content), HTTPStatus.CREATED)
            return
        if len(path) == 4 and path[:2] == ["api", "cases"] and path[3] == "consent":
            data = self._json_body()
            self._json(
                self.local_app.db.grant_remote_consent(path[2], data.get("provider"), bool(data.get("granted"))),
            )
            return
        if len(path) == 4 and path[:2] == ["api", "cases"] and path[3] == "analysis":
            data = self._json_body()
            self._json(self.local_app.analysis.run(path[2], data.get("provider"), data.get("model")))
            return
        if len(path) == 4 and path[:2] == ["api", "cases"] and path[3] == "chat":
            data = self._json_body()
            self._json(self.local_app.chat.ask(path[2], data.get("question", ""), data.get("provider"), data.get("model")))
            return
        if len(path) == 4 and path[:2] == ["api", "cases"] and path[3] == "summary":
            self._json(self.local_app.chat.support_summary(path[2]))
            return
        self._json({"error": "Not found"}, HTTPStatus.NOT_FOUND)

    def _segments(self) -> list[str]:
        parsed = urllib.parse.urlparse(self.path)
        return [urllib.parse.unquote(part) for part in parsed.path.split("/") if part]

    def _query(self) -> dict[str, list[str]]:
        return urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)

    def _read_body(self) -> bytes:
        length = int(self.headers.get("Content-Length", "0"))
        if length > self.local_app.config.upload_limit_bytes:
            raise ValueError("Upload exceeds configured limit")
        return self.rfile.read(length)

    def _json_body(self) -> dict[str, Any]:
        raw = self._read_body()
        if not raw:
            return {}
        return json.loads(raw.decode("utf-8"))

    def _form_body(self) -> dict[str, str]:
        raw = self._read_body().decode("utf-8")
        return {key: values[-1] for key, values in urllib.parse.parse_qs(raw).items()}

    def _multipart_body(self) -> dict[str, tuple[str, bytes]]:
        content_type = self.headers.get("Content-Type", "")
        if "multipart/form-data" not in content_type:
            raise ValueError("Expected multipart/form-data")
        raw = self._read_body()
        message = email.message_from_bytes(
            f"Content-Type: {content_type}\nMIME-Version: 1.0\n\n".encode("utf-8") + raw,
            policy=email.policy.default,
        )
        result: dict[str, tuple[str, bytes]] = {}
        for part in message.iter_parts():
            name = part.get_param("name", header="content-disposition")
            filename = part.get_filename() or name or "artifact.log"
            payload = part.get_payload(decode=True) or b""
            if name:
                result[name] = (filename, payload)
        return result

    def _json(self, payload: dict[str, Any], status: HTTPStatus = HTTPStatus.OK) -> None:
        body = json.dumps(payload, sort_keys=True).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _html(self, body: str) -> None:
        encoded = body.encode("utf-8")
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(encoded)))
        self.end_headers()
        self.wfile.write(encoded)

    def _serve_text(self, path: Path, content_type: str) -> None:
        if not path.exists():
            self._json({"error": "Not found"}, HTTPStatus.NOT_FOUND)
            return
        body = path.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _redirect(self, location: str) -> None:
        self.send_response(HTTPStatus.SEE_OTHER)
        self.send_header("Location", location)
        self.end_headers()

    def _error(self, exc: Exception) -> None:
        status = HTTPStatus.BAD_REQUEST
        if isinstance(exc, KeyError):
            status = HTTPStatus.NOT_FOUND
        if isinstance(exc, PermissionError):
            status = HTTPStatus.FORBIDDEN
        self._json({"error": str(exc)}, status)


def case_payload(app: JournatronApp, case_id: str) -> dict[str, Any]:
    return {
        "case": app.db.get_case(case_id),
        "artifacts": app.db.list_artifacts(case_id),
        "diagnostics": app.db.get_diagnostics(case_id),
        "analysis": app.db.latest_analysis_jobs(case_id),
        "chat": app.db.list_chat_turns(case_id),
    }


def overview_payload(app: JournatronApp, case_id: str) -> dict[str, Any]:
    diagnostics = app.db.get_diagnostics(case_id)
    if diagnostics is None:
        summary = compute_diagnostics(app.db, case_id)
        diagnostics = {"summary": summary}
    return {
        "case": app.db.get_case(case_id),
        "artifacts": app.db.list_artifacts(case_id),
        "diagnostics": diagnostics,
        "timeline": app.db.timeline(case_id, limit=25),
    }


def render_workspace(app: JournatronApp, selected_case_id: str | None) -> str:
    cases = app.db.list_cases()
    selected = selected_case_id or (cases[0]["id"] if cases else None)
    active = overview_payload(app, selected) if selected else None
    settings_href = _settings_path(selected)
    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Journatron</title>
  <style>{_css()}</style>
</head>
<body>
  <header>
    <div>
      <h1>Journatron</h1>
      <p>Local diagnostic case workspace</p>
    </div>
    <nav class="topnav">
      <a href="/openapi.yaml">OpenAPI</a>
      <a class="icon-link" href="{html.escape(settings_href)}" aria-label="Settings" title="Settings">&#9881;</a>
    </nav>
  </header>
  <main>
    <aside>
      <form method="post" action="/cases">
        <label>Case name <input name="name" required></label>
        <label>Customer ref <input name="customer_ref"></label>
        <button type="submit">Create</button>
      </form>
      <nav>{_case_links(cases, selected)}</nav>
    </aside>
    <section>{_case_panel(app, active) if active else _empty_panel()}</section>
  </main>
</body>
</html>"""


def render_settings(app: JournatronApp, return_case_id: str | None) -> str:
    back_href = _workspace_path(return_case_id)
    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Journatron Settings</title>
  <style>{_css()}</style>
</head>
<body>
  <header>
    <div>
      <h1>Settings</h1>
      <p>Provider configuration for local analysis and chat</p>
    </div>
    <nav class="topnav">
      <a href="{html.escape(back_href)}">Workspace</a>
      <a href="/openapi.yaml">OpenAPI</a>
    </nav>
  </header>
  <main class="settings-main">
    <section>
      <article>
        <h2>Provider Settings</h2>
        <p class="muted">Saved API keys are local overrides. Blank key fields keep the existing saved key unchanged.</p>
      </article>
      <div class="grid settings-grid">{_provider_settings_forms(app.providers.list_settings(), return_case_id)}</div>
    </section>
  </main>
</body>
</html>"""


def _case_links(cases: list[dict[str, Any]], selected: str | None) -> str:
    if not cases:
        return "<p class='muted'>No cases</p>"
    links = []
    for case in cases:
        klass = "active" if case["id"] == selected else ""
        links.append(f"<a class='{klass}' href='/?case={html.escape(case['id'])}'>{html.escape(case['name'])}</a>")
    return "\n".join(links)


def _case_panel(app: JournatronApp, payload: dict[str, Any]) -> str:
    case = payload["case"]
    diagnostics = payload["diagnostics"]["summary"]
    artifacts = payload["artifacts"]
    jobs = app.db.latest_analysis_jobs(case["id"], limit=3)
    turns = app.db.list_chat_turns(case["id"])
    return f"""
<div class="toolbar">
  <div>
    <h2>{html.escape(case['name'])}</h2>
    <p>{html.escape(case.get('customer_ref') or 'No customer ref')}</p>
  </div>
  <form method="post" action="/cases/{html.escape(case['id'])}/delete">
    <button class="danger" type="submit">Delete</button>
  </form>
</div>
<div class="grid metrics">
  {_metric('Artifacts', diagnostics.get('artifact_count', 0))}
  {_metric('Evidence', diagnostics.get('evidence_count', 0))}
  {_metric('First event', diagnostics.get('first_timestamp') or 'n/a')}
  {_metric('Last event', diagnostics.get('last_timestamp') or 'n/a')}
</div>
<div class="grid">
  <article>
    <h3>Upload</h3>
    <form enctype="multipart/form-data" method="post" action="/cases/{html.escape(case['id'])}/upload">
      <input type="file" name="file" required>
      <button type="submit">Upload</button>
    </form>
    {_artifact_table(artifacts)}
  </article>
  <article>
    <h3>Triage</h3>
    {_dict_table('Severity', diagnostics.get('severity_counts', {}))}
    {_dict_table('Sources', diagnostics.get('source_counts', {}))}
    {_repeated(diagnostics.get('repeated_messages', []))}
  </article>
</div>
<div class="grid">
  <article>
    <h3>Analysis</h3>
    {_remote_consent_forms(app, case)}
    <form method="post" action="/cases/{html.escape(case['id'])}/analysis">
      {_provider_select(app)}
      <label>Model override <input name="model"></label>
      <button type="submit">Analyze</button>
    </form>
    {_analysis_jobs(jobs)}
  </article>
</div>
<article>
  <h3>Chat</h3>
  <form method="post" action="/cases/{html.escape(case['id'])}/chat">
    <label>Question <input name="question" required></label>
    {_provider_select(app, allow_empty=True)}
    <label>Model override <input name="model"></label>
    <button type="submit">Ask</button>
  </form>
  {_chat_turns(turns)}
</article>
<article>
  <h3>Timeline</h3>
  {_timeline(payload['timeline'])}
</article>
"""


def _empty_panel() -> str:
    return "<article><h2>No case selected</h2><p class='muted'>Create a case to begin.</p></article>"


def _metric(label: str, value: object) -> str:
    return f"<article><span>{html.escape(label)}</span><strong>{html.escape(str(value))}</strong></article>"


def _artifact_table(artifacts: list[dict[str, Any]]) -> str:
    rows = "".join(
        "<tr>"
        f"<td>{html.escape(item['name'])}</td>"
        f"<td>{html.escape(item['detected_type'])}</td>"
        f"<td>{html.escape(item['ingestion_status'])}</td>"
        f"<td>{html.escape(item['parser_status'])}</td>"
        "</tr>"
        for item in artifacts
    )
    return f"<table><tr><th>Name</th><th>Type</th><th>Status</th><th>Parser</th></tr>{rows}</table>"


def _dict_table(title: str, values: dict[str, object]) -> str:
    rows = "".join(f"<tr><td>{html.escape(str(k))}</td><td>{html.escape(str(v))}</td></tr>" for k, v in values.items())
    return f"<h4>{html.escape(title)}</h4><table>{rows or '<tr><td>n/a</td><td>0</td></tr>'}</table>"


def _repeated(items: list[dict[str, Any]]) -> str:
    if not items:
        return "<h4>Repeated</h4><p class='muted'>n/a</p>"
    rows = "".join(
        f"<tr><td>{html.escape(item['fingerprint'])}</td><td>{html.escape(str(item['count']))}</td></tr>"
        for item in items
    )
    return f"<h4>Repeated</h4><table>{rows}</table>"


def _provider_select(app: JournatronApp, allow_empty: bool = False) -> str:
    options = ["<option value=''>No LLM</option>"] if allow_empty else []
    for setting in app.providers.list_settings():
        if not setting["enabled"]:
            continue
        options.append(f"<option value='{html.escape(setting['provider'])}'>{html.escape(setting['provider'])}</option>")
    return f"<label>Provider <select name='provider'>{''.join(options)}</select></label>"


def _remote_consent_forms(app: JournatronApp, case: dict[str, Any]) -> str:
    disclosure = app.privacy.disclosure(case.get("remote_consent_provider") or "ollama")
    providers = "".join(
        f"<button name='provider' value='{html.escape(item['provider'])}' type='submit'>{html.escape(item['provider'])}</button>"
        for item in app.providers.list_settings()
        if item["provider"] in {"openai", "claude"}
    )
    return (
        f"<p>{html.escape(disclosure['message'])}</p>"
        f"<p>Consent: {html.escape(case.get('remote_consent_provider') or 'none')}</p>"
        f"<form method='post' action='/cases/{html.escape(case['id'])}/consent'>"
        f"<input type='hidden' name='granted' value='yes'>{providers}</form>"
    )


def _provider_settings_forms(settings: list[dict[str, Any]], return_case_id: str | None) -> str:
    return "".join(_provider_settings_form(setting, return_case_id) for setting in settings)


def _provider_settings_form(setting: dict[str, Any], return_case_id: str | None) -> str:
    checked = " checked" if setting["enabled"] else ""
    key_field = ""
    if setting["requires_api_key"]:
        key_field = (
            "<label>API key override "
            "<input name='api_key' type='password' autocomplete='off' "
            "placeholder='Paste a new key to save a local override'></label>"
        )
    clear_button = ""
    if setting["credential_source"] == "local_override":
        clear_button = "<button class='secondary' type='submit' name='clear_api_key' value='yes'>Clear saved key</button>"
    return_case_input = ""
    if return_case_id:
        return_case_input = f"<input type='hidden' name='return_case' value='{html.escape(return_case_id)}'>"
    return f"""
<article>
  <h3>{html.escape(setting['provider'])}</h3>
  <p class="credential-status">Credential: {html.escape(setting['credential_source'].replace('_', ' '))}</p>
  <form method="post" action="/settings/providers/{html.escape(setting['provider'])}">
    {return_case_input}
    <label>Endpoint <input name="endpoint" value="{html.escape(setting['endpoint'])}" required></label>
    <label>Model <input name="model" value="{html.escape(setting['model'])}" required></label>
    <label class="checkline"><input name="enabled" type="checkbox" value="yes"{checked}> Enabled</label>
    {key_field}
    <div class="button-row">
      <button type="submit">Save</button>
      {clear_button}
    </div>
  </form>
</article>"""


def _analysis_jobs(jobs: list[dict[str, Any]]) -> str:
    if not jobs:
        return "<p class='muted'>No analysis jobs</p>"
    return "".join(
        f"<section class='turn'><strong>{html.escape(job['status'])}</strong><p>{html.escape(job['status_message'])}</p></section>"
        for job in jobs
    )


def _chat_turns(turns: list[dict[str, Any]]) -> str:
    if not turns:
        return "<p class='muted'>No chat yet</p>"
    return "".join(
        f"<section class='turn {html.escape(turn['role'])}'><strong>{html.escape(turn['role'])}</strong>"
        f"<p>{html.escape(turn['content'])}</p>"
        f"<small>{html.escape(', '.join(turn['cited_evidence_ids']))}</small></section>"
        for turn in turns
    )


def _timeline(items: list[dict[str, Any]]) -> str:
    if not items:
        return "<p class='muted'>No timeline evidence</p>"
    return "".join(
        f"<div class='event'><time>{html.escape(item.get('timestamp') or 'n/a')}</time>"
        f"<span>{html.escape(item.get('severity') or 'event')}</span>"
        f"<p>{html.escape(item['display_text'])}</p></div>"
        for item in items
    )


def _css() -> str:
    return """
:root { color-scheme: light; --ink:#1f2933; --muted:#667085; --line:#d7dee8; --bg:#f6f8fb; --panel:#ffffff; --accent:#0f766e; --danger:#b42318; --warn:#b7791f; }
* { box-sizing: border-box; }
body { margin: 0; font-family: ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; color: var(--ink); background: var(--bg); }
header { display:flex; align-items:center; justify-content:space-between; gap:16px; padding: 18px 24px; border-bottom:1px solid var(--line); background: var(--panel); }
h1, h2, h3, h4, p { margin: 0; }
h1 { font-size: 22px; }
h2 { font-size: 20px; }
h3 { font-size: 16px; margin-bottom: 12px; }
h4 { font-size: 13px; margin: 14px 0 6px; }
p, label, td, th, input, select, button, a { font-size: 14px; }
header p, .muted, small { color: var(--muted); }
main { display:grid; grid-template-columns: 280px 1fr; min-height: calc(100vh - 74px); }
main.settings-main { display:block; }
aside { padding: 18px; border-right:1px solid var(--line); background: #eef3f8; }
section { padding: 18px; }
article { background: var(--panel); border:1px solid var(--line); border-radius:8px; padding: 16px; margin-bottom: 16px; }
.grid { display:grid; grid-template-columns: repeat(auto-fit, minmax(240px, 1fr)); gap: 16px; }
.settings-grid { align-items:start; }
.metrics article { margin:0; }
.metrics span { display:block; color: var(--muted); margin-bottom: 8px; }
.metrics strong { font-size: 16px; overflow-wrap:anywhere; }
.toolbar { display:flex; align-items:center; justify-content:space-between; gap: 16px; margin-bottom: 16px; }
.topnav { display:flex; align-items:center; gap:10px; }
form { display:grid; gap: 10px; margin-bottom: 14px; }
label { display:grid; gap: 4px; font-weight: 600; }
input, select { width:100%; border:1px solid var(--line); border-radius:6px; padding:8px 10px; background:#fff; }
input[type="checkbox"] { width:auto; }
.checkline { display:flex; align-items:center; gap:8px; }
button { border:0; border-radius:6px; padding:9px 12px; color:#fff; background:var(--accent); cursor:pointer; }
button.danger { background:var(--danger); }
button.secondary { background:#475467; }
nav { display:grid; gap:8px; }
a { color: var(--accent); text-decoration:none; }
nav a { padding:10px; border-radius:6px; background:#fff; border:1px solid transparent; }
nav a.active { border-color: var(--accent); font-weight:700; }
.topnav a { background:transparent; border:0; padding:6px 8px; }
.icon-link { font-size:22px; line-height:1; }
.button-row { display:flex; flex-wrap:wrap; gap:8px; }
.credential-status { margin-bottom:12px; color:var(--muted); }
table { width:100%; border-collapse: collapse; }
td, th { padding:8px; border-bottom:1px solid var(--line); text-align:left; vertical-align:top; overflow-wrap:anywhere; }
.turn { background:#f9fbfd; border:1px solid var(--line); border-radius:8px; padding:12px; margin-bottom:10px; }
.turn.user { border-left:4px solid var(--accent); }
.event { display:grid; grid-template-columns: minmax(160px, 220px) 90px 1fr; gap:10px; border-bottom:1px solid var(--line); padding:8px 0; }
.event span { color: var(--warn); font-weight:700; }
@media (max-width: 860px) { main { grid-template-columns: 1fr; } aside { border-right:0; border-bottom:1px solid var(--line); } .event { grid-template-columns: 1fr; } }
"""


def _settings_path(case_id: str | None) -> str:
    return "/settings" if not case_id else f"/settings?case={urllib.parse.quote(case_id)}"


def _workspace_path(case_id: str | None) -> str:
    return "/" if not case_id else f"/?case={urllib.parse.quote(case_id)}"


def _empty_to_none(value: str | None) -> str | None:
    return value if value else None
