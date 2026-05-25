#!/usr/bin/env python3
"""
GameGrip / JaffaAI — Mobile Game Issue Crawler
================================================
Multi-source crawler for mobile game bug reports and issues.
Crawls Google Play reviews, App Store reviews, mobile gaming news,
Reddit communities, and game-specific APIs.

Usage:
    python crawl.py                         # Full crawl, all sources
    python crawl.py --category store_reviews # Only store reviews
    python crawl.py --source app_store_reviews # Single source
    python crawl.py --list-sources          # Show all sources
    python crawl.py --bugs-only             # Only bug-related results
    python crawl.py --game "Clash of Clans" # Single game
    python crawl.py --output report.json    # Custom output file

Sources: 12 source modules covering Google Play, App Store, 6 news sites,
Reddit, and game APIs.
Pure Python 3.10+ — zero external dependencies.

Output:
    output/crawl_YYYY-MM-DD_HHMMSS.json
"""

import argparse
import json
import os
import sys
import time
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(__file__))
from src.sources import ALL_SOURCES
from src.clustering import cluster_reviews, score_issues


def load_config(path: str = None) -> dict:
    if path is None:
        path = os.path.join(os.path.dirname(__file__), "config", "settings.json")
    with open(path) as f:
        return json.load(f)


def list_sources(config: dict):
    print(f"\n{'Source ID':<25} {'Name':<30} {'Category':<15} {'Key?':<8} {'Status'}")
    print("─" * 95)
    enabled = 0
    for src in ALL_SOURCES:
        ok = src.is_enabled(config)
        status = "✅" if ok else "❌"
        key = "🔑" if src.requires_key else "🆓"
        if ok:
            enabled += 1
        note = ""
        if src.requires_key and not src.get_key(config):
            note = " (no API key)"
        print(f"  {src.source_id:<25} {src.name:<30} {src.category:<15} {key:<8} {status}{note}")
    print(f"\n  {enabled}/{len(ALL_SOURCES)} sources enabled\n")


