"""`Resource`: data that arrives later (loading, ready or failed) and `load`, the cmd that fetches it.

    class Screen(Model):
        users: Resource = Resource.loading()

    return m, load(fetch_users, "users")           # runs in a thread; Loaded("users", resource) arrives

    @update.on(Loaded, tag="users")
    def arrived(m, msg): return m.set(users=msg.resource)

    m.users.is_loading / m.users.value / m.users.error   # in the view
"""

from __future__ import annotations

from collections.abc import Callable, Hashable
from dataclasses import dataclass
from typing import Any

from .state import Model

LOADING = "loading"
READY = "ready"
FAILED = "failed"
_STATUSES = (LOADING, READY, FAILED)


class Resource(Model):
    status: str = LOADING
    data: Any = None
    reason: str = ""

    def __post_init__(self) -> None:
        if self.status not in _STATUSES:
            raise ValueError(f"Resource: invalid status {self.status!r} (options: {', '.join(_STATUSES)})")

    @classmethod
    def loading(cls) -> Resource:
        return cls(LOADING)

    @classmethod
    def ready(cls, value: Any) -> Resource:
        return cls(READY, data=value)

    @classmethod
    def failed(cls, error: str) -> Resource:
        return cls(FAILED, reason=error)

    @property
    def is_loading(self) -> bool:
        return self.status == LOADING

    @property
    def value(self) -> Any:
        """The data, when ready; None while loading or if it failed."""
        return self.data if self.status == READY else None

    @property
    def error(self) -> str | None:
        """The error message, when it failed; None in the other states."""
        return self.reason if self.status == FAILED else None


@dataclass(frozen=True)
class Loaded:
    """Message delivered when `load` finishes, successfully or not."""

    tag: Hashable
    resource: Resource


def load(fn: Callable[[], Any], tag: Hashable) -> Callable[[], Loaded]:
    """Cmd that runs `fn` (a plain function: the App runs it in a thread) and delivers `Loaded(tag, resource)`.

    An exception in `fn` does not bring the app down: it becomes `Resource.failed(message)`.
    """
    if not callable(fn):
        raise ValueError(f"load: pass a function with no arguments, not {type(fn).__name__}")

    def run() -> Loaded:
        try:
            return Loaded(tag, Resource.ready(fn()))
        except Exception as e:
            return Loaded(tag, Resource.failed(str(e) or type(e).__name__))

    return run
