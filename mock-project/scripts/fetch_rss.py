#!/usr/bin/env python3
"""Fetch recent AI news from RSS/Atom feeds and Hacker News (Python stdlib only)."""

from __future__ import annotations

import argparse
import email.utils
import json
import sys
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CONFIG = ROOT / "config" / "sources.json"
USER_AGENT = "1001-days-in-ai-digest/1.0 (+https://local)"


def parse_date(raw: str | None) -> datetime | None:
    if not raw:
        return None
    raw = raw.strip()
    try:
        dt = email.utils.parsedate_to_datetime(raw)
        return dt.astimezone(timezone.utc) if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except (TypeError, ValueError):
        pass
    for candidate in (raw.replace("Z", "+00:00"), raw[:19]):
        try:
            dt = datetime.fromisoformat(candidate)
            return dt.astimezone(timezone.utc) if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
        except ValueError:
            continue
    return None


def local_tag(tag: str) -> str:
    return tag.rsplit("}", 1)[-1].lower()


def fetch_url(url: str, timeout: int = 12) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def parse_feed(feed: dict[str, Any], cutoff: datetime) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    try:
        data = fetch_url(feed["url"])
        root = ET.fromstring(data)
    except Exception as exc:
        print(f"[WARN] Không đọc được RSS '{feed['name']}': {exc}", file=sys.stderr)
        return items

    root_name = local_tag(root.tag)
    entries: list[ET.Element] = []
    if root_name == "feed":  # Atom
        entries = [el for el in root if local_tag(el.tag) == "entry"]
    else:  # RSS
        for el in root.iter():
            if local_tag(el.tag) == "item":
                entries.append(el)

    for entry in entries:
        title = ""
        link = ""
        published_raw = ""
        for child in entry:
            tag = local_tag(child.tag)
            if tag == "title" and child.text:
                title = " ".join(child.text.split())
            elif tag == "link":
                href = child.attrib.get("href")
                if href and not link:
                    link = href.strip()
                elif child.text and not link:
                    link = child.text.strip()
            elif tag in ("pubdate", "published", "updated", "date") and child.text and not published_raw:
                published_raw = child.text.strip()

        dt = parse_date(published_raw)
        if not title or not link:
            continue
        if dt and dt < cutoff:
            continue

        items.append(
            {
                "source": feed["name"],
                "tier": feed.get("tier", 2),
                "category": feed.get("category", "rss"),
                "title": title,
                "url": link,
                "published": dt.strftime("%Y-%m-%d %H:%M UTC") if dt else "unknown",
                "_ts": dt.timestamp() if dt else 0.0,
            }
        )
    return items


def fetch_hn(cfg: dict[str, Any], cutoff: datetime) -> list[dict[str, Any]]:
    if not cfg.get("enabled", False):
        return []
    min_points = int(cfg.get("min_points", 100))
    cutoff_ts = int(cutoff.timestamp())
    seen: set[str] = set()
    items: list[dict[str, Any]] = []

    for query in cfg.get("queries", ["AI", "LLM"]):
        params = urllib.parse.urlencode(
            {
                "query": query,
                "tags": "story",
                "numericFilters": f"points>{min_points},created_at_i>{cutoff_ts}",
                "hitsPerPage": 10,
            }
        )
        url = f"https://hn.algolia.com/api/v1/search_by_date?{params}"
        try:
            payload = json.loads(fetch_url(url, timeout=10).decode("utf-8"))
        except Exception as exc:
            print(f"[WARN] HN Algolia lỗi cho '{query}': {exc}", file=sys.stderr)
            continue

        for hit in payload.get("hits", []):
            story_url = hit.get("url") or f"https://news.ycombinator.com/item?id={hit.get('objectID')}"
            if story_url in seen:
                continue
            seen.add(story_url)
            created_i = hit.get("created_at_i") or 0
            dt = datetime.fromtimestamp(created_i, tz=timezone.utc) if created_i else None
            items.append(
                {
                    "source": f"Hacker News ({hit.get('points', 0)} pts)",
                    "tier": 3,
                    "category": "community",
                    "title": (hit.get("title") or "").strip(),
                    "url": story_url,
                    "published": dt.strftime("%Y-%m-%d %H:%M UTC") if dt else "unknown",
                    "_ts": float(created_i),
                }
            )
    return items


def main() -> None:
    parser = argparse.ArgumentParser(description="Kéo tin AI từ RSS uy tín và Hacker News.")
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG, help="Đường dẫn sources.json")
    parser.add_argument("--hours", type=int, default=72, help="Lọc tin trong N giờ gần nhất (mặc định: 72)")
    parser.add_argument("--limit", type=int, default=25, help="Số lượng tin tối đa hiển thị")
    parser.add_argument("--json", action="store_true", help="Xuất JSON thay vì Markdown")
    args = parser.parse_args()

    cfg = json.loads(args.config.read_text(encoding="utf-8"))
    cutoff = datetime.now(timezone.utc) - timedelta(hours=args.hours)

    all_items: list[dict[str, Any]] = []
    for feed in cfg.get("rss_feeds", []):
        all_items.extend(parse_feed(feed, cutoff))
    all_items.extend(fetch_hn(cfg.get("hn_algolia", {}), cutoff))

    # Deduplicate by normalized URL
    deduped: list[dict[str, Any]] = []
    seen_urls: set[str] = set()
    for item in sorted(all_items, key=lambda x: (x["tier"], -x["_ts"])):
        norm_url = item["url"].rstrip("/").lower()
        if norm_url in seen_urls:
            continue
        seen_urls.add(norm_url)
        item.pop("_ts", None)
        deduped.append(item)

    result = deduped[: args.limit]

    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return

    print(f"# Kết quả kéo tin AI ({len(result)} tin trong {args.hours}h gần nhất)\n")
    if not result:
        print("Không có tin mới nào trong khung thời gian đã chọn.")
        return

    for idx, item in enumerate(result, 1):
        print(f"{idx}. **[T{item['tier']} | {item['source']}]** {item['title']}")
        print(f"   - Ngày: {item['published']}")
        print(f"   - Link: {item['url']}\n")


if __name__ == "__main__":
    main()
