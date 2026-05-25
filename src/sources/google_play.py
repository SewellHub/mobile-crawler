"""
Google Play Store — Reviews & Search
======================================
Scrapes reviews and app data from the Play Store web interface.
No API key needed. Uses the internal batchexecute RPC endpoint.
"""

import json
import re
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone

import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))
from src.base_source import BaseSource, CrawlResult


class GooglePlayReviews(BaseSource):
    """Fetch reviews for specific mobile games from Google Play."""
    name = "Google Play Reviews"
    source_id = "google_play_reviews"
    category = "store_reviews"
    requires_key = False

    # Review sort options
    SORT_NEWEST = 2
    SORT_RATING = 3
    SORT_HELPFULNESS = 1

    def fetch(self, config: dict) -> list[CrawlResult]:
        results = []
        games = config.get("mobile_games", [])
        if not games:
            games = self._get_default_games()

        for game in games:
            pkg = game.get("play_id", "")
            name = game.get("name", pkg)
            if not pkg:
                continue

            self._log(f"Fetching reviews for {name} ({pkg})")
            reviews = self._fetch_reviews(pkg, max_reviews=200)
            self._log(f"  Got {len(reviews)} reviews")

            for r in reviews:
                results.append(CrawlResult(
                    source_id=self.source_id,
                    source_name=self.name,
                    category="store_review",
                    title=f"{name} review ({r.get('rating', '?')}★)",
                    text=r.get("text", ""),
                    url=f"https://play.google.com/store/apps/details?id={pkg}",
                    game=name,
                    game_id=pkg,
                    platform="android",
                    store="google_play",
                    rating=r.get("rating"),
                    votes_up=r.get("thumbs_up", 0),
                    device=r.get("device"),
                    app_version=r.get("app_version"),
                    timestamp=r.get("timestamp"),
                ))
            self._rate_limit(1.0)

        return results

    def _fetch_reviews(self, package_id: str, max_reviews: int = 200) -> list[dict]:
        """
        Fetch reviews via Google Play's internal batchexecute API.
        Falls back to HTML scraping if batchexecute fails.
        """
        reviews = []

        # Method 1: batchexecute RPC (most reviews)
        try:
            batch_reviews = self._batchexecute_reviews(package_id, max_reviews)
            if batch_reviews:
                return batch_reviews
        except Exception:
            pass

        # Method 2: Scrape the HTML page for reviews
        try:
            html_reviews = self._scrape_html_reviews(package_id)
            if html_reviews:
                return html_reviews
        except Exception:
            pass

        return reviews

    def _batchexecute_reviews(self, package_id: str, max_reviews: int) -> list[dict]:
        """Use Google Play's internal batchexecute endpoint to fetch reviews."""
        reviews = []
        token = None

        for batch in range(max_reviews // 40 + 1):
            if len(reviews) >= max_reviews:
                break

            # Build the request payload
            if token is None:
                # First page — newest, 1-2 star (bug reports)
                body = f'f.req=[[["UsvDTd","[null,null,[2,{self.SORT_NEWEST},[40,null,null],null,[1,2]],[\"{package_id}\",7]]",null,"generic"]]]'
            else:
                body = f'f.req=[[["UsvDTd","[null,null,[2,{self.SORT_NEWEST},[40,null,\\"{token}\\"],null,[1,2]],[\"{package_id}\",7]]",null,"generic"]]]'

            url = "https://play.google.com/_/PlayStoreUi/data/batchexecute?rpcids=UsvDTd&hl=en&gl=us"
            headers = {
                "Content-Type": "application/x-www-form-urlencoded;charset=utf-8",
            }

            raw = self._make_request(url, headers=headers, data=body.encode(), timeout=20)
            if not raw:
                break

            text = raw.decode("utf-8", errors="replace")

            # Parse the nested JSON response
            try:
                # Find the JSON payload in the response
                lines = text.split("\n")
                for line in lines:
                    line = line.strip()
                    if line.startswith("["):
                        try:
                            outer = json.loads(line)
                            if outer and isinstance(outer[0], list):
                                inner_str = outer[0][2]
                                if inner_str:
                                    inner = json.loads(inner_str)
                                    page_reviews, token = self._parse_batch_reviews(inner)
                                    reviews.extend(page_reviews)
                        except (json.JSONDecodeError, IndexError, TypeError):
                            continue
            except Exception:
                break

            if not token:
                break
            self._rate_limit(0.5)

        return reviews[:max_reviews]

    def _parse_batch_reviews(self, data) -> tuple[list[dict], str | None]:
        """Parse the batchexecute response into review dicts."""
        reviews = []
        token = None

        try:
            # Navigate the deeply nested response structure
            review_list = data
            if isinstance(data, list) and len(data) > 0:
                # Try to find the review array
                if isinstance(data[0], list):
                    review_list = data[0]

            for item in review_list:
                if not isinstance(item, list) or len(item) < 5:
                    continue
                try:
                    text = item[4] if len(item) > 4 else ""
                    if not text or not isinstance(text, str):
                        continue
                    rating = item[2] if len(item) > 2 else None
                    thumbs = item[6] if len(item) > 6 else 0
                    ts = None
                    if len(item) > 5 and isinstance(item[5], list) and len(item[5]) > 0:
                        ts_val = item[5][0]
                        if isinstance(ts_val, (int, float)) and ts_val > 1000000000:
                            ts = datetime.fromtimestamp(ts_val, tz=timezone.utc).isoformat()
                    device = None
                    app_ver = None
                    if len(item) > 10 and isinstance(item[10], str):
                        app_ver = item[10]

                    reviews.append({
                        "text": text,
                        "rating": rating,
                        "thumbs_up": thumbs if isinstance(thumbs, int) else 0,
                        "device": device,
                        "app_version": app_ver,
                        "timestamp": ts,
                    })
                except (IndexError, TypeError):
                    continue

            # Extract pagination token
            if isinstance(data, list) and len(data) > 1:
                if isinstance(data[-1], list) and len(data[-1]) > 0:
                    possible_token = data[-1][-1]
                    if isinstance(possible_token, str) and len(possible_token) > 10:
                        token = possible_token

        except Exception:
            pass

        return reviews, token

    def _scrape_html_reviews(self, package_id: str) -> list[dict]:
        """Fallback: scrape reviews from the HTML page."""
        url = f"https://play.google.com/store/apps/details?id={package_id}&hl=en&gl=us"
        html = self._get_text(url, timeout=20)
        if not html:
            return []

        reviews = []

        # Find review blocks in the HTML
        # Reviews are in divs with specific data attributes
        review_pattern = re.compile(
            r'<div[^>]*jscontroller="H6eOGe"[^>]*>.*?</div>\s*</div>\s*</div>',
            re.DOTALL
        )

        # Simpler approach — find review text in the page
        text_blocks = re.findall(
            r'<span[^>]*jsname="bN97Pc"[^>]*>(.*?)</span>',
            html, re.DOTALL
        )

        # Find star ratings
        star_blocks = re.findall(
            r'aria-label="Rated (\d) stars out of five stars"',
            html
        )

        for i, text in enumerate(text_blocks):
            clean_text = re.sub(r'<[^>]+>', '', text).strip()
            if not clean_text or len(clean_text) < 10:
                continue
            rating = int(star_blocks[i]) if i < len(star_blocks) else None
            reviews.append({
                "text": clean_text,
                "rating": rating,
                "thumbs_up": 0,
                "device": None,
                "app_version": None,
                "timestamp": None,
            })

        return reviews

    def _get_default_games(self) -> list[dict]:
        """Default list of top mobile games to crawl."""
        return [
            {"name": "Genshin Impact", "play_id": "com.miHoYo.GenshinImpact"},
            {"name": "PUBG Mobile", "play_id": "com.tencent.ig"},
            {"name": "Call of Duty: Mobile", "play_id": "com.activision.callofduty.shooter"},
            {"name": "Clash of Clans", "play_id": "com.supercell.clashofclans"},
            {"name": "Clash Royale", "play_id": "com.supercell.clashroyale"},
            {"name": "Brawl Stars", "play_id": "com.supercell.brawlstars"},
            {"name": "Roblox", "play_id": "com.roblox.client"},
            {"name": "Candy Crush Saga", "play_id": "com.king.candycrushsaga"},
            {"name": "Among Us", "play_id": "com.innersloth.spacemafia"},
            {"name": "Mobile Legends", "play_id": "com.mobile.legends"},
            {"name": "Free Fire", "play_id": "com.dts.freefireth"},
            {"name": "Pokemon GO", "play_id": "com.nianticlabs.pokemongo"},
            {"name": "Subway Surfers", "play_id": "com.kiloo.subwaysurf"},
            {"name": "Honkai: Star Rail", "play_id": "com.HoYoverse.hkrpgoversea"},
            {"name": "Diablo Immortal", "play_id": "com.blizzard.diablo.immortal"},
            {"name": "Fortnite", "play_id": "com.epicgames.fortnite"},
            {"name": "Stumble Guys", "play_id": "com.kitka.stumbleguys"},
            {"name": "Monopoly GO!", "play_id": "com.scopely.monopolygo"},
            {"name": "Royal Match", "play_id": "com.dreamgames.royalmatch"},
            {"name": "AFK Journey", "play_id": "com.farlightgames.igame.gp"},
        ]


class GooglePlaySearch(BaseSource):
    """Search Google Play for mobile game listings and metadata."""
    name = "Google Play Search"
    source_id = "google_play_search"
    category = "store_metadata"
    requires_key = False

    def fetch(self, config: dict) -> list[CrawlResult]:
        """Search for trending/new mobile games on Google Play."""
        results = []
        search_terms = config.get("search_terms", [
            "new mobile games 2026",
            "popular mobile games",
            "trending mobile games",
        ])

        for term in search_terms[:3]:
            self._log(f"Searching: {term}")
            encoded = urllib.parse.quote(term)
            url = f"https://play.google.com/store/search?q={encoded}&c=apps&hl=en&gl=us"
            html = self._get_text(url, timeout=15)
            if not html:
                continue

            # Extract app titles and IDs
            apps = re.findall(
                r'href="/store/apps/details\?id=([^"&]+)"[^>]*>.*?<span[^>]*>([^<]+)</span>',
                html, re.DOTALL
            )
            seen = set()
            for app_id, title in apps:
                if app_id in seen:
                    continue
                seen.add(app_id)
                results.append(CrawlResult(
                    source_id=self.source_id,
                    source_name=self.name,
                    category="store_listing",
                    title=title.strip(),
                    text=f"Mobile game listing: {title.strip()} ({app_id})",
                    url=f"https://play.google.com/store/apps/details?id={app_id}",
                    game=title.strip(),
                    game_id=app_id,
                    platform="android",
                    store="google_play",
                ))
            self._rate_limit(1.0)

        self._log(f"Found {len(results)} app listings")
        return results
