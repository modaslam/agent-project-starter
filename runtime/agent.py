"""Bounded orchestration and an explicitly read-only local tool registry."""

import copy
import json
import math
import time
from collections.abc import Sequence
from pathlib import Path
from typing import TypedDict

from .agents.diagnostics import REGISTRY
from .errors import ErrorCode
from .providers import ProviderError
from .telemetry import token_counts


class RunLimits(TypedDict):
    max_rounds: int
    max_calls: int
    deadline_seconds: float
    max_context_bytes: int
    recover_read_only: bool
    request_timeout: float
    replay_safe_tools: list[str]


ROOT = Path(__file__).resolve().parents[1]
# Backward-compatible aliases; domain implementation lives in agents/diagnostics.py.
TOOLS = REGISTRY.schemas()
dispatch = REGISTRY.dispatch


def instructions(skill=None, source="runtime/agent.md", root: Path = ROOT):
    # Developer-facing AGENTS.md is deliberately not used as an application prompt.
    prompt_file = (root / source).resolve()
    if not prompt_file.is_relative_to(root.resolve()):
        raise ValueError("Application instructions must be inside the project")
    text = prompt_file.read_text(encoding="utf-8")
    if skill:
        if (
            not isinstance(skill, str)
            or not skill
            or any(c not in "abcdefghijklmnopqrstuvwxyz0123456789-" for c in skill)
        ):
            raise ValueError("Invalid skill name")
        path = root / ".agents/skills" / skill / "SKILL.md"
        skill_root = (root / ".agents/skills").resolve()
        if not skill_root.is_relative_to(root.resolve()) or not path.resolve().is_relative_to(
            skill_root
        ):
            raise ValueError("Skill must be inside canonical skills")
        text += "\n\nExplicitly selected trusted project procedure:\n" + path.read_text(
            encoding="utf-8"
        )
    return text


