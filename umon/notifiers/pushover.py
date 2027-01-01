"""Pushover provider.

Config:
  [pushover]
  user_key = ...          required
  app_token = ...         optional fallback token

  Each monitor's own section may set app_token (e.g. [apt] app_token), so
  each source shows a different icon in Pushover. Sections without one use
  the [pushover] fallback.
"""

import logging
import urllib.error
import urllib.parse
import urllib.request
import json

from ..models import ConfigError
from .base import Notifier

log = logging.getLogger(__name__)

API_URL = "https://api.pushover.net/1/messages.json"
MESSAGE_LIMIT = 1024  # Pushover message limit


class PushoverNotifier(Notifier):
    name = "pushover"

    def __init__(self, user_key: str, tokens: dict[str, str],
                 default_token: str = ""):
        self.user_key = user_key
        self.tokens = tokens              # section name -> app token
        self.default_token = default_token

    @classmethod
    def from_config(cls, cfg):
        user_key = cfg.get("pushover", "user_key", fallback="")
        if not user_key:
            raise ConfigError("[pushover] user_key is not set")
        tokens = {s: cfg.get(s, "app_token") for s in cfg.sections()
                  if cfg.has_option(s, "app_token")}
        default = cfg.get("pushover", "app_token", fallback="")
        return cls(user_key, tokens, default)

    def send(self, notification) -> bool:
        token = self.tokens.get(notification.source) or self.default_token
        if not token:
            log.error("[pushover] no app_token for source %r", notification.source)
            return False
        data = urllib.parse.urlencode({
            "token": token,
            "user": self.user_key,
            "title": notification.title,
            "message": notification.message[:MESSAGE_LIMIT],
            "priority": notification.priority,
        }).encode()
        req = urllib.request.Request(API_URL, data=data)
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.load(r).get("status") == 1
        except urllib.error.HTTPError as e:
            log.error("[pushover] %s: %s", e, e.read().decode(errors="replace"))
        except urllib.error.URLError as e:
            log.error("[pushover] failed to send: %s", e)
        return False
