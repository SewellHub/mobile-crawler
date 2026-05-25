"""
Mobile-focused issue clustering
================================
Groups similar bug reports into distinct issue clusters.
Enhanced with mobile-specific categories (battery, IAP, device compat, etc.)

Quality filters:
  - Only negative/bug reviews are clustered (rating <= 3 or bug keywords)
  - "Other" catch-all is dropped — uncategorisable = noise
  - Minimum cluster size of 3 reports
  - Non-English noise is filtered out
  - Positive sentiment reviews are excluded
"""

import re
import math
from collections import Counter, defaultdict


# ---------------------------------------------------------------------------
# Mobile-specific issue categories (no "other" catch-all)
# ---------------------------------------------------------------------------
ISSUE_CATEGORIES = {
    "crash": [
        "crash", "crashing", "ctd", "close", "force close", "force quit",
        "closes itself", "keeps closing", "shuts down", "randomly closes",
        "app stopped", "unfortunately stopped", "keeps stopping",
    ],
    "freeze": [
        "freeze", "frozen", "hang", "not responding", "stuck", "lock up",
        "softlock", "infinite loop", "unresponsive", "deadlock",
    ],
    "performance": [
        "fps", "stutter", "lag", "laggy", "lagging", "frame rate", "frame drop",
        "slow", "choppy", "micro stutter", "performance", "jitter",
        "takes forever", "sluggish",
    ],
    "battery": [
        "battery", "battery drain", "drains battery", "power consumption",
        "overheating", "overheat", "phone gets hot", "heats up", "burns",
        "hot phone", "warm", "battery life", "kills battery",
    ],
    "storage": [
        "storage", "disk space", "takes up space", "too large", "download size",
        "obb", "file size", "out of space", "cache", "data usage",
        "takes too much space", "massive download",
    ],
    "network": [
        "disconnect", "server", "connection", "timeout", "kicked",
        "can't connect", "network error", "wifi", "data connection",
        "server down", "maintenance", "server issue", "matchmaking",
        "lag spike", "ping", "desync", "sync error",
    ],
    "login": [
        "login", "log in", "sign in", "account", "can't login",
        "authentication", "facebook login", "google login", "apple login",
        "guest account", "account lost", "account reset", "linked",
        "binding", "password",
    ],
    "iap": [
        "purchase", "bought", "paid", "refund", "money", "gems", "coins",
        "in-app", "iap", "didn't receive", "missing purchase",
        "charged", "billing", "subscription", "not delivered",
        "scam", "rip off", "ripoff", "pay to win", "p2w",
    ],
    "update": [
        "update", "new update", "after update", "latest update", "broke",
        "since update", "patch", "version", "downgrade", "update ruined",
        "rollback", "update broke", "new version",
    ],
    "device_compat": [
        "not compatible", "incompatible", "won't install", "can't install",
        "not supported", "black screen", "white screen", "display",
        "resolution", "screen size", "notch", "tablet", "won't open",
        "doesn't work on", "doesn't support", "blank screen",
    ],
    "loading": [
        "loading", "load time", "infinite load", "stuck loading",
        "won't launch", "won't start", "startup", "boot", "splash screen",
        "loading screen", "takes ages to load",
    ],
    "save_data": [
        "save", "progress", "lost progress", "data loss", "reset",
        "cloud save", "backup", "restore", "account transfer",
        "new phone", "device transfer", "sync progress",
    ],
    "visual": [
        "texture", "visual", "graphic", "glitch", "artifact", "screen tear",
        "flicker", "render", "blurry", "pixelated", "distorted",
    ],
    "audio": [
        "audio", "sound", "music", "no sound", "mute", "volume",
        "audio bug", "sound glitch",
    ],
    "gameplay": [
        "broken", "bug", "bugged", "exploit", "unplayable", "imbalance",
        "unfair", "cheat", "hack", "hacker",
    ],
}

# Words that indicate this is NOT a bug report
POSITIVE_SIGNALS = {
    "love", "amazing", "awesome", "great", "best", "excellent", "fantastic",
    "wonderful", "perfect", "addicted", "addictive", "fun", "enjoy",
    "recommend", "favourite", "favorite", "beautiful", "brilliant",
    "masterpiece", "incredible", "outstanding", "superb",
}

