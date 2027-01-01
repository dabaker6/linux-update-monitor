"""Debian/Ubuntu: packages with a pending upgrade (apt)."""

import shutil
import subprocess

from ..models import Finding, MonitorError, MonitorResult
from .base import Monitor


def parse_upgradable(text: str) -> list[Finding]:
    """Parse `apt list --upgradable` output into one Finding per package version."""
    current: dict[str, Finding] = {}
    for line in text.splitlines():
        # e.g. nginx/noble-updates 1.24.0-2ubuntu7.1 amd64 [upgradable from: 1.24.0-2ubuntu7]
        if "[upgradable from:" not in line:
            continue
        try:
            pkg = line.split("/")[0]
            new_ver = line.split()[1]
            old_ver = line.split("upgradable from:")[1].strip(" ]")
        except IndexError:
            continue
        key = f"{pkg}:{new_ver}"
        current[key] = Finding(
            subject=f"apt: {pkg} {new_ver}",
            description=f"{pkg}: {old_ver} -> {new_ver}",
            unique_key=key)
    return list(current.values())


class AptMonitor(Monitor):
    name = "apt"

    @classmethod
    def from_config(cls, cfg):
        return cls()

    def is_available(self) -> bool:
        return shutil.which("apt") is not None

    def check(self) -> MonitorResult:
        try:
            subprocess.run(["apt-get", "update", "-qq"],
                           capture_output=True, text=True, timeout=300)
            listing = subprocess.run(["apt", "list", "--upgradable"],
                                     capture_output=True, text=True, timeout=120)
        except (OSError, subprocess.SubprocessError) as e:
            raise MonitorError(f"apt check failed: {e}") from e
        # A failed listing must not look like "nothing to upgrade", or every
        # pending item would be marked as resolved.
        if listing.returncode != 0:
            raise MonitorError(f"apt list failed (exit {listing.returncode}): "
                               f"{listing.stderr.strip()}")
        return MonitorResult(findings=parse_upgradable(listing.stdout),
                             complete=True)
