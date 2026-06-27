#!/usr/bin/env python3
"""
atom: user - 用户主页提取

Tier 2 原子能力。从 user_id/state/URL 提取用户主页数据。
**默认不下载任何东西**。

Input:
  1. xhs user <user_id>
  2. xhs user --url <user_profile_url>
  3. xhs user --state <state_path> <user_id>  （省 fetch）

Output (JSON to stdout):
  {
    "input": "...",
    "user_id": "...",
    "userPageData": {basicInfo, interactions, tags, ...},
    "notes": [[card, card, ...], ...],   # 5 tab，每 tab 是笔记卡列表
    "collect": [[card, ...], ...],
    "flat": {nickname, red_id, desc, ...},  # flatten
    "summary": "时从今- (redId: 95852291534) | 31 笔记 | 0 收藏"
  }

Flags:
  --fields "nickname,red_id,notes.*.displayTitle"   字段筛选
  --raw-fields                                       不 flatten
  --no-notes                                         不输出 notes（只拿 profile）

Usage:
  python3 scripts/atoms/user.py 63c6b0ed00000000260102f6
  python3 scripts/atoms/user.py --url "https://www.xiaohongshu.com/user/profile/xxx"
  python3 scripts/atoms/user.py --state /tmp/s.json 63c6b0ed00000000260102f6
  python3 scripts/atoms/user.py <user_id> --fields "nickname,red_id,notes.*.displayTitle"

v6.1.0+ Progressive Enhancement（可选，不破坏 v6.0.0 行为）:
  - 检测到 TIKHUB_API_KEY → 自动补真实粉丝/关注/获赞/笔记数/IP 属地/level
  - 检测到 REDFOX_API_KEY → 自动补账号/作品详情（v6.1.0 暂为占位）
  - 没 key → enrichment 字段为 {"tikhub": null, "redfox": null}，结果与 v6.0.0 一致
"""
import argparse
import json
import os
import sys
import re
from pathlib import Path

SCRIPTS_DIR = Path(__file__).parent.parent
sys.path.insert(0, str(SCRIPTS_DIR))

from xhs_lib.state import _unwrap_mobx
from xhs_lib import api_keys, tikhub_client, redfox_client  # v6.1.0 第三方 API 增强
from xhs_public_scraper import XhsPublicScraper
from atoms.fields import select_fields
from atoms.resolve import resolve as atom_resolve


def _resolve_to_user_id(args) -> str:
    if args.state:
        return args.user_id
    if args.url:
        meta = atom_resolve(args.url, do_expand=True)
        if not meta.get("user_id"):
            raise ValueError(f"URL 解析失败: {meta}")
        return meta["user_id"]
    if args.user_id:
        return args.user_id
    raise ValueError("需要 user_id 或 --url 或 --state")


def _extract_from_state(state_path: str, user_id: str) -> dict:
    """从 state JSON 拿 userPageData + notes + collect"""
    state = json.loads(Path(state_path).read_text(encoding="utf-8"))
    user = state.get("user", {})
    return {
        "userPageData": _unwrap_mobx(user.get("userPageData", {})),
        "notes": _unwrap_mobx(user.get("notes", [])),
        "collect": _unwrap_mobx(user.get("collect", [])),
        "activeTab": user.get("activeTab"),
        "isFetchingNotes": user.get("isFetchingNotes"),
    }


def _flatten_user(profile: dict) -> dict:
    """把 userPageData 压成友好结构（嵌套 + 驼峰 key，与 raw 路径一致）

    字段名沿用 INITIAL_STATE 驼峰（如 userPageData.basicInfo.nickname），
    这样 --fields 默认模式能直接命中 raw 也能命中的路径。

    与 raw 的区别：default 裁掉了冗余字段（tabPublic 全部子字段 / extraInfo / result 之类）。
    """
    upd = profile.get("userPageData", {}) or {}
    if not isinstance(upd, dict):
        upd = {}
    bi = upd.get("basicInfo", {}) or {}
    interactions = upd.get("interactions", []) or []
    tags = upd.get("tags", []) or []

    return {
        "userPageData": {
            "basicInfo": {
                "userId": bi.get("userId", "") or bi.get("id", ""),
                "nickname": bi.get("nickname", ""),
                "redId": bi.get("redId", ""),
                "gender": bi.get("gender"),
                "ipLocation": bi.get("ipLocation", ""),
                "desc": bi.get("desc", ""),
                "images": bi.get("images", ""),
                "imageb": bi.get("imageb", ""),
            },
            "interactions": [
                {
                    "type": i.get("type", ""),
                    "name": i.get("name", ""),
                    "count": i.get("count", ""),
                    "i18nCount": i.get("i18nCount", ""),
                }
                for i in interactions if isinstance(i, dict)
            ],
            "tags": [
                {
                    "name": t.get("name", ""),
                    "tagType": t.get("tagType", ""),
                    "icon": t.get("icon", ""),
                }
                for t in tags if isinstance(t, dict)
            ],
        },
        "notes": profile.get("notes", []),
        "collect": profile.get("collect", []),
        "activeTab": profile.get("activeTab", {}),
    }


