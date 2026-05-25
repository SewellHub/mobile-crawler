"""
Apple App Store — Reviews & Lookup
====================================
Fetches reviews via the iTunes RSS feed and app metadata via the
iTunes Search / Lookup API. No API key needed.
"""

import json
import re
import urllib.parse
from datetime import datetime, timezone

import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))
from src.base_source import BaseSource, CrawlResult


class AppStoreReviews(BaseSource):
    """Fetch App Store reviews via the iTunes RSS feed."""
    name = "App Store Reviews"
    source_id = "app_store_reviews"
    category = "store_reviews"
    requires_key = False

    # iTunes RSS feed gives up to 50 reviews per page, 10 pages max (500 reviews)
    MAX_PAGES = 10

    def fetch(self, config: dict) -> list[CrawlResult]:
        results = []
        games = config.get("mobile_games", [])
        if not games:
            games = self._get_default_games()

        for game in games:
            app_id = game.get("apple_id", "")
            name = game.get("name", str(app_id))
            if not app_id:
                continue

            self._log(f"Fetching reviews for {name} (ID: {app_id})")
            reviews = self._fetch_reviews(app_id, max_pages=5)
            self._log(f"  Got {len(reviews)} reviews")

            for r in reviews:
                results.append(CrawlResult(
                    source_id=self.source_id,
                    source_name=self.name,
                    category="store_review",
                    title=r.get("title", f"{name} review"),
                    text=r.get("text", ""),
                    url=f"https://apps.apple.com/app/id{app_id}",
                    game=name,
                    game_id=str(app_id),
                    platform="ios",
                    store="app_store",
                    rating=r.get("rating"),
                    votes_up=r.get("vote_count", 0),
                    app_version=r.get("app_version"),
                    timestamp=r.get("timestamp"),
                ))
            self._rate_limit(0.5)

        return results

    def _fetch_reviews(self, app_id: str | int, max_pages: int = 5) -> list[dict]:
        """Fetch reviews from the iTunes customer reviews RSS feed."""
        reviews = []

        for page in range(1, min(max_pages + 1, self.MAX_PAGES + 1)):
            # JSON RSS feed — most recent reviews, 50 per page
            url = (
                f"https://itunes.apple.com/us/rss/customerreviews/"
                f"page={page}/id={app_id}/sortby=mostrecent/json"
            )
            data = self._get_json(url, timeout=15)
            if not data:
                break

            try:
                entries = data.get("feed", {}).get("entry", [])
                if not entries:
                    break

                for entry in entries:
                    # Skip the app metadata entry (first entry is sometimes the app itself)
                    if "im:name" in entry and "content" not in entry:
                        continue

                    text = ""
                    if "content" in entry:
                        content = entry["content"]
                        if isinstance(content, dict):
                            text = content.get("label", "")
                        elif isinstance(content, str):
                            text = content

                    if not text or len(text) < 10:
                        continue

                    title = ""
                    if "title" in entry:
                        t = entry["title"]
                        title = t.get("label", "") if isinstance(t, dict) else str(t)

                    rating = None
                    if "im:rating" in entry:
                        r = entry["im:rating"]
                        r_val = r.get("label", "") if isinstance(r, dict) else str(r)
                        try:
                            rating = int(r_val)
                        except (ValueError, TypeError):
                            pass

                    version = None
                    if "im:version" in entry:
                        v = entry["im:version"]
                        version = v.get("label", "") if isinstance(v, dict) else str(v)

                    vote_count = 0
                    if "im:voteCount" in entry:
                        vc = entry["im:voteCount"]
                        vc_val = vc.get("label", "0") if isinstance(vc, dict) else str(vc)
                        try:
                            vote_count = int(vc_val)
                        except (ValueError, TypeError):
                            pass

                    timestamp = None
                    if "updated" in entry:
                        u = entry["updated"]
                        ts_str = u.get("label", "") if isinstance(u, dict) else str(u)
                        if ts_str:
                            timestamp = ts_str

                    reviews.append({
                        "title": title,
                        "text": text,
                        "rating": rating,
                        "vote_count": vote_count,
                        "app_version": version,
                        "timestamp": timestamp,
                    })

            except (KeyError, TypeError, AttributeError):
                break

            self._rate_limit(0.3)

        return reviews

    def _get_default_games(self) -> list[dict]:
        """Default list of top mobile games with Apple IDs."""
        return [
            {"name": "Genshin Impact", "apple_id": "1517783697"},
            {"name": "PUBG Mobile", "apple_id": "1330123889"},
            {"name": "Call of Duty: Mobile", "apple_id": "1287282214"},
            {"name": "Clash of Clans", "apple_id": "529479190"},
            {"name": "Clash Royale", "apple_id": "1053012308"},
            {"name": "Brawl Stars", "apple_id": "1229016807"},
            {"name": "Roblox", "apple_id": "431946152"},
            {"name": "Candy Crush Saga", "apple_id": "553834731"},
            {"name": "Among Us", "apple_id": "1351168404"},
            {"name": "Mobile Legends: Bang Bang", "apple_id": "1160056295"},
            {"name": "Pokemon GO", "apple_id": "1094591345"},
            {"name": "Subway Surfers", "apple_id": "512939461"},
            {"name": "Honkai: Star Rail", "apple_id": "1599719154"},
            {"name": "Diablo Immortal", "apple_id": "1492005122"},
            {"name": "Stumble Guys", "apple_id": "1634685498"},
            {"name": "Monopoly GO!", "apple_id": "1621328561"},
            {"name": "Royal Match", "apple_id": "1482155847"},
            {"name": "AFK Journey", "apple_id": "6479896588"},
        ]


