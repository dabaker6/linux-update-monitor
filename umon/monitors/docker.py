"""Docker: local images whose remote tag now points at a different digest.

A lightweight digest check. Skipped silently if docker is not installed. For
private registries or anything more involved, use DIUN instead.
"""

import logging
import shutil
import subprocess

from ..models import Finding, MonitorError, MonitorResult
from .base import Monitor

log = logging.getLogger(__name__)


def _run(args: list[str], timeout: int) -> subprocess.CompletedProcess:
    return subprocess.run(args, capture_output=True, text=True, timeout=timeout)


class DockerMonitor(Monitor):
    name = "docker"

    @classmethod
    def from_config(cls, cfg):
        return cls()

    def is_available(self) -> bool:
        return shutil.which("docker") is not None

    def _digests(self, image: str) -> tuple[str, str] | None:
        """(local, remote) digest, or None if either cannot be determined."""
        local = _run(["docker", "image", "inspect", image,
                      "--format", "{{index .RepoDigests 0}}"], 30).stdout.strip()
        if "@" not in local:
            return None
        local_digest = local.split("@", 1)[1]
        # buildx handles auth and manifest lists
        remote = _run(["docker", "buildx", "imagetools", "inspect", image,
                       "--format", "{{json .Manifest.Digest}}"], 60).stdout.strip()
        remote_digest = remote.strip('"')
        if not remote_digest.startswith("sha256:"):
            return None
        return local_digest, remote_digest

    def check(self) -> MonitorResult:
        try:
            listing = _run(["docker", "image", "ls",
                            "--format", "{{.Repository}}:{{.Tag}}"], 60)
        except (OSError, subprocess.SubprocessError) as e:
            raise MonitorError(f"docker check failed: {e}") from e
        if listing.returncode != 0:
            raise MonitorError(f"docker image ls failed: {listing.stderr.strip()}")

        images = sorted({i for i in listing.stdout.splitlines()
                         if i and "<none>" not in i})
        findings = []
        for image in images:
            try:
                digests = self._digests(image)
            except (OSError, subprocess.SubprocessError) as e:
                log.warning("[docker] %s: %s", image, e)
                continue
            if digests is None:
                continue
            local_digest, remote_digest = digests
            if remote_digest != local_digest:
                findings.append(Finding(
                    subject=image,
                    description=f"New digest for {image} "
                                f"({local_digest[:19]} -> {remote_digest[:19]})",
                    unique_key=f"docker:{image}:{remote_digest[:19]}"))
        return MonitorResult(findings=findings)
