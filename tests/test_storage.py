"""Contract tests: every UpdateStore backend must pass the same checks."""

import unittest
import uuid
from datetime import datetime, timedelta, timezone

from umon.models import Finding
from umon.storage.base import DONE, PENDING, RESOLVED, UpdateStore
from umon.storage.sqlite import SQLiteStore


class MemoryStore(UpdateStore):
    """Pure-Python backend used to prove the interface is database-agnostic."""
    name = "memory"

    def __init__(self):
        self.rows = []

    @classmethod
    def from_config(cls, cfg):
        return cls()

    def add_finding(self, system, source, finding):
        if any(r["unique_key"] == finding.unique_key for r in self.rows):
            return False
        self.rows.append({
            "guid": str(uuid.uuid4()),
            "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "system": system, "source": source,
            "subject": finding.subject, "description": finding.description,
            "unique_key": finding.unique_key,
            "actioned": PENDING, "notified": 0})
        return True

    def resolve_missing(self, source, current_keys):
        n = 0
        for r in self.rows:
            if r["source"] == source and r["actioned"] == PENDING \
                    and r["unique_key"] not in current_keys:
                r["actioned"] = RESOLVED
                n += 1
        return n

    def sources_with_pending(self):
        return sorted({r["source"] for r in self.rows if r["actioned"] == PENDING})

    def unnotified_pending(self, source):
        return sorted((dict(r) for r in self.rows if r["actioned"] == PENDING
                       and r["notified"] == 0 and r["source"] == source),
                      key=lambda r: r["subject"])

    def notified_backlog(self, source):
        return sum(1 for r in self.rows if r["actioned"] == PENDING
                   and r["notified"] == 1 and r["source"] == source)

    def mark_notified(self, guids):
        for r in self.rows:
            if r["guid"] in guids:
                r["notified"] = 1

    def rearm_stale(self, source, days, now=None):
        cutoff = (now or datetime.now(timezone.utc)) - timedelta(days=days)
        n = 0
        for r in self.rows:
            if r["actioned"] == PENDING and r["notified"] == 1 \
                    and r["source"] == source \
                    and datetime.fromisoformat(r["created_at"]) <= cutoff:
                r["notified"] = 0
                n += 1
        return n

    def known_sources(self):
        return sorted({r["source"] for r in self.rows})

    def list_pending(self):
        return sorted(({k: r[k] for k in ("guid", "created_at", "source", "subject")}
                       for r in self.rows if r["actioned"] == PENDING),
                      key=lambda r: r["created_at"])

    def mark_done(self, guid_prefix):
        n = 0
        for r in self.rows:
            if r["actioned"] == PENDING and r["guid"].startswith(guid_prefix):
                r["actioned"] = DONE
                n += 1
        return n

    def mark_all_done(self, source=None):
        n = 0
        for r in self.rows:
            if r["actioned"] == PENDING and (source is None or r["source"] == source):
                r["actioned"] = DONE
                n += 1
        return n

    def all_rows(self):
        return [dict(r) for r in self.rows]

    def commit(self):
        pass

    def close(self):
        pass


def f(key):
    return Finding(subject=key, description=f"desc {key}", unique_key=key)


class StoreContract:
    """Mixin: subclasses provide make_store()."""

    def setUp(self):
        self.store = self.make_store()

    def tearDown(self):
        self.store.close()

    def test_add_is_idempotent_per_unique_key(self):
        self.assertTrue(self.store.add_finding("Box", "apt", f("a")))
        self.assertFalse(self.store.add_finding("Box", "apt", f("a")))
        self.assertEqual(len(self.store.all_rows()), 1)

    def test_resolve_missing_only_touches_that_source(self):
        self.store.add_finding("Box", "apt", f("a"))
        self.store.add_finding("Box", "apt", f("b"))
        self.store.add_finding("Box", "docker", f("d"))
        self.assertEqual(self.store.resolve_missing("apt", {"a"}), 1)
        status = {r["unique_key"]: r["actioned"] for r in self.store.all_rows()}
        self.assertEqual(status, {"a": PENDING, "b": RESOLVED, "d": PENDING})

    def test_mark_done_by_category_and_guid(self):
        self.store.add_finding("Box", "apt", f("a"))
        self.store.add_finding("Box", "docker", f("d"))
        guid = next(r["guid"] for r in self.store.all_rows() if r["unique_key"] == "d")
        self.assertEqual(self.store.mark_all_done("apt"), 1)
        self.assertEqual(self.store.mark_done(guid[:8]), 1)
        self.assertEqual(self.store.list_pending(), [])

    def test_known_sources_and_pending_sources(self):
        self.store.add_finding("Box", "apt", f("a"))
        self.store.add_finding("Box", "docker", f("d"))
        self.store.mark_all_done("docker")
        self.assertEqual(self.store.known_sources(), ["apt", "docker"])
        self.assertEqual(self.store.sources_with_pending(), ["apt"])

    def test_notified_flow(self):
        self.store.add_finding("Box", "apt", f("a"))
        pending = self.store.unnotified_pending("apt")
        self.assertEqual([p["unique_key"] for p in pending], ["a"])
        self.store.mark_notified([p["guid"] for p in pending])
        self.assertEqual(self.store.unnotified_pending("apt"), [])
        self.assertEqual(self.store.notified_backlog("apt"), 1)

    def test_rearm_stale_uses_the_given_clock(self):
        self.store.add_finding("Box", "apt", f("a"))
        self.store.mark_notified([r["guid"] for r in self.store.all_rows()])
        self.assertEqual(self.store.rearm_stale("apt", 1), 0)      # just created
        later = datetime.now(timezone.utc) + timedelta(days=2)
        self.assertEqual(self.store.rearm_stale("apt", 1, now=later), 1)
        self.assertEqual(len(self.store.unnotified_pending("apt")), 1)


class SQLiteContractTests(StoreContract, unittest.TestCase):
    def make_store(self):
        return SQLiteStore(":memory:")


class MemoryContractTests(StoreContract, unittest.TestCase):
    def make_store(self):
        return MemoryStore()


if __name__ == "__main__":
    unittest.main()
