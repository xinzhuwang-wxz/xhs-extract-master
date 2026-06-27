#!/usr/bin/env python3
"""
atom: resolve - URL 解析 + 短链展开 + 分类

Tier 1 原子能力。给定任意 XHS URL（含 xhslink 短链），返回标准化元数据。
**不抓页面，不发 HTML 请求以外的请求**。

Input:
  url (positional, required): 任意 XHS URL

Output (JSON to stdout):
  {
    "input_url": "...",
    "canonical_url": "...",
    "kind": "note|user|topic|search|feed|explore|unknown",
    "note_id": "...",          # 仅 note
    "user_id": "...",          # 仅 user
    "topic_name": "...",       # 仅 topic
    "xsec_token": "...",       # 仅 note（含短链展开后）
    "xsec_source": "app_share|pc_feed|...",
    "expand_ok": true,         # 短链是否成功展开
    "http_status": 200         # 短链展开时返回的 status
  }

Usage:
  python3 scripts/atoms/resolve.py "http://xhslink.com/o/7wUSqwhCGvG"
  python3 scripts/atoms/resolve.py "https://www.xiaohongshu.com/user/profile/5f0a..."
  python3 scripts/atoms/resolve.py "..." --output /tmp/resolved.json
"""
import argparse
import json
import sys
import re
from pathlib import Path
from urllib.parse import urlparse, parse_qs

# 让脚本能 import xhs_lib
SCRIPTS_DIR = Path(__file__).parent.parent
sys.path.insert(0, str(SCRIPTS_DIR))

from xhs_lib.urls import (
    detect_url_type,
    classify_url,
    expand_short_url,
    BASE_URL,
)


def resolve(url: str, do_expand: bool = True) -> dict:
    """解析任意 XHS URL，返回结构化元数据

    Args:
        url: 任意 XHS URL（含 xhslink / discovery / explore / user / topic）
        do_expand: 是否对短链发 HEAD/GET 请求

    Returns:
        dict with keys: input_url, canonical_url, kind, note_id, user_id,
                        topic_name, xsec_token, xsec_source, expand_ok, http_status
    """
    result = {
        "input_url": url,
        "canonical_url": url,
        "kind": "unknown",
        "note_id": None,
        "user_id": None,
        "topic_name": None,
        "xsec_token": None,
        "xsec_source": None,
        "expand_ok": True,
        "http_status": None,
    }

    # 1. 检测是否 xhslink 短链
    is_short = bool(re.search(r"xhslink\.com/", url))

    if is_short and do_expand:
        final_url, ok = expand_short_url(url, timeout=10)
        result["canonical_url"] = final_url
        result["expand_ok"] = ok
        if not ok:
            return result
        url = final_url
    elif is_short and not do_expand:
        # 不展开只能给个 unknown
        result["kind"] = "note"  # 短链默认是 note
        return result

    # 2. 解析 URL
    parsed = urlparse(url)
    qs = parse_qs(parsed.query) if parsed.query else {}

    # 3. 按 path 分类
    path = parsed.path

    # /explore/{24hex}
    m = re.search(r"/explore/([a-f0-9]{24})/?$", path)
    if m:
        result["kind"] = "note"
        result["note_id"] = m.group(1)
        result["xsec_token"] = qs.get("xsec_token", [None])[0]
        result["xsec_source"] = qs.get("xsec_source", [None])[0]
        return result

    # /discovery/item/{24hex}
    m = re.search(r"/discovery/item/([a-f0-9]{24})/?$", path)
    if m:
        result["kind"] = "note"
        result["note_id"] = m.group(1)
        result["xsec_token"] = qs.get("xsec_token", [None])[0]
        result["xsec_source"] = qs.get("xsec_source", [None])[0]
        return result

    # /user/profile/{24hex}
    m = re.search(r"/user/profile/([a-f0-9]{24})/?$", path)
    if m:
        result["kind"] = "user"
        result["user_id"] = m.group(1)
        return result

    # /topic/{name}
    m = re.search(r"/topic/([^/?]+)", path)
    if m:
        result["kind"] = "topic"
        result["topic_name"] = m.group(1)
        return result

    # /search_result?keyword=xxx
    if path == "/search_result" or path == "/search_result/":
        result["kind"] = "search"
        return result

    # /explore (首页)
    if path == "/explore" or path == "/explore/":
        result["kind"] = "feed"
        result["kind"] = "explore"  # 别名
        return result

    return result


def main():
    parser = argparse.ArgumentParser(
        description="解析 XHS URL → 短链展开 + 分类 + 提取 ID/token"
    )
    parser.add_argument("url", help="任意 XHS URL（含 xhslink 短链）")
    parser.add_argument(
        "--no-expand", action="store_true",
        help="不对短链发请求（只静态分类）"
    )
    parser.add_argument("--output", help="输出到文件")
    args = parser.parse_args()

    try:
        result = resolve(args.url, do_expand=not args.no_expand)
    except Exception as e:
        print(f"[!] resolve 失败: {e}", file=sys.stderr)
        sys.exit(1)

    text = json.dumps(result, ensure_ascii=False, indent=2, default=str)
    if args.output:
        with open(args.output, "w", encoding="utf-8") as f:
            f.write(text)
        print(f"[*] saved to {args.output}", file=sys.stderr)
    else:
        print(text)


if __name__ == "__main__":
    main()
