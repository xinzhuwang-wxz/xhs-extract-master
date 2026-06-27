#!/usr/bin/env python3
"""
atom: note - 笔记详情提取

Tier 2 原子能力。从 URL/note_id/state 提取一个 note 的完整数据。
**默认不下载媒体**（agent 想下可显式 xhs media）。

Input (3 种调用方式):
  1. xhs note <note_id> <xsec_token> [--source S]   传统
  2. xhs note --url <xhslink_or_discovery_url>       短链
  3. xhs note --state <state_path> <note_id>         从已有 state 拿（推荐，省 fetch）

Output (JSON to stdout):
  {
    "input": "...",
    "note_id": "...",
    "source": "app_share",
    "xsec_token": "...",
    "note": {...完整 note dict...},
    "flat": {... flatten 后的核心字段...},   # 始终输出
    "enrichment": {                            # v6.1.0+ 第三方 API 增强
      "tikhub": {...} or null,
      "redfox": {...} or null,
    },
    "summary": "title=... | liked=... | imgs=N | type=video|image"
  }

Flags:
  --fields "title,interactInfo.likedCount"   字段筛选（jq 风格 dot path）
  --raw-fields                               不 flatten，用原始 INITIAL_STATE 路径
  --download                                 自动下载所有媒体到 /tmp/xhs_media
  --media-dir DIR                            下载目录

v6.1.0+ Progressive Enhancement（可选，不破坏 v6.0.0 行为）:
  - 检测到 TIKHUB_API_KEY → 自动补真实评论数/评论内容/分享数/视频流
  - 检测到 REDFOX_API_KEY → 自动补账号/作品详情
  - 没 key → enrichment 字段为 {"tikhub": null, "redfox": null}，结果与 v6.0.0 一致

Usage:
  python3 scripts/atoms/note.py --url "http://xhslink.com/o/7wUSqwhCGvG"
  python3 scripts/atoms/note.py 6538dbf70000000025021f30 CBxxx
  python3 scripts/atoms/note.py --state /tmp/s.json 6538dbf70000000025021f30
  python3 scripts/atoms/note.py --url <xhslink> --fields "title,interactInfo.likedCount,video.media.stream.h264[0].masterUrl"
  python3 scripts/atoms/note.py --url <xhslink> --download
  TIKHUB_API_KEY=tk_xxx python3 scripts/atoms/note.py --url <xhslink>   # 自动增强
"""
import argparse
import json
import os
import sys
import re
import subprocess
from pathlib import Path
from urllib.parse import urlparse, parse_qs

SCRIPTS_DIR = Path(__file__).parent.parent
sys.path.insert(0, str(SCRIPTS_DIR))

from xhs_lib.state import _unwrap_mobx  # noqa
from xhs_lib import api_keys, tikhub_client, redfox_client  # v6.1.0 第三方 API 增强
from xhs_public_scraper import XhsPublicScraper
from atoms.fields import select_fields
from atoms.resolve import resolve as atom_resolve
from atoms.media import download as atom_download


def _resolve_to_note_id(args) -> tuple[str, str, str]:
    """从 args 解析出 (note_id, xsec_token, source)

    Returns:
        (note_id, xsec_token, source)  三元组
    """
    if args.state:
        # 从 state 拿 note_id（state 里其实没有 token，但 detail_map 自带完整数据）
        # 留 token/ source 留空
        return args.note_id, "", "from_state"

    if args.url:
        meta = atom_resolve(args.url, do_expand=True)
        if meta.get("_error") or not meta.get("note_id"):
            raise ValueError(f"URL 解析失败: {meta}")
        return (
            meta["note_id"],
            meta.get("xsec_token") or "",
            meta.get("xsec_source") or "app_share",
        )

    if args.note_id and args.xsec_token:
        return args.note_id, args.xsec_token, args.source

    raise ValueError("需要 (note_id + xsec_token) 或 --url 或 --state")


def _extract_from_state(state_path: str, note_id: str) -> dict | None:
    """从已有 state JSON 拿 note（首页 explore 的 state 才有 noteDetailMap）"""
    state = json.loads(Path(state_path).read_text(encoding="utf-8"))
    ndm = _unwrap_mobx(state.get("note", {}).get("noteDetailMap", {}))
    if isinstance(ndm, dict) and note_id in ndm:
        item = ndm[note_id]
        if isinstance(item, dict):
            return item.get("note", item)
    return None