def _summary(flat: dict, profile: dict) -> str:
    bi = flat.get("userPageData", {}).get("basicInfo", {}) or {}
    nickname = bi.get("nickname", "N/A")
    red_id = bi.get("redId", "N/A")
    notes_count = sum(
        len(tab) for tab in flat.get("notes", []) if isinstance(tab, list)
    )
    return (
        f"{nickname} (redId: {red_id}) | "
        f"{notes_count} 笔记"
    )


# ========== v6.1.0 第三方 API 增强 ==========

def _enrich_user(user_id: str, flat: dict) -> dict:
    """Progressive enhancement：用第三方 API 补全用户数据

    行为:
      - TIKHUB_API_KEY 存在 → 调 TikHub 拿真实粉丝/关注/获赞/笔记数/IP 属地
      - REDFOX_API_KEY 存在 → 调红狐（v6.1.0 暂为占位，endpoint 待用户后台确认）
      - 都没 → 返回 {"tikhub": null, "redfox": null}，不影响主流程

    Returns:
        {"tikhub": dict | None, "redfox": dict | None}
    """
    result = {"tikhub": None, "redfox": None}

    # --- TikHub ---
    if api_keys.is_available("tikhub"):
        t = tikhub_client.enrich_user(user_id)
        result["tikhub"] = t
        if t.get("error"):
            print(f"[!] TikHub 增强失败: {t['error']}", file=sys.stderr)
        else:
            print(
                f"[*] TikHub 增强: fans={t.get('fans')} "
                f"follows={t.get('follows')} "
                f"liked={t.get('liked')} "
                f"notes={t.get('notes_count')} "
                f"IP={t.get('ip_location')}",
                file=sys.stderr,
            )

    # --- 红狐 ---
    if api_keys.is_available("redfox"):
        rf = redfox_client.enrich_user(user_id, flat)
        result["redfox"] = rf
        if rf.get("status") == "skipped":
            print(f"[*] redfox: {rf.get('note')}", file=sys.stderr)
        elif rf.get("available") and rf.get("account_fans"):
            print(
                f"[*] redfox.hk: fans={rf.get('account_fans')} "
                f"likes={rf.get('account_likes')} works={rf.get('account_total_works')}",
                file=sys.stderr,
            )
        else:
            print(f"[*] redfox: {rf.get('error', rf.get('status'))}", file=sys.stderr)

    return result


def main():
    parser = argparse.ArgumentParser(
        description="提取用户主页（userPageData + 笔记 tabs + 收藏 tabs）"
    )
    parser.add_argument("user_id", nargs="?", help="24 位 hex user ID")
    parser.add_argument(
        "--url", help="user profile URL"
    )
    parser.add_argument(
        "--state", help="已有 state JSON 路径"
    )
    parser.add_argument(
        "--fields",
        help="jq 风格字段筛选，如 'nickname,red_id,notes.*.displayTitle'"
    )
    parser.add_argument(
        "--raw-fields", action="store_true",
        help="--fields 用原始 INITIAL_STATE 路径"
    )
    parser.add_argument(
        "--no-notes", action="store_true",
        help="不输出 notes / collect tab（只拿 profile 概要）"
    )
    parser.add_argument("--output", help="结果 JSON 输出文件")
    args = parser.parse_args()

    try:
        user_id = _resolve_to_user_id(args)
    except ValueError as e:
        print(f"[!] 参数错误: {e}", file=sys.stderr)
        sys.exit(1)

    profile = None
    if args.state:
        profile = _extract_from_state(args.state, user_id)
    else:
        scraper = XhsPublicScraper()
        profile = scraper.get_user_profile(user_id)
        if not profile or (isinstance(profile, dict) and "_error" in profile):
            err = profile.get("_error") if isinstance(profile, dict) else "unknown"
            print(f"[!] 抓取失败: {err}", file=sys.stderr)
            sys.exit(1)

    flat = _flatten_user(profile)

    if args.no_notes:
        profile = {**profile, "notes": [], "collect": []}

    if args.fields:
        source_obj = profile if args.raw_fields else flat
        filtered = select_fields(source_obj, args.fields)
        result = {"user_id": user_id, "fields": filtered}
    else:
        result = {
            "input": args.url or args.user_id or f"state={args.state}",
            "user_id": user_id,
            "userPageData": profile.get("userPageData", {}),
            "notes": profile.get("notes", []),
            "collect": profile.get("collect", []),
            "activeTab": profile.get("activeTab"),
            "isFetchingNotes": profile.get("isFetchingNotes"),
            "flat": flat,
        }

    result["summary"] = _summary(flat, profile)

    # v6.1.0+ 第三方 API 增强（progressive enhancement）
    result["enrichment"] = _enrich_user(user_id, flat)

    print(f"[*] {result['summary']}", file=sys.stderr)
    print(f"[*] {api_keys.api_status_message()}", file=sys.stderr)

    text = json.dumps(result, ensure_ascii=False, indent=2, default=str)
    if args.output:
        with open(args.output, "w", encoding="utf-8") as f:
            f.write(text)
        print(f"[*] saved to {args.output}", file=sys.stderr)
    else:
        print(text)


if __name__ == "__main__":
    main()
