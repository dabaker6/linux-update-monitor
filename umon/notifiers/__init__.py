"""Notifier registry. To add a provider, write a Notifier subclass and add it here."""

from .base import Notifier
from .pushover import PushoverNotifier

REGISTRY: dict[str, type[Notifier]] = {
    cls.name: cls for cls in (PushoverNotifier,)
}

__all__ = ["Notifier", "PushoverNotifier", "REGISTRY"]