def _flatten_note(note: dict) -> dict:
    """把 INITIAL_STATE 里的复杂 note 压成友好结构（嵌套 + 驼峰 key，与 raw 路径一致）

    字段名沿用 INITIAL_STATE 驼峰（如 interactInfo.likedCount / imageList[i].urlDefault），
    这样 --fields 默认模式能直接命中 raw 也能命中的路径。

    与 raw 的区别：default 裁掉了冗余字段（如 imageList[i].infoList 仍保留但裁掉 MobX 包装）。
    """
    if not isinstance(note, dict):
        return {}

    user = note.get("user", {}) or {}
    interact = note.get("interactInfo", {}) or {}
    image_list = note.get("imageList", []) or []
    tag_list = note.get("tagList", []) or []
    video = note.get("video", {}) or {}
    share_info = note.get("shareInfo", {}) or {}
    at_user_list = note.get("atUserList", []) or []

    # video: 挑最佳 h264 流
    video_url = None
    video_duration = None
    video_size = None
    if isinstance(video, dict):
        media = video.get("media", {}) or {}
        stream = media.get("stream", {}) or {}
        h264 = stream.get("h264", []) or []
        if h264:
            best = max(h264, key=lambda x: x.get("avgBitrate", 0) or 0)
            video_url = best.get("masterUrl", "")
            video_duration = best.get("duration")
            video_size = best.get("size")

    # images: 保留 fileId/width/height/url(友好默认=WB_DFT)/urlDefault/urlPre/infoList
    images = []
    for img in image_list:
        if not isinstance(img, dict):
            continue
        best_url = ""
        for info in img.get("infoList", []) or []:
            if info.get("imageScene") == "WB_DFT":
                best_url = info.get("url", "")
                break
        if not best_url and img.get("infoList"):
            best_url = img["infoList"][-1].get("url", "")
        images.append({
            "fileId": img.get("fileId", ""),
            "width": img.get("width", 0),
            "height": img.get("height", 0),
            "url": best_url,
            "urlDefault": img.get("urlDefault", ""),
            "urlPre": img.get("urlPre", ""),
            "infoList": img.get("infoList", []),
        })

    # tags: 保留 id/name/type
    tags = []
    for t in tag_list:
        if isinstance(t, dict):
            tags.append({
                "id": t.get("id", ""),
                "name": t.get("name", ""),
                "type": t.get("type", ""),
            })

    return {
        "noteId": note.get("noteId", ""),
        "type": note.get("type", ""),
        "title": note.get("title", ""),
        "desc": note.get("desc", ""),
        "time": note.get("time"),
        "lastUpdateTime": note.get("lastUpdateTime"),
        "user": {
            "userId": user.get("userId", ""),
            "nickname": user.get("nickname", ""),
            "avatar": user.get("avatar", ""),
            "redId": user.get("redId", ""),
        },
        "imageList": images,
        "imageCount": len(images),
        "video": (
            {"url": video_url, "duration": video_duration, "size": video_size}
            if video_url else None
        ),
        "tagList": tags,
        "atUserList": at_user_list,
        "interactInfo": {
            "liked": interact.get("liked", False),
            "likedCount": interact.get("likedCount", ""),
            "commentCount": interact.get("commentCount", ""),
            "shareCount": interact.get("shareCount", ""),
            "collected": interact.get("collected", False),
            "collectedCount": interact.get("collectedCount", ""),
            "followed": interact.get("followed", False),
            "relation": interact.get("relation", "none"),
        },
        "shareInfo": share_info,
        "xsecToken": note.get("xsecToken", ""),
    }


def _summary(flat: dict) -> str:
    interact = flat.get("interactInfo", {}) or {}
    video = flat.get("video") or {}
    return (
        f"title={flat.get('title','')[:40]} | "
        f"liked={interact.get('likedCount','')} | "
        f"imgs={flat.get('imageCount', 0)} | "
        f"type={'video' if video.get('url') else 'image'}"
    )


# ========== v6.1.0 第三方 API 增强 ==========

def _enrich_note(note_id: str, note: dict, flat: dict, enable_comments: bool = True) -> dict:
    """Progressive enhancement：用第三方 API 补全数据

    行为:
      - TIKHUB_API_KEY 存在 → 调 TikHub 拿真实评论数 + 评论内容
      - REDFOX_API_KEY 存在 → 调红狐（v6.1.0 暂为占位，endpoint 待用户后台确认）
      - 都没 → 返回 {"tikhub": null, "redfox": null}，不影响主流程

    Returns:
        {"tikhub": dict | None, "redfox": dict | None}
    """
    result = {"tikhub": None, "redfox": None}

    # --- TikHub ---
    if api_keys.is_available("tikhub"):
        # 是否要拉评论？默认拉；可通过 env XHS_SKIP_COMMENTS=1 跳过（省钱）
        skip_comments = bool(os.environ.get("XHS_SKIP_COMMENTS"))
        if not enable_comments or skip_comments:
            # 只拉主笔记详情
            t = tikhub_client.enrich_note(note_id, note)
            t["comments"] = None
            t["comments_total"] = None
        else:
            t = tikhub_client.enrich_note(note_id, note)
        result["tikhub"] = t
        # 友好 stderr
        if t.get("error"):
            print(f"[!] TikHub 增强失败: {t['error']}", file=sys.stderr)
        else:
            re_ = t.get("real_engagement", {}) or {}
            print(
                f"[*] TikHub 增强: real L={re_.get('liked_count')} "
                f"C={re_.get('comments_count')} S={re_.get('share_count')} "
                f"+ {len(t.get('comments') or [])} comments",
                file=sys.stderr,
            )

    # --- 红狐 (v6.1.0 暂为占位，等 endpoint 确认后接入) ---
    if api_keys.is_available("redfox"):
        rf = redfox_client.enrich_note(note_id, note, flat)
        result["redfox"] = rf
        if rf.get("available") and rf.get("real_engagement"):
            eng = rf["real_engagement"]
            print(
                f"[*] redfox.hk: L={eng.get('liked_count')} C={eng.get('comments_count')} "
                f"S={eng.get('shared_count')} R={eng.get('read_count')}",
                file=sys.stderr,
            )
        elif rf.get("status") == "skipped":
            print(f"[*] redfox: {rf.get('note')}", file=sys.stderr)
        else:
            print(f"[*] redfox: {rf.get('error', rf.get('status'))}", file=sys.stderr)

    return result


