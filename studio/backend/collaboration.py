"""Human-directed, bounded text contributions, without an agent scheduler."""

import hmac
import json
import re
import secrets
import time
from contextlib import contextmanager, nullcontext
from datetime import datetime
from pathlib import Path
from typing import Iterator

from pydantic import BaseModel, ConfigDict, Field

from runtime.config import PAID_PROVIDERS
from runtime.definitions import project_file, validate_name
from runtime.environment import environment
from runtime.storage import SQLiteStore

from .conversations import now
from .history import NO_EXPIRY, redact_record
from .management import ManagementError, redact, reject_credentials
from .models import (
    CollaborationCreate,
    CollaborationDelete,
    CollaborationDetail,
    CollaborationIndex,
    CollaborationMember,
    CollaborationRun,
    CollaborationSummary,
    PlaygroundEvent,
    PlaygroundRun,
    RunRecord,
    WorkflowEdge,
    WorkflowPosition,
)
from .playground import Playground, RunAccess, prepare, text_turn
from .service import agent_names
from .workflow import validate_handoffs, validate_layout

PATH = ".agent-state/studio-collaboration.sqlite3"
PREFIX = "collaboration:"
CAPACITY = 32
MAX_BYTES = 2 * 1024 * 1024


class Session(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    id: str = Field(pattern=r"^[a-f0-9]{32}$")
    title: str = Field(min_length=1, max_length=120)
    objective: str = Field(min_length=1, max_length=4000)
    created_at: str = Field(max_length=40)
    updated_at: str = Field(max_length=40)
    members: list[CollaborationMember] = Field(min_length=2, max_length=4)
    handoffs: list[WorkflowEdge] | None = Field(default=None, max_length=6)
    layout: list[WorkflowPosition | None] | None = Field(default=None, max_length=4)


class Collaborations:
    def __init__(self, root: Path, playground: Playground):
        self.root = root
        self.playground = playground

    @contextmanager
    def store(self, create: bool = False) -> Iterator[SQLiteStore | None]:
        path = project_file(self.root, PATH)
        if not path.exists() and not create:
            yield None
            return
        if path.exists() and not path.is_file():
            raise ManagementError("Invalid local collaboration database", 409)
        db = SQLiteStore(path)
        try:
            yield db
        finally:
            db.close()

    @staticmethod
    def key(ident: str) -> str:
        if not re.fullmatch(r"[a-f0-9]{32}", ident):
            raise ManagementError("Collaboration not found", 404)
        return PREFIX + ident

    def validate(self, session: Session) -> None:
        self.check(session)
        env = environment(self.root)
        # Check raw text too: JSON escaping could hide a multi-line or quoted key.
        reject_credentials(session.title + "\n" + session.objective, env)
        for member in session.members:
            reject_credentials(member.role + "\n" + member.responsibility, env)
        reject_credentials(session.model_dump_json(), env)

    def check(self, session: Session) -> None:
        validate_handoffs(session.handoffs, len(session.members))
        validate_layout(session.layout, len(session.members))
        if not session.title.strip() or not session.objective.strip():
            raise ManagementError("Enter a title and shared objective")
        if any(ord(c) < 32 for c in session.title):
            raise ManagementError("Enter a single-line title")
        roles = set()
        ids = set()
        for member in session.members:
            validate_name(member.agent)
            role = member.role.strip().casefold()
            if (
                not role
                or role in roles
                or not member.responsibility.strip()
                or any(ord(c) < 32 for c in member.role)
            ):
                raise ManagementError("Enter unique role names and nonempty responsibilities")
            roles.add(role)
            if member.record:
                self.playground.history.check(member.record)
                run = member.record.run
                if run.agent != member.agent or run.run_id in ids:
                    raise ManagementError("Invalid collaboration contribution", 409)
                ids.add(run.run_id)
        for timestamp in (session.created_at, session.updated_at):
            if datetime.fromisoformat(timestamp).tzinfo is None:
                raise ManagementError("Invalid collaboration timestamp", 409)
        payload = session.model_dump_json()
        if "\0" in session.objective or any("\0" in m.responsibility for m in session.members):
            raise ManagementError("Invalid collaboration text")
        if len(payload.encode()) > MAX_BYTES:
            raise ManagementError("Collaboration exceeds its storage limit", 409)

    def load(self, db: SQLiteStore | None, ident: str) -> tuple[str, Session]:
        row = db.get(self.key(ident)) if db else None
        if not row:
            raise ManagementError("Collaboration not found", 404)
        revision, raw = row
        session = Session.model_validate(raw)
        if session.id != ident:
            raise ManagementError("Invalid collaboration ID", 409)
        self.check(session)
        return revision, session

    def view(self, session: Session) -> Session:
        """Copy for display; stored text may match a key that was saved later."""
        env = environment(self.root)
        return session.model_copy(
            update={
                "title": redact(session.title, env),
                "objective": redact(session.objective, env),
                "members": [
                    member.model_copy(
                        update={
                            "role": redact(member.role, env),
                            "responsibility": redact(member.responsibility, env),
                            "record": redact_record(member.record, env) if member.record else None,
                        }
                    )
                    for member in session.members
                ],
            }
        )

    @staticmethod
    def summary(session: Session) -> CollaborationSummary:
        return CollaborationSummary(
            id=session.id,
            title=session.title,
            created_at=session.created_at,
            updated_at=session.updated_at,
            role_count=len(session.members),
            attempted_count=sum(m.record is not None for m in session.members),
            completed_count=sum(
                m.record is not None and m.record.run.status == "COMPLETED" for m in session.members
            ),
        )

    def detail(self, revision: str, session: Session) -> CollaborationDetail:
        session = self.view(session)
        return CollaborationDetail(
            **self.summary(session).model_dump(),
            objective=session.objective,
            members=session.members,
            revision=revision,
            handoffs=session.handoffs,
            layout=session.layout,
        )

    def list(self) -> CollaborationIndex:
        with self.store() as db:
            keys = db.keys(PREFIX) if db else []
            if len(keys) > CAPACITY:
                raise ManagementError("Collaboration capacity exceeded", 409)
            sessions = [
                self.summary(self.view(self.load(db, key[len(PREFIX) :])[1])) for key in keys
            ]
        sessions.sort(key=lambda item: (item.updated_at, item.id), reverse=True)
        return CollaborationIndex(sessions=sessions, capacity=CAPACITY)

    def analytics_records(self) -> Iterator[RunRecord]:
        with self.store() as db:
            keys = db.keys(PREFIX) if db else []
            if len(keys) > CAPACITY:
                raise ManagementError("Collaboration capacity exceeded", 409)
            for key in keys:
                for member in self.load(db, key[len(PREFIX) :])[1].members:
                    if member.record is not None:
                        yield member.record

    def get(self, ident: str) -> CollaborationDetail:
        with self.store() as db:
            return self.detail(*self.load(db, ident))

    def build_session(self, request: CollaborationCreate) -> Session:
        if not request.title.strip() or not request.objective.strip():
            raise ManagementError("Enter a title and shared objective")
        timestamp = now()
        session = Session(
            id=secrets.token_hex(16),
            title=request.title.strip(),
            objective=request.objective.strip(),
            created_at=timestamp,
            updated_at=timestamp,
            members=[CollaborationMember(**member.model_dump()) for member in request.assignments],
            handoffs=request.handoffs,
            layout=request.layout,
        )
        self.validate(session)
        return session

    def create(self, request: CollaborationCreate) -> CollaborationDetail:
        agents = agent_names(self.root)
        if any(member.agent not in agents for member in request.assignments):
            raise ManagementError("Select registered agents", 404)
        session = self.build_session(request)
        with self.store(create=True) as db:
            assert db is not None
            if len(db.keys(PREFIX)) >= CAPACITY:
                raise ManagementError("Collaboration capacity reached; delete a session first", 409)
            revision = db.put(self.key(session.id), session.model_dump(mode="json"), 0, NO_EXPIRY)
        return self.detail(revision, session)

    def delete(self, ident: str, request: CollaborationDelete) -> CollaborationIndex:
        self.playground.require_settled(ident)
        with self.store() as db:
            revision, session = self.load(db, ident)
            assert db is not None
            if revision != request.revision or request.confirmation != self.view(session).title:
                raise ManagementError("Refresh and enter the exact collaboration title", 409)
            db.delete(self.key(ident), revision)
        return self.list()

    def contribute(
        self, ident: str, request: CollaborationRun, access: RunAccess = nullcontext
    ) -> CollaborationDetail:
        """One user-selected role, one explicitly approved request, never a chain."""
        playground = self.playground
        with access(), self.store() as db:
            playground.require_idle()
            revision, session = self.load(db, ident)
            assert db is not None
            if revision != request.revision:
                raise ManagementError("Collaboration changed; refresh before sending", 409)
            if request.member >= len(session.members):
                raise ManagementError("Role not found", 404)
            member = session.members[request.member]
            if member.record is not None:
                raise ManagementError("This role already has an attempt; no automatic replay", 409)
            for edge in session.handoffs or []:
                if edge.target == request.member:
                    predecessor = session.members[edge.source].record
                    if predecessor is None or predecessor.run.status != "COMPLETED":
                        raise ManagementError("Complete the required predecessor roles first", 409)
            prepared = prepare(self.root, member.agent, playground.revision_key)
            plan = prepared.plan
            if not hmac.compare_digest(plan.revision, request.plan_revision):
                raise ManagementError("Agent settings changed; review the run plan again", 409)
            if not plan.ready:
                raise ManagementError("Configure the agent's model and provider first", 409)
            if plan.provider in PAID_PROVIDERS and not request.approve_paid:
                raise ManagementError("Explicit paid-run approval is required", 403)
            prompt = request.prompt
            if not prompt.strip() or "\0" in prompt:
                raise ManagementError("Enter a nonempty contribution prompt")
            if any(secret in prompt for secret in prepared.secrets):
                raise ManagementError("Contribution must not contain credentials")
            messages = [{"role": "user", "content": prompt}]
            reject_credentials(prompt, environment(self.root))
            payload = json.dumps([prepared.instructions, messages], ensure_ascii=True)
            reject_credentials(payload, environment(self.root))
            if len(payload.encode()) > plan.max_context_bytes:
                raise ManagementError("Contribution exceeds the context limit")
            started = time.monotonic()
            run = PlaygroundRun(
                run_id=secrets.token_hex(16),
                agent=member.agent,
                provider=plan.provider,
                model=plan.model,
                response_format=plan.response_format,
                status="FAILED",
                outcome="INTERRUPTED",
                history_saved=True,
                events=[PlaygroundEvent(stage="accepted", elapsed_ms=0)],
            )
            member.record = RunRecord(saved_at=now(), prompt=prompt, run=run)
            session.updated_at = now()
            self.validate(session)
            if len(session.model_dump_json().encode()) + 65536 * 6 + 2048 > MAX_BYTES:
                raise ManagementError("Collaboration storage limit reached", 409)
            charge = playground.spending.reserve(
                plan.provider, plan.cost, [prompt], plan.max_output_tokens
            )
            try:
                revision = db.put(
                    self.key(ident), session.model_dump(mode="json"), revision, NO_EXPIRY
                )
            except BaseException:
                playground.spending.release(charge)
                raise
            model_started = round((time.monotonic() - started) * 1000, 2)
            activity = playground.begin(member.agent, ident)
        try:
            # Other Studio pages stay usable while the provider responds.
            outcome, response, usage = (
                playground.live.execute(
                    prepared, messages, run.run_id, "collaboration", ident, request.member
                )
                if request.stream
                else text_turn(prepared, messages)
            )
            playground.spending.settle(charge, outcome, usage)
            with access(), self.store() as db:
                assert db is not None
                elapsed = round((time.monotonic() - started) * 1000, 2)
                member.record.run = run.model_copy(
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
                member.record.saved_at = now()
                session.updated_at = member.record.saved_at
                self.validate(session)
                revision = db.put(
                    self.key(ident), session.model_dump(mode="json"), revision, NO_EXPIRY
                )
                return self.detail(revision, session)
        finally:
            playground.finish(activity)
