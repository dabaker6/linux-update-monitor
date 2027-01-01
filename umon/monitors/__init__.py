"""Monitor registry. To add a system to watch, write a Monitor subclass and
add it here; it can then be selected with `monitors = ...` in [general]."""

from .apt import AptMonitor
from .base import Monitor
from .dnf import DnfMonitor
from .docker import DockerMonitor
from .github import GithubMonitor
from .reboot import RebootMonitor

REGISTRY: dict[str, type[Monitor]] = {
    cls.name: cls
    for cls in (AptMonitor, DnfMonitor, RebootMonitor, GithubMonitor, DockerMonitor)
}

__all__ = ["Monitor", "REGISTRY"]
