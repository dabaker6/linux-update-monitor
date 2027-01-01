"""Notifier interface: anything that can tell the user about pending updates."""

from abc import ABC, abstractmethod
from typing import ClassVar


class Notifier(ABC):
    name: ClassVar[str]   # value of `notifier = ...` in [general]

    @classmethod
    @abstractmethod
    def from_config(cls, cfg) -> "Notifier":
        """Build the notifier from the parsed config (raise ConfigError if
        required settings are missing)."""

    @abstractmethod
    def send(self, notification) -> bool:
        """Deliver a Notification. Return True on success; False means the
        items stay un-notified and are retried on the next run."""
