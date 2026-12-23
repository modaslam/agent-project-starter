"""Bounded text-only provider event streams; no tool dispatch or retry."""

import http.client
import json
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Iterator
from typing import TYPE_CHECKING, Any

from runtime.errors import ErrorCode, ProviderError, http_code
from runtime.ollama import chat as ollama_chat
from runtime.providers import NoRedirect
from runtime.telemetry import token_counts

from .presentation import demo_openui, demo_response

if TYPE_CHECKING:
    from .playground import Prepared

MAX_WIRE = 2_000_000
MAX_TEXT = 65536


class Cancelled(Exception):
    pass


def sse_events(url, headers, body, timeout, check: Callable[[], None]) -> Iterator[dict]:
    request = urllib.request.Request(
        url,
        data=json.dumps(body).encode(),
        method="POST",
        headers={"Content-Type": "application/json", "Accept": "text/event-stream", **headers},
    )
    try:
        check()
        with urllib.request.build_opener(NoRedirect()).open(request, timeout=timeout) as response:
            if response.headers.get_content_type() != "text/event-stream":
                raise ProviderError(code=ErrorCode.INVALID_RESPONSE)
            data: list[str] = []
            total = 0
            while True:
                check()
                raw = response.readline(MAX_WIRE + 1)
                check()
                total += len(raw)
                if total > MAX_WIRE:
                    raise ProviderError(code=ErrorCode.INVALID_RESPONSE)
                if not raw:
                    break
                line = raw.decode("utf-8").rstrip("\r\n")
                if not line:
                    if data:
                        event = json.loads("\n".join(data))
                        data.clear()
                        if not isinstance(event, dict):
                            raise ProviderError(code=ErrorCode.INVALID_RESPONSE)
                        yield event
                elif line.startswith("data:"):
                    data.append(line[5:].removeprefix(" "))
    except urllib.error.HTTPError as exc:
        exc.close()
        raise ProviderError(code=http_code(exc.code)) from None
    except (OSError, http.client.HTTPException) as exc:
        timeout_error = isinstance(exc, TimeoutError) or isinstance(
            getattr(exc, "reason", None), TimeoutError
        )
        raise ProviderError(
            code=ErrorCode.TIMEOUT if timeout_error else ErrorCode.CONNECTION_ERROR
        ) from None
    except ValueError:
        raise ProviderError(code=ErrorCode.INVALID_RESPONSE) from None


def safe_text(raw: str, secrets: tuple[str, ...], *, final: bool = False) -> str:
    # Withhold only a trailing partial credential; never publish a split key.
    for secret in secrets:
        raw = raw.replace(secret, "[redacted]")
    if not final:
        tail = 0
        for secret in secrets:
            for length in range(min(len(secret) - 1, len(raw)), 0, -1):
                if raw.endswith(secret[:length]):
                    tail = max(tail, length)
                    break
        if tail:
            raw = raw[:-tail]
    return raw[:MAX_TEXT]


