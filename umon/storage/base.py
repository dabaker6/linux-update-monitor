"""Storage interface: where findings and their state are kept.

Rows are returned as plain dicts with the keys documented on each method, so
callers never depend on a particular database driver.
"""

from abc import ABC, abstractmethod
from datetime import datetime
from typing import ClassVar

from ..models import Finding

# actioned values
PENDING = 0
DONE = 1          # done by the user
RESOLVED = 2      # gone upstream, e.g. the apt package was upgraded


class UpdateStore(ABC):
    name: ClassVar[str]   # value of `database = ...` in [general]

    @classmethod
    @abstractmethod
    def from_config(cls, cfg) -> "UpdateStore":
        """Open the store described by the parsed config file."""

    # --- writing findings -------------------------------------------------

    @abstractmethod
    def add_finding(self, system: str, source: str, finding: Finding) -> bool:
        """Insert a finding if its unique_key is new. Returns True if inserted."""

    @abstractmethod
    def resolve_missing(self, source: str, current_keys: set[str]) -> int:
        """Mark pending items from `source` whose key is not in `current_keys`
        as RESOLVED. Returns how many were resolved."""

    # --- notifications ----------------------------------------------------

    @abstractmethod
    def sources_with_pending(self) -> list[str]:
        """Distinct sources that have at least one pending item."""

    @abstractmethod
    def unnotified_pending(self, source: str) -> list[dict]:
        """Pending, not-yet-notified items for `source`, ordered by subject.
        Keys: guid, subject, description, unique_key, created_at."""

    @abstractmethod
    def notified_backlog(self, source: str) -> int:
        """Pending items for `source` that were already notified."""

    @abstractmethod
    def mark_notified(self, guids: list[str]) -> None:
        ...

    @abstractmethod
    def rearm_stale(self, source: str, days: int,
                    now: datetime | None = None) -> int:
        """Set notified=0 on notified, pending items of `source` created more
        than `days` before `now` (default: current UTC time). Returns the count."""

    # --- user actions and queries -----------------------------------------

    @abstractmethod
    def known_sources(self) -> list[str]:
        """Every distinct source stored, pending or not."""

    @abstractmethod
    def list_pending(self) -> list[dict]:
        """Keys: guid, created_at, source, subject; ordered by created_at."""

    @abstractmethod
    def mark_done(self, guid_prefix: str) -> int:
        """Mark pending items whose guid starts with `guid_prefix` as DONE."""

    @abstractmethod
    def mark_all_done(self, source: str | None = None) -> int:
        """Mark all pending items (or only those of `source`) as DONE."""

    @abstractmethod
    def all_rows(self) -> list[dict]:
        """Every stored item with all columns. Intended for inspection and tests."""

    @abstractmethod
    def commit(self) -> None:
        """Make pending changes durable. A no-op for stores that write immediately."""

    @abstractmethod
    def close(self) -> None:
        ...
