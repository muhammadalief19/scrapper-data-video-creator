from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from playwright.sync_api import Page, TimeoutError as PlaywrightTimeoutError

from app.scrapers.utils import deep_get, parse_count


@dataclass(frozen=True)
class TikTokVideoMetrics:
    video_url: str
    video_id: str | None
    views: int | None
    likes: int | None
    comments: int | None
    shares: int | None
    scraped_at: str

    def as_dict(self) -> dict[str, Any]:
        return {
            "platform": "tiktok",
            "video_url": self.video_url,
            "video_id": self.video_id,
            "views": self.views,
            "likes": self.likes,
            "comments": self.comments,
            "shares": self.shares,
            "scraped_at": self.scraped_at,
        }


_VIDEO_ID_RE = re.compile(r"/video/(?P<id>\d+)", re.IGNORECASE)


def _extract_video_id_from_url(url: str) -> str | None:
    m = _VIDEO_ID_RE.search(url)
    return m.group("id") if m else None


def _try_parse_sigi_state(page: Page) -> dict[str, Any] | None:
    """
    TikTok web pages often embed state in `script#SIGI_STATE`.
    We prefer this as it tends to be more stable than CSS selectors.
    """
    try:
        node = page.locator("script#SIGI_STATE").first
        text = node.inner_text(timeout=5_000)
        if not text:
            return None
        return json.loads(text)
    except PlaywrightTimeoutError:
        return None
    except Exception:
        return None


def _try_parse_next_data(page: Page) -> dict[str, Any] | None:
    try:
        node = page.locator("script#__NEXT_DATA__").first
        text = node.inner_text(timeout=5_000)
        if not text:
            return None
        return json.loads(text)
    except PlaywrightTimeoutError:
        return None
    except Exception:
        return None


def _extract_metrics_from_sigi(sigi: dict[str, Any], fallback_video_id: str | None) -> TikTokVideoMetrics | None:
    item_module = sigi.get("ItemModule")
    if not isinstance(item_module, dict) or not item_module:
        return None

    # Prefer explicit id; otherwise pick the first item.
    item: dict[str, Any] | None = None
    chosen_id: str | None = None
    if fallback_video_id and fallback_video_id in item_module:
        chosen_id = fallback_video_id
        raw = item_module.get(fallback_video_id)
        if isinstance(raw, dict):
            item = raw
    if item is None:
        for k, v in item_module.items():
            if isinstance(v, dict):
                chosen_id = str(k)
                item = v
                break
    if item is None:
        return None

    stats = item.get("stats") if isinstance(item.get("stats"), dict) else {}

    views = parse_count(stats.get("playCount") or stats.get("play_count"))
    likes = parse_count(stats.get("diggCount") or stats.get("likeCount") or stats.get("digg_count"))
    comments = parse_count(stats.get("commentCount") or stats.get("comment_count"))
    shares = parse_count(stats.get("shareCount") or stats.get("share_count"))

    return TikTokVideoMetrics(
        video_url=str(item.get("shareInfo", {}).get("url") or item.get("video", {}).get("downloadAddr") or ""),
        video_id=chosen_id,
        views=views,
        likes=likes,
        comments=comments,
        shares=shares,
        scraped_at=datetime.now(timezone.utc).isoformat(),
    )


def _extract_metrics_from_next_data(next_data: dict[str, Any]) -> dict[str, Any] | None:
    # TikTok may embed useful info under props/pageProps; structure varies.
    candidates: list[Any] = [
        deep_get(next_data, ["props", "pageProps", "itemInfo", "itemStruct", "stats"]),
        deep_get(next_data, ["props", "pageProps", "itemInfo", "itemStruct"]),
        deep_get(next_data, ["props", "pageProps", "itemInfo"]),
        deep_get(next_data, ["props", "pageProps"]),
    ]
    for c in candidates:
        if isinstance(c, dict) and c:
            return c
    return None


def scrape_tiktok_video(page: Page, video_url: str) -> dict[str, Any]:
    """
    Best-effort TikTok metrics extraction for a single video URL.

    Returns a normalized dict with keys: views, likes, comments, shares, video_id, scraped_at.
    """
    page.goto(video_url, wait_until="domcontentloaded", timeout=45_000)

    # A small wait often helps TikTok render its embedded state.
    try:
        page.wait_for_selector("script#SIGI_STATE, script#__NEXT_DATA__", timeout=10_000)
    except PlaywrightTimeoutError:
        pass

    vid = _extract_video_id_from_url(video_url)

    sigi = _try_parse_sigi_state(page)
    if isinstance(sigi, dict):
        metrics = _extract_metrics_from_sigi(sigi, vid)
        if metrics is not None:
            # `video_url` in SIGI_STATE can be empty depending on region; force input URL.
            d = metrics.as_dict()
            d["video_url"] = video_url
            return d

    next_data = _try_parse_next_data(page)
    if isinstance(next_data, dict):
        extracted = _extract_metrics_from_next_data(next_data)
        if isinstance(extracted, dict):
            stats = extracted.get("stats") if isinstance(extracted.get("stats"), dict) else extracted
            return {
                "platform": "tiktok",
                "video_url": video_url,
                "video_id": vid or str(extracted.get("id") or extracted.get("itemId") or "") or None,
                "views": parse_count(stats.get("playCount") or stats.get("viewCount") or stats.get("views")),
                "likes": parse_count(stats.get("diggCount") or stats.get("likeCount") or stats.get("likes")),
                "comments": parse_count(stats.get("commentCount") or stats.get("comments")),
                "shares": parse_count(stats.get("shareCount") or stats.get("shares")),
                "scraped_at": datetime.now(timezone.utc).isoformat(),
            }

    # Fallback: try meta og:description (rarely contains counts reliably).
    desc = None
    try:
        desc = page.locator('meta[property="og:description"]').get_attribute("content", timeout=2_000)
    except Exception:
        desc = None

    views = likes = comments = shares = None
    if desc:
        # Example patterns vary; we only do soft parsing.
        views = parse_count(desc)

    return {
        "platform": "tiktok",
        "video_url": video_url,
        "video_id": vid,
        "views": views,
        "likes": likes,
        "comments": comments,
        "shares": shares,
        "scraped_at": datetime.now(timezone.utc).isoformat(),
        "note": "best-effort; no embedded state found",
    }

