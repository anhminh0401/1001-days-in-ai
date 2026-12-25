#!/usr/bin/env python3
"""Check and record topics in data/topics_history.jsonl to prevent duplicate episodes."""

from __future__ import annotations

import argparse
import difflib
import json
import re
import sys
import unicodedata
from datetime import date
from pathlib import Path
from typing import Any

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_HISTORY = ROOT / "data" / "topics_history.jsonl"


def normalize_text(text: str) -> str:
    nfkd = unicodedata.normalize("NFKD", text.lower())
    no_accents = "".join(ch for ch in nfkd if not unicodedata.combining(ch))
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9\s]", " ", no_accents)).strip()


def normalize_url(url: str) -> str:
    cleaned = url.strip().lower().rstrip("/")
    cleaned = re.sub(r"^https?://(www\.)?", "", cleaned)
    return cleaned.split("#", 1)[0]


def load_history(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    entries: list[dict[str, Any]] = []
    for line_no, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        raw = raw.strip()
        if not raw:
            continue
        try:
            entries.append(json.loads(raw))
        except json.JSONDecodeError as exc:
            print(f"[WARN] Dòng {line_no} trong {path} không phải JSON hợp lệ: {exc}", file=sys.stderr)
    return entries


def check_matches(
    entries: list[dict[str, Any]],
    title: str | None,
    urls: list[str],
    threshold: float,
) -> list[dict[str, Any]]:
    matches: list[dict[str, Any]] = []
    norm_title = normalize_text(title) if title else ""
    norm_urls = {normalize_url(u) for u in urls if u.strip()}

    for entry in entries:
        reasons: list[str] = []
        entry_urls = {normalize_url(u) for u in entry.get("source_urls", []) if u}
        overlap_urls = norm_urls & entry_urls
        if overlap_urls:
            reasons.append(f"Trùng URL nguồn: {', '.join(sorted(overlap_urls))}")

        if norm_title:
            entry_norm = normalize_text(entry.get("title", ""))
            ratio = difflib.SequenceMatcher(None, norm_title, entry_norm).ratio()
            title_tokens = set(norm_title.split())
            entry_tokens = set(entry_norm.split())
            jaccard = (
                len(title_tokens & entry_tokens) / len(title_tokens | entry_tokens)
                if (title_tokens and entry_tokens)
                else 0.0
            )
            score = max(ratio, jaccard)
            if score >= threshold:
                reasons.append(f"Tiêu đề tương đồng ({score:.0%})")

        if reasons:
            matches.append({"entry": entry, "reasons": reasons})
    return matches


def main() -> None:
    parser = argparse.ArgumentParser(description="Kiểm tra và lưu lịch sử chủ đề để tránh trùng bài.")
    parser.add_argument("--history", type=Path, default=DEFAULT_HISTORY, help="Đường dẫn topics_history.jsonl")
    parser.add_argument("--title", type=str, help="Tiêu đề chủ đề cần kiểm tra hoặc lưu")
    parser.add_argument("--url", "--urls", dest="urls", type=str, default="", help="URL nguồn (cách nhau bằng dấu phẩy)")
    parser.add_argument("--threshold", type=float, default=0.62, help="Ngưỡng tương đồng tiêu đề (mặc định: 0.62)")

    # Add mode
    parser.add_argument("--add", action="store_true", help="Thêm bản ghi mới vào topics_history.jsonl")
    parser.add_argument("--day", type=int, help="Số thứ tự Ngày XX (tự tăng nếu bỏ trống)")
    parser.add_argument("--slug", type=str, default="", help="Slug tập (vd: rag-la-gi)")
    parser.add_argument("--tags", type=str, default="", help="Tags cách nhau bằng dấu phẩy")
    parser.add_argument("--formats", type=str, default="fb_post", help="Định dạng đã làm (vd: fb_post,video_script)")
    parser.add_argument("--status", type=str, default="draft", choices=["idea", "draft", "published"])
    parser.add_argument("--list", action="store_true", help="Liệt kê toàn bộ lịch sử đã lưu")
    args = parser.parse_args()

    entries = load_history(args.history)

    if args.list:
        if not entries:
            print("Lịch sử trống (0 bài).")
            return
        for e in entries:
            print(f"Ngày {e.get('day', '?'):>3} | [{e.get('status', '?')}] {e.get('title')} ({e.get('date')})")
        return

    url_list = [u.strip() for u in args.urls.split(",") if u.strip()]

    if args.add:
        if not args.title:
            print("[ERROR] Cần truyền --title khi dùng --add.", file=sys.stderr)
            sys.exit(1)
        matches = check_matches(entries, args.title, url_list, args.threshold)
        if matches:
            print("[WARN] Phát hiện chủ đề có thể trùng lặp:")
            for m in matches:
                e = m["entry"]
                print(f"  - Ngày {e.get('day')}: {e.get('title')} -> {'; '.join(m['reasons'])}")
        next_day = args.day if args.day is not None else (max((int(e.get("day", 0)) for e in entries), default=0) + 1)
        slug = args.slug or re.sub(r"\s+", "-", normalize_text(args.title))[:50]
        record = {
            "day": next_day,
            "date": date.today().isoformat(),
            "slug": slug,
            "title": args.title.strip(),
            "tags": [t.strip().lower() for t in args.tags.split(",") if t.strip()],
            "source_urls": url_list,
            "formats": [f.strip() for f in args.formats.split(",") if f.strip()],
            "status": args.status,
        }
        args.history.parent.mkdir(parents=True, exist_ok=True)
        with args.history.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(record, ensure_ascii=False) + "\n")
        print(f"[OK] Đã lưu Ngày {next_day:03d}: {record['title']} -> {args.history}")
        return

    if not args.title and not url_list:
        parser.print_help()
        return

    matches = check_matches(entries, args.title, url_list, args.threshold)
    if not matches:
        print(f"[OK] Không trùng lặp với {len(entries)} bài trong lịch sử.")
        sys.exit(0)

    print(f"[DUPLICATE] Tìm thấy {len(matches)} mục trùng hoặc gần giống:")
    for m in matches:
        e = m["entry"]
        print(f"  - Ngày {e.get('day')} ({e.get('date')}): {e.get('title')} [{e.get('status')}]")
        for r in m["reasons"]:
            print(f"      * {r}")
    sys.exit(2)


if __name__ == "__main__":
    main()
