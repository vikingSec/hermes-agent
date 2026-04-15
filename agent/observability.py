"""Generic observer registry for agent execution telemetry.

This module intentionally has no vendor-specific behavior. Third-party
packages can register observers through the Hermes plugin context and receive
best-effort lifecycle events from the agent loop.
"""

from __future__ import annotations

import logging
import threading
import uuid
from typing import Any, Protocol

logger = logging.getLogger(__name__)


class Observer(Protocol):
    """Protocol implemented by third-party observability integrations."""

    def on_event(self, event_type: str, payload: dict[str, Any]) -> None:
        """Handle a generic observer event."""


def make_observation_id(prefix: str) -> str:
    """Return a compact, globally unique observation id."""
    return f"{prefix}_{uuid.uuid4().hex}"


class ObserverManager:
    """Thread-safe observer fanout with failure isolation."""

    def __init__(self) -> None:
        self._observers: list[Any] = []
        self._lock = threading.RLock()

    def register(self, observer: Any) -> None:
        """Register an observer object.

        Observers may implement either ``on_event(event_type, payload)`` or
        event-specific methods such as ``on_trace_start(**payload)``.
        """
        if observer is None:
            return
        with self._lock:
            if observer not in self._observers:
                self._observers.append(observer)

    def clear(self) -> None:
        """Remove all observers. Intended for tests."""
        with self._lock:
            self._observers.clear()

    def observers(self) -> list[Any]:
        with self._lock:
            return list(self._observers)

    def emit(self, event_type: str, **payload: Any) -> None:
        """Emit an event to all observers.

        Observer exceptions are logged and swallowed so telemetry can never
        break agent execution.
        """
        method_name = f"on_{event_type}"
        for observer in self.observers():
            try:
                handler = getattr(observer, "on_event", None)
                if callable(handler):
                    handler(event_type, dict(payload))
                    continue
                specific = getattr(observer, method_name, None)
                if callable(specific):
                    specific(**payload)
            except Exception as exc:
                logger.warning(
                    "Observer %s failed handling %s: %s",
                    observer.__class__.__name__,
                    event_type,
                    exc,
                )


_observer_manager = ObserverManager()


def get_observer_manager() -> ObserverManager:
    return _observer_manager


def register_observer(observer: Any) -> None:
    get_observer_manager().register(observer)