# Minimum ratio of ASCII/English chars to consider a review
MIN_ENGLISH_RATIO = 0.6


def _is_english_enough(text: str) -> bool:
    """Reject reviews that are mostly non-English."""
    if not text:
        return False
    ascii_chars = sum(1 for c in text if ord(c) < 128)
    return (ascii_chars / len(text)) >= MIN_ENGLISH_RATIO


def _is_bug_review(review: dict) -> bool:
    """Return True only if the review is reporting an actual issue."""
    text = review.get("text", "")
    rating = review.get("rating", 5)

    # Must be English enough
    if not _is_english_enough(text):
        return False

    text_lower = text.lower()

    # High rating + no bug keywords → not a bug
    if rating >= 4:
        has_bug_keyword = any(
            kw in text_lower
            for cat_kws in ISSUE_CATEGORIES.values()
            for kw in cat_kws
        )
        if not has_bug_keyword:
            return False

    # Very short reviews are noise
    if len(text.strip()) < 20:
        return False

    # Mostly positive sentiment → not a bug report
    words = set(re.findall(r"[a-z]+", text_lower))
    positive_count = len(words & POSITIVE_SIGNALS)
    negative_indicators = {"crash", "bug", "broken", "fix", "error", "freeze",
                           "lag", "stuck", "lost", "can't", "won't", "doesn't",
                           "failed", "issue", "problem", "worse", "terrible",
                           "horrible", "awful", "worst", "ruined", "unplayable",
                           "disappointed", "frustrating", "annoying", "glitch"}
    negative_count = len(words & negative_indicators)

    if positive_count > 2 and negative_count == 0:
        return False

    # Low rating (1-3) is always potentially a bug
    if rating <= 3:
        return True

    # High rating but has bug keywords → keep
    return negative_count >= 1


def categorise_review(text: str) -> str | None:
    """Return the best-fit category, or None if no clear match."""
    text_lower = text.lower()
    scores = {}
    for cat, keywords in ISSUE_CATEGORIES.items():
        score = sum(1 for kw in keywords if kw in text_lower)
        if score > 0:
            scores[cat] = score
    if not scores:
        return None  # No category = skip this review
    return max(scores, key=scores.get)


def extract_platforms(text: str) -> list[str]:
    """Extract platform mentions from review text."""
    text_lower = text.lower()
    platforms = []
    platform_map = {
        "android": ["android", "samsung", "pixel", "xiaomi", "oneplus",
                     "huawei", "oppo", "vivo", "redmi", "realme", "poco",
                     "motorola", "galaxy", "google play"],
        "ios": ["ios", "iphone", "ipad", "ipod", "apple", "app store"],
    }
    for platform, keywords in platform_map.items():
        if any(kw in text_lower for kw in keywords):
            platforms.append(platform)
    return platforms if platforms else ["unknown"]


def extract_device(text: str) -> str | None:
    """Try to extract device model from review text."""
    patterns = [
        r"(?:samsung\s+)?galaxy\s+[a-z]\d{1,2}[\s+]?(?:ultra|plus|fe)?",
        r"(?:google\s+)?pixel\s+\d[a-z]?(?:\s+pro)?",
        r"iphone\s+\d{1,2}(?:\s+pro)?(?:\s+max)?",
        r"ipad\s+(?:air|pro|mini)?\s*\d*",
        r"(?:xiaomi\s+)?redmi\s+note?\s*\d+(?:\s+pro)?",
        r"oneplus\s+\d{1,2}[t]?(?:\s+pro)?",
        r"poco\s+[a-z]\d+(?:\s+pro)?",
    ]
    text_lower = text.lower()
    for pat in patterns:
        m = re.search(pat, text_lower)
        if m:
            return m.group(0).strip()
    return None


# ---------------------------------------------------------------------------
# TF-IDF (lightweight, no sklearn)
# ---------------------------------------------------------------------------
def _tokenize(text: str) -> list[str]:
    return re.findall(r"[a-z]{3,}", text.lower())


