#!/usr/bin/env python3
"""
atom: feed - 首页 feed 提取

Tier 2 原子能力。抓 XHS 首页 /explore 的 25-28 个 feed item。
**默认不下任何东西**。

Input:
  无（无 positional）

Output (JSON to stdout):
  {
    "feeds_count": 27,
    "feeds": [
      {
        "id": "...",
        "xsecToken": "...",
        "xsecSource": "...",
        "noteCard": {
          "displayTitle": "...",
          "type": "video|image",
          "interactInfo": {...},
          "cover": {...},
          "user": {...}
        }
      },
      ...
    ],
    "summary": "27 feeds | 14 video | 13 image"
  }

Flags:
  --fields "id,xsecToken,noteCard.displayTitle"  字段筛选
  --raw-fields                                    不处理

Usage:
  python3 scripts/atoms/feed.py
  python3 scripts/atoms/feed.py --fields "id,noteCard.displayTitle,noteCard.interactInfo.likedCount"
  python3 scripts/atoms/feed.py --output /tmp/feeds.json
"""
import argparse
import json
import sys
from pathlib import Path

SCRIPTS_DIR = Path(__file__).parent.parent
sys.path.insert(0, str(SCRIPTS_DIR))

from xhs_lib.state import _unwrap_mobx
from xhs_public_scraper import XhsPublicScraper
from atoms.fields import select_fields


def main():
    parser = argparse.ArgumentParser(
        description="抓 XHS 首页 /explore feeds（不下任何东西）"
    )
    parser.add_argument(
        "--fields",
        help="jq 风格字段筛选，如 'id,noteCard.displayTitle,noteCard.interactInfo.likedCount'"
    )
    parser.add_argument(
        "--raw-fields", action="store_true",
    )
    parser.add_argument("--output", help="结果 JSON 输出文件")
    args = parser.parse_args()

    scraper = XhsPublicScraper()
    feeds = scraper.get_explore_feeds()
    feeds_clean = [_unwrap_mobx(f) for f in feeds if isinstance(f, dict)]
    # 标准化每个 feed 结构：top-level id/xsecToken + noteCard
    normalized = []
    for f in feeds_clean:
        normalized.append({
            "id": f.get("id", ""),
            "xsecToken": f.get("xsecToken", ""),
            "xsecSource": f.get("xsecSource", ""),
            "index": f.get("index"),
            "noteCard": f.get("noteCard", {}) or {},
        })

    if args.fields:
        # 字段筛选：对整个 output 一次性操作（feeds[*] 命中数组，channels[*] 命中顶层）
        output = {
            "feeds_count": len(normalized),
            "feeds": normalized,
        }
        filtered = select_fields(output, args.fields)
        result = {
            "feeds_count": len(normalized),
            "fields": filtered,
        }
    else:
        result = {
            "feeds_count": len(normalized),
            "feeds": normalized,
        }

    # 摘要
    n_video = sum(
        1 for f in normalized
        if (f.get("noteCard") or {}).get("type") == "video"
    )
    n_image = sum(
        1 for f in normalized
        if (f.get("noteCard") or {}).get("type") == "normal"
    )
    result["summary"] = (
        f"{len(normalized)} feeds | {n_video} video | {n_image} image"
    )
    print(f"[*] {result['summary']}", file=sys.stderr)

    text = json.dumps(result, ensure_ascii=False, indent=2, default=str)
    if args.output:
        with open(args.output, "w", encoding="utf-8") as f:
            f.write(text)
        print(f"[*] saved to {args.output}", file=sys.stderr)
    else:
        print(text)


if __name__ == "__main__":
    main()
