"""Ubuntu/Debian: a reboot is pending (the kernel or a library was updated)."""

from datetime import datetime, timezone
from pathlib import Path

from ..models import Finding, MonitorResult
from .base import Monitor

REBOOT_FLAG = Path("/var/run/reboot-required")
REBOOT_PKGS = Path("/var/run/reboot-required.pkgs")


class RebootMonitor(Monitor):
    # Config section and stored source stay "system" for compatibility with
    # existing databases and config files.
    name = "system"

    def __init__(self, flag: Path = REBOOT_FLAG, pkgs_file: Path = REBOOT_PKGS):
        self.flag = flag
        self.pkgs_file = pkgs_file

    @classmethod
    def from_config(cls, cfg):
        return cls()

    def check(self) -> MonitorResult:
        if not self.flag.exists():
            return MonitorResult()
        pkgs = ""
        if self.pkgs_file.exists():
            pkgs = ", ".join(self.pkgs_file.read_text().split())
        # Keyed by date so a lingering flag re-notifies daily rather than never.
        key = f"reboot:{datetime.now(timezone.utc).date()}"
        return MonitorResult(findings=[Finding(
            subject="Reboot required",
            description=f"Pending reboot ({pkgs or 'kernel/libs'})",
            unique_key=key)])
