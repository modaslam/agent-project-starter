"""Provider wire protocols; HTTP is injectable for offline contract tests."""

import http.client
import json
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from typing import Any, Protocol

from .errors import ErrorCode, ProviderError, http_code


@dataclass
class Call:
    id: str
    name: str
    arguments: object


@dataclass
class Turn:
    text: str = ""
    calls: list[Call] = field(default_factory=list)
    complete: bool = True
    usage: dict = field(default_factory=dict)


class Provider(Protocol):
    history: list[dict[str, Any]]

    def next(self, results: list[tuple[str, dict[str, Any]]], timeout: float) -> Turn: ...


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def post(url, headers, body, timeout):
    request = urllib.request.Request(
        url,
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json", **headers},
        method="POST",
    )
    return request_json(request, timeout)


def get(url: str, headers: dict[str, str], timeout: float) -> dict:
    request = urllib.request.Request(url, headers=headers, method="GET")
    return request_json(request, timeout)


def request_json(request: urllib.request.Request, timeout: float) -> dict:
    try:
        with urllib.request.build_opener(NoRedirect()).open(request, timeout=timeout) as response:
            data = response.read(2_000_001)
            if len(data) > 2_000_000:
                raise ProviderError(code=ErrorCode.INVALID_RESPONSE)
            result = json.loads(data)
            if not isinstance(result, dict):
                raise ProviderError(code=ErrorCode.INVALID_RESPONSE)
            return result
    except urllib.error.HTTPError as exc:
        error_type = None
        try:
            raw = exc.read(65537)
            body = json.loads(raw) if len(raw) <= 65536 else {}
            error = body.get("error", {}) if isinstance(body, dict) else {}
            if isinstance(error, dict):
                candidate = error.get("code") or error.get("type")
                if isinstance(candidate, str):
                    error_type = candidate
        except (OSError, ValueError, RecursionError, http.client.HTTPException):
            pass
        request_id = (
            exc.headers.get("x-request-id") or exc.headers.get("request-id")
            if exc.headers
            else None
        )
        exc.close()
        raise ProviderError(
            code=http_code(exc.code, error_type), http_status=exc.code, request_id=request_id
        ) from None
    except (OSError, http.client.HTTPException) as exc:
        timeout_error = isinstance(exc, TimeoutError) or isinstance(
            getattr(exc, "reason", None), TimeoutError
        )
        raise ProviderError(
            code=ErrorCode.TIMEOUT if timeout_error else ErrorCode.CONNECTION_ERROR
        ) from None
    except (ValueError, RecursionError):
        raise ProviderError(code=ErrorCode.INVALID_RESPONSE) from None


class OpenAIProvider:
    def __init__(
        self, key, model, instructions, prompt, tools, transport=post, max_output_tokens=2048
    ):
        self.key, self.model, self.instructions = key, model, instructions
        self.history = [{"role": "user", "content": prompt}]
        self.tools = [
            {
                "type": "function",
                "name": t["name"],
                "description": t["description"],
                "parameters": t["schema"],
                "strict": True,
            }
            for t in tools
        ]
        self.transport = transport
        self.max_output_tokens = max_output_tokens

    def next(self, results, timeout):
        self.history.extend(
            {"type": "function_call_output", "call_id": ident, "output": json.dumps(output)}
            for ident, output in results
        )
        response = self.transport(
            "https://api.openai.com/v1/responses",
            {"Authorization": f"Bearer {self.key}"},
            {
                "model": self.model,
                "instructions": self.instructions,
                "input": self.history,
                "tools": self.tools,
                "store": False,
                "include": ["reasoning.encrypted_content"],
                "max_output_tokens": self.max_output_tokens,
            },
            timeout,
        )
        if response.get("status") == "failed":
            error = response.get("error")
            raise ProviderError(
                code=http_code(500, error.get("code") if isinstance(error, dict) else None)
            )
        output = response.get("output")
        if not isinstance(output, list):
            raise ProviderError(code=ErrorCode.INVALID_RESPONSE)
        self.history.extend(output)  # Preserve reasoning and other output items.
        calls, texts = [], []
        for item in output:
            if item.get("type") == "function_call":
                try:
                    arguments = json.loads(item.get("arguments", ""))
                except (ValueError, TypeError):
                    arguments = None
                calls.append(Call(item.get("call_id"), item.get("name"), arguments))
            if item.get("type") == "message":
                texts.extend(
                    block["text"]
                    for block in item.get("content", [])
                    if block.get("type") == "output_text"
                )
        return Turn(
            "\n".join(texts),
            calls,
            response.get("status") == "completed",
            response.get("usage", {}),
        )


class ClaudeProvider:
    def __init__(
        self, key, model, instructions, prompt, tools, transport=post, max_output_tokens=2048
    ):
        self.key, self.model, self.instructions = key, model, instructions
        self.history = [{"role": "user", "content": prompt}]
        self.tools = [
            {"name": t["name"], "description": t["description"], "input_schema": t["schema"]}
            for t in tools
        ]
        self.transport = transport
        self.max_output_tokens = max_output_tokens

    def next(self, results, timeout):
        if results:
            self.history.append(
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "tool_result",
                            "tool_use_id": ident,
                            "content": json.dumps(output),
                            "is_error": not output["ok"],
                        }
                        for ident, output in results
                    ],
                }
            )
        response = self.transport(
            "https://api.anthropic.com/v1/messages",
            {"x-api-key": self.key, "anthropic-version": "2023-06-01"},
            {
                "model": self.model,
                "system": self.instructions,
                "messages": self.history,
                "tools": self.tools,
                "max_tokens": self.max_output_tokens,
            },
            timeout,
        )
        content = response.get("content")
        if not isinstance(content, list):
            raise ProviderError(code=ErrorCode.INVALID_RESPONSE)
        self.history.append({"role": "assistant", "content": content})
        calls = [
            Call(b.get("id"), b.get("name"), b.get("input"))
            for b in content
            if b.get("type") == "tool_use"
        ]
        text = "\n".join(b["text"] for b in content if b.get("type") == "text")
        return Turn(
            text,
            calls,
            response.get("stop_reason") in ("end_turn", "tool_use"),
            response.get("usage", {}),
        )


class DemoProvider:
    """Deterministic protocol demo; does not simulate model intelligence."""

    def __init__(self, service):
        self.service = service
        self.history = []

    def next(self, results, timeout):
        if not results:
            return Turn(
                calls=[
                    Call(
                        f"demo-{len(self.history) + 1}",
                        "get_service_status",
                        {"service_name": self.service},
                    )
                ]
            )
        return Turn(text="Offline scripted demo: " + json.dumps(results[0][1]))


class TextDemoProvider:
    """Scripted setup check for an agent without tools; no inference occurs."""

    def __init__(self, service: str):
        self.history: list[dict[str, Any]] = []

    def next(self, results: list[tuple[str, dict[str, Any]]], timeout: float) -> Turn:
        return Turn(text="Offline scaffold demo completed. No model or tool was called.")
