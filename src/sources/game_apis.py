"""
Game-Specific APIs — Supercell, etc.
======================================
Crawls game-specific APIs for server status, known issues, and metadata.
"""

import json
import urllib.parse

import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))
from src.base_source import BaseSource, CrawlResult


class SupercellAPI(BaseSource):
    """Crawl Supercell's official API for game data and known issues."""
    name = "Supercell API"
    source_id = "supercell_api"
    category = "game_api"
    requires_key = True
    key_config_name = "supercell_api_key"

    # Supercell games
    GAMES = {
        "clash_of_clans": {
            "name": "Clash of Clans",
            "base_url": "https://api.clashofclans.com/v1",
        },
        "clash_royale": {
            "name": "Clash Royale",
            "base_url": "https://api.clashroyale.com/v1",
        },
        "brawl_stars": {
            "name": "Brawl Stars",
            "base_url": "https://api.brawlstars.com/v1",
        },
    }

    def fetch(self, config: dict) -> list[CrawlResult]:
        results = []
        api_key = self.get_key(config)
        if not api_key:
            self._log("No Supercell API key — skipping")
            return results

        headers = {
            "Authorization": f"Bearer {api_key}",
            "Accept": "application/json",
        }

        for game_id, game_info in self.GAMES.items():
            self._log(f"Checking {game_info['name']}")
            base = game_info["base_url"]

            # Fetch server status / metadata where available
            # Note: Supercell API doesn't have a direct "known issues" endpoint,
            # but we can check gold/elixir leagues, rankings, etc. to infer
            # server health. For now, just verify API is up.
            test_url = f"{base}/locations?limit=5"
            data = self._get_json(test_url, headers=headers, timeout=10)

            if data and "items" in data:
                results.append(CrawlResult(
                    source_id=self.source_id,
                    source_name=self.name,
                    category="game_api_status",
                    title=f"{game_info['name']} — API Online",
                    text=f"{game_info['name']} API responding normally. {len(data['items'])} locations available.",
                    url=base,
                    game=game_info["name"],
                    platform="mobile",
                    store="none",
                    extra={"api_status": "online", "game_id": game_id},
                ))
            elif data and "reason" in data:
                results.append(CrawlResult(
                    source_id=self.source_id,
                    source_name=self.name,
                    category="game_api_status",
                    title=f"{game_info['name']} — API Error",
                    text=f"{game_info['name']} API error: {data.get('message', data.get('reason', 'Unknown'))}",
                    url=base,
                    game=game_info["name"],
                    platform="mobile",
                    store="none",
                    extra={"api_status": "error", "game_id": game_id, "error": data},
                ))
            else:
                results.append(CrawlResult(
                    source_id=self.source_id,
                    source_name=self.name,
                    category="game_api_status",
                    title=f"{game_info['name']} — API Unreachable",
                    text=f"{game_info['name']} API is not responding. Possible server issues.",
                    url=base,
                    game=game_info["name"],
                    platform="mobile",
                    store="none",
                    extra={"api_status": "down", "game_id": game_id},
                ))

            self._rate_limit(0.5)

        return results
