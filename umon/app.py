"""Composition root: turns the config file into concrete monitors, a notifier
and a service. This is the only place that knows which implementations exist.

Config keys read here:
  [general] system      display name used in notifications
  [general] monitors    comma-separated monitor names to run (default: all)
  [general] notifier    notifier name (default: pushover)
  [general] database    storage backend name (default: sqlite)
  [general] db_path     SQLite file path (used by the sqlite backend)
  [<monitor>] enabled   false to skip a monitor listed above
  [renotify] <monitor>  days before an unactioned item is re-notified
"""

from configparser import ConfigParser

from .models import ConfigError
from .monitors import REGISTRY as MONITORS
from .monitors.base import Monitor
from .notifiers import REGISTRY as NOTIFIERS
from .notifiers.base import Notifier
from .service import UpdateService
from .storage import REGISTRY as STORES
from .storage.base import UpdateStore


def build_monitors(cfg: ConfigParser, registry=MONITORS) -> list[Monitor]:
    if cfg.has_option("general", "monitors") and cfg.get("general", "monitors").strip():
        names = [n.strip() for n in cfg.get("general", "monitors").split(",") if n.strip()]
    else:
        names = list(registry)

    unknown = [n for n in names if n not in registry]
    if unknown:
        raise ConfigError(f"unknown monitor(s): {', '.join(unknown)} "
                          f"(available: {', '.join(registry)})")

    monitors = []
    for name in dict.fromkeys(names):          # dedupe, keep order
        if cfg.getboolean(name, "enabled", fallback=True):
            monitors.append(registry[name].from_config(cfg))
    return monitors


def build_notifier(cfg: ConfigParser, registry=NOTIFIERS) -> Notifier:
    name = cfg.get("general", "notifier", fallback="pushover").strip()
    if name not in registry:
        raise ConfigError(f"unknown notifier: {name} "
                          f"(available: {', '.join(registry)})")
    return registry[name].from_config(cfg)


def build_renotify(cfg: ConfigParser) -> dict[str, int]:
    if not cfg.has_section("renotify"):
        return {}
    return {name: cfg.getint("renotify", name) for name in cfg.options("renotify")}


def build_store(cfg: ConfigParser, registry=STORES) -> UpdateStore:
    name = cfg.get("general", "database", fallback="sqlite").strip()
    if name not in registry:
        raise ConfigError(f"unknown database: {name} "
                          f"(available: {', '.join(registry)})")
    return registry[name].from_config(cfg)


def build_service(cfg: ConfigParser, store: UpdateStore) -> UpdateService:
    return UpdateService(
        store=store,
        monitors=build_monitors(cfg),
        notifier=build_notifier(cfg),
        system_name=cfg.get("general", "system", fallback="Unknown System"),
        renotify=build_renotify(cfg),
    )
