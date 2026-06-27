#!/usr/bin/env python3
"""
atom: search - 搜索结果提取

Tier 2 原子能力。给定 keyword，抓 XHS 搜索结果页 INITIAL_STATE。
注意：搜索结果 INITIAL_STATE 里 feeds 通常为 []（XHR 加载），需要登录态。
无登录时只能拿 suggestions / query。

Input:
  keyword (positional, required)

Output (JSON to stdout):
  {
    "keyword": "...",
    "feeds": [],            # v6.0.0 通常空（XHR 加载），无登录拿不到
    "suggestions": [...],
    "query": "...",
    "enrichment": {                            # v6.1.0+ 第三方 API 增强
      "tikhub": {...} or null,                 # 真实搜索结果（20 条/页 + 翻页 token）
      "redfox": null,
    },
    "summary": "0 feeds | 12 suggestions | 20 enrichment items"
  }

Usage:
  python3 scripts/atoms/search.py 美妆
  python3 scripts/atoms/search.py 美妆 --output /tmp/search.json
  TIKHUB_API_KEY=tk_xxx python3 scripts/atoms/search.py 美妆     # 自动增强

v6.1.0+ Progressive Enhancement（可选，不破坏 v6.0.0 行为）:
  - 检测到 TIKHUB_API_KEY → 自动用 App V2 搜索接口补全真实笔记（20/页）
  - 没 key → feeds=[]，enrichment 字段为 {"tikhub": null, "redfox": null}
"""
import argparse
import json
import sys
import urllib.parse
from pathlib import Path

SCRIPTS_DIR = Path(__file__).parent.parent
sys.path.insert(0, str(SCRIPTS_DIR))

from xhs_lib.state import _unwrap_mobx
from xhs_lib import api_keys, tikhub_client, redfox_client  # v6.1.0 第三方 API 增强
from xhs_public_scraper import XhsPublicScraper


def _enrich_search(keyword: str, page: int = 1) -> dict:
    """Progressive enhancement：用第三方 API 补全搜索结果

    行为:
      - TIKHUB_API_KEY 存在 → 调 TikHub 拿 20 条真实搜索结果
      - REDFOX_API_KEY 存在 → 调红狐（v6.1.0 暂为占位）
      - 都没 → 返回 {"tikhub": null, "redfox": null}

    Returns:
        {"tikhub": dict | None, "redfox": dict | None}
    """
    result = {"tikhub": None, "redfox": None}

    if api_keys.is_available("tikhub"):
        t = tikhub_client.enrich_search(keyword, page=page)
        result["tikhub"] = t
        if t.get("error"):
            print(f"[!] TikHub 增强失败: {t['error']}", file=sys.stderr)
        else:
            print(
                f"[*] TikHub 增强: 找到 {len(t.get('items') or [])} 条 "
                f"(page={t.get('page')} → next={t.get('next_page')})",
                file=sys.stderr,
            )

    if api_keys.is_available("redfox"):
        rf = redfox_client.enrich_search(keyword, page)
        result["redfox"] = rf
        if rf.get("available") and rf.get("items"):
            print(
                f"[*] redfox.hk: search \"{keyword}\" → {len(rf['items'])} items"
                f" (total={rf.get('total')}, page={page} → next={rf.get('next_page')})",
                file=sys.stderr,
            )
        elif rf.get("status") == "skipped":
            print(f"[*] redfox: {rf.get('note')}", file=sys.stderr)
        else:
            print(f"[*] redfox: {rf.get('error', rf.get('status'))}", file=sys.stderr)

    return result


def main():
    parser = argparse.ArgumentParser(
        description="抓 XHS 搜索结果 INITIAL_STATE"
    )
    parser.add_argument("keyword", help="搜索关键词")
    parser.add_argument("--page", type=int, default=1, help="页码")
    parser.add_argument("--output", help="结果 JSON 输出文件")
    args = parser.parse_args()

    scraper = XhsPublicScraper()
    result = scraper.get_search_results(args.keyword, page=args.page)

    feeds = result.get("feeds", []) if isinstance(result, dict) else []
    suggestions = result.get("suggestions", []) if isinstance(result, dict) else []
    query = result.get("query", "") if isinstance(result, dict) else ""

    out = {
        "keyword": args.keyword,
        "feeds": feeds,
        "suggestions": suggestions,
        "query": query,
    }

    # v6.1.0+ 第三方 API 增强（progressive enhancement）
    out["enrichment"] = _enrich_search(args.keyword, page=args.page)

    # 计算 summary
    enrich = out["enrichment"]
    enrich_count = len((enrich.get("tikhub") or {}).get("items") or [])
    out["summary"] = (
        f"{len(feeds)} feeds | {len(suggestions)} suggestions "
        f"| {enrich_count} enrichment items"
    )

    print(f"[*] {out['summary']}", file=sys.stderr)
    print(f"[*] {api_keys.api_status_message()}", file=sys.stderr)

    text = json.dumps(out, ensure_ascii=False, indent=2, default=str)
    if args.output:
        with open(args.output, "w", encoding="utf-8") as f:
            f.write(text)
        print(f"[*] saved to {args.output}", file=sys.stderr)
    else:
        print(text)


if __name__ == "__main__":
    main()
