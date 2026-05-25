"""
Mobile Game Crawler — Source Registry
All source modules register themselves here.
"""

from .google_play import GooglePlayReviews, GooglePlaySearch
from .app_store import AppStoreReviews, AppStoreLookup
from .mobile_news import (
    PocketGamerRSS, TouchArcadeRSS, PocketTacticsRSS,
    DroidGamersRSS, GamezeboRSS, PocketGamerBizRSS,
)
from .reddit_mobile import RedditMobileGaming
from .game_apis import SupercellAPI

ALL_SOURCES = [
    # Store reviews — primary bug sources
    GooglePlayReviews(),
    GooglePlaySearch(),
    AppStoreReviews(),
    AppStoreLookup(),
    # Mobile news sites
    PocketGamerRSS(),
    TouchArcadeRSS(),
    PocketTacticsRSS(),
    DroidGamersRSS(),
    GamezeboRSS(),
    PocketGamerBizRSS(),
    # Reddit
    RedditMobileGaming(),
    # Game-specific APIs
    SupercellAPI(),
]
