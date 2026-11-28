"""Terminal Playground snapshots in a separate, gitignored SQLite store."""

import re
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator, Literal, cast

from runtime.definitions import project_file
from runtime.environment import environment
from runtime.storage import SQLiteStore

from .management import ManagementError, reject_credentials
from .models import PlaygroundRun, RunHistory, RunRecord, RunSummary

PATH = ".agent-state/studio-runs.sqlite3"
PREFIX = "studio-run:"
RETENTION_DAYS = 90
CAPACITY = 200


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
            yield store
        finally:
            store.close()

    def preflight(self) -> None:
        with self.store(create=True) as store:
            assert store is not None
            store.purge(PREFIX)
            if len(store.keys(PREFIX)) >= CAPACITY:
                raise ManagementError(
                    "Run history is full; delete an old run before starting another", 409
                )

    def save(self, run: PlaygroundRun, prompt: str) -> None:
        if run.status not in ("COMPLETED", "FAILED", "CANCELLED"):
            raise ValueError("Only terminal runs may be saved")
        record = RunRecord(saved_at=datetime.now(timezone.utc).isoformat(), prompt=prompt, run=run)
        reject_credentials(record.model_dump_json(), environment(self.root))
        with self.store(create=True) as store:
            assert store is not None
            store.purge(PREFIX)
            if len(store.keys(PREFIX)) >= CAPACITY:
                raise ManagementError("Run history is full", 409)
            store.put(
                PREFIX + run.run_id,
                record.model_dump(mode="json"),
                expected=0,
                ttl=RETENTION_DAYS * 86400,
            )

    def read_record(self, store: SQLiteStore, key: str) -> tuple[str, RunRecord] | None:
        row = store.get(key)
        if row is None:
            return None
        rev, data = row
        record = RunRecord.model_validate(data)
        if key != PREFIX + record.run.run_id or record.run.status not in (
            "COMPLETED",
            "FAILED",
            "CANCELLED",
        ):
            raise ManagementError("Invalid stored run", 409)
        reject_credentials(record.model_dump_json(), environment(self.root))
        return rev, record

    def records(self) -> list[RunRecord]:
        with self.store() as store:
            if store is None:
                return []
            keys = store.keys(PREFIX)
            if len(keys) > CAPACITY:
                raise ManagementError("Run history exceeds local capacity", 409)
            records = [row[1] for key in keys if (row := self.read_record(store, key)) is not None]
        records.sort(key=lambda value: (value.saved_at, value.run.run_id), reverse=True)
        return records

    def latest(self) -> PlaygroundRun | None:
        records = self.records()
        return records[0].run if records else None

    def list(self) -> RunHistory:
        return RunHistory(
            retention_days=RETENTION_DAYS,
            capacity=CAPACITY,
            runs=[
                RunSummary(
                    run_id=record.run.run_id,
                    saved_at=record.saved_at,
                    agent=record.run.agent,
                    provider=record.run.provider,
                    model=record.run.model,
                    status=cast(Literal["COMPLETED", "FAILED", "CANCELLED"], record.run.status),
                    elapsed_ms=record.run.elapsed_ms,
                    input_tokens=record.run.input_tokens,
                    output_tokens=record.run.output_tokens,
                )
                for record in self.records()
            ],
        )

    def key(self, run_id: str) -> str:
        if not re.fullmatch(r"[a-f0-9]{32}", run_id):
            raise ManagementError("Run not found", 404)
        return PREFIX + run_id

    def detail(self, run_id: str) -> RunRecord:
        key = self.key(run_id)
        with self.store() as store:
            row = self.read_record(store, key) if store else None
            if row is None:
                raise ManagementError("Run not found", 404)
            return row[1]

    def delete(self, run_id: str) -> None:
        key = self.key(run_id)
        with self.store() as store:
            row = store.get(key) if store else None
            if row is None or store is None:
                raise ManagementError("Run not found", 404)
            store.delete(key, row[0])