def main():
    parser = argparse.ArgumentParser(
        description="提取单条笔记详情（默认不下载媒体）"
    )
    parser.add_argument("note_id", nargs="?", help="24 位 hex 笔记 ID")
    parser.add_argument("xsec_token", nargs="?", help="xsec_token")
    parser.add_argument(
        "--url",
        help="xhslink 短链 / discovery URL（自动解析 noteId + token + source）"
    )
    parser.add_argument(
        "--state", help="已有 state JSON 路径（从 state 拿，省一次 fetch）"
    )
    parser.add_argument(
        "--source", default="app_share",
        help="xsec_source (默认 app_share)"
    )
    parser.add_argument(
        "--fields",
        help="jq 风格字段筛选，如 'title,interactInfo.likedCount,images[].url'"
    )
    parser.add_argument(
        "--raw-fields", action="store_true",
        help="--fields 用原始 INITIAL_STATE 路径（默认走 flatten 字段）"
    )
    parser.add_argument(
        "--download", action="store_true",
        help="自动下载所有媒体到 /tmp/xhs_media"
    )
    parser.add_argument(
        "--media-dir", default="/tmp/xhs_media",
        help="下载目录（默认 /tmp/xhs_media）"
    )
    parser.add_argument("--output", help="结果 JSON 输出文件")
    args = parser.parse_args()

    try:
        note_id, xsec_token, source = _resolve_to_note_id(args)
    except ValueError as e:
        print(f"[!] 参数错误: {e}", file=sys.stderr)
        sys.exit(1)

    note = None
    if args.state:
        note = _extract_from_state(args.state, note_id)
        if not note:
            print(
                f"[!] state {args.state} 中找不到 note {note_id}",
                file=sys.stderr,
            )
            sys.exit(1)
    else:
        if not xsec_token:
            print("[!] 缺 xsec_token（除非用 --state）", file=sys.stderr)
            sys.exit(1)
        scraper = XhsPublicScraper()
        note = scraper.get_note_detail(note_id, xsec_token, source=source)
        if not note or (isinstance(note, dict) and "_error" in note):
            err = note.get("_error") if isinstance(note, dict) else "unknown"
            print(f"[!] 抓取失败: {err}", file=sys.stderr)
            sys.exit(1)

    flat = _flatten_note(note)

    # 字段筛选
    if args.fields:
        source_obj = note if args.raw_fields else flat
        filtered = select_fields(source_obj, args.fields)
        result = {
            "note_id": note_id,
            "source": source,
            "fields": filtered,
        }
    else:
        result = {
            "input": args.url or (f"{note_id} {xsec_token}" if xsec_token else f"state={args.state}"),
            "note_id": note_id,
            "source": source,
            "xsec_token": xsec_token or None,
            "note": note,
            "flat": flat,
        }

    # v6.1.0+ 第三方 API 增强（progressive enhancement）
    result["enrichment"] = _enrich_note(note_id, note, flat)

    # 自动下载
    downloads = []
    if args.download:
        video = flat.get("video") or {}
        if video.get("url"):
            r = atom_download(video["url"], media_dir=args.media_dir)
            downloads.append(r)
        for img in flat.get("imageList", []):
            if img.get("url"):
                r = atom_download(img["url"], media_dir=args.media_dir)
                downloads.append(r)
        result["downloads"] = downloads

    result["summary"] = _summary(flat)

    # stderr 摘要
    print(f"[*] {result['summary']}", file=sys.stderr)
    print(f"[*] {api_keys.api_status_message()}", file=sys.stderr)
    if downloads:
        ok = sum(1 for d in downloads if d.get("status") == 200)
        print(
            f"[*] 下载: {ok}/{len(downloads)} 成功 → {args.media_dir}",
            file=sys.stderr,
        )

    text = json.dumps(result, ensure_ascii=False, indent=2, default=str)
    if args.output:
        with open(args.output, "w", encoding="utf-8") as f:
            f.write(text)
        print(f"[*] saved to {args.output}", file=sys.stderr)
    else:
        print(text)


if __name__ == "__main__":
    main()
