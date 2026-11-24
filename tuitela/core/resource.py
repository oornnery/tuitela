"""`Resource`: data that arrives later (loading, ready or failed) and `load`, the cmd that fetches it.

    class Screen(Model):
        users: Resource = Resource.loading()

    return m, load(fetch_users, on_done=arrived)   # runs in a thread; then arrived(m, resource)

    def arrived(m, users: Resource): return m.set(users=users)

    m.users.is_loading / m.users.value / m.users.error   # in the view
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from .effects import Call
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


def load(fn: Callable[[], Any], *, on_done: Callable) -> Callable[[], Any]:
    """Cmd that runs `fn` (a plain function: the App runs it in a thread) and calls `on_done(model, resource)`.

    An exception in `fn` does not bring the app down: it becomes `Resource.failed(message)`.
    """
    if not callable(fn):
        raise ValueError(f"load: pass a function with no arguments, not {type(fn).__name__}")

    def run() -> Any:
        try:
            resource = Resource.ready(fn())
        except Exception as e:
            resource = Resource.failed(str(e) or type(e).__name__)
        return Call(on_done, resource)

    return run
