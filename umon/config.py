"""Configuration file loading."""

import configparser
from pathlib import Path

from .models import ConfigError

CONFIG_PATHS = [
    Path("/etc/update-monitor.conf"),
    Path(__file__).resolve().parent.parent / "update-monitor.conf",
]

DEFAULT_DB_PATH = "/var/lib/update-monitor/updates.db"


def load_config(paths=CONFIG_PATHS) -> configparser.ConfigParser:
    cfg = configparser.ConfigParser()
    for path in paths:
        if path.exists():
            cfg.read(path)
            return cfg
    raise ConfigError("No config file found (looked for: "
                      + ", ".join(str(p) for p in paths) + ")")
