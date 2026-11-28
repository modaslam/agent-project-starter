"""Explicit, credential-bound provider model metadata discovery."""

import hmac
import re
import secrets
import threading
import time
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlencode

from runtime.environment import environment
from runtime.errors import ErrorCode, ProviderError
from runtime.providers import get

from .credentials import KEYS, Provider
from .management import ManagementError
from .models import ModelCatalog
from .service import safe_label

CACHE_SECONDS = 900
MAX_MODELS = 1000
MAX_PAGES = 10
DEADLINE_SECONDS = 20.0


def safe_id(value: object, env: Mapping[str, str]) -> str | None:
    if not isinstance(value, str) or value.startswith(("sk-", "sk_")):
        return None
    return safe_label(value, env)


def discover(provider: Provider, key: str, env: Mapping[str, str]) -> tuple[list[str], bool]:
    if not re.fullmatch(r"[A-Za-z0-9_.-]{1,4096}", key):
        raise ProviderError(code=ErrorCode.AUTHENTICATION)
    end = time.monotonic() + DEADLINE_SECONDS
    models: set[str] = set()
    seen_cursors: set[str] = set()
    cursor: str | None = None
    for _ in range(MAX_PAGES):
        remaining = end - time.monotonic()
        if remaining <= 0:
            raise ProviderError(code=ErrorCode.TIMEOUT)
        if provider == "openai":
            url = "https://api.openai.com/v1/models"
            headers = {"Authorization": f"Bearer {key}"}
        else:
            query = {"limit": "100"}
            if cursor:
                query["after_id"] = cursor
            url = "https://api.anthropic.com/v1/models?" + urlencode(query)
            headers = {"x-api-key": key, "anthropic-version": "2023-06-01"}
        payload = get(url, headers, min(10.0, remaining))
        data = payload.get("data")
        if not isinstance(data, list):
            raise ProviderError(code=ErrorCode.INVALID_RESPONSE)
        for item in data:
            if not isinstance(item, dict) or not isinstance(item.get("id"), str):
                raise ProviderError(code=ErrorCode.INVALID_RESPONSE)
            ident = safe_id(item["id"], env)
            if ident:
                models.add(ident)
        if provider == "openai":
            return sorted(models)[:MAX_MODELS], len(models) > MAX_MODELS
        more = payload.get("has_more")
        if type(more) is not bool:
            raise ProviderError(code=ErrorCode.INVALID_RESPONSE)
        if not more:
            return sorted(models)[:MAX_MODELS], len(models) > MAX_MODELS
        if len(models) >= MAX_MODELS:
            return sorted(models)[:MAX_MODELS], True
        # Only identifier-shaped cursors are accepted, never URLs or header content.
        cursor = safe_id(payload.get("last_id"), env)
        if cursor is None or cursor in seen_cursors or not data or cursor != data[-1]["id"]:
            raise ProviderError(code=ErrorCode.INVALID_RESPONSE)
        seen_cursors.add(cursor)
    return sorted(models)[:MAX_MODELS], True


@dataclass(frozen=True)
class Entry:
    binding: bytes
    models: tuple[str, ...] = ()
    fetched_at: str | None = None
    expires: float = 0
    truncated: bool = False
    error: ErrorCode | None = None


class Catalog:
    """One bounded in-memory cache entry per configured provider; never stores keys."""

    def __init__(self, root: Path):
        self.root = root
        self.secret = secrets.token_bytes(32)
        self.lock = threading.RLock()
        self.entries: dict[Provider, Entry] = {}
        self.inflight: set[Provider] = set()

    def binding(self, provider: Provider, key: str) -> bytes:
        return hmac.digest(self.secret, (provider + "\0" + key).encode(), "sha256")

    def matching(self, provider: Provider, binding: bytes) -> Entry | None:
        entry = self.entries.get(provider)
        if entry and not hmac.compare_digest(entry.binding, binding):
            self.entries.pop(provider, None)
            return None
        return entry

    def view(self, provider: Provider) -> ModelCatalog:
        with self.lock:
            env = environment(self.root)
            key = env.get(KEYS[provider], "")
            if not key:
                self.entries.pop(provider, None)
                return ModelCatalog(
                    provider=provider,
                    status="missing_key",
                    models=[],
                    fetched_at=None,
                    truncated=False,
                    error_code=None,
                )
            entry = self.matching(provider, self.binding(provider, key))
            if not entry:
                return ModelCatalog(
                    provider=provider,
                    status="not_loaded",
                    models=[],
                    fetched_at=None,
                    truncated=False,
                    error_code=None,
                )
            return ModelCatalog(
                provider=provider,
                status=(
                    "error"
                    if not entry.fetched_at
                    else "stale"
                    if entry.error or time.monotonic() >= entry.expires
                    else "ready"
                ),
                models=[ident for ident in entry.models if safe_id(ident, env)],
                fetched_at=entry.fetched_at,
                truncated=entry.truncated,
                error_code=entry.error.value if entry.error else None,
            )

    def refresh(self, provider: Provider) -> ModelCatalog:
        with self.lock:
            env = environment(self.root)
            key = env.get(KEYS[provider], "")
            if not key:
                return self.view(provider)
            binding = self.binding(provider, key)
            if provider in self.inflight:
                raise ManagementError("Model discovery is already running for this provider", 409)
            self.inflight.add(provider)
            previous = self.matching(provider, binding)
        try:
            try:
                models, truncated = discover(provider, key, env)
                entry = Entry(
                    binding,
                    tuple(models),
                    datetime.now(timezone.utc).isoformat(),
                    time.monotonic() + CACHE_SECONDS,
                    truncated,
                )
            except ProviderError as exc:
                if exc.code in (ErrorCode.AUTHENTICATION, ErrorCode.PERMISSION_DENIED):
                    previous = None
                entry = Entry(
                    binding,
                    previous.models if previous else (),
                    previous.fetched_at if previous else None,
                    previous.expires if previous else 0,
                    previous.truncated if previous else False,
                    exc.code,
                )
            # A response obtained with a replaced/removed credential must not
            # populate a cache for the new credential.
            with self.lock:
                current = environment(self.root).get(KEYS[provider], "")
                if current and hmac.compare_digest(self.binding(provider, current), binding):
                    self.entries[provider] = entry
            return self.view(provider)
        finally:
            with self.lock:
                self.inflight.discard(provider)

    def invalidate(self, provider: Provider) -> None:
        with self.lock:
            self.entries.pop(provider, None)
