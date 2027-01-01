"""Data types shared between monitors, the store, the service and notifiers."""

from dataclasses import dataclass, field


class ConfigError(Exception):
    """The configuration file is missing or contains an invalid setting."""


class MonitorError(Exception):
    """A monitor could not complete its check. Its results are ignored for
    that run: nothing is added and nothing is resolved."""


@dataclass(frozen=True)
class Finding:
    """One thing the user may need to act on.

    unique_key identifies the item across runs, so repeated checks do not
    create duplicates. The owning monitor's name is attached by the service,
    so a monitor cannot store findings under another source.
    """
    subject: str
    description: str
    unique_key: str


@dataclass(frozen=True)
class MonitorResult:
    findings: list[Finding] = field(default_factory=list)
    # True means `findings` is the complete current set for this monitor.
    # Unactioned items it previously reported but no longer lists are then
    # marked as resolved (e.g. an apt package was upgraded by hand).
    complete: bool = False


@dataclass(frozen=True)
class Notification:
    source: str          # name of the monitor the items came from
    title: str
    message: str
    priority: int = 0
