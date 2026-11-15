"""Opt-in, payload-free telemetry with replaceable local sinks."""

from __future__ import annotations

import json
import logging
import math
import os
import sys
import tempfile
import time
import uuid
from datetime import datetime, timezone
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Protocol

from .errors import ErrorCode


class Observer(Protocol):
    def emit(self, event: str, **fields): ...


EVENTS = {
    "run_started",
    "run_finished",
    "run_aborted",
    "model_started",
    "model_finished",
    "model_failed",
    "tool_started",
    "tool_finished",
    "tool_failed",
}
STATUSES = {
    "COMPLETED",
    "PROVIDER_ERROR",
    "TOOL_ERROR",
    "INVALID_TOOL_CALL",
    "INCOMPLETE",
    "BUDGET_EXHAUSTED",
    "DEADLINE_EXCEEDED",
    "CONTEXT_LIMIT",
    "RECOVERY_REQUIRED",
    "ABORTED",
    "OK",
    "ERROR",
}
NUMERIC = {"duration_seconds", "input_tokens", "output_tokens"}


class StrictStream(logging.StreamHandler):
    def handleError(self, record):
        raise OSError("Telemetry write failed")


class StrictRotating(RotatingFileHandler):
    def _open(self):
        fd = os.open(self.baseFilename, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
        return os.fdopen(fd, "a", encoding="utf-8")

    def handleError(self, record):
        raise OSError("Telemetry write failed")


class Telemetry:
    """One instance per invocation; logs/metrics never contain model payloads."""

    def __init__(self, config):
        self.run_id = uuid.uuid4().hex
        self.started = time.monotonic()
        self.warned = False
        self.finished = False
        self.status = "ABORTED"
        self.metrics_file = (
            config.get("metrics_file")
            if config.get("metrics_backend") == "prometheus_textfile"
            else None
        )
        self.values = dict(
            model_requests=0,
            model_failures=0,
            tool_calls=0,
            tool_failures=0,
            input_tokens=0,
            output_tokens=0,
        )
        self.logger = logging.Logger("agent." + self.run_id)
        self.logger.propagate = False
        self.logger.addHandler(logging.NullHandler())
        self.logger.setLevel(config.get("log_level", "INFO"))
        self.provider = (
            config["provider"] if config["provider"] in ("demo", "openai", "claude") else "other"
        )
        try:
            backend = config.get("log_backend", "none")
            if backend in ("console", "both"):
                self.logger.addHandler(StrictStream(sys.stderr))
            if backend in ("jsonl", "both"):
                path = Path(config["log_file"]).expanduser()
                path.parent.mkdir(parents=True, exist_ok=True)
                if not path.exists():
                    try:
                        path.touch(mode=0o600, exist_ok=False)
                    except FileExistsError:
                        pass
                handler = StrictRotating(
                    path,
                    maxBytes=config["log_max_bytes"],
                    backupCount=config["log_backup_count"],
                    encoding="utf-8",
                )
                self.logger.addHandler(handler)
        except (OSError, ValueError):
            self.warning()

    def warning(self):
        if not self.warned:
            self.warned = True
            try:
                sys.stderr.write("Warning: a telemetry sink failed; agent execution continues.\n")
            except OSError:
                pass

    def emit(self, event, **fields):
        if event not in EVENTS:
            return
        record = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "event": event,
            "run_id": self.run_id,
            "provider": self.provider,
        }
        for key, value in fields.items():
            if (
                key in NUMERIC
                and type(value) in (int, float)
                and math.isfinite(value)
                and value >= 0
            ):
                record[key] = value
            elif (
                key == "error_code"
                and isinstance(value, str)
                and value in {code.value for code in ErrorCode}
            ):
                record[key] = value
            elif key == "status" and isinstance(value, str) and value in STATUSES:
                record[key] = value
        if event == "model_started":
            self.values["model_requests"] += 1
        if event == "model_failed":
            self.values["model_failures"] += 1
        if event == "tool_started":
            self.values["tool_calls"] += 1
        if event == "tool_failed":
            self.values["tool_failures"] += 1
        if event == "model_finished":
            for key in ("input_tokens", "output_tokens"):
                self.values[key] += record.get(key, 0)
        if event in ("run_finished", "run_aborted"):
            self.finished = True
            self.status = record.get("status", "ABORTED")
        level = logging.ERROR if event.endswith(("failed", "aborted")) else logging.INFO
        if event == "run_finished" and self.status != "COMPLETED":
            level = logging.WARNING
        try:
            self.logger.log(level, json.dumps(record, allow_nan=False))
        except Exception:
            self.warning()

    def close(self):
        if not self.finished:
            self.emit("run_aborted", status="ABORTED")
        if self.metrics_file:
            path = Path(self.metrics_file).expanduser()
            temporary = None
            try:
                path.parent.mkdir(parents=True, exist_ok=True)
                values = {
                    **self.values,
                    "duration_seconds": time.monotonic() - self.started,
                    "finished_timestamp_seconds": time.time(),
                    "success": int(self.status == "COMPLETED"),
                }
                lines = []
                for key, value in values.items():
                    name = "agent_last_run_" + key
                    lines += [
                        f"# HELP {name} Most recent invocation snapshot; not a cumulative counter.",
                        f"# TYPE {name} gauge",
                        f"{name} {value}",
                    ]
                fd, temporary = tempfile.mkstemp(prefix=".metrics-", dir=path.parent)
                with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as file:
                    file.write("\n".join(lines) + "\n")
                os.replace(temporary, path)
            except Exception:
                self.warning()
            finally:
                if temporary:
                    try:
                        Path(temporary).unlink(missing_ok=True)
                    except OSError:
                        pass
        for handler in list(self.logger.handlers):
            try:
                handler.close()
            except Exception:
                self.warning()
            self.logger.removeHandler(handler)


def token_counts(usage):
    if not isinstance(usage, dict):
        return {}
    return {
        key: usage[key]
        for key in ("input_tokens", "output_tokens")
        if type(usage.get(key)) is int and usage[key] >= 0
    }
