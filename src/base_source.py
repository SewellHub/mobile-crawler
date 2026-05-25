"""
Base source class for all mobile crawler sources.
Every source module inherits from this and implements fetch().
"""

import json
import time
import urllib.request
import urllib.error
import ssl
import re
from datetime import datetime, timezone


class CrawlResult:
    """Standardised result from any mobile game source."""
    __slots__ = (
        "source_id", "source_name", "category", "title", "text",
        "url", "game", "game_id", "platform", "store",
        "rating", "votes_up", "views", "reply_count",
        "device", "os_version", "app_version",
        "timestamp", "extra",
    )

    def __init__(self, **kw):
        for s in self.__slots__:
            setattr(self, s, kw.get(s))

    def to_dict(self) -> dict:
        return {s: getattr(self, s) for s in self.__slots__ if getattr(self, s) is not None}


class BaseSource:
    """
    Base class for all mobile crawler sources.
    Subclasses must implement:
        name: str
        source_id: str
        category: str
        requires_key: bool
        fetch(config) -> list[CrawlResult]
    """
    name: str = "Unknown"
    source_id: str = "unknown"
    category: str = "misc"
    requires_key: bool = False
    key_config_name: str = ""

    _ssl_ctx = None

    @classmethod
    def _get_ssl_ctx(cls):
        if cls._ssl_ctx is None:
            cls._ssl_ctx = ssl.create_default_context()
            cls._ssl_ctx.check_hostname = False
            cls._ssl_ctx.verify_mode = ssl.CERT_NONE
        return cls._ssl_ctx

    def fetch(self, config: dict) -> list[CrawlResult]:
        raise NotImplementedError

    def is_enabled(self, config: dict) -> bool:
        sources_cfg = config.get("sources", {})
        if self.source_id in sources_cfg and not sources_cfg[self.source_id]:
            return False
        if self.requires_key:
            key = config.get("api_keys", {}).get(self.key_config_name, "")
            if not key:
                return False
        return True

    def get_key(self, config: dict) -> str:
        return config.get("api_keys", {}).get(self.key_config_name, "")

    # ── HTTP helpers ──────────────────────────────────────

    @staticmethod
    def _make_request(url: str, headers: dict = None, timeout: int = 15,
                      data: bytes = None, skip_ssl: bool = False) -> bytes | None:
        hdrs = {
            "User-Agent": "Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 "
                          "(KHTML, like Gecko) Chrome/116.0.0.0 Mobile Safari/537.36",
            "Accept-Language": "en-GB,en;q=0.9",
        }
        if headers:
            hdrs.update(headers)
        req = urllib.request.Request(url, headers=hdrs, data=data)
        try:
            ctx = BaseSource._get_ssl_ctx() if skip_ssl else None
            with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
                return resp.read()
        except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, OSError):
            return None

    @staticmethod
    def _get_json(url: str, headers: dict = None, timeout: int = 15,
                  skip_ssl: bool = False) -> dict | list | None:
        raw = BaseSource._make_request(url, headers, timeout, skip_ssl=skip_ssl)
        if raw:
            try:
                return json.loads(raw.decode("utf-8", errors="replace"))
            except (json.JSONDecodeError, UnicodeDecodeError):
                pass
        return None

    @staticmethod
    def _get_text(url: str, headers: dict = None, timeout: int = 15,
                  skip_ssl: bool = False) -> str | None:
        raw = BaseSource._make_request(url, headers, timeout, skip_ssl=skip_ssl)
        if raw:
            return raw.decode("utf-8", errors="replace")
        return None

    @staticmethod
    def _rate_limit(seconds: float = 0.5):
        time.sleep(seconds)

    def _log(self, msg: str):
        print(f"  [{self.source_id}] {msg}")
