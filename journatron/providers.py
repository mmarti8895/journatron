from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from typing import Mapping, Protocol

from journatron.models import CancellationToken, ProviderRequest, ProviderResponse


class HTTPClient(Protocol):
    def post_json(self, url: str, headers: dict[str, str], payload: dict[str, object], timeout: float) -> dict[str, object]:
        ...


class UrllibHTTPClient:
    def post_json(self, url: str, headers: dict[str, str], payload: dict[str, object], timeout: float) -> dict[str, object]:
        data = json.dumps(payload).encode("utf-8")
        request = urllib.request.Request(
            url,
            data=data,
            headers={**headers, "Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                return json.loads(response.read().decode("utf-8"))
        except urllib.error.URLError as exc:
            raise RuntimeError(f"Provider request failed: {exc}") from exc


class LLMProvider(Protocol):
    name: str

    def complete(self, request: ProviderRequest, token: CancellationToken | None = None) -> ProviderResponse:
        ...


@dataclass(frozen=True)
class ProviderSettings:
    provider: str
    endpoint: str
    model: str
    api_key_env: str | None
    environment: Mapping[str, str] | None = field(default=None, repr=False, compare=False)
    api_key_override: str | None = field(default=None, repr=False, compare=False)

    def api_key(self) -> str | None:
        if self.api_key_override:
            return self.api_key_override
        if not self.api_key_env:
            return None
        environment = os.environ if self.environment is None else self.environment
        return environment.get(self.api_key_env)


class BaseHTTPProvider:
    name = "base"

    def __init__(self, settings: ProviderSettings, http: HTTPClient | None = None):
        self.settings = settings
        self.http = http or UrllibHTTPClient()

    def _post_with_retries(
        self,
        headers: dict[str, str],
        payload: dict[str, object],
        request: ProviderRequest,
        token: CancellationToken | None,
    ) -> dict[str, object]:
        attempts = max(1, request.max_retries + 1)
        last_error: Exception | None = None
        for _ in range(attempts):
            if token:
                token.throw_if_cancelled()
            try:
                return self.http.post_json(self.settings.endpoint, headers, payload, request.timeout_seconds)
            except Exception as exc:
                last_error = exc
        raise RuntimeError(f"{self.name} provider failed after {attempts} attempt(s): {last_error}")


class OpenAIProvider(BaseHTTPProvider):
    name = "openai"

    def complete(self, request: ProviderRequest, token: CancellationToken | None = None) -> ProviderResponse:
        api_key = self.settings.api_key()
        if not api_key:
            raise RuntimeError("OPENAI_API_KEY is not configured; add it in Settings or .env")
        payload = {"model": request.model, "messages": request.messages, "temperature": 0.2}
        data = self._post_with_retries({"Authorization": f"Bearer {api_key}"}, payload, request, token)
        choices = data.get("choices")
        if not isinstance(choices, list) or not choices:
            raise RuntimeError("OpenAI response did not include choices")
        message = choices[0].get("message", {}) if isinstance(choices[0], dict) else {}
        text = message.get("content") if isinstance(message, dict) else None
        if not isinstance(text, str):
            raise RuntimeError("OpenAI response did not include message content")
        return ProviderResponse(self.name, request.model, text)


class ClaudeProvider(BaseHTTPProvider):
    name = "claude"

    def complete(self, request: ProviderRequest, token: CancellationToken | None = None) -> ProviderResponse:
        api_key = self.settings.api_key()
        if not api_key:
            raise RuntimeError("ANTHROPIC_API_KEY is not configured; add it in Settings or .env")
        system = "\n".join(msg["content"] for msg in request.messages if msg["role"] == "system")
        messages = [msg for msg in request.messages if msg["role"] != "system"]
        payload = {"model": request.model, "max_tokens": 1200, "system": system, "messages": messages}
        data = self._post_with_retries(
            {"x-api-key": api_key, "anthropic-version": "2023-06-01"},
            payload,
            request,
            token,
        )
        content = data.get("content")
        if not isinstance(content, list) or not content:
            raise RuntimeError("Claude response did not include content")
        text = content[0].get("text") if isinstance(content[0], dict) else None
        if not isinstance(text, str):
            raise RuntimeError("Claude response did not include text content")
        return ProviderResponse(self.name, request.model, text)


class OllamaProvider(BaseHTTPProvider):
    name = "ollama"

    def complete(self, request: ProviderRequest, token: CancellationToken | None = None) -> ProviderResponse:
        payload = {"model": request.model, "messages": request.messages, "stream": False}
        data = self._post_with_retries({}, payload, request, token)
        message = data.get("message")
        text = message.get("content") if isinstance(message, dict) else None
        if not isinstance(text, str):
            raise RuntimeError("Ollama response did not include message content")
        return ProviderResponse(self.name, request.model, text)


class StaticProvider:
    def __init__(self, name: str = "static", text: str = "Static diagnostic response"):
        self.name = name
        self.text = text
        self.requests: list[ProviderRequest] = []

    def complete(self, request: ProviderRequest, token: CancellationToken | None = None) -> ProviderResponse:
        if token:
            token.throw_if_cancelled()
        self.requests.append(request)
        return ProviderResponse(request.provider, request.model, self.text)


def provider_from_settings(settings: ProviderSettings, http: HTTPClient | None = None) -> LLMProvider:
    provider = settings.provider.lower()
    if provider == "openai":
        return OpenAIProvider(settings, http=http)
    if provider == "claude":
        return ClaudeProvider(settings, http=http)
    if provider == "ollama":
        return OllamaProvider(settings, http=http)
    raise KeyError(f"Unknown provider: {settings.provider}")
