"""Single-turn, text-only playground with terminal local run history."""

import hmac
import json
import secrets
import sqlite3
import threading
import time
from collections.abc import Callable
from contextlib import AbstractContextManager
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, cast

from runtime.agent import run
from runtime.config import PAID_PROVIDERS
from runtime.definitions import project_file
from runtime.environment import environment, provider_secrets
from runtime.errors import ErrorCode
from runtime.ollama import OllamaProvider
from runtime.providers import ClaudeProvider, OpenAIProvider, TextDemoProvider
from runtime.telemetry import token_counts

from .history import History
from .live import LiveExecution
from .management import ManagementError, bounded, reject_credentials
from .models import (
    AgentProvider,
    PlaygroundEvent,
    PlaygroundPlan,
    PlaygroundRun,
    PlaygroundStart,
    PlaygroundState,
)
from .presentation import OPENUI_INSTRUCTIONS, STRUCTURED_INSTRUCTIONS, demo_openui, demo_response
from .service import agent_names, config_for, safe_label
from .spending import Charge, Spending, cost_basis
from .streaming import stream_text_turn
from .versions import AgentVersions

# Enters the workspace edit and run locks; released while a model request is in flight.
RunAccess = Callable[[], AbstractContextManager[object]]


@dataclass(frozen=True, eq=False)
class Activity:
    """One synchronous model request running outside the workspace locks."""

    agent: str | None
    owner: str | None


@dataclass(frozen=True)
class Prepared:
    plan: PlaygroundPlan
    instructions: str
    credential: str
    secrets: tuple[str, ...]


def prepare(root: Path, name: str, revision_key: bytes) -> Prepared:
    names = agent_names(root)
    if name not in names:
        raise ManagementError("Agent not found", 404)
    if names[name] == "project":
        AgentVersions(root).require_settled(name)
    env = environment(root)
    definition, config, _ = config_for(root, name, names[name], env)
    # Only the selected agent's canonical prompt file may leave the workspace.
    expected = (
        "runtime/agent.md"
        if name == "diagnostics"
        else "runtime/agents/text.md"
        if name == "text-assistant"
        else f"runtime/agents/{name}/instructions.md"
    )
    if definition.instructions_file != expected or config["instructions_file"] or config["skill"]:
        raise ManagementError(
            "Playground requires the agent's standard instructions without a skill or path override",
            409,
        )
    instructions = bounded(project_file(root, expected), 65536).decode("utf-8")
    reject_credentials(instructions, env)
    response_format = cast(Literal["markdown", "structured", "openui"], config["response_format"])
    if response_format == "structured":
        instructions += "\n\n" + STRUCTURED_INSTRUCTIONS
    elif response_format == "openui":
        instructions += "\n\n" + OPENUI_INSTRUCTIONS
    provider = cast(AgentProvider, config["provider"])
    model = safe_label(config["model"], env) if provider != "demo" else None
    if model and model.startswith(("sk-", "sk_")):
        model = None
    credential = (
        env.get("OPENAI_API_KEY" if provider == "openai" else "ANTHROPIC_API_KEY", "")
        if provider in PAID_PROVIDERS
        else ""
    )
    deadline = min(config["deadline"], 60.0)
    plan = PlaygroundPlan(
        response_format=response_format,
        agent=name,
        provider=provider,
        model=model,
        ready=provider == "demo" or bool(model and (provider == "ollama" or credential)),
        revision="",
        max_output_tokens=min(config["max_output_tokens"], 4096),
        max_context_bytes=min(config["max_context_bytes"], 65536),
        deadline_seconds=deadline,
        request_timeout_seconds=min(config["request_timeout"], deadline),
        cost=cost_basis(root, provider, model, instructions),
    )
    payload = json.dumps(
        [plan.model_dump(), definition.version, instructions, credential], sort_keys=True
    ).encode()
    plan = plan.model_copy(update={"revision": hmac.digest(revision_key, payload, "sha256").hex()})
    return Prepared(
        plan,
        instructions,
        credential,
        provider_secrets(env),
    )


def no_dispatch(name: str, arguments: object) -> dict:
    raise ValueError("Playground tool execution is disabled")


