"""Revision-bound snapshots of the Studio-editable parts of a project agent."""

import secrets
import sqlite3
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from difflib import unified_diff
from pathlib import Path
from typing import Any, Iterator

from pydantic import BaseModel, Field

from runtime.definitions import project_file, validate_name
from runtime.environment import environment
from runtime.storage import SQLiteStore

from .history import NO_EXPIRY
from .management import (
    ManagementError,
    atomic_replace,
    bounded,
    config_content,
    instructions_content,
    paths,
    reject_credentials,
    revision,
    snapshot,
    validate_model,
)
from .models import (
    AgentEditor,
    AgentVersionComparison,
    AgentVersionHistory,
    AgentVersionRestore,
    AgentVersionSummary,
    ConfigEdit,
    EditableSettings,
    InstructionsEdit,
    VersionSettingChange,
)

DIRECTORY = ".agent-state/studio-versions"
LIMIT = 40
KEY = "agent-versions:v1"


class Snapshot(AgentVersionSummary):
    settings: EditableSettings
    instructions: str | None = Field(max_length=32768)


class FileRevisions(BaseModel):
    config: str
    instructions: str | None


class Pending(BaseModel):
    before: FileRevisions
    after: FileRevisions
    target: Snapshot


class Journal(BaseModel):
    versions: list[Snapshot] = Field(default_factory=list, max_length=LIMIT)
    pending: Pending | None = None


@dataclass(frozen=True)
class AgentFiles:
    editor: AgentEditor
    raw: dict[str, Any]
    manifest: bytes
    config: bytes

    def revisions(self) -> FileRevisions:
        return FileRevisions(
            config=self.editor.config_revision, instructions=self.editor.instructions_revision
        )


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def describe(entry: Snapshot) -> AgentVersionSummary:
    return AgentVersionSummary.model_validate(
        entry.model_dump(include=set(AgentVersionSummary.model_fields))
    )


def matches(entry: Snapshot, editor: AgentEditor) -> bool:
    return entry.settings == editor.settings and entry.instructions == editor.instructions


def diff_instructions(before: str | None, after: str | None) -> str | None:
    if before is None or after is None:
        return None
    if before == after:
        return ""
    if before.splitlines() == after.splitlines():
        return "Line endings or final newline changed."
    return "\n".join(
        unified_diff(before.splitlines(), after.splitlines(), "Before", "After", lineterm="")
    )