def _compute_tfidf(docs: list[str]) -> list[dict]:
    df = Counter()
    tokenized = [_tokenize(d) for d in docs]
    for tokens in tokenized:
        for word in set(tokens):
            df[word] += 1
    n = len(docs)
    idf = {word: math.log(n / freq) for word, freq in df.items() if freq < n * 0.8}
    vectors = []
    for tokens in tokenized:
        tf = Counter(tokens)
        total = len(tokens) if tokens else 1
        vec = {}
        for word, count in tf.items():
            if word in idf:
                vec[word] = (count / total) * idf[word]
        vectors.append(vec)
    return vectors


def _cosine_sim(v1: dict, v2: dict) -> float:
    common = set(v1.keys()) & set(v2.keys())
    if not common:
        return 0.0
    dot = sum(v1[k] * v2[k] for k in common)
    mag1 = math.sqrt(sum(v ** 2 for v in v1.values()))
    mag2 = math.sqrt(sum(v ** 2 for v in v2.values()))
    if mag1 == 0 or mag2 == 0:
        return 0.0
    return dot / (mag1 * mag2)


# ---------------------------------------------------------------------------
# Clustering engine
# ---------------------------------------------------------------------------
MIN_CLUSTER_SIZE = 3  # Minimum reviews to form an issue


def cluster_reviews(reviews: list[dict], similarity_threshold: float = 0.15) -> list[dict]:
    """
    Cluster bug reviews into distinct issues.
    Only processes reviews that pass the quality filter.
    Drops "other"/uncategorisable clusters entirely.
    Returns list of issue dicts.
    """
    if not reviews:
        return []

    # === QUALITY FILTER: Only bug reviews ===
    bug_reviews = [(i, r) for i, r in enumerate(reviews) if _is_bug_review(r)]

    if not bug_reviews:
        return []

    # Group by category — skip uncategorisable
    by_category = defaultdict(list)
    for i, r in bug_reviews:
        cat = categorise_review(r["text"])
        if cat is not None:  # None = uncategorisable = skip
            by_category[cat].append((i, r))

    issues = []

    for category, cat_reviews in by_category.items():
        # Need minimum cluster size
        if len(cat_reviews) < MIN_CLUSTER_SIZE:
            continue

        texts = [r["text"] for _, r in cat_reviews]
        vectors = _compute_tfidf(texts)

        assigned = [False] * len(cat_reviews)
        sub_clusters = []

        for i in range(len(cat_reviews)):
            if assigned[i]:
                continue
            cluster = [i]
            assigned[i] = True
            for j in range(i + 1, len(cat_reviews)):
                if assigned[j]:
                    continue
                sim = _cosine_sim(vectors[i], vectors[j])
                if sim >= similarity_threshold:
                    cluster.append(j)
                    assigned[j] = True
            sub_clusters.append(cluster)

        # Only keep clusters that meet minimum size
        valid_clusters = [c for c in sub_clusters if len(c) >= MIN_CLUSTER_SIZE]

        for ci, cluster_indices in enumerate(valid_clusters):
            real_indices = [cat_reviews[i][0] for i in cluster_indices]
            cluster_reviews_data = [cat_reviews[i][1] for i in cluster_indices]

            platforms = set()
            devices = set()
            total_upvotes = 0
            for r in cluster_reviews_data:
                platforms.update(extract_platforms(r["text"]))
                d = extract_device(r["text"])
                if d:
                    devices.add(d)
                total_upvotes += r.get("votes_up", 0)

            sub_id = f"{category}-{ci + 1}" if len(valid_clusters) > 1 else category

            # Use the most-upvoted review as representative
            best = max(cluster_reviews_data, key=lambda r: r.get("votes_up", 0))

            issues.append({
                "issue_id": sub_id,
                "title": _generate_title(category, cluster_reviews_data),
                "description": _generate_description(category, cluster_reviews_data),
                "category": category,
                "severity": _severity_for_category(category),
                "platforms": list(platforms),
                "devices": list(devices),
                "review_indices": real_indices,
                "direct_in_sample": len(real_indices),
                "total_upvotes": total_upvotes,
                "sample_quote": best["text"][:300],
                "game": best.get("game") or cluster_reviews_data[0].get("game"),
            })

    return issues


