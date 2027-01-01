"""GitHub: latest release of each configured repository.

Config:
  [github]
  repos = owner/repo, owner/other     comma-separated
  token =                             optional; avoids the anonymous rate limit
"""

import json
import logging
import urllib.request

from ..models import Finding, MonitorResult
from .base import Monitor

log = logging.getLogger(__name__)


class GithubMonitor(Monitor):
    name = "github"

    def __init__(self, repos: list[str], token: str = ""):
        self.repos = repos
        self.token = token

    @classmethod
    def from_config(cls, cfg):
        repos = [r.strip() for r in cfg.get("github", "repos", fallback="").split(",")
                 if r.strip()]
        return cls(repos, cfg.get("github", "token", fallback=""))

    def _latest_release(self, repo: str) -> dict:
        req = urllib.request.Request(
            f"https://api.github.com/repos/{repo}/releases/latest",
            headers={"Accept": "application/vnd.github+json",
                     "User-Agent": "update-monitor"})
        if self.token:
            req.add_header("Authorization", f"Bearer {self.token}")
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.load(r)

    def check(self) -> MonitorResult:
        findings = []
        for repo in self.repos:
            try:
                rel = self._latest_release(repo)
            except Exception as e:
                log.error("[github] %s: %s", repo, e)
                continue
            tag = rel.get("tag_name")
            if not tag:
                continue
            name = rel.get("name") or tag
            findings.append(Finding(
                subject=f"{repo} {tag}",
                description=f"New release '{name}' - {rel.get('html_url', '')}",
                unique_key=f"github:{repo}:{tag}"))
        # A release is an event, not a state: it is not resolved when a newer
        # one appears, so the result is not "complete".
        return MonitorResult(findings=findings)