def stream_text_turn(
    prepared: "Prepared",
    messages: list[dict[str, str]],
    publish: Callable[[str], None],
    cancelled: Callable[[], bool],
    transport=None,
) -> tuple[str, str | None, dict]:
    plan = prepared.plan
    deadline = time.monotonic() + plan.deadline_seconds
    raw = ""
    usage: dict[str, Any] = {}

    def check():
        if cancelled():
            raise Cancelled()
        if time.monotonic() >= deadline:
            raise ProviderError(code=ErrorCode.TIMEOUT)

    def add(delta: object):
        nonlocal raw
        check()
        if not isinstance(delta, str) or len(raw) + len(delta) > MAX_TEXT:
            raise ProviderError(code=ErrorCode.INVALID_RESPONSE)
        raw += delta
        publish(safe_text(raw, prepared.secrets))

    events = None
    try:
        check()
        if plan.provider == "demo":
            answer = (
                demo_response()
                if plan.response_format == "structured"
                else demo_openui()
                if plan.response_format == "openui"
                else "Offline scaffold demo completed. No model or tool was called."
            )
            chunk_size = 64 if plan.response_format != "markdown" else 8
            for offset in range(0, len(answer), chunk_size):
                add(answer[offset : offset + chunk_size])
                time.sleep(0.08)
            check()
            return "COMPLETED", safe_text(raw, prepared.secrets, final=True), {}
        if plan.provider == "ollama":
            if not plan.model:
                raise ProviderError(code=ErrorCode.INVALID_REQUEST)
            turn = ollama_chat(
                plan.model,
                [{"role": "system", "content": prepared.instructions}, *messages],
                plan.max_output_tokens,
                min(plan.request_timeout_seconds, deadline - time.monotonic()),
                before_dispatch=check,
            )
            check()
            return (
                "COMPLETED" if turn.complete else "INCOMPLETE",
                safe_text(turn.text, prepared.secrets, final=True),
                token_counts(turn.usage),
            )
        if plan.provider == "openai":
            url = "https://api.openai.com/v1/responses"
            headers = {"Authorization": f"Bearer {prepared.credential}"}
            body = {
                "model": plan.model,
                "instructions": prepared.instructions,
                "input": messages,
                "tools": [],
                "store": False,
                "stream": True,
                "max_output_tokens": plan.max_output_tokens,
            }
        else:
            url = "https://api.anthropic.com/v1/messages"
            headers = {"x-api-key": prepared.credential, "anthropic-version": "2023-06-01"}
            body = {
                "model": plan.model,
                "system": prepared.instructions,
                "messages": messages,
                "tools": [],
                "stream": True,
                "max_tokens": plan.max_output_tokens,
            }
        events = (transport or sse_events)(
            url, headers, body, min(plan.request_timeout_seconds, plan.deadline_seconds), check
        )
        stop_reason = None
        terminal = None
        for event in events:
            check()
            if not isinstance(event, dict):
                raise ProviderError(code=ErrorCode.INVALID_RESPONSE)
            kind = event.get("type")
            if kind in ("error", "response.failed"):
                raise ProviderError(code=ErrorCode.PROVIDER_UNAVAILABLE)
            if plan.provider == "openai":
                if kind == "response.output_text.delta":
                    add(event.get("delta"))
                elif kind in ("response.output_item.added", "response.output_item.done"):
                    if event.get("item", {}).get("type") not in ("message", "reasoning"):
                        raise ProviderError(code=ErrorCode.INVALID_RESPONSE)
                elif kind in ("response.completed", "response.incomplete"):
                    response = event.get("response", {})
                    if not isinstance(response, dict):
                        raise ProviderError(code=ErrorCode.INVALID_RESPONSE)
                    if any(
                        item.get("type") not in ("message", "reasoning")
                        for item in response.get("output", [])
                    ):
                        raise ProviderError(code=ErrorCode.INVALID_RESPONSE)
                    usage = token_counts(response.get("usage"))
                    terminal = "COMPLETED" if kind == "response.completed" else "INCOMPLETE"
                    break
            else:
                if kind == "message_start":
                    usage.update(token_counts(event.get("message", {}).get("usage")))
                elif kind == "content_block_start":
                    block = event.get("content_block", {})
                    if block.get("type") == "text":
                        add(block.get("text", ""))
                    elif block.get("type") not in ("thinking", "redacted_thinking"):
                        raise ProviderError(code=ErrorCode.INVALID_RESPONSE)
                elif kind == "content_block_delta":
                    delta = event.get("delta", {})
                    if delta.get("type") == "text_delta":
                        add(delta.get("text"))
                    elif delta.get("type") == "input_json_delta":
                        raise ProviderError(code=ErrorCode.INVALID_RESPONSE)
                elif kind == "message_delta":
                    stop_reason = event.get("delta", {}).get("stop_reason")
                    usage.update(token_counts(event.get("usage")))
                elif kind == "message_stop":
                    if stop_reason is None or stop_reason == "tool_use":
                        raise ProviderError(code=ErrorCode.INVALID_RESPONSE)
                    terminal = (
                        "COMPLETED"
                        if stop_reason in ("end_turn", "stop_sequence")
                        else "INCOMPLETE"
                    )
                    break
        check()
        if terminal is None:
            return "INTERRUPTED", None, usage
        return terminal, safe_text(raw, prepared.secrets, final=True), usage
    except Cancelled:
        return "CANCELLED", None, usage
    except ProviderError as exc:
        return exc.code.value, None, usage
    except Exception:
        return "INVALID_RESPONSE", None, usage
    finally:
        close = getattr(events, "close", None)
        if close is not None:
            close()