class AppStoreLookup(BaseSource):
    """Search and lookup mobile game metadata from the iTunes API."""
    name = "App Store Lookup"
    source_id = "app_store_lookup"
    category = "store_metadata"
    requires_key = False

    def fetch(self, config: dict) -> list[CrawlResult]:
        """Search for top mobile games and return metadata."""
        results = []
        search_terms = config.get("search_terms", [
            "top mobile games",
            "new mobile games",
            "popular ios games",
        ])

        for term in search_terms[:3]:
            self._log(f"Searching: {term}")
            encoded = urllib.parse.quote(term)
            url = (
                f"https://itunes.apple.com/search?"
                f"term={encoded}&media=software&entity=software&genreId=6014&limit=25"
            )
            data = self._get_json(url, timeout=15)
            if not data or "results" not in data:
                continue

            for app in data["results"]:
                name = app.get("trackName", "")
                app_id = app.get("trackId", "")
                if not name:
                    continue

                rating = app.get("averageUserRating")
                rating_count = app.get("userRatingCount", 0)

                results.append(CrawlResult(
                    source_id=self.source_id,
                    source_name=self.name,
                    category="store_listing",
                    title=name,
                    text=(
                        f"{name} — {app.get('description', '')[:200]}. "
                        f"Rating: {rating:.1f}/5 ({rating_count:,} ratings). "
                        f"Size: {app.get('fileSizeBytes', 'N/A')} bytes. "
                        f"Genre: {app.get('primaryGenreName', 'Games')}."
                    ),
                    url=app.get("trackViewUrl", ""),
                    game=name,
                    game_id=str(app_id),
                    platform="ios",
                    store="app_store",
                    rating=round(rating, 1) if rating else None,
                    extra={
                        "developer": app.get("artistName", ""),
                        "bundle_id": app.get("bundleId", ""),
                        "current_version": app.get("version", ""),
                        "rating_count": rating_count,
                        "price": app.get("price", 0),
                        "genre": app.get("primaryGenreName", ""),
                    },
                ))

            self._rate_limit(0.5)

        self._log(f"Found {len(results)} app listings")
        return results
