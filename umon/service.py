"""Orchestration: run monitors, store their findings, notify about pending items.

The service knows only the interfaces (Monitor, Notifier, UpdateStore), never a
concrete monitor, provider or database.
"""

import logging

from .models import MonitorError, Notification
from .monitors.base import Monitor
from .notifiers.base import Notifier
from .storage.base import UpdateStore

log = logging.getLogger(__name__)


class UpdateService:
    def __init__(self, store: UpdateStore, monitors: list[Monitor],
                 notifier: Notifier, system_name: str,
                 renotify: dict[str, int] | None = None):
        self.store = store
        self.monitors = monitors
        self.notifier = notifier
        self.system_name = system_name
        self.renotify = renotify or {}   # source -> days; 0/missing = once only

    def check(self) -> dict[str, int]:
        """Run every monitor, store the results, then notify."""
        counts = {m.name: self._run_monitor(m) for m in self.monitors}
        self.store.commit()
        rearmed = self._rearm_stale()
        notified = self.notify_pending()
        log.info("new: %s  re-armed: %d  notified: %d", counts, rearmed, notified)
        return counts

    def _run_monitor(self, monitor: Monitor) -> int:
        if not monitor.is_available():
            log.info("[%s] not available on this system, skipped", monitor.name)
            return 0
        try:
            result = monitor.check()
        except MonitorError as e:
            log.error("[%s] check failed: %s", monitor.name, e)
            return 0
        except Exception:
            # One broken monitor must not stop the others.
            log.exception("[%s] unexpected error", monitor.name)
            return 0

        if result.complete:
            resolved = self.store.resolve_missing(
                monitor.name, {f.unique_key for f in result.findings})
            if resolved:
                log.info("[%s] auto upgraded/removed %d item(s)",
                         monitor.name, resolved)

        return sum(1 for f in result.findings
                   if self.store.add_finding(self.system_name, monitor.name, f))

    def _rearm_stale(self) -> int:
        rearmed = sum(self.store.rearm_stale(source, days)
                      for source, days in self.renotify.items() if days > 0)
        self.store.commit()
        return rearmed

    def notify_pending(self) -> int:
        """Send one notification per source that has unnotified items.
        Returns the number of items that were included."""
        total = 0
        for source in self.store.sources_with_pending():
            rows = self.store.unnotified_pending(source)
            if not rows:
                continue
            message = "\n".join(f"• {r['description']}" for r in rows)
            backlog = self.store.notified_backlog(source)
            if backlog:
                message += f"\n({backlog} older items still unactioned)"
            notification = Notification(
                source=source,
                title=f"{len(rows)} update(s) pending for {self.system_name}",
                message=message)
            if self.notifier.send(notification):
                self.store.mark_notified([r["guid"] for r in rows])
                self.store.commit()
            total += len(rows)
        return total
