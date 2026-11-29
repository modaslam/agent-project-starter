"""Loopback-only, text-only Ollama provider and installed-model metadata."""

import json
import re
import time
from collections.abc import Callable
from http.client import HTTPConnection, HTTPException
from typing import Any

from .errors import ErrorCode, ProviderError, http_code
from .providers import Turn

LOCAL_MODEL_NAME = (
    r"^[A-Za-z0-9][A-Za-z0-9._-]*(/[A-Za-z0-9][A-Za-z0-9._-]*)*(:[A-Za-z0-9][A-Za-z0-9._-]*)?$"
)
MAX_RESPONSE_BYTES = 1024 * 1024


class OllamaError(ProviderError):
    def __init__(self, detail: str, status: int, code: ErrorCode):
        super().__init__(code=code)
        self.detail = detail
        self.status = status


def local_model_name(name: str) -> bool:
    return (
        len(name) <= 128
        and re.fullmatch(LOCAL_MODEL_NAME, name) is not None
        and not name.lower().endswith((":cloud", "-cloud"))
    )


def _request(
    path: str, body: dict[str, Any] | None = None, *, timeout: float = 3
) -> dict[str, Any]:
    # A fixed connection bypasses proxy environment variables and redirects.
    connection = HTTPConnection("127.0.0.1", 11434, timeout=timeout)
    try:
        connection.request(
            "POST" if body is not None else "GET",
            path,
            body=json.dumps(body) if body is not None else None,
            headers={"Content-Type": "application/json"},
        )
        with connection.getresponse() as response:
            if path == "/api/status" and response.status == 404:
                raise OllamaError(
                    "Update Ollama to a version that reports cloud status.",
                    503,
                    ErrorCode.PROVIDER_UNAVAILABLE,
                )
            if path in ("/api/show", "/api/chat") and response.status == 404:
                raise OllamaError(
                    "Ollama could not find the selected installed model.", 409, ErrorCode.NOT_FOUND
                )
            if response.status != 200:
                raise OllamaError("Ollama rejected the request.", 502, http_code(response.status))
            raw = response.read(MAX_RESPONSE_BYTES + 1)
        if len(raw) > MAX_RESPONSE_BYTES:
            raise ValueError("Oversized response")
        data = json.loads(raw)
        if not isinstance(data, dict):
            raise ValueError("Invalid response")
        return data
    except TimeoutError:
        raise OllamaError("The local Ollama request timed out.", 504, ErrorCode.TIMEOUT) from None
    except (OSError, HTTPException):
        raise OllamaError(
            "Could not connect to Ollama at 127.0.0.1:11434.", 503, ErrorCode.CONNECTION_ERROR
        ) from None
    except (ValueError, RecursionError):
        raise OllamaError(
            "Ollama returned an invalid response.", 502, ErrorCode.INVALID_RESPONSE
        ) from None
    finally:
        connection.close()


def _is_remote(data: dict[str, Any]) -> bool:
    return bool(data.get("remote_model") or data.get("remote_host"))


def _remaining(deadline: float) -> float:
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise OllamaError("The local Ollama request timed out.", 504, ErrorCode.TIMEOUT)
    return remaining


def installed_models(deadline: float) -> dict[str, str]:
    # Loopback Ollama can proxy cloud prompts. Require it to confirm local-only mode.
    cloud = _request("/api/status", timeout=min(3, _remaining(deadline))).get("cloud")
    if not isinstance(cloud, dict) or cloud.get("disabled") is not True:
        raise OllamaError(
            "Disable Ollama cloud features and restart Ollama.", 409, ErrorCode.PERMISSION_DENIED
        )
    rows = _request("/api/tags", timeout=min(3, _remaining(deadline))).get("models")
    if not isinstance(rows, list):
        raise OllamaError("Ollama returned an invalid model list.", 502, ErrorCode.INVALID_RESPONSE)
    installed: dict[str, str] = {}
    for row in rows:
        if not isinstance(row, dict) or _is_remote(row):
            continue
        name, digest = row.get("model"), row.get("digest")
        if (
            isinstance(name, str)
            and local_model_name(name)
            and isinstance(digest, str)
            and re.fullmatch(r"[a-f0-9]{64}", digest)
        ):
            installed[name] = digest
    return installed


def check_model(model: str, deadline: float) -> str:
    if not local_model_name(model):
        raise OllamaError("Select a local Ollama model name.", 409, ErrorCode.INVALID_REQUEST)
    installed = installed_models(deadline)
    # Ollama resolves a bare identifier to its latest tag.
    digest = installed.get(model)
    if digest is None and ":" not in model:
        digest = installed.get(f"{model}:latest")
    if digest is None:
        raise OllamaError(
            "The selected model is not installed locally in Ollama.", 409, ErrorCode.NOT_FOUND
        )
    details = _request("/api/show", {"model": model}, timeout=min(3, _remaining(deadline)))
    capabilities = details.get("capabilities")
    if (
        _is_remote(details)
        or not isinstance(capabilities, list)
        or "completion" not in capabilities
    ):
        raise OllamaError(
            "Choose an installed Ollama model that supports text generation.",
            409,
            ErrorCode.INVALID_REQUEST,
        )
    return digest


def chat(
    model: str,
    messages: list[dict[str, Any]],
    max_output_tokens: int,
    timeout: float,
    *,
    expected_digest: str | None = None,
    before_dispatch: Callable[[], None] | None = None,
) -> Turn:
    deadline = time.monotonic() + timeout
    digest = check_model(model, deadline)
    if expected_digest is not None and digest != expected_digest:
        raise OllamaError(
            "The selected model changed. Check it again before running.",
            409,
            ErrorCode.INVALID_REQUEST,
        )
    if before_dispatch is not None:
        before_dispatch()
    data = _request(
        "/api/chat",
        {
            "model": model,
            "messages": messages,
            "stream": False,
            "options": {"num_predict": max_output_tokens},
        },
        timeout=_remaining(deadline),
    )
    _remaining(deadline)
    message = data.get("message")
    if (
        data.get("done") is not True
        or _is_remote(data)
        or not isinstance(message, dict)
        or message.get("role") != "assistant"
        or message.get("tool_calls")
        or not isinstance(content := message.get("content"), str)
        or not content.strip()
    ):
        raise OllamaError(
            "Ollama did not return a completed text response.", 502, ErrorCode.INVALID_RESPONSE
        )
    return Turn(
        text=content,
        complete=data.get("done_reason") != "length",
        usage={
            "input_tokens": data.get("prompt_eval_count"),
            "output_tokens": data.get("eval_count"),
        },
    )


class OllamaProvider:
    """Text turns over the shared workspace provider interface."""

    def __init__(self, model: str, instructions: str, prompt: str, *, max_output_tokens: int):
        self.model = model
        self.instructions = instructions
        self.history: list[dict[str, Any]] = [{"role": "user", "content": prompt}]
        self.max_output_tokens = max_output_tokens

    def next(self, results: list[tuple[str, dict[str, Any]]], timeout: float) -> Turn:
        if results:
            raise ProviderError(code=ErrorCode.INVALID_REQUEST)
        return chat(
            self.model,
            [{"role": "system", "content": self.instructions}, *self.history],
            self.max_output_tokens,
            timeout,
        )