def run_crawl(config: dict, category_filter: str = None, source_filter: str = None,
              game_filter: str = None, bugs_only: bool = False) -> dict:
    ts = datetime.now(timezone.utc)
    print("=" * 65)
    print("📱 GAMEGRIP / JAFFAAI — MOBILE GAME ISSUE CRAWLER")
    print(f"   Timestamp: {ts.strftime('%Y-%m-%d %H:%M:%S UTC')}")
    if category_filter:
        print(f"   Filter: category={category_filter}")
    if source_filter:
        print(f"   Filter: source={source_filter}")
    if game_filter:
        print(f"   Filter: game={game_filter}")
    print("=" * 65)

    all_results = []
    source_stats = {}

    for src in ALL_SOURCES:
        if source_filter and src.source_id != source_filter:
            continue
        if category_filter and src.category != category_filter:
            continue
        if not src.is_enabled(config):
            print(f"  [{src.source_id}] Skipped (disabled or missing key)")
            continue

        print(f"\n▶ {src.name} ({src.source_id})")
        t0 = time.time()
        try:
            items = src.fetch(config)
            elapsed = time.time() - t0

            # Apply game filter
            if game_filter:
                items = [i for i in items if game_filter.lower() in (getattr(i, "game", "") or "").lower()]

            source_stats[src.source_id] = {"count": len(items), "time": round(elapsed, 1), "status": "ok"}
            all_results.extend(items)
            print(f"  ✅ {len(items)} results in {elapsed:.1f}s")
        except Exception as e:
            elapsed = time.time() - t0
            source_stats[src.source_id] = {"count": 0, "time": round(elapsed, 1), "status": f"error: {e}"}
            print(f"  ❌ Error: {e}")

    # Convert to dicts
    results_dicts = [r.to_dict() for r in all_results]

    # Separate reviews for clustering
    review_results = [r for r in results_dicts if r.get("category") == "store_review"]
    other_results = [r for r in results_dicts if r.get("category") != "store_review"]

    # Cluster reviews into issues
    print(f"\n{'=' * 65}")
    print(f"📊 CLUSTERING {len(review_results)} reviews...")
    issues = []
    if review_results:
        issues = cluster_reviews(review_results)
        total_negative = len([r for r in review_results if (r.get("rating") or 5) <= 2])
        issues = score_issues(issues, len(review_results), max(total_negative, 1),
                              len(review_results))
        issues.sort(key=lambda x: x.get("estimated_reports", 0), reverse=True)

    # Build report
    report = {
        "crawler": "GameGrip Mobile Issue Crawler",
        "version": "1.0.0",
        "timestamp": ts.isoformat(),
        "filters": {
            "category": category_filter,
            "source": source_filter,
            "game": game_filter,
            "bugs_only": bugs_only,
        },
        "summary": {
            "total_results": len(results_dicts),
            "total_reviews": len(review_results),
            "total_news": len([r for r in other_results if r.get("category") == "news"]),
            "total_forum_posts": len([r for r in other_results if r.get("category") == "forum_post"]),
            "total_issues_found": len(issues),
            "sources_crawled": len(source_stats),
        },
        "source_stats": source_stats,
        "issues": issues,
        "reviews": review_results if not bugs_only else [
            r for r in review_results if (r.get("rating") or 5) <= 2
        ],
        "news": [r for r in other_results if r.get("category") == "news"],
        "forum_posts": [r for r in other_results if r.get("category") == "forum_post"],
        "store_listings": [r for r in other_results if r.get("category") == "store_listing"],
    }

    # Print summary
    print(f"\n{'=' * 65}")
    print("📋 RESULTS SUMMARY")
    print(f"{'=' * 65}")
    print(f"  Total results:     {report['summary']['total_results']}")
    print(f"  Store reviews:     {report['summary']['total_reviews']}")
    print(f"  News articles:     {report['summary']['total_news']}")
    print(f"  Forum posts:       {report['summary']['total_forum_posts']}")
    print(f"  Issues clustered:  {report['summary']['total_issues_found']}")

    if issues:
        print(f"\n{'─' * 65}")
        print(f"  {'Sev':<8} {'Game':<25} {'Issue':<28} {'Est. Reports'}")
        print(f"{'─' * 65}")
        for issue in issues[:15]:
            sev = issue["severity"].upper()[:4]
            game = (issue.get("sample_quote", "")[:24] or "Various")
            title = issue["title"][:27]
            reports = issue.get("estimated_reports", issue["direct_in_sample"])
            print(f"  {sev:<8} {game:<25} {title:<28} ~{reports}")

    return report


def main():
    parser = argparse.ArgumentParser(description="Mobile Game Issue Crawler")
    parser.add_argument("--config", help="Config file path")
    parser.add_argument("--category", help="Filter by source category")
    parser.add_argument("--source", help="Filter by source ID")
    parser.add_argument("--game", help="Filter by game name")
    parser.add_argument("--bugs-only", action="store_true", help="Only bug-related results")
    parser.add_argument("--list-sources", action="store_true", help="List all sources")
    parser.add_argument("--output", "-o", help="Output filename")
    args = parser.parse_args()

    config = load_config(args.config)

    if args.list_sources:
        list_sources(config)
        return

    report = run_crawl(config, args.category, args.source, args.game, args.bugs_only)

    # Save output
    out_dir = os.path.join(os.path.dirname(__file__), "output")
    os.makedirs(out_dir, exist_ok=True)
    ts = datetime.now().strftime("%Y-%m-%d_%H%M%S")
    out_file = args.output or os.path.join(out_dir, f"crawl_{ts}.json")
    with open(out_file, "w") as f:
        json.dump(report, f, indent=2, default=str)
    print(f"\n💾 Report saved: {out_file}")


if __name__ == "__main__":
    main()