def run(
    provider,
    max_rounds=3,
    max_calls=8,
    deadline_seconds: float = 90,
    execute=dispatch,
    state=None,
    checkpoint=None,
    max_context_bytes=262144,
    recover_read_only=False,
    request_timeout: float = 30,
    observer=None,
    replay_safe_tools: Sequence[str] = (),
):
    if (
        type(max_rounds) is not int
        or max_rounds < 0
        or type(max_calls) is not int
        or max_calls < 0
        or not math.isfinite(deadline_seconds)
        or deadline_seconds <= 0
    ):
        raise ValueError("Invalid runtime limits")
    deadline = time.monotonic() + deadline_seconds
    state = (
        state
        if state is not None
        else {
            "phase": "model",
            "rounds": 0,
            "calls": 0,
            "seen": [],
            "results": [],
            "usage": [],
            "pending": [],
            "index": 0,
            "elapsed": 0,
        }
    )
    started = time.monotonic()
    elapsed_before = state.get("elapsed", 0)

    def observe(event, **fields):
        if observer:
            try:
                observer.emit(event, **fields)
            except Exception:
                pass

    observe("run_started")

    def save():
        state["elapsed"] = elapsed_before + time.monotonic() - started
        if checkpoint:
            checkpoint(state)

    def finish(status, text=""):
        # Pending work survives a budget/deadline/error terminal result.
        result = {
            "status": status,
            "text": text,
            "tool_rounds": state["rounds"],
            "tool_calls": state["calls"],
            "usage": state["usage"],
        }
        if status == "PROVIDER_ERROR" and "provider_error" in state:
            result["error"] = state["provider_error"]
        state["outcome"] = result
        if status == "COMPLETED":
            state["phase"] = "done"
        save()
        observe("run_finished", status=status, duration_seconds=time.monotonic() - started)
        return result

    if state["phase"] == "done":
        observe("run_finished", status=state["outcome"]["status"], duration_seconds=0)
        return state["outcome"]
    while True:
        remaining = min(
            deadline - time.monotonic(),
            deadline_seconds - elapsed_before - (time.monotonic() - started),
        )
        if remaining <= 0:
            return finish("DEADLINE_EXCEEDED")
        if state["phase"] in ("tools", "tool_running"):
            while state["index"] < len(state["pending"]):
                call = state["pending"][state["index"]]
                if state["phase"] == "tool_running" and not (
                    recover_read_only
                    and (
                        (call["name"] == "get_service_status" and execute is dispatch)
                        or call["name"] in replay_safe_tools
                    )
                ):
                    return finish("RECOVERY_REQUIRED")
                if (
                    time.monotonic() >= deadline
                    or elapsed_before + time.monotonic() - started >= deadline_seconds
                ):
                    return finish("DEADLINE_EXCEEDED")
                state["phase"] = "tool_running"
                save()  # Durable intent before external effect.
                tool_started = time.monotonic()
                observe("tool_started")
                try:
                    output = execute(call["name"], call["arguments"])
                except (OSError, ValueError, KeyError):
                    observe(
                        "tool_failed",
                        status="ERROR",
                        duration_seconds=time.monotonic() - tool_started,
                    )
                    return finish("TOOL_ERROR")
                observe(
                    "tool_finished"
                    if isinstance(output, dict) and output.get("ok")
                    else "tool_failed",
                    status="OK" if isinstance(output, dict) and output.get("ok") else "ERROR",
                    duration_seconds=time.monotonic() - tool_started,
                )
                state["calls"] += 1
                state["results"].append((call["id"], output))
                state["index"] += 1
                state["phase"] = "tools"
                save()  # Completed output prevents replay of earlier calls.
            state["phase"] = "model"
            save()
        history = getattr(provider, "history", [])
        if len(json.dumps([history, state["results"]]).encode()) > max_context_bytes:
            return finish("CONTEXT_LIMIT")
        remaining = min(
            deadline - time.monotonic(),
            deadline_seconds - elapsed_before - (time.monotonic() - started),
        )
        if remaining <= 0:
            return finish("DEADLINE_EXCEEDED")
        before_history = copy.deepcopy(getattr(provider, "history", None))
        state["phase"] = "model_pending"
        save()  # Provider snapshot is before next() mutates its history.
        model_started = time.monotonic()
        observe("model_started")
        try:
            turn = provider.next(state["results"], min(request_timeout, remaining))
        except (ProviderError, KeyError, TypeError, AttributeError) as exc:
            failure = (
                exc
                if isinstance(exc, ProviderError)
                else ProviderError(code=ErrorCode.INVALID_RESPONSE)
            )
            state["provider_error"] = failure.public()
            observe(
                "model_failed", status="ERROR", duration_seconds=time.monotonic() - model_started
            )
            if before_history is not None:
                provider.history = before_history
            return finish("PROVIDER_ERROR")
        observe(
            "model_finished",
            duration_seconds=time.monotonic() - model_started,
            **token_counts(turn.usage),
        )
        state["results"] = []
        state["usage"].append(turn.usage)
        if (
            time.monotonic() >= deadline
            or elapsed_before + time.monotonic() - started >= deadline_seconds
        ):
            state["phase"] = "blocked"
            return finish("DEADLINE_EXCEEDED")
        if not turn.complete:
            state["phase"] = "blocked"
            return finish("INCOMPLETE", turn.text)
        if not turn.calls:
            state["phase"] = "blocked"
            return finish("COMPLETED" if turn.text.strip() else "INCOMPLETE", turn.text)
        identifiers = [call.id for call in turn.calls]
        if (
            any(not isinstance(i, str) or not i for i in identifiers)
            or len(set(identifiers)) != len(identifiers)
            or set(state["seen"]).intersection(identifiers)
        ):
            state["phase"] = "blocked"
            return finish("INVALID_TOOL_CALL")
        state["pending"] = [dict(id=c.id, name=c.name, arguments=c.arguments) for c in turn.calls]
        state["index"] = 0
        state["phase"] = "tools"
        if state["rounds"] >= max_rounds or state["calls"] + len(turn.calls) > max_calls:
            state["phase"] = "blocked"
            return finish("BUDGET_EXHAUSTED")
        state["seen"].extend(identifiers)
        state["rounds"] += 1
        save()
