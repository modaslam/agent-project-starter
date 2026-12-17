"""Worst-case request prices and a local monthly limit for paid model requests."""

import json
import math
import secrets
import sqlite3
import threading
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from runtime.config import PAID_PROVIDERS
from runtime.definitions import project_file
from runtime.errors import ErrorCode
from runtime.storage import SQLiteStore, StateError

from .history import NO_EXPIRY
from .management import ManagementError
from .models import AnalyticsPricing, CostBasis, SpendingLimit, SpendingSummary

PATH = ".agent-state/studio-analytics.sqlite3"
PRICING_KEY = "pricing:v1"
LIMIT_KEY = "spending-limit:v1"
MONTH_PREFIX = "spending-month:"
EMPTY_REVISION = "0" * 32
RATES: dict[str, dict[str, dict[str, float]]] = json.loads(
    (Path(__file__).parent / "resources/model-rates.json").read_text(encoding="utf-8")
)["rates"]

# Text tokens cover at least one UTF-8 byte each, so byte counts bound token counts.
# These allowances cover the message framing that providers add around the text.
REQUEST_TOKENS = 500
MESSAGE_TOKENS = 16

# The provider refused these requests, or Studio never sent them.
UNBILLED = {
    "CONTEXT_LIMIT",
    ErrorCode.AUTHENTICATION.value,
    ErrorCode.PERMISSION_DENIED.value,
    ErrorCode.NOT_FOUND.value,
    ErrorCode.RATE_LIMITED.value,
    ErrorCode.QUOTA_EXCEEDED.value,
    ErrorCode.INVALID_REQUEST.value,
    ErrorCode.REQUEST_TOO_LARGE.value,
    ErrorCode.REDIRECT_REJECTED.value,
}


@dataclass(frozen=True)
class Charge:
    id: str
    month: str
    cost: CostBasis | None
    ceiling: float | None


@contextmanager
def open_store(root: Path, *, create: bool = False) -> Iterator[SQLiteStore | None]:
    path = project_file(root, PATH)
    if not path.exists() and not create:
        yield None
        return
    if path.exists() and not path.is_file():
        raise ManagementError("Invalid local analytics database", 409)
    try:
        db = SQLiteStore(path)
        try:
            yield db
        finally:
            db.close()
    except (sqlite3.Error, StateError):
        raise ManagementError("Review local pricing and spending storage", 409) from None


def read_pricing(db: SQLiteStore | None) -> AnalyticsPricing:
    row = db.get(PRICING_KEY) if db else None
    if not row:
        return AnalyticsPricing(revision=EMPTY_REVISION, prices=[])
    return AnalyticsPricing.model_validate({"revision": row[0], "prices": row[1]["prices"]})


def cost_basis(root: Path, provider: str, model: str | None, instructions: str) -> CostBasis | None:
    """Return the saved rate and fixed input for a paid model, or None if it has no price."""
    if provider not in PAID_PROVIDERS or not model:
        return None
    with open_store(root) as db:
        custom = {(p.provider, p.model): p for p in read_pricing(db).prices}.get((provider, model))
    bundled = RATES.get(provider, {}).get(model)
    if custom:
        rates = custom.input_per_million, custom.output_per_million
    elif bundled:
        rates = float(bundled["input"]), float(bundled["output"])
    else:
        return None
    return CostBasis(
        input_per_million=rates[0],
        output_per_million=rates[1],
        request_tokens=REQUEST_TOKENS + len(instructions.encode("utf-8")),
        message_tokens=MESSAGE_TOKENS,
    )


def price(cost: CostBasis, input_tokens: int, output_tokens: int) -> float:
    return (
        input_tokens * cost.input_per_million + output_tokens * cost.output_per_million
    ) / 1_000_000


def max_cost(
    cost: CostBasis | None, messages: Sequence[str], max_output_tokens: int
) -> float | None:
    if cost is None:
        return None
    tokens = cost.request_tokens + sum(
        len(text.encode("utf-8")) + cost.message_tokens for text in messages
    )
    return price(cost, tokens, max_output_tokens)


def dollars(value: float) -> str:
    """Round up, so a displayed maximum is never below the real one."""
    return f"${math.ceil(round(value * 10_000, 6)) / 10_000:,.4f}"


