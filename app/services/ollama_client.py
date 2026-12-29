"""Local HTTP client for Ollama inference (stdlib only, no external APIs)."""

from __future__ import annotations

import json
import logging
import socket
import urllib.error
import urllib.request
from typing import Any

from app.models.classification_result import OllamaStatus

logger = logging.getLogger(__name__)

DEFAULT_OLLAMA_BASE_URL = "http://127.0.0.1:11434"
DEFAULT_MODEL_NAME = "qwen2.5:3b"
DEFAULT_TIMEOUT_SECONDS = 60.0
DEFAULT_STATUS_TIMEOUT_SECONDS = 3.0


class OllamaError(Exception):
    """Base error for local Ollama client operations."""


class OllamaUnavailableError(OllamaError):
    """Raised when the local Ollama server cannot be reached."""


class OllamaModelNotFoundError(OllamaError):
    """Raised when the requested model is not installed in Ollama."""


class OllamaTimeoutError(OllamaError):
    """Raised when an Ollama request exceeds its configured timeout."""


class OllamaResponseError(OllamaError):
    """Raised when Ollama returns an empty or malformed response."""


def _model_matches(installed: str, target: str) -> bool:
    """Match exact tag or bare model name cleanly (e.g. qwen2.5:3b)."""
    inst = installed.strip().lower()
    tgt = target.strip().lower()
    if not inst or not tgt:
        return False
    if inst == tgt:
        return True
    # Allow matching tagless default name to :latest.
    if ":" not in tgt and inst == f"{tgt}:latest":
        return True
    return False


class OllamaClient:
    """Minimal, defensive client communicating with a local Ollama instance."""

    def __init__(
        self,
        base_url: str = DEFAULT_OLLAMA_BASE_URL,
        model: str = DEFAULT_MODEL_NAME,
        timeout: float = DEFAULT_TIMEOUT_SECONDS,
        status_timeout: float = DEFAULT_STATUS_TIMEOUT_SECONDS,
    ) -> None:
        if timeout <= 0:
            raise ValueError("timeout must be positive.")
        self.base_url = base_url.rstrip("/")
        self.model = model.strip() or DEFAULT_MODEL_NAME
        self.timeout = timeout
        self.status_timeout = status_timeout

    def list_models(self, *, timeout: float | None = None) -> tuple[str, ...]:
        """Query installed models from `/api/tags`."""
        data = self._request_json(
            "GET",
            "/api/tags",
            payload=None,
            timeout=timeout or self.status_timeout,
        )
        raw_models = data.get("models")
        if not isinstance(raw_models, list):
            raise OllamaResponseError("Ollama returned an unexpected model list payload.")

        names: list[str] = []
        for entry in raw_models:
            if isinstance(entry, dict) and isinstance(entry.get("name"), str):
                names.append(entry["name"])
        return tuple(names)

    def check_status(self, model: str | None = None) -> OllamaStatus:
        """Check whether Ollama is reachable and whether `model` is available."""
        target = (model or self.model).strip() or DEFAULT_MODEL_NAME
        try:
            installed = self.list_models(timeout=self.status_timeout)
        except OllamaUnavailableError as exc:
            return OllamaStatus(
                available=False,
                base_url=self.base_url,
                configured_model=target,
                model_available=False,
                installed_models=(),
                message=str(exc),
            )
        except OllamaError as exc:
            return OllamaStatus(
                available=False,
                base_url=self.base_url,
                configured_model=target,
                model_available=False,
                installed_models=(),
                message=str(exc),
            )

        found = any(_model_matches(name, target) for name in installed)
        if found:
            msg = f"Local Ollama ready ({target})."
        elif installed:
            msg = (
                f"Model '{target}' is not installed. "
                f"Run 'ollama pull {target}' or choose an installed model."
            )
        else:
            msg = f"No Ollama models installed. Run 'ollama pull {target}'."

        return OllamaStatus(
            available=True,
            base_url=self.base_url,
            configured_model=target,
            model_available=found,
            installed_models=installed,
            message=msg,
        )

    def chat(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        model: str | None = None,
        json_format: bool = True,
        timeout: float | None = None,
    ) -> str:
        """Send a non-streaming chat completion request to local Ollama."""
        target_model = (model or self.model).strip() or DEFAULT_MODEL_NAME
        payload: dict[str, Any] = {
            "model": target_model,
            "stream": False,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "options": {
                "temperature": 0.1,
            },
        }
        if json_format:
            payload["format"] = "json"

        try:
            data = self._request_json(
                "POST",
                "/api/chat",
                payload=payload,
                timeout=timeout or self.timeout,
            )
        except OllamaError:
            raise

        if isinstance(data.get("error"), str):
            err_text = data["error"]
            if "not found" in err_text.lower():
                raise OllamaModelNotFoundError(
                    f"Model '{target_model}' was not found in Ollama. "
                    f"Run 'ollama pull {target_model}'."
                )
            raise OllamaResponseError(err_text)

        message = data.get("message")
        if not isinstance(message, dict) or not isinstance(message.get("content"), str):
            raise OllamaResponseError("Ollama returned an empty or malformed chat message.")

        content = message["content"].strip()
        if not content:
            raise OllamaResponseError("Ollama returned an empty response.")
        return content

    def _request_json(
        self,
        method: str,
        endpoint: str,
        *,
        payload: dict[str, Any] | None,
        timeout: float,
    ) -> dict[str, Any]:
        url = f"{self.base_url}{endpoint}"
        body = json.dumps(payload).encode("utf-8") if payload is not None else None
        headers = {"Content-Type": "application/json"} if body is not None else {}
        request = urllib.request.Request(url, data=body, headers=headers, method=method)

        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                raw_bytes = response.read()
        except urllib.error.HTTPError as exc:
            detail = self._read_http_error(exc)
            if exc.code == 404 or "not found" in detail.lower():
                raise OllamaModelNotFoundError(
                    detail or f"Requested Ollama resource not found ({endpoint})."
                ) from exc
            raise OllamaResponseError(
                f"Ollama HTTP {exc.code}: {detail or exc.reason}"
            ) from exc
        except (TimeoutError, socket.timeout) as exc:
            raise OllamaTimeoutError(
                f"Ollama request timed out after {timeout:.0f}s."
            ) from exc
        except urllib.error.URLError as exc:
            reason = exc.reason
            if isinstance(reason, (TimeoutError, socket.timeout)):
                raise OllamaTimeoutError(
                    f"Ollama request timed out after {timeout:.0f}s."
                ) from exc
            raise OllamaUnavailableError(
                f"Could not connect to Ollama at {self.base_url}. "
                "Ensure Ollama is installed and running."
            ) from exc
        except OSError as exc:
            raise OllamaUnavailableError(
                f"Connection error communicating with Ollama at {self.base_url}: {exc}"
            ) from exc

        try:
            decoded = json.loads(raw_bytes.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise OllamaResponseError("Ollama returned invalid JSON.") from exc

        if not isinstance(decoded, dict):
            raise OllamaResponseError("Ollama returned an unexpected JSON structure.")
        return decoded

    @staticmethod
    def _read_http_error(exc: urllib.error.HTTPError) -> str:
        try:
            raw = exc.read().decode("utf-8", errors="replace")
            parsed = json.loads(raw)
            if isinstance(parsed, dict) and isinstance(parsed.get("error"), str):
                return parsed["error"]
            return raw.strip()
        except Exception:
            return ""

