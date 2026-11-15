"""Replaceable JSON record stores with optimistic concurrency and run leases."""

from __future__ import annotations

import copy
import json
import sqlite3
import threading
import time
import uuid
from pathlib import Path
from typing import Any, Protocol

Record = tuple[str, dict[str, Any]]


class StateError(ValueError):
    pass


class Store(Protocol):
    def get(self, key: str) -> Record | None: ...
    def put(self, key: str, value: dict, expected: str | int, ttl: float) -> str: ...
    def delete(self, key: str, expected: str | int) -> None: ...
    def acquire(self, key: str, token: str, seconds: float) -> None: ...
    def release(self, key: str, token: str) -> None: ...
    def owns(self, key: str, token: str) -> bool: ...
    def keys(self, prefix: str) -> list[str]: ...
    def purge(self, prefix: str) -> None: ...
    def close(self) -> None: ...


class MemoryStore:
    """Process-local test/embedded backend; never survives a CLI invocation."""

    def __init__(self):
        self.records: dict[str, tuple[str, dict[str, Any], float]] = {}
        self.leases: dict[str, tuple[str, float]] = {}
        self.lock = threading.RLock()

    def get(self, key: str) -> Record | None:
        with self.lock:
            row = self.records.get(key)
            if row and row[2] <= time.time():
                del self.records[key]
                return None
            return (row[0], copy.deepcopy(row[1])) if row else None

    def put(self, key: str, value: dict[str, Any], expected: str | int, ttl: float) -> str:
        with self.lock:
            old = self.get(key)
            if (old[0] if old else 0) != expected:
                raise StateError("State changed concurrently")
            version = uuid.uuid4().hex
            self.records[key] = (version, copy.deepcopy(value), time.time() + ttl)
            return version

    def delete(self, key: str, expected: str | int) -> None:
        with self.lock:
            row = self.get(key)
            if not row or row[0] != expected:
                raise StateError("State changed or expired")
            del self.records[key]

    def acquire(self, key: str, token: str, seconds: float) -> None:
        with self.lock:
            lease = self.leases.get(key)
            if lease and lease[1] > time.time():
                raise StateError("Session is busy; wait for its lease to expire")
            self.leases[key] = (token, time.time() + seconds)

    def release(self, key: str, token: str) -> None:
        with self.lock:
            if self.leases.get(key, (None,))[0] == token:
                del self.leases[key]

    def owns(self, key: str, token: str) -> bool:
        lease = self.leases.get(key)
        return bool(lease and lease[0] == token and lease[1] > time.time())

    def keys(self, prefix: str) -> list[str]:
        return [k for k in list(self.records) if k.startswith(prefix) and self.get(k)]

    def purge(self, prefix: str) -> None:
        for key in list(self.records):
            if key.startswith(prefix):
                self.get(key)

    def close(self) -> None:
        pass


class SQLiteStore:
    """Local durable adapter. No credentials or provider objects are serialized."""

    def __init__(self, path):
        path = Path(path).expanduser()
        path.parent.mkdir(parents=True, exist_ok=True)
        if not path.exists():
            try:
                path.touch(mode=0o600, exist_ok=False)
            except FileExistsError:
                pass
        self.db = sqlite3.connect(path, timeout=5, isolation_level=None)
        self.db.execute("PRAGMA busy_timeout=5000")
        self.db.execute("CREATE TABLE IF NOT EXISTS metadata (version INTEGER NOT NULL)")
        if self.db.execute("SELECT COUNT(*) FROM metadata").fetchone()[0] == 0:
            self.db.execute("INSERT INTO metadata VALUES (1)")
        if self.db.execute("SELECT version FROM metadata").fetchone()[0] != 1:
            self.db.close()
            raise StateError("Unsupported database version")
        self.db.execute(
            "CREATE TABLE IF NOT EXISTS records (key TEXT PRIMARY KEY, revision TEXT NOT NULL, payload TEXT NOT NULL, expires REAL NOT NULL)"
        )
        self.db.execute(
            "CREATE TABLE IF NOT EXISTS leases (key TEXT PRIMARY KEY, token TEXT NOT NULL, expires REAL NOT NULL)"
        )

    def get(self, key: str) -> Record | None:
        row = self.db.execute(
            "SELECT revision,payload FROM records WHERE key=? AND expires>?", (key, time.time())
        ).fetchone()
        return (row[0], json.loads(row[1])) if row else None

    def put(self, key: str, value: dict[str, Any], expected: str | int, ttl: float) -> str:
        data = json.dumps(value, allow_nan=False)
        self.db.execute("BEGIN IMMEDIATE")
        try:
            row = self.get(key)
            if (row[0] if row else 0) != expected:
                raise StateError("State changed concurrently")
            version = uuid.uuid4().hex
            self.db.execute(
                "INSERT OR REPLACE INTO records VALUES (?,?,?,?)",
                (key, version, data, time.time() + ttl),
            )
            self.db.execute("COMMIT")
            return version
        except BaseException:
            self.db.execute("ROLLBACK")
            raise

    def delete(self, key: str, expected: str | int) -> None:
        cursor = self.db.execute(
            "DELETE FROM records WHERE key=? AND revision=? AND expires>?",
            (key, expected, time.time()),
        )
        if cursor.rowcount != 1:
            raise StateError("State changed or expired")

    def acquire(self, key: str, token: str, seconds: float) -> None:
        self.db.execute("BEGIN IMMEDIATE")
        try:
            row = self.db.execute("SELECT expires FROM leases WHERE key=?", (key,)).fetchone()
            if row and row[0] > time.time():
                raise StateError("Session is busy; wait for its lease to expire")
            self.db.execute(
                "INSERT OR REPLACE INTO leases VALUES (?,?,?)", (key, token, time.time() + seconds)
            )
            self.db.execute("COMMIT")
        except BaseException:
            self.db.execute("ROLLBACK")
            raise

    def release(self, key: str, token: str) -> None:
        self.db.execute("DELETE FROM leases WHERE key=? AND token=?", (key, token))

    def owns(self, key: str, token: str) -> bool:
        return (
            self.db.execute(
                "SELECT 1 FROM leases WHERE key=? AND token=? AND expires>?",
                (key, token, time.time()),
            ).fetchone()
            is not None
        )

    def keys(self, prefix: str) -> list[str]:
        return [
            r[0]
            for r in self.db.execute(
                "SELECT key FROM records WHERE substr(key,1,?)=? AND expires>?",
                (len(prefix), prefix, time.time()),
            )
        ]

    def purge(self, prefix: str) -> None:
        self.db.execute(
            "DELETE FROM records WHERE expires<=? AND substr(key,1,?)=?",
            (time.time(), len(prefix), prefix),
        )
        self.db.execute(
            "DELETE FROM leases WHERE expires<=? AND substr(key,1,?)=?",
            (time.time(), len(prefix), prefix),
        )

    def close(self) -> None:
        self.db.close()