def _severity_for_category(category: str) -> str:
    mapping = {
        "crash": "critical",
        "save_data": "critical",
        "login": "critical",
        "freeze": "high",
        "performance": "high",
        "network": "high",
        "iap": "high",
        "battery": "medium",
        "loading": "medium",
        "update": "medium",
        "device_compat": "medium",
        "visual": "medium",
        "audio": "medium",
        "gameplay": "medium",
        "storage": "low",
    }
    return mapping.get(category, "medium")


def _generate_title(category: str, reviews: list[dict]) -> str:
    """Generate a meaningful issue title from the cluster."""
    cat_label = category.replace("_", " ").title()

    # Find the most descriptive review (longest that's not too long)
    candidates = sorted(reviews, key=lambda r: len(r.get("text", "")))
    # Pick a medium-length one
    mid = len(candidates) // 2
    best_text = candidates[mid]["text"][:200]

    # Extract the first sentence as the title
    sentences = re.split(r'[.!?\n]', best_text)
    first_sentence = ""
    for s in sentences:
        s = s.strip()
        if len(s) >= 10:
            first_sentence = s
            break

    if first_sentence:
        # Truncate to 80 chars
        title = first_sentence[:80]
        if len(first_sentence) > 80:
            title = title[:title.rfind(" ")] + "..."
        return f"[{cat_label}] {title}"

    # Fallback: use keywords
    all_text = " ".join(r["text"][:200] for r in reviews).lower()
    words = _tokenize(all_text)
    common = Counter(words).most_common(20)
    stop_words = {
        "the", "and", "this", "that", "with", "for", "are", "was", "have", "has",
        "not", "but", "you", "can", "game", "play", "just", "get", "its",
        "been", "from", "they", "very", "will", "when", "out", "all", "there",
        "app", "one", "even", "now", "don", "still", "every", "time",
    }
    descriptive = [w for w, _ in common if w not in stop_words and len(w) > 3][:3]
    return f"[{cat_label}] {' '.join(descriptive)}" if descriptive else f"{cat_label} Issue"


def _generate_description(category: str, reviews: list[dict]) -> str:
    """Generate a brief description summarising the cluster."""
    count = len(reviews)
    cat_label = category.replace("_", " ")

    # Get unique game names
    games = set()
    for r in reviews:
        g = r.get("game")
        if g:
            games.add(g)

    game_str = ", ".join(sorted(games)[:3]) if games else "multiple games"

    # Get platform breakdown
    plat_counts = Counter()
    for r in reviews:
        for p in extract_platforms(r["text"]):
            plat_counts[p] += 1

    plat_str = ", ".join(f"{p} ({c})" for p, c in plat_counts.most_common(3))

    return (
        f"{count} players reporting {cat_label} issues in {game_str}. "
        f"Platforms: {plat_str}."
    )


# ---------------------------------------------------------------------------
# Scoring
# ---------------------------------------------------------------------------
def score_issues(
    issues: list[dict],
    total_bug_reviews: int,
    total_negative: int,
    sampled: int,
    review_multiplier: int = 8,
) -> list[dict]:
    """Scale issue cluster sizes to estimated real-world report counts."""
    if total_bug_reviews == 0 or sampled == 0:
        return issues

    bug_fraction = total_bug_reviews / sampled
    estimated_total_bug = int(total_negative * bug_fraction)

    for issue in issues:
        cluster_fraction = issue["direct_in_sample"] / total_bug_reviews
        estimated_reviews = int(estimated_total_bug * cluster_fraction)
        estimated_reports = (estimated_reviews * review_multiplier) + issue["total_upvotes"]

        issue["estimated_total_reviews"] = estimated_reviews
        issue["estimated_reports"] = estimated_reports
        issue["cluster_share_pct"] = round(cluster_fraction * 100, 1)

    return issues
