"""Fedora/RHEL family: packages with a pending upgrade (dnf).

Not yet run on a real Fedora/RHEL host; the parsing is covered by unit tests.
"""

import shutil
import subprocess

from ..models import Finding, MonitorError, MonitorResult
from .base import Monitor

DNF_UPDATES_AVAILABLE = 100   # `dnf check-update` exit code when updates exist


def parse_check_update(text: str) -> list[Finding]:
    """Parse `dnf check-update` output: `name.arch  version-release  repo`."""
    findings: dict[str, Finding] = {}
    for line in text.splitlines():
        parts = line.split()
        if len(parts) != 3:       # skips headers such as "Obsoleting Packages"
            continue
        name_arch, version, repo = parts
        name = name_arch.rsplit(".", 1)[0]
        key = f"{name}:{version}"
        findings[key] = Finding(
            subject=f"dnf: {name} {version}",
            description=f"{name} {version} from {repo}",
            unique_key=key)
    return list(findings.values())


class DnfMonitor(Monitor):
    name = "dnf"

    @classmethod
    def from_config(cls, cfg):
        return cls()

    def is_available(self) -> bool:
        return shutil.which("dnf") is not None

    def check(self) -> MonitorResult:
        try:
            proc = subprocess.run(["dnf", "-q", "check-update"],
                                  capture_output=True, text=True, timeout=600)
        except (OSError, subprocess.SubprocessError) as e:
            raise MonitorError(f"dnf check failed: {e}") from e
        if proc.returncode == 0:
            return MonitorResult(findings=[], complete=True)
        if proc.returncode != DNF_UPDATES_AVAILABLE:
            raise MonitorError(f"dnf check-update failed (exit {proc.returncode}): "
                               f"{proc.stderr.strip()}")
        return MonitorResult(findings=parse_check_update(proc.stdout),
                             complete=True)
