"""Monitor interface: anything that can check a system for updates."""

from abc import ABC, abstractmethod
from typing import ClassVar

from ..models import MonitorResult


class Monitor(ABC):
    name: ClassVar[str]   # used in [general] monitors = ..., as the config
                          # section name, and as the stored `source`

    @classmethod
    @abstractmethod
    def from_config(cls, cfg) -> "Monitor":
        """Build the monitor from the parsed config file."""

    def is_available(self) -> bool:
        """False if the required tool is not installed; the monitor is then
        skipped without an error."""
        return True

    @abstractmethod
    def check(self) -> MonitorResult:
        """Return the current findings. Raise MonitorError if the check could
        not be completed."""
