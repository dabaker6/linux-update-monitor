import unittest
from configparser import ConfigParser

from umon.app import build_monitors
from umon.models import ConfigError, Finding, MonitorError, MonitorResult
from umon.monitors import REGISTRY as MONITORS
from umon.monitors.apt import parse_upgradable
from umon.monitors.base import Monitor
from umon.monitors.dnf import parse_check_update
from umon.notifiers.base import Notifier
from umon.service import UpdateService
from umon.storage.sqlite import SQLiteStore


class FakeMonitor(Monitor):
    def __init__(self, name, result=None, error=None, available=True):
        self.name = name
        self.result = result or MonitorResult()
        self.error = error
        self.available = available

    @classmethod
    def from_config(cls, cfg):
        return cls("fake")

    def is_available(self):
        return self.available

    def check(self):
        if self.error:
            raise self.error
        return self.result


class FakeNotifier(Notifier):
    name = "fake"

    def __init__(self, ok=True):
        self.sent = []
        self.ok = ok

    @classmethod
    def from_config(cls, cfg):
        return cls()

    def send(self, notification):
        self.sent.append(notification)
        return self.ok


def f(key, subject=None):
    return Finding(subject=subject or key, description=f"desc {key}", unique_key=key)


_OPEN_STORES = []


def make_service(monitors, notifier=None, renotify=None):
    store = SQLiteStore(":memory:")
    _OPEN_STORES.append(store)
    notifier = notifier or FakeNotifier()
    svc = UpdateService(store, monitors, notifier, "TestBox", renotify)
    return svc, store, notifier


def rows(store):
    return store.all_rows()


class ServiceTests(unittest.TestCase):
    def tearDown(self):
        while _OPEN_STORES:
            _OPEN_STORES.pop().close()

    def test_findings_flow_into_db_with_monitor_name_as_source(self):
        m = FakeMonitor("apt", MonitorResult([f("a"), f("b")]))
        svc, store, _ = make_service([m])
        svc.check()
        got = rows(store)
        self.assertEqual(len(got), 2)
        self.assertEqual({r["source"] for r in got}, {"apt"})
        self.assertEqual({r["system"] for r in got}, {"TestBox"})

    def test_repeated_findings_are_not_duplicated(self):
        m = FakeMonitor("github", MonitorResult([f("a")]))
        svc, store, _ = make_service([m])
        svc.check()
        svc.check()
        self.assertEqual(len(rows(store)), 1)

    def test_complete_monitor_resolves_items_no_longer_reported(self):
        m = FakeMonitor("apt", MonitorResult([f("a"), f("b")], complete=True))
        svc, store, _ = make_service([m])
        svc.check()
        m.result = MonitorResult([f("a")], complete=True)
        svc.check()
        status = {r["unique_key"]: r["actioned"] for r in rows(store)}
        self.assertEqual(status, {"a": 0, "b": 2})

    def test_incomplete_monitor_does_not_resolve_items(self):
        m = FakeMonitor("github", MonitorResult([f("a")]))
        svc, store, _ = make_service([m])
        svc.check()
        m.result = MonitorResult([])
        svc.check()
        self.assertEqual(rows(store)[0]["actioned"], 0)

    def test_failing_monitor_resolves_nothing_and_does_not_stop_others(self):
        broken = FakeMonitor("apt", error=MonitorError("boom"))
        other = FakeMonitor("docker", MonitorResult([f("d")]))
        svc, store, _ = make_service([broken, other])
        store.add_finding("TestBox", "apt", f("a"))   # pending from an earlier run
        svc.check()
        status = {r["unique_key"]: (r["source"], r["actioned"]) for r in rows(store)}
        self.assertEqual(status["a"], ("apt", 0))     # not resolved by the failure
        self.assertEqual(status["d"], ("docker", 0))  # other monitor still ran

    def test_unexpected_exception_is_isolated(self):
        bad = FakeMonitor("bad", error=RuntimeError("kaboom"))
        good = FakeMonitor("good", MonitorResult([f("g")]))
        svc, store, _ = make_service([bad, good])
        svc.check()
        self.assertEqual([r["source"] for r in rows(store)], ["good"])

    def test_unavailable_monitor_is_skipped(self):
        m = FakeMonitor("dnf", MonitorResult([f("x")]), available=False)
        svc, store, _ = make_service([m])
        svc.check()
        self.assertEqual(rows(store), [])

    def test_notifies_once_per_source_and_marks_notified(self):
        a = FakeMonitor("apt", MonitorResult([f("a"), f("b")], complete=True))
        d = FakeMonitor("docker", MonitorResult([f("d")]))
        svc, store, notifier = make_service([a, d])
        svc.check()
        self.assertEqual(sorted(n.source for n in notifier.sent), ["apt", "docker"])
        apt_note = next(n for n in notifier.sent if n.source == "apt")
        self.assertEqual(apt_note.title, "2 update(s) pending for TestBox")
        svc.check()   # nothing new: no further notifications
        self.assertEqual(len(notifier.sent), 2)

    def test_failed_send_leaves_items_unnotified_for_retry(self):
        m = FakeMonitor("apt", MonitorResult([f("a")]))
        svc, store, notifier = make_service([m], notifier=FakeNotifier(ok=False))
        svc.check()
        self.assertEqual(rows(store)[0]["notified"], 0)

    def test_notification_mentions_backlog(self):
        m = FakeMonitor("apt", MonitorResult([f("a")]))
        svc, store, notifier = make_service([m])
        svc.check()
        m.result = MonitorResult([f("a"), f("b")])
        svc.check()
        self.assertIn("(1 older items still unactioned)", notifier.sent[1].message)


class ConfigSelectionTests(unittest.TestCase):
    def cfg(self, text):
        c = ConfigParser()
        c.read_string(text)
        return c

    def test_default_is_all_registered_monitors(self):
        names = [m.name for m in build_monitors(self.cfg("[general]\n"))]
        self.assertEqual(sorted(names), sorted(MONITORS))

    def test_monitors_list_selects_only_those(self):
        cfg = self.cfg("[general]\nmonitors = apt\n")
        self.assertEqual([m.name for m in build_monitors(cfg)], ["apt"])

    def test_enabled_false_skips_listed_monitor(self):
        cfg = self.cfg("[general]\nmonitors = apt, docker\n[docker]\nenabled = false\n")
        self.assertEqual([m.name for m in build_monitors(cfg)], ["apt"])

    def test_unknown_monitor_is_a_config_error(self):
        with self.assertRaises(ConfigError):
            build_monitors(self.cfg("[general]\nmonitors = apt, nope\n"))


class ParserTests(unittest.TestCase):
    def test_apt_parse(self):
        text = ("Listing... Done\n"
                "nginx/noble-updates 1.24.0-2ubuntu7.1 amd64 [upgradable from: 1.24.0-2ubuntu7]\n"
                "junk line\n")
        got = parse_upgradable(text)
        self.assertEqual(len(got), 1)
        self.assertEqual(got[0].unique_key, "nginx:1.24.0-2ubuntu7.1")
        self.assertEqual(got[0].description,
                         "nginx: 1.24.0-2ubuntu7 -> 1.24.0-2ubuntu7.1")

    def test_dnf_parse_skips_headers(self):
        text = ("Last metadata expiration check: 0:10:00 ago\n"
                "bash.x86_64     5.2.26-1.fc40   updates\n"
                "Obsoleting Packages\n"
                "Security: kernel-core-6.8 is an installed security update\n")
        got = parse_check_update(text)
        self.assertEqual([g.unique_key for g in got], ["bash:5.2.26-1.fc40"])


if __name__ == "__main__":
    unittest.main()