class AgentVersions:
    def __init__(self, root: Path):
        self.root = root

    @contextmanager
    def store(self, name: str, *, create: bool = False) -> Iterator[SQLiteStore | None]:
        path = project_file(self.root, f"{DIRECTORY}/{validate_name(name)}.sqlite3")
        if not path.exists() and not create:
            yield None
            return
        if path.exists() and not path.is_file():
            raise ManagementError("Invalid local version database", 409)
        db = SQLiteStore(path)
        try:
            yield db
        finally:
            db.close()

    @staticmethod
    def read(db: SQLiteStore | None) -> tuple[str | int, Journal]:
        row = db.get(KEY) if db else None
        return (row[0], Journal.model_validate(row[1])) if row else (0, Journal())

    @staticmethod
    def write(db: SQLiteStore, journal: Journal, expected: str | int) -> str:
        return db.put(KEY, journal.model_dump(), expected, NO_EXPIRY)

    def files(self, name: str) -> AgentFiles:
        return AgentFiles(*snapshot(self.root, name))

    def require_settled(self, name: str) -> None:
        try:
            with self.store(name) as db:
                _, journal = self.read(db)
        except (OSError, sqlite3.Error):
            raise ManagementError("Unable to read local version history", 409) from None
        if journal.pending:
            raise ManagementError(
                "Open the Agent Editor to finish an interrupted version save", 409
            )

    def open_editor(self, name: str) -> AgentEditor:
        current = self.files(name)
        with self.store(name) as db:
            return self.settle(name, db, current)[0].editor

    def settle(
        self, name: str, db: SQLiteStore | None, current: AgentFiles
    ) -> tuple[AgentFiles, str | int, Journal]:
        token, journal = self.read(db)
        pending = journal.pending
        if pending is None or db is None:
            return current, token, journal
        actual = current.revisions()
        if actual.config not in (
            pending.before.config,
            pending.after.config,
        ) or actual.instructions not in (pending.before.instructions, pending.after.instructions):
            raise ManagementError(
                "Agent files changed outside Studio during a version save. Review the files locally.",
                409,
            )
        manifest_path, config_path, prompt_path = paths(self.root, name)
        if bounded(manifest_path) != current.manifest:
            raise ManagementError("Agent definition changed during a version save", 409)
        # Compute and validate all remaining writes before replacing either file.
        config = None
        if actual.config != pending.after.config:
            config = config_content(self.root, name, current.raw, pending.target.settings)
            if revision(current.manifest, config) != pending.after.config:
                raise ManagementError("Configuration changed during a version save", 409)
        instructions = None
        previous = None
        if actual.instructions != pending.after.instructions:
            assert pending.target.instructions is not None
            instructions = instructions_content(self.root, pending.target.instructions)
            previous = bounded(prompt_path, 131072)
            if (
                revision(current.manifest, previous) != actual.instructions
                or revision(current.manifest, instructions) != pending.after.instructions
            ):
                raise ManagementError("Instructions changed during a version save", 409)
        if config is not None:
            atomic_replace(config_path, config, current.config)
        if instructions is not None and previous is not None:
            atomic_replace(prompt_path, instructions, previous)
        current = self.files(name)
        if current.revisions() != pending.after:
            raise ManagementError("Agent files changed during a version save", 409)
        completed = pending.target.model_copy(update={"saved_at": utc_now()})
        journal = Journal(versions=[completed, *journal.versions][:LIMIT])
        return current, self.write(db, journal, token), journal

    def list(self, name: str) -> AgentVersionHistory:
        paths(self.root, name)
        with self.store(name) as db:
            _, journal = self.read(db)
        return AgentVersionHistory(
            versions=[describe(item) for item in journal.versions], capacity=LIMIT
        )

    @staticmethod
    def find(journal: Journal, ident: str) -> Snapshot:
        for entry in journal.versions:
            if entry.id == ident:
                return entry
        raise ManagementError("Agent version not found", 404)

    @staticmethod
    def preview_revision(current: AgentFiles, token: str | int, target: Snapshot) -> str:
        return revision(
            str(token).encode(),
            current.editor.config_revision.encode(),
            (current.editor.instructions_revision or "").encode(),
            target.id.encode(),
        )

    def compare(self, name: str, ident: str, against: str | None) -> AgentVersionComparison:
        current = self.files(name)
        with self.store(name) as db:
            token, journal = self.read(db)
        target = self.find(journal, ident)
        base = self.find(journal, against) if against else None
        reference = base if base is not None else current.editor
        env = environment(self.root)
        for entry in (reference, target):
            validate_model(entry.settings.model, env)
            if entry.instructions is not None:
                reject_credentials(entry.instructions, env)
        before, after = reference.settings.model_dump(), target.settings.model_dump()
        changes = [
            VersionSettingChange(field=key, before=before[key], after=value)
            for key, value in after.items()
            if before[key] != value
        ]
        diff = diff_instructions(reference.instructions, target.instructions)
        restorable = (
            base is None
            and journal.pending is None
            and (target.instructions is None or current.editor.instructions is not None)
            and bool(changes or diff)
        )
        return AgentVersionComparison(
            target=describe(target),
            base=describe(base) if base else None,
            settings=changes,
            instructions_diff=diff,
            restore_revision=self.preview_revision(current, token, target) if restorable else None,
        )

    def change(
        self, name: str, edit: ConfigEdit | InstructionsEdit | AgentVersionRestore
    ) -> AgentEditor:
        current = self.files(name)
        with ExitStack() as stack:
            db = stack.enter_context(self.store(name))
            current, token, journal = self.settle(name, db, current)
            editor = current.editor
            saved = Snapshot(
                id=secrets.token_hex(16),
                saved_at=utc_now(),
                change="baseline",
                settings=editor.settings,
                instructions=editor.instructions,
            )
            if isinstance(edit, ConfigEdit):
                if editor.config_revision != edit.revision:
                    raise ManagementError("Configuration changed; reload before saving", 409)
                target = saved.model_copy(
                    update={"settings": edit.settings, "change": "configuration"}
                )
            elif isinstance(edit, InstructionsEdit):
                if editor.instructions_revision != edit.revision:
                    raise ManagementError(
                        "Instructions changed or use a custom path; reload before saving", 409
                    )
                target = saved.model_copy(
                    update={"instructions": edit.instructions, "change": "instructions"}
                )
            else:
                selected = self.find(journal, edit.version)
                if edit.revision != self.preview_revision(current, token, selected):
                    raise ManagementError(
                        "Agent or history changed; compare the version again", 409
                    )
                if selected.instructions is not None and editor.instructions is None:
                    raise ManagementError("Current instructions use an overridden path", 409)
                target = saved.model_copy(
                    update={
                        "settings": selected.settings,
                        "instructions": selected.instructions
                        if selected.instructions is not None
                        else editor.instructions,
                        "change": "restore",
                        "restored_from": selected.id,
                    }
                )
            if matches(target, editor):
                return editor
            before = current.revisions()
            after = before.model_copy()
            if target.settings != editor.settings:
                updated = config_content(self.root, name, current.raw, target.settings)
                after.config = revision(current.manifest, updated)
            if target.instructions != editor.instructions:
                assert target.instructions is not None
                instructions = instructions_content(self.root, target.instructions)
                after.instructions = revision(current.manifest, instructions)
            recorded = journal.versions
            if not recorded or not matches(recorded[0], editor):
                recorded = [saved.model_copy(update={"id": secrets.token_hex(16)}), *recorded][
                    :LIMIT
                ]
            pending = Pending(before=before, after=after, target=target)
            if db is None:
                db = stack.enter_context(self.store(name, create=True))
                assert db is not None
            self.write(db, Journal(versions=recorded, pending=pending), token)
            return self.settle(name, db, self.files(name))[0].editor
