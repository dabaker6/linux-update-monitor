"""Command-line interface.

Usage:
  update_monitor.py check          # run all monitors, notify new items
  update_monitor.py list           # list unactioned items
  update_monitor.py done <guid>    # mark one item actioned (guid prefix works)
  update_monitor.py done <category>  # mark all pending items in a category
  update_monitor.py done-all       # mark ALL unactioned items actioned
  update_monitor.py done-all <category>  # mark pending items in one category
  update_monitor.py test-notify    # send a test notification

Storage backend is chosen by `database = ...` in [general] (default: sqlite).

Categories are the monitor names, e.g. apt, dnf, system, github, docker.

Config: /etc/update-monitor.conf (or ./update-monitor.conf) - see example.
Cron:   0 8 * * * /usr/local/bin/update_monitor.py check
"""

import logging
import sys

from .app import build_notifier, build_service, build_store
from .config import load_config
from .models import ConfigError, Notification


def cmd_check(cfg, store) -> int:
    build_service(cfg, store).check()
    return 0


def cmd_list(store) -> int:
    rows = store.list_pending()
    if not rows:
        print("Nothing pending. ✓")
        return 0
    for r in rows:
        print(f"{r['guid']}  {r['created_at']}  [{r['source']}] {r['subject']}")
    return 0


def _unknown_category(store, category) -> int:
    known = store.known_sources()
    print(f"error: unknown category '{category}' "
          f"(known: {', '.join(known) or 'none yet'})", file=sys.stderr)
    return 1


def cmd_done(store, target) -> int:
    """`target` is a category name if it matches one, otherwise a guid prefix."""
    if target in store.known_sources():
        n = store.mark_all_done(target)
    else:
        n = store.mark_done(target)
    store.commit()
    print(f"{n} item(s) marked actioned")
    return 0


def cmd_done_all(store, category=None) -> int:
    if category is not None and category not in store.known_sources():
        return _unknown_category(store, category)
    n = store.mark_all_done(category)
    store.commit()
    print(f"{n} item(s) marked actioned"
          + (f" in category '{category}'" if category else ""))
    return 0


def cmd_test_notify(cfg) -> int:
    ok = build_notifier(cfg).send(
        Notification(source="apt", title="update-monitor",
                     message="Test notification ✓"))
    print("sent" if ok else "failed")
    return 0 if ok else 1


def main(argv=None) -> int:
    argv = sys.argv if argv is None else argv
    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(message)s")

    try:
        cfg = load_config()
        store = build_store(cfg)
    except ConfigError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2

    try:
        return dispatch(store, argv, cfg)
    except ConfigError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    finally:
        store.close()


def dispatch(store, argv, cfg=None) -> int:
    cmd = argv[1] if len(argv) > 1 else "check"
    if cmd == "check":
        return cmd_check(cfg, store)
    if cmd == "list":
        return cmd_list(store)
    if cmd == "done" and len(argv) > 2:
        return cmd_done(store, argv[2])
    if cmd == "done-all":
        return cmd_done_all(store, argv[2] if len(argv) > 2 else None)
    if cmd == "test-notify":
        return cmd_test_notify(cfg)
    print(__doc__)
    return 1
