"""Transient execution progress for synchronous conversation and collaboration sends."""

import threading
import time
from typing import TYPE_CHECKING, Literal

from .management import ManagementError
from .models import LiveProgress, LiveState, PlaygroundEvent
from .streaming import stream_text_turn

if TYPE_CHECKING:
    from .playground import Prepared


class LiveExecution:
    def __init__(self):
        self.lock = threading.Lock()
        self.active: LiveProgress | None = None
        self.started = 0.0
        self.cancel_at: float | None = None

    def state(self) -> LiveState:
        with self.lock:
            return LiveState(
                active=self.active.model_copy(
                    update={
                        "elapsed_ms": round((time.monotonic() - self.started) * 1000, 2),
                    }
                )
                if self.active
                else None
            )

    def serves(self, owner: str) -> bool:
        with self.lock:
            return self.active is not None and self.active.owner == owner

    def cancel(self, run_id: str) -> LiveState:
        with self.lock:
            if not self.active or self.active.run_id != run_id:
                raise ManagementError("Live request not found", 404)
            if self.active.status == "RUNNING":
                self.cancel_at = time.monotonic()
            self.active = self.active.model_copy(update={"status": "CANCELLING", "response": ""})
        return self.state()

    def execute(
        self,
        prepared: "Prepared",
        messages: list[dict[str, str]],
        run_id: str,
        surface: Literal["conversation", "collaboration"],
        owner: str,
        member: int | None = None,
    ):
        with self.lock:
            if self.active:
                raise ManagementError("A live request is already active", 409)
            self.started = time.monotonic()
            self.cancel_at = None
            self.active = LiveProgress(
                run_id=run_id, surface=surface, owner=owner, member=member, status="RUNNING"
            )

        def publish(text: str):
            with self.lock:
                if self.active and self.active.status == "RUNNING":
                    self.active = self.active.model_copy(update={"response": text})

        def cancelled():
            with self.lock:
                return self.active is None or self.active.status == "CANCELLING"

        try:
            result = stream_text_turn(prepared, messages, publish, cancelled)
            # Atomically settle cancellation before releasing the progress slot.
            with self.lock:
                if self.active and self.active.status == "CANCELLING":
                    result = ("CANCELLED", None, result[2])
                self.active = None
            return result
        finally:
            with self.lock:
                self.active = None

    def cancellation_events(self, started: float) -> list[PlaygroundEvent]:
        with self.lock:
            return (
                [
                    PlaygroundEvent(
                        stage="cancel_requested",
                        elapsed_ms=round((self.cancel_at - started) * 1000, 2),
                    )
                ]
                if self.cancel_at is not None and self.cancel_at >= started
                else []
            )
