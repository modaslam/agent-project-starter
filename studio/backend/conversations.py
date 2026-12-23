"""Persistent local conversations with explicitly requested text-only turns."""

import hmac
import json
import re
import secrets
import time
from contextlib import contextmanager, nullcontext
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator

from pydantic import BaseModel, ConfigDict, Field

from runtime.config import PAID_PROVIDERS
from runtime.definitions import project_file, validate_name
from runtime.environment import environment
from runtime.storage import SQLiteStore

from .history import NO_EXPIRY, History, redact_record
from .management import ManagementError, redact, reject_credentials
from .models import (
    ConversationChange,
    ConversationCreate,
    ConversationIndex,
    ConversationSend,
    ConversationSummary,
    ConversationThread,
    PlaygroundEvent,
    PlaygroundRun,
    RunRecord,
)
from .playground import Playground, RunAccess, prepare, text_turn
from .service import agent_names

PATH = ".agent-state/studio-conversations.sqlite3"
PREFIX = "conversation:"
CAPACITY = 64
RUN_CAPACITY = 32
MAX_BYTES = 1048576


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


class Notebook(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    id: str = Field(pattern=r"^[a-f0-9]{32}$")
    agent: str = Field(min_length=1, max_length=64)
    title: str = Field(min_length=1, max_length=120)
    created_at: str = Field(max_length=40)
    updated_at: str = Field(max_length=40)
    archived: bool = False
    runs: list[RunRecord] = Field(max_length=RUN_CAPACITY)


class Conversations:
    def __init__(self, root: Path, history: History):
        self.root = root
        self.history = history

    @contextmanager
    def store(self, create: bool = False) -> Iterator[SQLiteStore | None]:
        path = project_file(self.root, PATH)
        if not path.exists() and not create:
            yield None
            return
        if path.exists() and not path.is_file():
            raise ManagementError("Invalid local conversation database", 409)
        db = SQLiteStore(path)
        try:
            yield db
        finally:
            db.close()

    def key(self, ident: str) -> str:
        if not re.fullmatch(r"[a-f0-9]{32}", ident):
            raise ManagementError("Conversation not found", 404)
        return PREFIX + ident

    @staticmethod
    def check_title(value: str) -> str:
        title = value.strip()
        if not title or any(ord(c) < 32 for c in title):
            raise ManagementError("Enter a nonempty conversation title")
        return title

    def title(self, value: str) -> str:
        title = self.check_title(value)
        reject_credentials(title, environment(self.root))
        return title

    def validate(self, notebook: Notebook) -> None:
        self.check(notebook)
        reject_credentials(notebook.model_dump_json(), environment(self.root))

    def check(self, notebook: Notebook) -> None:
        validate_name(notebook.agent)
        self.check_title(notebook.title)
        for timestamp in (notebook.created_at, notebook.updated_at):
            if datetime.fromisoformat(timestamp).tzinfo is None:
                raise ManagementError("Invalid conversation timestamp", 409)
        ids = set()
        for record in notebook.runs:
            self.history.check(record)
            if record.run.agent != notebook.agent or record.run.run_id in ids:
                raise ManagementError("Invalid conversation run association", 409)
            ids.add(record.run.run_id)
        if len(notebook.model_dump_json().encode()) > MAX_BYTES:
            raise ManagementError("Conversation exceeds its local size limit", 409)

    def load(self, db: SQLiteStore | None, ident: str) -> tuple[str, Notebook]:
        row = db.get(self.key(ident)) if db else None
        if not row:
            raise ManagementError("Conversation not found", 404)
        revision, raw = row
        notebook = Notebook.model_validate(raw)
        if notebook.id != ident:
            raise ManagementError("Invalid conversation ID", 409)
        self.check(notebook)
        return revision, notebook

    def view(self, notebook: Notebook) -> Notebook:
        """Copy for display; stored text may match a key that was saved later."""
        env = environment(self.root)
        return notebook.model_copy(
            update={
                "title": redact(notebook.title, env),
                "runs": [redact_record(record, env) for record in notebook.runs],
            }
        )

    def summary(self, notebook: Notebook) -> ConversationSummary:
        return ConversationSummary(
            id=notebook.id,
            agent=notebook.agent,
            title=notebook.title,
            created_at=notebook.created_at,
            updated_at=notebook.updated_at,
            archived=notebook.archived,
            run_count=len(notebook.runs),
        )

    def detail(self, revision: str, notebook: Notebook) -> ConversationThread:
        notebook = self.view(notebook)
        return ConversationThread(
            **self.summary(notebook).model_dump(), revision=revision, runs=notebook.runs
        )

    def list(self) -> ConversationIndex:
        with self.store() as db:
            keys = db.keys(PREFIX) if db else []
            if len(keys) > CAPACITY:
                raise ManagementError("Conversation database exceeds local capacity", 409)
            summaries = [
                self.summary(self.view(self.load(db, key[len(PREFIX) :])[1])) for key in keys
            ]
        summaries.sort(
            key=lambda item: (datetime.fromisoformat(item.updated_at), item.id), reverse=True
        )
        return ConversationIndex(threads=summaries, capacity=CAPACITY, run_capacity=RUN_CAPACITY)

    def analytics_records(self) -> Iterator[RunRecord]:
        with self.store() as db:
            keys = db.keys(PREFIX) if db else []
            if len(keys) > CAPACITY:
                raise ManagementError("Conversation database exceeds local capacity", 409)
            for key in keys:
                yield from self.load(db, key[len(PREFIX) :])[1].runs

    def get(self, ident: str) -> ConversationThread:
        with self.store() as db:
            return self.detail(*self.load(db, ident))

    def send(
        self,
        ident: str,
        request: ConversationSend,
        playground: Playground,
        access: RunAccess = nullcontext,
    ) -> ConversationThread:
        """Reserve durable intent under the locks, then release them for inference."""
        with access(), self.store() as db:
            playground.require_idle()
            revision, notebook = self.load(db, ident)
            assert db is not None
            if revision != request.revision or notebook.archived:
                raise ManagementError("Restore or refresh the conversation before sending", 409)
            if len(notebook.runs) >= RUN_CAPACITY:
                raise ManagementError("Conversation turn capacity reached", 409)
            prepared = prepare(self.root, notebook.agent, playground.revision_key)
            plan = prepared.plan
            if not hmac.compare_digest(plan.revision, request.plan_revision):
                raise ManagementError("Agent settings changed; review the run plan again", 409)
            if not plan.ready:
                raise ManagementError("Configure the agent's model and provider first", 409)
            if plan.provider in PAID_PROVIDERS and not request.approve_paid:
                raise ManagementError("Explicit paid-run approval is required", 403)
            prompt = request.prompt
            if not prompt.strip() or "\0" in prompt:
                raise ManagementError("Enter a nonempty message")
            messages: list[dict[str, str]] = []
            for record in notebook.runs:
                if record.run.status == "COMPLETED" and record.run.response:
                    messages.extend(
                        [
                            {"role": "user", "content": record.prompt},
                            {"role": "assistant", "content": record.run.response},
                        ]
                    )
            messages.append({"role": "user", "content": prompt})
            for message in messages:
                if any(secret in message["content"] for secret in prepared.secrets):
                    raise ManagementError("Conversation messages must not contain credentials")
            payload = json.dumps([prepared.instructions, messages], ensure_ascii=True)
            reject_credentials(payload, environment(self.root))
            if len(payload.encode()) > plan.max_context_bytes:
                raise ManagementError(
                    "Conversation exceeds the context limit; start a new conversation"
                )
            started = time.monotonic()
            run = PlaygroundRun(
                response_format=plan.response_format,
                run_id=secrets.token_hex(16),
                agent=notebook.agent,
                provider=plan.provider,
                model=plan.model,
                status="FAILED",
                outcome="INTERRUPTED",
                history_saved=True,
                events=[PlaygroundEvent(stage="accepted", elapsed_ms=0)],
            )
            record = RunRecord(saved_at=now(), prompt=prompt, run=run)
            notebook.runs.append(record)
            notebook.updated_at = record.saved_at
            self.validate(notebook)
            # Reserve enough local storage for the bounded response before a paid request.
            if len(notebook.model_dump_json().encode()) + 65536 * 6 + 2048 > MAX_BYTES:
                raise ManagementError(
                    "Conversation storage limit reached; start a new conversation", 409
                )
            charge = playground.spending.reserve(
                plan.provider,
                plan.cost,
                [message["content"] for message in messages],
                plan.max_output_tokens,
            )
            try:
                revision = db.put(
                    self.key(ident), notebook.model_dump(mode="json"), revision, NO_EXPIRY
                )
            except BaseException:
                playground.spending.release(charge)
                raise
            model_started = round((time.monotonic() - started) * 1000, 2)
            activity = playground.begin(notebook.agent, ident)
        try:
            # Other Studio pages stay usable while the provider responds.
            outcome, response, usage = (
                playground.live.execute(prepared, messages, run.run_id, "conversation", ident)
                if request.stream
                else text_turn(prepared, messages)
            )
            playground.spending.settle(charge, outcome, usage)
            with access(), self.store() as db:
                assert db is not None
                elapsed = round((time.monotonic() - started) * 1000, 2)
                record.run = run.model_copy(
                    update={
                        "status": "COMPLETED"
                        if outcome == "COMPLETED"
                        else "CANCELLED"
                        if outcome == "CANCELLED"
                        else "FAILED",
                        "outcome": outcome,
                        "response": response,
                        "elapsed_ms": elapsed,
                        "events": [
                            *run.events,
                            PlaygroundEvent(stage="model_started", elapsed_ms=model_started),
                            *(
                                playground.live.cancellation_events(started)
                                if request.stream
                                else []
                            ),
                            PlaygroundEvent(stage="model_finished", elapsed_ms=elapsed),
                            PlaygroundEvent(stage="finished", elapsed_ms=elapsed),
                        ],
                        **usage,
                    }
                )
                record.saved_at = now()
                notebook.updated_at = record.saved_at
                self.validate(notebook)
                revision = db.put(
                    self.key(ident), notebook.model_dump(mode="json"), revision, NO_EXPIRY
                )
                return self.detail(revision, notebook)
        finally:
            playground.finish(activity)

    def source_record(self, agent: str, run_id: str) -> RunRecord:
        record = self.history.detail(run_id)
        if record.run.agent != agent:
            raise ManagementError("Select a saved run belonging to the conversation agent", 409)
        return record

    def create(self, request: ConversationCreate) -> ConversationThread:
        validate_name(request.agent)
        runs = [self.source_record(request.agent, request.run_id)] if request.run_id else []
        if not runs and request.agent not in agent_names(self.root):
            raise ManagementError(
                "Agent not found; select a saved run to create a historical conversation", 404
            )
        timestamp = now()
        notebook = Notebook(
            id=secrets.token_hex(16),
            agent=request.agent,
            title=self.title(request.title),
            created_at=timestamp,
            updated_at=timestamp,
            runs=runs,
        )
        self.validate(notebook)
        with self.store(create=True) as db:
            assert db is not None
            if len(db.keys(PREFIX)) >= CAPACITY:
                raise ManagementError("Conversation capacity reached; delete a notebook first", 409)
            revision = db.put(self.key(notebook.id), notebook.model_dump(mode="json"), 0, NO_EXPIRY)
        return self.detail(revision, notebook)

    def change(self, ident: str, request: ConversationChange) -> ConversationThread | None:
        with self.store() as db:
            revision, notebook = self.load(db, ident)
            assert db is not None
            if revision != request.revision:
                raise ManagementError("Conversation changed; refresh before editing", 409)
            if request.action == "delete":
                if request.confirmation != self.view(notebook).title:
                    raise ManagementError("Enter the exact conversation title to confirm deletion")
                db.delete(self.key(ident), revision)
                return None
            if request.action == "restore":
                if not notebook.archived:
                    raise ManagementError("Conversation is already active", 409)
                notebook.archived = False
            elif notebook.archived:
                raise ManagementError("Restore the conversation before editing", 409)
            elif request.action == "archive":
                notebook.archived = True
            elif request.action == "rename":
                notebook.title = self.title(request.title or "")
            elif request.action == "append":
                if not request.run_id:
                    raise ManagementError("Select a saved run")
                if any(record.run.run_id == request.run_id for record in notebook.runs):
                    raise ManagementError("Run already exists in this conversation", 409)
                if len(notebook.runs) >= RUN_CAPACITY:
                    raise ManagementError(
                        "Conversation run capacity reached; create another notebook", 409
                    )
                notebook.runs.append(self.source_record(notebook.agent, request.run_id))
            notebook.updated_at = now()
            self.validate(notebook)
            updated = db.put(self.key(ident), notebook.model_dump(mode="json"), revision, NO_EXPIRY)
            return self.detail(updated, notebook)
