"""
Mobile Gaming News — RSS Feeds
================================
Crawls mobile gaming news sites for bug reports, patch notes,
and issue coverage via RSS/Atom feeds.
"""

import re
import xml.etree.ElementTree as ET
from datetime import datetime

import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))
from src.base_source import BaseSource, CrawlResult


class RSSSource(BaseSource):
    """Base class for RSS/Atom feed sources."""
    feed_url: str = ""
    site_url: str = ""

    def fetch(self, config: dict) -> list[CrawlResult]:
        results = []
        self._log(f"Fetching RSS: {self.feed_url}")

        text = self._get_text(self.feed_url, timeout=15, skip_ssl=True)
        if not text:
            self._log("  Failed to fetch feed")
            return results

        try:
            entries = self._parse_feed(text)
            self._log(f"  Got {len(entries)} entries")

            # Filter for bug/issue related posts
            issue_keywords = [
                "bug", "crash", "fix", "patch", "update", "issue", "problem",
                "error", "broken", "glitch", "lag", "performance", "server",
                "maintenance", "outage", "hotfix", "emergency", "battery",
                "freeze", "not working", "won't load", "can't connect",
            ]

            for entry in entries:
                title_lower = entry.get("title", "").lower()
                desc_lower = entry.get("description", "").lower()
                combined = title_lower + " " + desc_lower

                # Score relevance to bug/issue reports
                relevance = sum(1 for kw in issue_keywords if kw in combined)

                results.append(CrawlResult(
                    source_id=self.source_id,
                    source_name=self.name,
                    category="news",
                    title=entry.get("title", ""),
                    text=entry.get("description", ""),
                    url=entry.get("link", self.site_url),
                    platform="mobile",
                    store="none",
                    timestamp=entry.get("published"),
                    extra={
                        "issue_relevance": relevance,
                        "is_bug_related": relevance >= 2,
                    },
                ))

        except Exception as e:
            self._log(f"  Parse error: {e}")

        return results

    def _parse_feed(self, text: str) -> list[dict]:
        """Parse RSS or Atom XML into a list of entry dicts."""
        entries = []
        try:
            root = ET.fromstring(text)
        except ET.ParseError:
            return entries

        # Remove namespaces for easier parsing
        ns = {"atom": "http://www.w3.org/2005/Atom"}

        # Try RSS 2.0
        channel = root.find("channel")
        if channel is not None:
            for item in channel.findall("item"):
                entry = {
                    "title": self._el_text(item, "title"),
                    "link": self._el_text(item, "link"),
                    "description": self._clean_html(self._el_text(item, "description")),
                    "published": self._el_text(item, "pubDate"),
                }
                if entry["title"]:
                    entries.append(entry)
            return entries

        # Try Atom
        for item in root.findall("atom:entry", ns):
            link_el = item.find("atom:link", ns)
            link = link_el.get("href", "") if link_el is not None else ""
            content = self._el_text(item, "atom:content", ns) or self._el_text(item, "atom:summary", ns)
            entry = {
                "title": self._el_text(item, "atom:title", ns),
                "link": link,
                "description": self._clean_html(content or ""),
                "published": self._el_text(item, "atom:published", ns) or self._el_text(item, "atom:updated", ns),
            }
            if entry["title"]:
                entries.append(entry)

        # Try without namespace (some feeds)
        if not entries:
            for item in root.findall("entry"):
                link_el = item.find("link")
                link = link_el.get("href", "") if link_el is not None else ""
                content = self._el_text(item, "content") or self._el_text(item, "summary")
                entry = {
                    "title": self._el_text(item, "title"),
                    "link": link,
                    "description": self._clean_html(content or ""),
                    "published": self._el_text(item, "published") or self._el_text(item, "updated"),
                }
                if entry["title"]:
                    entries.append(entry)

        return entries

    @staticmethod
    def _el_text(parent, tag, ns=None) -> str:
        if ns:
            el = parent.find(tag, ns)
        else:
            el = parent.find(tag)
        return el.text.strip() if el is not None and el.text else ""

    @staticmethod
    def _clean_html(text: str) -> str:
        """Strip HTML tags and decode entities."""
        text = re.sub(r'<[^>]+>', ' ', text)
        text = re.sub(r'&amp;', '&', text)
        text = re.sub(r'&lt;', '<', text)
        text = re.sub(r'&gt;', '>', text)
        text = re.sub(r'&quot;', '"', text)
        text = re.sub(r'&#\d+;', '', text)
        text = re.sub(r'\s+', ' ', text)
        return text.strip()[:1000]


class PocketGamerRSS(RSSSource):
    name = "Pocket Gamer"
    source_id = "pocket_gamer"
    category = "mobile_news"
    feed_url = "https://www.pocketgamer.com/rss/"
    site_url = "https://www.pocketgamer.com"


class TouchArcadeRSS(RSSSource):
    name = "Touch Arcade"
    source_id = "touch_arcade"
    category = "mobile_news"
    feed_url = "https://toucharcade.com/feed/"
    site_url = "https://toucharcade.com"


class PocketTacticsRSS(RSSSource):
    name = "Pocket Tactics"
    source_id = "pocket_tactics"
    category = "mobile_news"
    feed_url = "https://www.pockettactics.com/feed"
    site_url = "https://www.pockettactics.com"


class DroidGamersRSS(RSSSource):
    name = "Droid Gamers"
    source_id = "droid_gamers"
    category = "mobile_news"
    feed_url = "https://www.droidgamers.com/feed/"
    site_url = "https://www.droidgamers.com"


class GamezeboRSS(RSSSource):
    name = "Gamezebo"
    source_id = "gamezebo"
    category = "mobile_news"
    feed_url = "https://www.gamezebo.com/feed/"
    site_url = "https://www.gamezebo.com"


class PocketGamerBizRSS(RSSSource):
    name = "PocketGamer.biz"
    source_id = "pocket_gamer_biz"
    category = "mobile_news"
    feed_url = "https://www.pocketgamer.biz/feed/"
    site_url = "https://www.pocketgamer.biz"
