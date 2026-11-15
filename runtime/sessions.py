"""Application-owned scope, persistence, and provider-bound checkpoint recovery."""

import copy
import hashlib
import json
import uuid
from collections.abc import Sequence

from .agent import dispatch, run
from .storage import StateError


def namespace(project, user, agent, kind):
    for value in (project, user, agent):
        if not isinstance(value, str) or not value.strip() or len(value) > 256:
            raise StateError("Scope identifiers must be nonempty strings <=256 characters")
    return json.dumps([project, user, agent, kind], separators=(",", ":")) + ":"


def identifier(value):
    if not isinstance(value, str) or not value.strip() or len(value) > 256:
        raise StateError("Record identifiers must be nonempty strings <=256 characters")
    return value


def run_session(
    provider,
    store,
    key,
    binding,
    ttl=86400,
    resume=False,
    max_rounds=3,
    max_calls=8,
    deadline_seconds: float = 90,
    max_context_bytes=262144,
    recover_read_only=False,
    request_timeout: float = 30,
    execute=dispatch,
    observer=None,
    replay_safe_tools: Sequence[str] = (),
):
    if ttl <= deadline_seconds + 60:
        raise StateError("Session retention must exceed deadline plus 60 seconds")
    metadata = copy.deepcopy({k: v for k, v in binding.items() if k != "prompt"})
    metadata.get("limits", {}).pop("recover_read_only", None)
    fingerprint = hashlib.sha256(json.dumps(metadata, sort_keys=True).encode()).hexdigest()
    token = uuid.uuid4().hex
    # One run owns the session. An unclean exit leaves a bounded lease.
    store.acquire(key, token, deadline_seconds + 60)
    try:
        row = store.get(key)
        revision, payload = row if row else (0, None)
        state = None
        if payload:
            if payload.get("schema_version") != 1 or payload.get("binding") != fingerprint:
                raise StateError("Session configuration changed; start another session")
            if (
                not isinstance(payload.get("history"), list)
                or not isinstance(payload.get("state"), dict)
                or payload["state"].get("phase")
                not in ("model", "model_pending", "tools", "tool_running", "done", "blocked")
            ):
                raise StateError("Malformed session checkpoint")
            provider.history = copy.deepcopy(payload["history"])
            if resume:
                state = copy.deepcopy(payload["state"])
                if state["phase"] == "blocked":
                    raise StateError(
                        "Session stopped without a safe continuation; start a new session"
                    )
            else:
                if payload["state"]["phase"] != "done":
                    raise StateError("Unfinished session: use resume or another session ID")
                provider.history.append({"role": "user", "content": binding["prompt"]})
        elif resume:
            raise StateError("Session missing or expired")

        def checkpoint(current):
            nonlocal revision
            if not store.owns(key, token):
                raise StateError("Session lease expired; refusing stale checkpoint")
            snapshot = {
                "schema_version": 1,
                "binding": fingerprint,
                "metadata": metadata,
                "history": copy.deepcopy(provider.history),
                "state": copy.deepcopy(current),
            }
            revision = store.put(key, snapshot, revision, ttl)

        return run(
            provider,
            max_rounds,
            max_calls,
            deadline_seconds,
            state=state,
            checkpoint=checkpoint,
            execute=execute,
            max_context_bytes=max_context_bytes,
            recover_read_only=recover_read_only,
            request_timeout=request_timeout,
            observer=observer,
            replay_safe_tools=replay_safe_tools,
        )
    finally:
        store.release(key, token)