class Spending:
    """Monthly totals survive history deletion and stay conservative when usage is unknown."""

    def __init__(self, root: Path):
        self.root = root
        self.lock = threading.Lock()

    @staticmethod
    def month() -> str:
        return datetime.now(timezone.utc).strftime("%Y-%m")

    @staticmethod
    def load(db: SQLiteStore | None, month: str) -> tuple[str | int, dict]:
        row = db.get(MONTH_PREFIX + month) if db else None
        empty = {"spent": 0.0, "unconfirmed": 0.0, "requests": 0, "unpriced": 0, "pending": {}}
        return row if row else (0, empty)

    @staticmethod
    def limit(db: SQLiteStore | None) -> tuple[str, float | None]:
        row = db.get(LIMIT_KEY) if db else None
        return (row[0], row[1]["monthly_limit"]) if row else (EMPTY_REVISION, None)

    @staticmethod
    def reserved(ledger: dict) -> float:
        return ledger["unconfirmed"] + sum(ledger["pending"].values())

    def summary(self) -> SpendingSummary:
        month = self.month()
        with self.lock, open_store(self.root) as db:
            revision, limit = self.limit(db)
            _, ledger = self.load(db, month)
        return SpendingSummary(
            month=month,
            revision=revision,
            monthly_limit=limit,
            spent=ledger["spent"],
            reserved=self.reserved(ledger),
            requests=ledger["requests"],
            unpriced_requests=ledger["unpriced"],
        )

    def set_limit(self, request: SpendingLimit) -> SpendingSummary:
        with self.lock, open_store(self.root, create=True) as db:
            assert db is not None
            revision, _ = self.limit(db)
            if revision != request.revision:
                raise ManagementError("The spending limit changed. Reload it before saving.", 409)
            expected = 0 if revision == EMPTY_REVISION else revision
            db.put(LIMIT_KEY, {"monthly_limit": request.monthly_limit}, expected, NO_EXPIRY)
        return self.summary()

    def reserve(
        self,
        provider: str,
        cost: CostBasis | None,
        messages: Sequence[str],
        max_output_tokens: int,
    ) -> Charge | None:
        """Count the worst case before dispatch, or refuse a request the limit cannot cover."""
        if provider not in PAID_PROVIDERS:
            return None
        ceiling = max_cost(cost, messages, max_output_tokens)
        month = self.month()
        charge = Charge(secrets.token_hex(8), month, cost, ceiling)
        with self.lock, open_store(self.root, create=True) as db:
            assert db is not None
            _, limit = self.limit(db)
            revision, ledger = self.load(db, month)
            if limit is not None:
                if ceiling is None:
                    raise ManagementError(
                        "This model has no saved price, so the monthly limit cannot be checked. "
                        "Add its price in Analytics",
                        409,
                    )
                left = max(0.0, limit - ledger["spent"] - self.reserved(ledger))
                if ceiling > left:
                    raise ManagementError(
                        f"This request could cost up to {dollars(ceiling)}, more than is left of "
                        f"this month's ${limit:,.2f} limit. Change the limit in Analytics",
                        409,
                    )
            ledger["requests"] += 1
            if ceiling is None:
                ledger["unpriced"] += 1
            else:
                ledger["pending"][charge.id] = ceiling
            db.put(MONTH_PREFIX + month, ledger, revision, NO_EXPIRY)
        return charge

    def settle(self, charge: Charge | None, outcome: str, usage: dict) -> None:
        """Replace a reservation with the reported cost. Never lose a reply over bookkeeping."""
        if charge is None:
            return
        try:
            with self.lock, open_store(self.root) as db:
                revision, ledger = self.load(db, charge.month)
                if db is None:
                    return
                held = ledger["pending"].pop(charge.id, None)
                tokens = usage.get("input_tokens"), usage.get("output_tokens")
                if outcome in UNBILLED:
                    ledger["requests"] -= 1
                    if charge.ceiling is None:
                        ledger["unpriced"] -= 1
                elif charge.cost is None or held is None:
                    return
                elif (
                    outcome in ("COMPLETED", "INCOMPLETE")
                    and tokens[0] is not None
                    and tokens[1] is not None
                ):
                    ledger["spent"] += price(charge.cost, tokens[0], tokens[1])
                else:
                    # Interrupted or unclear requests may still be billed.
                    ledger["unconfirmed"] += held
                db.put(MONTH_PREFIX + charge.month, ledger, revision, NO_EXPIRY)
        except (OSError, ValueError, KeyError, ManagementError):
            return

    def release(self, charge: Charge | None) -> None:
        """Drop a reservation whose request was never sent."""
        self.settle(charge, "CONTEXT_LIMIT", {})
