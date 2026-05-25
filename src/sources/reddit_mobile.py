"""
Reddit Mobile Gaming — Subreddit Scraper
==========================================
Crawls mobile gaming subreddits for bug reports and issue discussions.
Uses Reddit's JSON endpoints (no API key needed for public posts).
Falls back to OAuth API if a key is provided.
"""

import json
import time
import urllib.parse

import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))
from src.base_source import BaseSource, CrawlResult


class RedditMobileGaming(BaseSource):
    """Crawl mobile gaming subreddits for bug reports."""
    name = "Reddit Mobile Gaming"
    source_id = "reddit_mobile"
    category = "forum"
    requires_key = False  # Works without key via .json endpoints

    SUBREDDITS = [
        "AndroidGaming",
        "iosgaming",
        "MobileGaming",
        "gachagaming",
        "PokemonGo",
        "ClashOfClans",
        "ClashRoyale",
        "BrawlStars",
        "Genshin_Impact",
        "RobloxMobile",
        "CallOfDutyMobile",
        "PUBGMobile",
        "MobileLegendsGame",
        "DiabloImmortal",
        "HonkaiStarRail",
        "StumbleGuys",
    ]

    # Keywords that indicate a bug report (for filtering)
    BUG_KEYWORDS = [
        "bug", "crash", "error", "glitch", "broken", "fix", "issue",
        "not working", "can't", "unable", "freezes", "lag", "server",
        "stuck", "black screen", "won't load", "maintenance", "down",
        "battery", "overheat", "storage", "update broke", "login",
    ]

    def fetch(self, config: dict) -> list[CrawlResult]:
        results = []
        subs = config.get("subreddits", self.SUBREDDITS)
        max_per_sub = config.get("reddit_max_per_sub", 50)

        for sub in subs:
            self._log(f"Crawling r/{sub}")
            posts = self._fetch_subreddit(sub, limit=max_per_sub)
            self._log(f"  Got {len(posts)} posts")

            for post in posts:
                title = post.get("title", "")
                text = post.get("selftext", "")
                combined = (title + " " + text).lower()

                # Score bug relevance
                bug_score = sum(1 for kw in self.BUG_KEYWORDS if kw in combined)

                results.append(CrawlResult(
                    source_id=self.source_id,
                    source_name=self.name,
                    category="forum_post",
                    title=title,
                    text=text[:2000] if text else title,
                    url=f"https://reddit.com{post.get('permalink', '')}",
                    game=self._extract_game(sub, title),
                    platform="mobile",
                    store="none",
                    votes_up=post.get("ups", 0),
                    reply_count=post.get("num_comments", 0),
                    timestamp=post.get("created_utc"),
                    extra={
                        "subreddit": sub,
                        "bug_relevance": bug_score,
                        "is_bug_report": bug_score >= 2,
                        "flair": post.get("link_flair_text", ""),
                        "score": post.get("score", 0),
                    },
                ))
            self._rate_limit(1.0)  # Be respectful to Reddit

        return results

    def _fetch_subreddit(self, subreddit: str, limit: int = 50) -> list[dict]:
        """Fetch recent posts from a subreddit using the public JSON endpoint."""
        posts = []
        after = None

        while len(posts) < limit:
            url = f"https://www.reddit.com/r/{subreddit}/new.json?limit=100&raw_json=1"
            if after:
                url += f"&after={after}"

            data = self._get_json(url, timeout=15)
            if not data or "data" not in data:
                break

            children = data["data"].get("children", [])
            if not children:
                break

            for child in children:
                post = child.get("data", {})
                if post:
                    posts.append(post)

            after = data["data"].get("after")
            if not after:
                break

            if len(posts) >= limit:
                break
            self._rate_limit(1.0)

        return posts[:limit]

    @staticmethod
    def _extract_game(subreddit: str, title: str) -> str:
        """Try to map the subreddit to a game name."""
        sub_game_map = {
            "PokemonGo": "Pokemon GO",
            "ClashOfClans": "Clash of Clans",
            "ClashRoyale": "Clash Royale",
            "BrawlStars": "Brawl Stars",
            "Genshin_Impact": "Genshin Impact",
            "RobloxMobile": "Roblox",
            "CallOfDutyMobile": "Call of Duty: Mobile",
            "PUBGMobile": "PUBG Mobile",
            "MobileLegendsGame": "Mobile Legends",
            "DiabloImmortal": "Diablo Immortal",
            "HonkaiStarRail": "Honkai: Star Rail",
            "StumbleGuys": "Stumble Guys",
        }
        return sub_game_map.get(subreddit, subreddit)
