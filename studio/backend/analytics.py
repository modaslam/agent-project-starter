"""Project-local run metrics and editable model prices."""

import secrets
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator, Literal

from runtime.definitions import project_file
from runtime.environment import environment
from runtime.storage import SQLiteStore

from . import evaluation
from .collaboration import Collaborations
from .conversations import Conversations, now
from .history import NO_EXPIRY, History
from .management import ManagementError, validate_model
from .models import AnalyticsPricing, AnalyticsRun, AnalyticsSnapshot, AnalyticsSource, RunRecord
from .service import safe_label

PATH = ".agent-state/studio-analytics.sqlite3"
PRICING_KEY = "pricing:v1"
EMPTY_REVISION = "0" * 32
TEST_PREFIX = "local-test:"
TEST_TTL_SECONDS = 90 * 86400
TEST_CAPACITY = 500


def count(value: int | None) -> int | None:
    return value if value is not None and 0 <= value <= 1_000_000_000 else None


def summarize(source: AnalyticsSource, record: RunRecord) -> AnalyticsRun | None:
    run = record.run
    if run.status in ("COMPLETED", "FAILED", "CANCELLED"):
        return AnalyticsRun(
            source=source,
            saved_at=record.saved_at,
            agent=run.agent,
            provider=run.provider,
            model=run.model,
            status=run.status,
            elapsed_ms=None if run.outcome == "INTERRUPTED" else run.elapsed_ms,
            input_tokens=count(run.input_tokens),
            output_tokens=count(run.output_tokens),
        )
    return None


class Analytics:
    def __init__(self, root: Path):
        self.root = root

    @contextmanager
    def store(self, *, create: bool = False) -> Iterator[SQLiteStore | None]:
        path = project_file(self.root, PATH)
        if not path.exists() and not create:
            yield None
            return
        if path.exists() and not path.is_file():
            raise ManagementError("Invalid local analytics database", 409)
        db = SQLiteStore(path)
        try:
            yield db
        finally:
            db.close()

    def pricing(self, db: SQLiteStore | None) -> AnalyticsPricing:
        row = db.get(PRICING_KEY) if db else None
        if not row:
            return AnalyticsPricing(revision=EMPTY_REVISION, prices=[])
        return AnalyticsPricing.model_validate({"revision": row[0], "prices": row[1]["prices"]})

    def update(self, request: AnalyticsPricing) -> AnalyticsPricing:
        env = environment(self.root)
        for entry in request.prices:
            validate_model(entry.model, env)
        identities = {(entry.provider, entry.model) for entry in request.prices}
        if len(identities) != len(request.prices):
            raise ManagementError("Use one price per provider and model.")
        with self.store(create=True) as db:
            if db is None or self.pricing(db).revision != request.revision:
                raise ManagementError("Pricing changed. Reload it before saving.", 409)
            expected = 0 if request.revision == EMPTY_REVISION else request.revision
            revision = db.put(
                PRICING_KEY, request.model_dump(include={"prices"}), expected, NO_EXPIRY
            )
            return request.model_copy(update={"revision": revision})

    def record_test(
        self, model: str, elapsed_ms: float, status: Literal["COMPLETED", "FAILED"], usage: dict
    ) -> None:
        entry = AnalyticsRun(
            source="local-test",
            saved_at=now(),
            provider="ollama",
            model=model,
            status=status,
            elapsed_ms=elapsed_ms,
            input_tokens=count(usage.get("input_tokens")),
            output_tokens=count(usage.get("output_tokens")),
        )
        with self.store(create=True) as db:
            assert db is not None
            db.purge(TEST_PREFIX)
            key = f"{TEST_PREFIX}{time.time_ns():020d}:{secrets.token_hex(8)}"
            db.put(key, entry.model_dump(), 0, TEST_TTL_SECONDS)
            for old in sorted(db.keys(TEST_PREFIX))[:-TEST_CAPACITY]:
                row = db.get(old)
                if row is not None:
                    db.delete(old, row[0])

    def snapshot(
        self, history: History, conversations: Conversations, collaborations: Collaborations
    ) -> AnalyticsSnapshot:
        sources: tuple[tuple[AnalyticsSource, Iterator[RunRecord]], ...] = (
            ("playground", history.analytics_records()),
            ("archive", history.analytics_records(archived=True)),
            ("conversation", conversations.analytics_records()),
            ("collaboration", collaborations.analytics_records()),
        )
        runs = [
            row
            for source, records in sources
            for record in records
            if (row := summarize(source, record)) is not None
        ]
        for ident in evaluation.ids(self.root):
            review = evaluation.read(self.root, ident)
            if (judge := review.judge) is not None:
                runs.append(
                    AnalyticsRun(
                        source="evaluation",
                        saved_at=review.created_at,
                        provider=judge.provider,
                        model=judge.model,
                        status="COMPLETED",
                        elapsed_ms=judge.elapsed_ms,
                        input_tokens=count(judge.input_tokens),
                        output_tokens=count(judge.output_tokens),
                    )
                )
        with self.store() as db:
            pricing = self.pricing(db)
            if db is not None:
                for key in db.keys(TEST_PREFIX)[:TEST_CAPACITY]:
                    if (stored := db.get(key)) is not None:
                        runs.append(AnalyticsRun.model_validate(stored[1]))
        env = environment(self.root)
        pricing = pricing.model_copy(
            update={"prices": [entry for entry in pricing.prices if safe_label(entry.model, env)]}
        )
        visible = [
            run.model_copy(
                update={
                    "agent": safe_label(run.agent, env),
                    "model": safe_label(run.model, env),
                    "saved_at": datetime.fromisoformat(run.saved_at)
                    .astimezone(timezone.utc)
                    .isoformat(),
                }
            )
            for run in runs
        ]
        return AnalyticsSnapshot(runs=visible, pricing=pricing)
