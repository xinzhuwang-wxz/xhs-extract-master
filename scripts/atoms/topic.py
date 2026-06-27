#!/usr/bin/env python3
"""
atom: topic - 话题页提取

Tier 2 原子能力。给定 topic name，抓 XHS 话题页 INITIAL_STATE。
不下任何东西。

Input:
  topic_name (positional, required)
  --page-id 24hex     # v6.1.0+ 显式传 page_id，跳过 XHS 抓取直接调 TikHub

Output (JSON to stdout):
  {
    "topic": "...",
    "page_id": "...",                       # v6.1.0+ 用户传的
    "state": {...完整 topic state...},      # v6.0.0 行为
    "enrichment": {                         # v6.1.0+ 第三方 API 增强
      "tikhub": {...} or null,
      "redfox": null,
    },
    "summary": "..."
  }

Usage:
  python3 scripts/atoms/topic.py 美妆
  python3 scripts/atoms/topic.py 美妆 --output /tmp/topic.json
  TIKHUB_API_KEY=tk_xxx python3 scripts/atoms/topic.py --page-id 5c78d4f8000000000e03c01a   # 显式 page_id

v6.1.0+ Progressive Enhancement（可选，不破坏 v6.0.0 行为）:
  - 传 --page-id → 用 TikHub App V2 话题笔记列表接口拿真实 0~N 条
  - 不传 → enrichment 字段为 {"tikhub": null, ...}，与 v6.0.0 一致
  - 注：TikHub 的 get_topic_feed 需要 page_id（24 hex），XHS 话题页无登录时不返回 page_id，
       所以用户需要从笔记的 tagList[].id 拿（type=topic）
"""
import argparse
import json
import re
import sys
from pathlib import Path

SCRIPTS_DIR = Path(__file__).parent.parent
sys.path.insert(0, str(SCRIPTS_DIR))

from xhs_lib import api_keys, tikhub_client, redfox_client  # v6.1.0 第三方 API 增强
from xhs_public_scraper import XhsPublicScraper


_PAGE_ID_RE = re.compile(r"^[a-f0-9]{20,32}$", re.IGNORECASE)


def _looks_like_page_id(s: str) -> bool:
    """判断输入是否像 page_id（24 hex 等）"""
    return bool(s) and bool(_PAGE_ID_RE.match(s))


def _enrich_topic(page_id: str, sort: str = "trend") -> dict:
    """Progressive enhancement：用 TikHub 拿话题笔记列表

    Returns:
        {"tikhub": dict | None, "redfox": dict | None}
    """
    result = {"tikhub": None, "redfox": None}

    if api_keys.is_available("tikhub"):
        t = tikhub_client.enrich_topic(page_id, sort=sort)
        result["tikhub"] = t
        if t.get("error"):
            print(f"[!] TikHub 增强失败: {t['error']}", file=sys.stderr)
        else:
            n = len(t.get("items") or [])
            print(
                f"[*] TikHub 增强: topic {page_id[:12]}... | sort={sort} | "
                f"items={n} has_more={t.get('has_more')}",
                file=sys.stderr,
            )

    if api_keys.is_available("redfox"):
        rf = redfox_client.enrich_topic(page_id, sort, cursor, has_more)
        result["redfox"] = rf
        if rf.get("status") == "skipped":
            print(f"[*] redfox: {rf.get('note')}", file=sys.stderr)
        else:
            print(f"[*] redfox: {rf.get('error', rf.get('status'))}", file=sys.stderr)

    return result


def main():
    parser = argparse.ArgumentParser(
        description="抓 XHS 话题页 INITIAL_STATE（v6.1.0+ 可选 TikHub 增强）"
    )
    parser.add_argument(
        "topic", nargs="?",
        help="话题名（如 '美妆'）；或 24hex page_id（直接调 TikHub 增强）"
    )
    parser.add_argument(
        "--page-id",
        help="显式传 page_id（24 hex），跳过 XHS 抓取直接调 TikHub 增强"
    )
    parser.add_argument(
        "--sort", default="trend",
        help="TikHub 话题笔记排序 (trend|time|popularity_descending)，默认 trend"
    )
    parser.add_argument("--output", help="结果 JSON 输出文件")
    args = parser.parse_args()

    if not args.topic and not args.page_id:
        print("[!] 需要 topic 名 或 --page-id", file=sys.stderr)
        sys.exit(1)

    # 1) XHS scraper 拿 topic state（v6.0.0 行为；page_id 模式可以跳过）
    state = None
    if args.topic:
        scraper = XhsPublicScraper()
        state = scraper.get_topic_notes(args.topic)
        if not state or (isinstance(state, dict) and "_error" in state):
            err = state.get("_error") if isinstance(state, dict) else "unknown"
            if not args.page_id:
                print(f"[!] 抓取失败: {err}", file=sys.stderr)
                sys.exit(1)
            print(f"[!] XHS state 抓取失败: {err}（继续用 --page-id 模式）", file=sys.stderr)
            state = None

    # 2) 决定 page_id
    page_id = None
    if args.page_id:
        page_id = args.page_id
    elif args.topic and _looks_like_page_id(args.topic):
        page_id = args.topic
        print(
            f"[*] 第一个位置参数看起来像 page_id ({page_id[:12]}...)，直接调 TikHub",
            file=sys.stderr,
        )

    # 3) 第三方 API 增强（progressive enhancement）
    enrichment = _enrich_topic(page_id, sort=args.sort) if page_id else {
        "tikhub": None, "redfox": None,
    }

    # 4) 组装输出
    top_keys = list(state.keys())[:10] if isinstance(state, dict) else []
    out = {
        "topic": args.topic,
        "page_id": page_id,
        "top_keys": top_keys,
        "state": state,
        "enrichment": enrichment,
    }
    enrich_count = len((enrichment.get("tikhub") or {}).get("items") or [])
    out["summary"] = (
        f"topic {args.topic or '-'} | {len(top_keys)} top keys | "
        f"page_id={page_id[:12] + '...' if page_id else 'N/A'} | "
        f"{enrich_count} enrichment items"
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