def text_turn(prepared: Prepared, messages: list[dict[str, str]]) -> tuple[str, str | None, dict]:
    """Execute one bounded text request, without any tool dispatch."""
    plan = prepared.plan
    response = None
    usage = {}
    outcome = "INTERNAL_ERROR"
    try:
        if plan.provider == "demo":
            provider = TextDemoProvider("playground")
        elif plan.provider == "ollama":
            if not plan.model:
                return "INVALID_REQUEST", None, {}
            provider = OllamaProvider(
                plan.model,
                prepared.instructions,
                messages[-1]["content"],
                max_output_tokens=plan.max_output_tokens,
            )
        else:
            factory = OpenAIProvider if plan.provider == "openai" else ClaudeProvider
            provider = factory(
                prepared.credential,
                plan.model,
                prepared.instructions,
                messages[-1]["content"],
                [],
                max_output_tokens=plan.max_output_tokens,
            )
        provider.history = messages.copy()
        result = run(
            provider,
            max_rounds=0,
            max_calls=0,
            execute=no_dispatch,
            deadline_seconds=plan.deadline_seconds,
            request_timeout=plan.request_timeout_seconds,
            max_context_bytes=plan.max_context_bytes,
        )
        outcome = result["status"]
        if outcome == "PROVIDER_ERROR":
            code = result.get("error", {}).get("code")
            if code in {item.value for item in ErrorCode}:
                outcome = code
        if outcome in ("COMPLETED", "INCOMPLETE"):
            response = result["text"]
            if plan.provider == "demo" and plan.response_format == "structured":
                response = demo_response()
            elif plan.provider == "demo" and plan.response_format == "openui":
                response = demo_openui()
            for secret in prepared.secrets:
                response = response.replace(secret, "[redacted]")
            response = response[:65536]
        if result["usage"]:
            usage = token_counts(result["usage"][0])
    except Exception:
        outcome = "INTERNAL_ERROR"
    return outcome, response, usage


