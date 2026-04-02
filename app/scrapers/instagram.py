from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from typing import Any

from playwright.sync_api import Page, TimeoutError as PlaywrightTimeoutError

from app.scrapers.utils import parse_count


_WORD_BOUNDARY_NUM = r"(?P<num>\d+(?:[.,]\d+)?\s*[KMB]?)"
_LIKES_RE = re.compile(rf"{_WORD_BOUNDARY_NUM}\s+likes?\b", re.IGNORECASE)
_COMMENTS_RE = re.compile(rf"{_WORD_BOUNDARY_NUM}\s+comments?\b", re.IGNORECASE)
_VIEWS_RE = re.compile(rf"{_WORD_BOUNDARY_NUM}\s+views?\b", re.IGNORECASE)


def _try_ld_json(page: Page) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    try:
        loc = page.locator('script[type="application/ld+json"]')
        count = loc.count()
        for i in range(min(count, 10)):
            raw = loc.nth(i).inner_text(timeout=2_000)
            if not raw:
                continue
            try:
                parsed = json.loads(raw)
            except Exception:
                continue
            if isinstance(parsed, dict):
                items.append(parsed)
            elif isinstance(parsed, list):
                items.extend([x for x in parsed if isinstance(x, dict)])
    except PlaywrightTimeoutError:
        return items
    except Exception:
        return items
    return items


def _extract_counts_from_ld(items: list[dict[str, Any]]) -> dict[str, int | None]:
    views = likes = comments = None

    for it in items:
        # Common in IG: commentCount sometimes exists on the root.
        if comments is None and "commentCount" in it:
            comments = parse_count(it.get("commentCount"))

        stats = it.get("interactionStatistic")
        if isinstance(stats, dict):
            stats = [stats]
        if isinstance(stats, list):
            for s in stats:
                if not isinstance(s, dict):
                    continue
                count = parse_count(s.get("userInteractionCount"))
                if count is None:
                    continue
                interaction = (s.get("interactionType") or "").lower()
                # interactionType can be a URL like https://schema.org/LikeAction
                if "like" in interaction and likes is None:
                    likes = count
                if "comment" in interaction and comments is None:
                    comments = count
                if ("view" in interaction or "watch" in interaction) and views is None:
                    views = count

        # Some variants embed as "aggregateRating" or "commentCount" only; keep scanning.

    return {"views": views, "likes": likes, "comments": comments}


def _extract_counts_from_og_description(desc: str) -> dict[str, int | None]:
    """
    IG's og:description often looks like:
    '12,345 likes, 123 comments - ...'
    or for reels: '1.2M views, 34K likes, 123 comments - ...'
    """
    views = likes = comments = None

    m = _VIEWS_RE.search(desc)
    if m:
        views = parse_count(m.group("num"))
    m = _LIKES_RE.search(desc)
    if m:
        likes = parse_count(m.group("num"))
    m = _COMMENTS_RE.search(desc)
    if m:
        comments = parse_count(m.group("num"))

    return {"views": views, "likes": likes, "comments": comments}


def scrape_instagram_video(page: Page, video_url: str) -> dict[str, Any]:
    """
    Best-effort Instagram metrics extraction for a single post/reel URL.

    Returns a normalized dict with keys: views, likes, comments, scraped_at.
    """
    page.goto(video_url, wait_until="domcontentloaded", timeout=45_000)

    # Give the page a moment to attach meta/script tags.
    try:
        page.wait_for_selector('script[type="application/ld+json"], meta[property="og:description"]', timeout=10_000)
    except PlaywrightTimeoutError:
        pass

    ld_items = _try_ld_json(page)
    counts = _extract_counts_from_ld(ld_items)

    if counts.get("views") is not None or counts.get("likes") is not None or counts.get("comments") is not None:
        return {
            "platform": "instagram",
            "video_url": video_url,
            **counts,
            "scraped_at": datetime.now(timezone.utc).isoformat(),
        }

    desc = None
    try:
        desc = page.locator('meta[property="og:description"]').get_attribute("content", timeout=2_000)
    except Exception:
        desc = None

    if desc:
        og_counts = _extract_counts_from_og_description(desc)
        return {
            "platform": "instagram",
            "video_url": video_url,
            **og_counts,
            "scraped_at": datetime.now(timezone.utc).isoformat(),
        }

    return {
        "platform": "instagram",
        "video_url": video_url,
        "views": None,
        "likes": None,
        "comments": None,
        "scraped_at": datetime.now(timezone.utc).isoformat(),
        "note": "best-effort; no ld+json or og:description found",
    }

