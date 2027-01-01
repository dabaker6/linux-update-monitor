"""Storage registry. To use another database, write an UpdateStore subclass and
add it here; select it with `database = ...` in [general]."""

from .base import UpdateStore
from .sqlite import SQLiteStore

REGISTRY: dict[str, type[UpdateStore]] = {
    cls.name: cls for cls in (SQLiteStore,)
}

__all__ = ["UpdateStore", "SQLiteStore", "REGISTRY"]