class Playground:
    """At most one active request; persist terminal records without replay."""

    def __init__(self, root: Path):
        self.root = root
        self.revision_key = secrets.token_bytes(32)
        self.lock = threading.RLock()
        self.current: PlaygroundRun | None = None
        self.started = 0.0
        self.history = History(root)
        self.spending = Spending(root)
        self.live = LiveExecution()
        self.streaming = False
        self.activity: Activity | None = None
        self.settled = threading.Condition(self.lock)

    def require_idle(self) -> None:
        with self.lock:
            if self.current and self.current.status in ("RUNNING", "CANCELLING"):
                raise ManagementError("A Playground run is already active", 409)
            if self.activity:
                raise ManagementError("Another model request is active; wait for it to finish", 409)

    def begin(self, agent: str | None = None, owner: str | None = None) -> Activity:
        """Reserve the single request slot so callers can release the locks for inference."""
        with self.lock:
            self.require_idle()
            self.activity = Activity(agent, owner)
            return self.activity

    def finish(self, activity: Activity) -> None:
        with self.settled:
            if self.activity is activity:
                self.activity = None
                self.settled.notify_all()

    def has_active_run(self, agent: str) -> bool:
        with self.lock:
            return bool(
                (self.activity and self.activity.agent == agent)
                or (
                    self.current
                    and self.current.agent == agent
                    and self.current.status in ("RUNNING", "CANCELLING")
                )
            )

    def require_settled(self, owner: str) -> None:
        with self.lock:
            if self.activity and self.activity.owner == owner:
                raise ManagementError("Wait for the active request before changing this entry", 409)

    def wait_settled(self, owner: str) -> None:
        """Hold reads of one in-flight record, whose stored turn is only a recovery marker.

        A streamed turn is readable at once: its live progress shows that it is still running.
        """
        deadline = time.monotonic() + 120
        with self.settled:
            while (
                self.activity is not None
                and self.activity.owner == owner
                and not self.live.serves(owner)
                and time.monotonic() < deadline
            ):
                # Streaming can start after this read; only settling sends a notification.
                self.settled.wait(timeout=0.1)

    def plan(self, name: str) -> PlaygroundPlan:
        return prepare(self.root, name, self.revision_key).plan

    def state(self) -> PlaygroundState:
        with self.lock:
            if self.current is not None:
                if self.current.status in ("RUNNING", "CANCELLING"):
                    return PlaygroundState(
                        run=self.current.model_copy(update={"elapsed_ms": self.elapsed()})
                    )
                if not self.current.history_saved:
                    return PlaygroundState(run=self.current)
            return PlaygroundState(run=self.history.latest())

    def delete_history(self, run_id: str) -> None:
        with self.lock:
            if (
                self.current
                and self.current.run_id == run_id
                and self.current.status in ("RUNNING", "CANCELLING")
            ):
                raise ManagementError("Wait for the active run before deleting its marker", 409)
            self.history.delete(run_id)
            if self.current and self.current.run_id == run_id:
                self.current = None

    def save_terminal(self, prompt: str) -> None:
        assert self.current is not None
        saved = self.current.model_copy(update={"history_saved": True})
        try:
            if self.streaming:
                self.history.replace_interrupted(saved, prompt)
            else:
                self.history.save(saved, prompt)
        except (OSError, ValueError, sqlite3.Error, RuntimeError):
            # The provider result remains visible; never claim persistence on failure.
            return
        self.current = saved

    def elapsed(self) -> float:
        return round((time.monotonic() - self.started) * 1000, 2)

    def event(
        self,
        stage: Literal[
            "accepted", "model_started", "model_finished", "cancel_requested", "finished"
        ],
        **changes,
    ) -> None:
        # Caller holds lock; immutable snapshots avoid concurrent serialization races.
        assert self.current is not None
        elapsed = self.elapsed()
        self.current = self.current.model_copy(
            update={
                "events": [*self.current.events, PlaygroundEvent(stage=stage, elapsed_ms=elapsed)],
                "elapsed_ms": elapsed,
                **changes,
            }
        )

    def start(self, request: PlaygroundStart) -> PlaygroundRun:
        with self.lock:
            self.require_idle()
            prepared = prepare(self.root, request.agent, self.revision_key)
            plan = prepared.plan
            if not hmac.compare_digest(plan.revision, request.revision):
                raise ManagementError("Agent settings changed; review the run plan again", 409)
            if not plan.ready:
                raise ManagementError("Configure the agent's model and provider first", 409)
            if plan.provider in PAID_PROVIDERS and not request.approve_paid:
                raise ManagementError("Explicit paid-run approval is required", 403)
            prompt = request.prompt
            if (
                not prompt.strip()
                or "\0" in prompt
                or any(secret in prompt for secret in prepared.secrets)
            ):
                raise ManagementError("Enter a nonempty prompt without credentials")
            if (
                len(json.dumps([prepared.instructions, prompt], ensure_ascii=True).encode())
                > plan.max_context_bytes
            ):
                raise ManagementError("Prompt and instructions exceed the Playground context limit")
            try:
                self.history.preflight()
            except (OSError, sqlite3.Error) as exc:
                raise ManagementError(
                    "Local run history unavailable; review storage before running", 503
                ) from exc
            charge = self.spending.reserve(
                plan.provider, plan.cost, [prompt], plan.max_output_tokens
            )
            self.started = time.monotonic()
            self.streaming = request.stream
            self.current = PlaygroundRun(
                response_format=plan.response_format,
                run_id=secrets.token_hex(16),
                agent=plan.agent,
                provider=plan.provider,
                model=plan.model,
                status="RUNNING",
                events=[PlaygroundEvent(stage="accepted", elapsed_ms=0)],
            )
            if request.stream:
                marker = self.current.model_copy(
                    update={"status": "FAILED", "outcome": "INTERRUPTED", "history_saved": True}
                )
                try:
                    self.history.save(marker, prompt)
                except (OSError, ValueError, sqlite3.Error, RuntimeError):
                    self.current = None
                    self.spending.release(charge)
                    raise ManagementError(
                        "Unable to reserve run history before inference", 409
                    ) from None
            initial = self.current
            try:
                threading.Thread(
                    target=self.execute, args=(prepared, prompt, charge), daemon=True
                ).start()
            except RuntimeError:
                self.spending.release(charge)
                self.event("finished", status="FAILED", outcome="START_FAILED")
                self.save_terminal(prompt)
                raise ManagementError("Unable to start Playground run", 503) from None
            return initial

    def cancel(self, run_id: str) -> PlaygroundState:
        with self.lock:
            if self.current is None or self.current.run_id != run_id:
                raise ManagementError("Run not found", 404)
            if self.current.status == "RUNNING":
                self.event("cancel_requested", status="CANCELLING", response=None)
            return self.state()

    def execute(self, prepared: Prepared, prompt: str, charge: Charge | None) -> None:
        with self.lock:
            assert self.current is not None
            if self.current.status == "CANCELLING":
                self.spending.release(charge)
                self.event("finished", status="CANCELLED", outcome="CANCELLED")
                self.save_terminal(prompt)
                return
            self.event("model_started")
        messages = [{"role": "user", "content": prompt}]
        if self.streaming:

            def publish(text: str):
                with self.lock:
                    if self.current and self.current.status == "RUNNING":
                        self.current = self.current.model_copy(update={"response": text})

            def cancelled():
                with self.lock:
                    return self.current is None or self.current.status == "CANCELLING"

            outcome, response, usage = stream_text_turn(prepared, messages, publish, cancelled)
        else:
            outcome, response, usage = text_turn(prepared, messages)
        self.spending.settle(charge, outcome, usage)
        with self.lock:
            assert self.current is not None
            self.event("model_finished")
            if self.current.status == "CANCELLING" or outcome == "CANCELLED":
                self.event(
                    "finished", status="CANCELLED", outcome="CANCELLED", response=None, **usage
                )
            else:
                self.event(
                    "finished",
                    status="COMPLETED" if outcome == "COMPLETED" else "FAILED",
                    outcome=outcome,
                    response=response,
                    **usage,
                )
            self.save_terminal(prompt)
