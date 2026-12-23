"""Transactional terminal run history and archives in the local SQLite store."""

from __future__ import annotations

import re
import time
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator, Literal, Mapping, cast

from runtime.definitions import project_file
from runtime.environment import environment
from runtime.storage import SQLiteStore

from .management import ManagementError, redact, reject_credentials
from .models import ArchiveBundle, HistorySettings, PlaygroundRun, RunHistory, RunRecord, RunSummary

PATH = ".agent-state/studio-runs.sqlite3"
PREFIX = "studio-run:"
ARCHIVE = "studio-archive:"
SETTINGS = "studio-history-settings"
ARCHIVE_CAPACITY = 2000
EXPORT_LIMIT = 1048576
NO_EXPIRY = 253402300799.0


class ArchiveFull(ManagementError):
    pass


def redact_record(record: RunRecord, env: Mapping[str, str]) -> RunRecord:
    response = record.run.response
    return record.model_copy(
        update={
            "prompt": redact(record.prompt, env),
            "run": record.run.model_copy(
                update={"response": None if response is None else redact(response, env)}
            ),
        }
    )


class History:
    def __init__(self, root: Path):
        self.root = root

    @contextmanager
    def store(self, create: bool = False) -> Iterator[SQLiteStore | None]:
        path = project_file(self.root, PATH)
        if not path.exists() and not create:
            yield None
            return
        store = SQLiteStore(path)
        try:
            # One transaction covers policy changes, moves and imports.
            store.db.execute("BEGIN IMMEDIATE")
            try:
                yield store
                store.db.execute("COMMIT")
            except BaseException:
                store.db.execute("ROLLBACK")
                raise
        finally:
            store.close()

    def write(self, store: SQLiteStore, key: str, payload: str) -> None:
        store.db.execute(
            "INSERT INTO records VALUES (?,?,?,?)",
            (key, uuid.uuid4().hex, payload, NO_EXPIRY),
        )

    def settings(self, store: SQLiteStore) -> HistorySettings:
        row = store.get(SETTINGS)
        return HistorySettings.model_validate(row[1]) if row else HistorySettings()

    def timestamp(self, record: RunRecord) -> float:
        try:
            dt = datetime.fromisoformat(record.saved_at)
        except ValueError:
            raise ManagementError("Invalid run timestamp", 422) from None
        if dt.tzinfo is None or dt.timestamp() > time.time() + 60:
            raise ManagementError("Invalid run timestamp", 422)
        return dt.timestamp()

    def check(self, record: RunRecord) -> None:
        self.timestamp(record)
        if (
            record.run.status not in ("COMPLETED", "FAILED", "CANCELLED")
            or not record.run.history_saved
        ):
            raise ManagementError("Only saved terminal runs may be stored", 422)

    def validate(self, record: RunRecord, env: Mapping[str, str]) -> None:
        self.check(record)
        reject_credentials(record.model_dump_json(), env)

    def decode(self, key: str, payload: str, prefix: str) -> RunRecord:
        """Accept text that matches a key saved later; readers redact it."""
        record = RunRecord.model_validate_json(payload)
        if key != prefix + record.run.run_id:
            raise ManagementError("Invalid stored run", 409)
        self.check(record)
        return record

    def iterate(self, store: SQLiteStore, prefix: str) -> Iterator[RunRecord]:
        for key, payload in store.db.execute(
            "SELECT key,payload FROM records WHERE substr(key,1,?)=?",
            (len(prefix), prefix),
        ):
            yield self.decode(key, payload, prefix)

    def records(self, store: SQLiteStore, prefix: str) -> list[RunRecord]:
        # Include expired Phase 8 rows before applying the configured policy.
        return sorted(
            self.iterate(store, prefix),
            key=lambda r: (self.timestamp(r), r.run.run_id),
            reverse=True,
        )

    def lookup(self, store: SQLiteStore, prefix: str, ident: str) -> RunRecord | None:
        key = prefix + self.key(ident)
        row = store.db.execute("SELECT payload FROM records WHERE key=?", (key,)).fetchone()
        return self.decode(key, row[0], prefix) if row else None

    def archive_count(self, store: SQLiteStore) -> int:
        return int(
            store.db.execute(
                "SELECT COUNT(*) FROM records WHERE substr(key,1,?)=?", (len(ARCHIVE), ARCHIVE)
            ).fetchone()[0]
        )

    def move(self, store: SQLiteStore, records: list[RunRecord]) -> None:
        if not records:
            return
        existing = {r.run.run_id: self.lookup(store, ARCHIVE, r.run.run_id) for r in records}
        if self.archive_count(store) + sum(r is None for r in existing.values()) > ARCHIVE_CAPACITY:
            raise ArchiveFull("Archive is full; export and delete archived runs first", 409)
        for record in records:
            ident = record.run.run_id
            if existing[ident] is not None:
                if existing[ident] != record:
                    raise ManagementError("Conflicting archived run ID", 409)
            else:
                self.write(store, ARCHIVE + ident, record.model_dump_json())
            store.db.execute("DELETE FROM records WHERE key=?", (PREFIX + ident,))

    def maintain(self, store: SQLiteStore, settings: HistorySettings, reserve: int = 0) -> None:
        cutoff = time.time() - settings.retention_days * 86400
        records = self.records(store, PREFIX)
        expired = [r for r in records if self.timestamp(r) <= cutoff]
        remaining = [r for r in records if self.timestamp(r) > cutoff]
        overflow = remaining[settings.capacity - reserve :]
        if settings.auto_archive:
            self.move(store, expired + overflow)
        else:
            if overflow:
                raise ManagementError("Run history is full; archive or delete old runs first", 409)
            for record in expired:
                store.db.execute("DELETE FROM records WHERE key=?", (PREFIX + record.run.run_id,))

    def preflight(self) -> None:
        with self.store(create=True) as store:
            assert store is not None
            self.maintain(store, self.settings(store), reserve=1)

    def save(self, run: PlaygroundRun, prompt: str) -> None:
        record = RunRecord(saved_at=datetime.now(timezone.utc).isoformat(), prompt=prompt, run=run)
        self.validate(record, environment(self.root))
        with self.store(create=True) as store:
            assert store is not None
            self.maintain(store, self.settings(store), reserve=1)
            if store.get(ARCHIVE + run.run_id):
                raise ManagementError("Run ID already archived", 409)
            self.write(store, PREFIX + run.run_id, record.model_dump_json())

    def replace_interrupted(self, run: PlaygroundRun, prompt: str) -> None:
        """Settle a pre-dispatch marker, never create or replay a request."""
        record = RunRecord(saved_at=datetime.now(timezone.utc).isoformat(), prompt=prompt, run=run)
        env = environment(self.root)
        self.validate(record, env)
        with self.store(create=True) as store:
            assert store is not None
            previous = self.lookup(store, PREFIX, run.run_id)
            if (
                previous is None
                or previous.run.outcome != "INTERRUPTED"
                or previous.prompt != prompt
            ):
                raise ManagementError("Run recovery marker unavailable", 409)
            store.db.execute("DELETE FROM records WHERE key=?", (PREFIX + run.run_id,))
            self.write(store, PREFIX + run.run_id, record.model_dump_json())

    def update_settings(self, settings: HistorySettings) -> None:
        with self.store(create=True) as store:
            assert store is not None
            self.maintain(store, settings)
            store.db.execute("DELETE FROM records WHERE key=?", (SETTINGS,))
            self.write(store, SETTINGS, settings.model_dump_json())

    def visible(self, store: SQLiteStore, settings: HistorySettings) -> list[RunRecord]:
        cutoff = time.time() - settings.retention_days * 86400
        return [
            r
            for r in self.records(store, PREFIX)
            if settings.auto_archive or self.timestamp(r) > cutoff
        ]

    def latest(self) -> PlaygroundRun | None:
        with self.store() as store:
            if store is None:
                return None
            settings = self.settings(store)
            if settings.auto_archive:
                try:
                    self.maintain(store, settings)
                except ArchiveFull:
                    pass
            records = self.visible(store, settings)
            return redact_record(records[0], environment(self.root)).run if records else None

    def summaries(self, records: Iterator[RunRecord] | list[RunRecord]) -> list[RunSummary]:
        summaries = [
            RunSummary(
                run_id=r.run.run_id,
                saved_at=r.saved_at,
                agent=r.run.agent,
                provider=r.run.provider,
                model=r.run.model,
                status=cast(Literal["COMPLETED", "FAILED", "CANCELLED"], r.run.status),
                elapsed_ms=r.run.elapsed_ms,
                input_tokens=r.run.input_tokens,
                output_tokens=r.run.output_tokens,
            )
            for r in records
        ]
        return sorted(
            summaries,
            key=lambda r: (datetime.fromisoformat(r.saved_at).timestamp(), r.run_id),
            reverse=True,
        )

    def list(self) -> RunHistory:
        with self.store() as store:
            settings = self.settings(store) if store else HistorySettings()
            if store and settings.auto_archive:
                try:
                    self.maintain(store, settings)
                except ArchiveFull:
                    # Keep pending runs accessible so the user can free archive space.
                    pass
            return RunHistory(
                retention_days=settings.retention_days,
                capacity=settings.capacity,
                auto_archive=settings.auto_archive,
                archive_capacity=ARCHIVE_CAPACITY,
                runs=self.summaries(self.visible(store, settings)) if store else [],
                archived_runs=self.summaries(self.iterate(store, ARCHIVE)) if store else [],
            )

    def analytics_records(self, *, archived: bool = False) -> Iterator[RunRecord]:
        with self.store() as store:
            if store is not None:
                if archived:
                    yield from self.iterate(store, ARCHIVE)
                else:
                    yield from self.visible(store, self.settings(store))

    def key(self, run_id: str) -> str:
        if not re.fullmatch(r"[a-f0-9]{32}", run_id):
            raise ManagementError("Run not found", 404)
        return run_id

    def select(self, records: list[RunRecord], ids: list[str]) -> list[RunRecord]:
        lookup = {r.run.run_id: r for r in records}
        unique = dict.fromkeys(self.key(i) for i in ids)
        if any(i not in lookup for i in unique):
            raise ManagementError("Selected run not found", 404)
        return [lookup[i] for i in unique]

    def detail(self, run_id: str) -> RunRecord:
        env = environment(self.root)
        with self.store() as store:
            if store:
                record = self.lookup(store, PREFIX, run_id)
                settings = self.settings(store)
                if record and (
                    settings.auto_archive
                    or self.timestamp(record) > time.time() - settings.retention_days * 86400
                ):
                    return redact_record(record, env)
                archived = self.lookup(store, ARCHIVE, run_id)
                if archived:
                    return redact_record(archived, env)
        raise ManagementError("Run not found", 404)

    def delete(self, run_id: str) -> None:
        with self.store() as store:
            if store:
                settings = self.settings(store)
                record = self.lookup(store, PREFIX, run_id)
                if record and (
                    settings.auto_archive
                    or self.timestamp(record) > time.time() - settings.retention_days * 86400
                ):
                    store.db.execute("DELETE FROM records WHERE key=?", (PREFIX + run_id,))
                    return
                if self.lookup(store, ARCHIVE, run_id):
                    store.db.execute("DELETE FROM records WHERE key=?", (ARCHIVE + run_id,))
                    return
        raise ManagementError("Run not found", 404)

    def archive(self, ids: list[str]) -> None:
        with self.store() as store:
            if store:
                self.move(store, self.select(self.visible(store, self.settings(store)), ids))
                return
        raise ManagementError("Run not found", 404)

    def export(self, ids: list[str]) -> ArchiveBundle:
        env = environment(self.root)
        with self.store() as store:
            records: list[RunRecord] = []
            size = 32
            for ident in dict.fromkeys(ids):
                record = self.lookup(store, ARCHIVE, ident) if store else None
                if record is None:
                    raise ManagementError("Selected run not found", 404)
                self.validate(record, env)
                size += len(record.model_dump_json().encode()) + 1
                if size > EXPORT_LIMIT:
                    raise ManagementError("Export is too large; select fewer runs", 413)
                records.append(record)
            bundle = ArchiveBundle(version=1, records=records)
            if len(bundle.model_dump_json().encode()) > EXPORT_LIMIT:
                raise ManagementError("Export is too large; select fewer runs", 413)
            return bundle

    def import_bundle(self, bundle: ArchiveBundle) -> None:
        with self.store(create=True) as store:
            assert store is not None
            existing: dict[str, RunRecord] = {}
            additions: list[RunRecord] = []
            env = environment(self.root)
            for record in bundle.records:
                self.validate(record, env)
                ident = record.run.run_id
                previous = (
                    existing.get(ident)
                    or self.lookup(store, PREFIX, ident)
                    or self.lookup(store, ARCHIVE, ident)
                )
                if previous:
                    if previous != record:
                        raise ManagementError("Conflicting run ID in archive import", 409)
                    continue
                existing[ident] = record
                additions.append(record)
            if self.archive_count(store) + len(additions) > ARCHIVE_CAPACITY:
                raise ManagementError("Archive is full", 409)
            for record in additions:
                self.write(store, ARCHIVE + record.run.run_id, record.model_dump_json())
