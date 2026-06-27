#!/usr/bin/env python3
"""
Xiaohongshu (XHS) metadata extractor — V3 (full data capture).

V3 changes (vs V2):
- Multi-input dispatch: note URL / user profile URL / search URL / keyword
- Auto-detect input type from URL pattern or fallback to keyword search
- HTML <head> metadata extraction: og:*, xhs:*, meta description, meta keywords, link rel
- INITIAL_STATE full top-level capture: 27 keys, structural summary
- state.global.appSettings capture (signConfig, webPlayerConfig, grayMode, etc.)
- state.note full 19 keys (serverRequestInfo, mediaWidth, recommendVideoMap, etc.)
- state.feed full 25 keys (currentChannel, unreadInfo, mfStatistics, etc.)
- state.search full extraction (hintWord, suggestions, trending, etc.)
- note_entry container capture (comments structure, currentTime)
- User profile support: userPageData + 5-tab user.notes list
- 3-tier backward compat: --minimal-v1, default (V2), --full (V3)
- All extraction is agent-agnostic: pure stdlib + requests only
"""
import argparse
import json
import re
import sys
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlparse, parse_qs

import requests


DEFAULT_UA = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)


class ExtractError(RuntimeError):
    pass


BLOCKER_PATTERNS = [
    (
        "login",
        re.compile(r"(login|sign\s*in|\u767b\u5f55|\u767b\u5165|\u8d26\u53f7)"),
        "Page looks like a login prompt. Try a public share URL or ensure the link is public.",
    ),
    (
        "captcha",
        re.compile(
            r"(captcha|verify|validation|\u9a8c\u8bc1|\u6ed1\u52a8|\u5b89\u5168)"
        ),
        "Page shows a verification or anti-bot prompt. Try again later or from a trusted network.",
    ),
    (
        "access",
        re.compile(r"(access\s*denied|forbidden|blocked|\u8bbf\u95ee\u88ab\u62d6)"),
        "Access appears blocked. The site may be rate-limiting or restricting access.",
    ),
]


# ==================== HTTP / HTML 基础 ====================


def fetch_url(url: str, timeout: int) -> Tuple[str, str, int]:
    resp = requests.get(
        url,
        allow_redirects=True,
        timeout=timeout,
        headers={"User-Agent": DEFAULT_UA},
    )
    return resp.url, resp.text, resp.status_code


def detect_blocker_hint(html: str) -> Optional[str]:
    for _, pattern, hint in BLOCKER_PATTERNS:
        if pattern.search(html):
            return hint
    return None


def _brace_match_json(source: str, start_idx: int) -> str:
    brace = 0
    in_str = False
    esc = False
    end_idx = None

    for i, ch in enumerate(source[start_idx:], start=start_idx):
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
        else:
            if ch == '"':
                in_str = True
            elif ch == "{":
                brace += 1
            elif ch == "}":
                brace -= 1
                if brace == 0:
                    end_idx = i + 1
                    break

    if end_idx is None:
        raise ExtractError("Failed to locate JSON object end.")

    return source[start_idx:end_idx]


def parse_initial_state(html: str) -> Dict[str, Any]:
    marker = "window.__INITIAL_STATE__="
    idx = html.find(marker)
    if idx == -1:
        hint = detect_blocker_hint(html)
        if hint:
            raise ExtractError(f"window.__INITIAL_STATE__ not found. {hint}")
        raise ExtractError("window.__INITIAL_STATE__ not found.")

    start = idx + len(marker)
    raw = _brace_match_json(html, start)
    raw = re.sub(r"\bundefined\b", "null", raw)

    try:
        return json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ExtractError(f"JSON parse failed: {exc}") from exc


# ==================== 通用工具 ====================


def _pick_best_stream(streams: list) -> Dict[str, Any]:
    if not streams:
        return {}
    return max(
        streams,
        key=lambda s: (
            s.get("size") or 0,
            s.get("videoBitrate") or 0,
            s.get("weight") or 0,
        ),
    )


def parse_count(value: Any) -> Optional[int]:
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return int(value)
    text = str(value).strip().replace(",", "")
    if not text:
        return None

    multiplier = 1
    if "\u4e07" in text:
        multiplier = 10000
        text = text.replace("\u4e07", "")
    elif "\u5343" in text:
        multiplier = 1000
        text = text.replace("\u5343", "")
    elif text.lower().endswith("k"):
        multiplier = 1000
        text = text[:-1]
    elif text.lower().endswith("w"):
        multiplier = 10000
        text = text[:-1]

    match = re.search(r"[0-9.]+", text)
    if not match:
        return None

    try:
        return int(float(match.group()) * multiplier)
    except ValueError:
        return None


def to_iso_utc(ts_ms: Optional[int]) -> Optional[str]:
    if not ts_ms:
        return None
    return datetime.fromtimestamp(ts_ms / 1000, tz=timezone.utc).isoformat()


def _safe_parse_json_str(value: Any) -> Any:
    if isinstance(value, str):
        try:
            return json.loads(value)
        except json.JSONDecodeError:
            return value
    return value


# ==================== 输入类型识别 ====================


def classify_input(
    raw_input: str, allow_keyword_search: bool = False
) -> Dict[str, Any]:
    """根据 URL 模式或文本判断输入类型。

    返回:
      - input_type: 'note' | 'user' | 'search' | 'board' | 'unknown'
      - input_format: 'url' | 'short_link' | 'user_id' | 'keyword'
      - target: 解析出的 note_id / user_id / keyword
      - 纯文本默认 unknown；必须显式 allow_keyword_search=True 才走搜索
    """
    s = raw_input.strip()
    info: Dict[str, Any] = {
        "raw": raw_input,
        "input_type": "unknown",
        "input_format": "keyword",
        "target": None,
        "url": None,
    }

    if not s:
        return info

    # 是否像 URL
    looks_like_url = (
        s.startswith("http://")
        or s.startswith("https://")
        or "xhslink.com" in s
        or "xiaohongshu.com" in s
    )

    if looks_like_url:
        info["input_format"] = "url"
        info["url"] = s
        parsed = urlparse(s)
        path = (parsed.path or "").lower()
        query = parse_qs(parsed.query)

        # 笔记
        m = re.search(r"/(?:discovery|explore)/item/([0-9a-f]+)", path)
        if not m:
            m = re.search(r"/(?:discovery|explore)/([0-9a-f]+)", path)
        if m:
            info["input_type"] = "note"
            info["target"] = m.group(1)
            return info

        # 用户主页
        m = re.search(r"/user/profile/([0-9a-f]+)", path)
        if m:
            info["input_type"] = "user"
            info["target"] = m.group(1)
            return info

        # 搜索
        if "/search_result" in path or "/search" in path:
            info["input_type"] = "search"
            info["target"] = (
                query.get("keyword", [s])[0] if query.get("keyword") else s
            )
            return info

        # 短链 (xhslink.com/o/...) 走跟随重定向
        if "xhslink.com" in (parsed.netloc or ""):
            info["input_type"] = "note"  # 默认假设 note，会在 fetch 后修正
            info["target"] = None
            return info

        # 画板、专辑等
        if "/board/" in path:
            info["input_type"] = "board"
            return info

        info["input_type"] = "unknown"
        return info

    # 纯文本：判断是 user_id 还是 keyword
    if re.fullmatch(r"[0-9a-f]{20,}", s):
        info["input_format"] = "user_id"
        info["input_type"] = "user"
        info["target"] = s
        info["url"] = f"https://www.xiaohongshu.com/user/profile/{s}"
        return info

    # 纯文本当关键词搜索 —— 必须显式开启
    if allow_keyword_search:
        info["input_format"] = "keyword"
        info["input_type"] = "search"
        info["target"] = s
        info["url"] = (
            f"https://www.xiaohongshu.com/search_result?keyword="
            f"{requests.utils.quote(s)}&source=web_search_result_notes"
        )
    else:
        info["note"] = (
            "Plain-text input is treated as unknown. "
            "Pass a note URL / user profile URL, or use --keyword-search "
            "to search by keyword (note: SSR feeds are typically empty for search)."
        )
    return info


# ==================== HTML <head> 解析 ====================


def parse_html_meta(html: str) -> Dict[str, Any]:
    """提取 <head> 里所有 og:* / xhs:* / meta / link rel。"""
    meta: Dict[str, Any] = {
        "og": {},
        "xhs": {},
        "meta": {},
        "link": [],
        "title": None,
        "description": None,
        "keywords": None,
    }

    # <title>
    m = re.search(r"<title[^>]*>(.*?)</title>", html, re.IGNORECASE | re.DOTALL)
    if m:
        meta["title"] = m.group(1).strip()

    # <meta>
    for tag in re.findall(r"<meta[^>]*?>", html, re.IGNORECASE):
        # property
        prop_match = re.search(
            r'property=["\']([^"\']+)["\']', tag, re.IGNORECASE
        )
        name_match = re.search(r'name=["\']([^"\']+)["\']', tag, re.IGNORECASE)
        content_match = re.search(
            r'content=["\']([^"\']*)["\']', tag, re.IGNORECASE
        )
        if not content_match:
            continue
        content = content_match.group(1)
        if prop_match:
            prop = prop_match.group(1)
            if prop.startswith("og:"):
                meta["og"][prop] = content
            elif prop.startswith("og:xhs:") or prop.startswith("xhs:"):
                meta["xhs"][prop] = content
            else:
                meta["meta"][prop] = content
        elif name_match:
            name = name_match.group(1)
            if name == "description":
                meta["description"] = content
            elif name == "keywords":
                meta["keywords"] = content
            else:
                meta["meta"][name] = content

    # <link rel="...">
    for tag in re.findall(r"<link[^>]*?>", html, re.IGNORECASE):
        rel_match = re.search(r'rel=["\']([^"\']+)["\']', tag, re.IGNORECASE)
        href_match = re.search(
            r'href=["\']([^"\']+)["\']', tag, re.IGNORECASE
        )
        if rel_match and href_match:
            meta["link"].append(
                {"rel": rel_match.group(1), "href": href_match.group(1)}
            )

    return meta


# ==================== INITIAL_STATE 顶层结构摘要 ====================


def _summarize_value(v: Any, depth: int = 0, max_depth: int = 2) -> Any:
    """递归生成值摘要，控制深度避免爆炸。"""
    if depth >= max_depth:
        return f"<{type(v).__name__}>"
    if isinstance(v, dict):
        out: Dict[str, Any] = {}
        for k, vv in v.items():
            if isinstance(vv, dict):
                out[k] = (
                    f"dict({len(vv)} keys)"
                    if depth + 1 >= max_depth
                    else _summarize_value(vv, depth + 1, max_depth)
                )
            elif isinstance(vv, list):
                if vv:
                    first = vv[0]
                    if isinstance(first, dict):
                        out[k] = (
                            f"list[{len(vv)}] of dict({len(first)} keys)"
                            if depth + 1 >= max_depth
                            else _summarize_value(first, depth + 1, max_depth)
                        )
                    else:
                        out[k] = f"list[{len(vv)}] of {type(first).__name__}"
                else:
                    out[k] = "list[0]"
            else:
                out[k] = vv if isinstance(vv, (str, int, float, bool, type(None))) else str(vv)[:80]
        return out
    if isinstance(v, list):
        if v:
            first = v[0]
            if isinstance(first, dict):
                return f"list[{len(v)}] of dict({len(first)} keys)"
            return f"list[{len(v)}] of {type(first).__name__}"
        return "list[0]"
    return v


def summarize_initial_state(state: Dict[str, Any]) -> Dict[str, Any]:
    """生成 INITIAL_STATE 顶层 27 keys 的结构摘要。"""
    return {k: _summarize_value(v, max_depth=1) for k, v in state.items()}


# ==================== V2 笔记辅助函数 ====================


def _extract_image_record(img: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "file_id": img.get("fileId"),
        "width": img.get("width"),
        "height": img.get("height"),
        "url_default": img.get("urlDefault"),
        "url_pre": img.get("urlPre"),
        "url": img.get("url"),
        "live_photo": img.get("livePhoto", False),
        "stream": img.get("stream", {}),
        "info_list": img.get("infoList", []),
        "trace_id": img.get("traceId"),
    }


def _extract_video_meta(video: Dict[str, Any]) -> Dict[str, Any]:
    media = video.get("media", {}) or {}
    media_video = media.get("video", {}) or {}
    stream = media.get("stream", {}) or {}
    media_v2_raw = video.get("mediaV2")
    media_v2_parsed = _safe_parse_json_str(media_v2_raw)

    codec_urls: Dict[str, Optional[str]] = {}
    available_codecs: List[str] = []
    for codec in ["h264", "h265", "h266", "av1"]:
        streams = stream.get(codec) or []
        if streams:
            best = _pick_best_stream(streams)
            codec_urls[codec] = best.get("masterUrl")
            available_codecs.append(codec)
        else:
            codec_urls[codec] = None

    video_image = video.get("image", {}) or {}
    capa = video.get("capa", {}) or {}

    return {
        "md5": media_video.get("md5"),
        "hdr_type": media_video.get("hdrType"),
        "drm_type": media_video.get("drmType"),
        "stream_types": media_video.get("streamTypes"),
        "biz_name": media_video.get("bizName"),
        "biz_id": media_video.get("bizId"),
        "duration_ms": media_video.get("duration"),
        "capa_duration": capa.get("duration"),
        "first_frame_fileid": video_image.get("firstFrameFileid"),
        "thumbnail_fileid": video_image.get("thumbnailFileid"),
        "available_codecs": available_codecs,
        "codec_urls": codec_urls,
        "media_v2": media_v2_parsed,
    }


def _extract_tags_meta(tag_list: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    return [
        {"id": t.get("id"), "name": t.get("name"), "type": t.get("type")}
        for t in (tag_list or [])
        if t.get("name")
    ]


def _extract_at_users(at_list: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    return [
        {
            "user_id": u.get("userId") or u.get("user_id"),
            "nickname": u.get("nickname"),
        }
        for u in (at_list or [])
    ]


def _extract_note_card(card: Dict[str, Any]) -> Dict[str, Any]:
    """从搜索结果 / 用户笔记列表的 noteCard 提取标准化结构。"""
    user = card.get("user", {}) or {}
    cover = card.get("cover", {}) or {}
    interact = card.get("interactInfo", {}) or {}
    info_list = cover.get("infoList") or []
    cover_default = next(
        (s.get("url") for s in info_list if s.get("imageScene") == "WB_DFT"),
        cover.get("urlDefault"),
    )
    cover_pre = next(
        (s.get("url") for s in info_list if s.get("imageScene") == "WB_PRV"),
        cover.get("urlPre"),
    )
    return {
        "note_id": card.get("noteId") or None,
        "type": card.get("type"),
        "title": card.get("displayTitle"),
        "user": {
            "user_id": user.get("userId"),
            "nickname": user.get("nickname") or user.get("nickName"),
            "avatar": user.get("avatar"),
        },
        "interact": {
            "liked": interact.get("liked", False),
            "liked_count": interact.get("likedCount"),
            "liked_count_num": parse_count(interact.get("likedCount")),
            "sticky": interact.get("sticky", False),
        },
        "cover": {
            "file_id": cover.get("fileId"),
            "width": cover.get("width"),
            "height": cover.get("height"),
            "url_default": cover_default,
            "url_pre": cover_pre,
            "scenes": [s.get("imageScene") for s in info_list if s.get("imageScene")],
        },
        "xsec_token": card.get("xsecToken"),
    }


# ==================== 类型路由：note / user / search ====================


def extract_note_data(
    state: Dict[str, Any], minimal: bool = False
) -> Dict[str, Any]:
    """笔记类型：保留 V2 完整输出。

    V4 行为变化：noteDetailMap 为空时（XHS 改版后未登录常见）不 raise，
    而是返回包含 note_data_status="unavailable_in_ssr" 的占位 dict，
    调用方可通过该字段判定原始笔记详情是否需要走 API/逆向补齐。
    """
    note_map = state.get("note", {}).get("noteDetailMap", {})
    if not note_map:
        # V4 fallback: 不抛错，输出占位
        return {
            "note_id": None,
            "note_data_status": "unavailable_in_ssr",
            "note_map_empty": True,
            "hint": (
                "noteDetailMap is empty in SSR INITIAL_STATE. "
                "XHS removed public SSR note details in 2026-06. "
                "Use api_fetch.py (mnsv2 signature) to retrieve note details, "
                "or call agent-browser with login state for full data."
            ),
        }

    note_id, note_entry = next(iter(note_map.items()))
    note = (note_entry or {}).get("note", {}) or {}
    user = note.get("user", {}) or {}
    interact = note.get("interactInfo", {}) or {}
    tags = [t.get("name") for t in (note.get("tagList") or []) if t.get("name")]

    video = note.get("video", {}) or {}
    media = video.get("media", {}) or {}
    stream = (media.get("stream", {}) or {}).get("h264", []) or []
    best_stream = _pick_best_stream(stream)
    video_meta_inner = media.get("video", {}) or {}

    data: Dict[str, Any] = {
        "note_id": note_id,
        "title": note.get("title"),
        "desc": note.get("desc"),
        "type": note.get("type"),
        "time": note.get("time"),
        "ip_location": note.get("ipLocation"),
        "user": {
            "nickname": user.get("nickname"),
            "user_id": user.get("userId"),
            "avatar": user.get("avatar"),
        },
        "interact": {
            "liked_count": interact.get("likedCount"),
            "liked_count_num": parse_count(interact.get("likedCount")),
            "collected_count": interact.get("collectedCount"),
            "collected_count_num": parse_count(interact.get("collectedCount")),
            "comment_count": interact.get("commentCount"),
            "comment_count_num": parse_count(interact.get("commentCount")),
            "share_count": interact.get("shareCount"),
            "share_count_num": parse_count(interact.get("shareCount")),
        },
        "tags": tags,
        "video": {
            "video_id": media.get("videoId"),
            "duration": video_meta_inner.get("duration"),
            "width": best_stream.get("width"),
            "height": best_stream.get("height"),
            "fps": best_stream.get("fps"),
            "size": best_stream.get("size"),
            "format": best_stream.get("format"),
            "stream_url": best_stream.get("masterUrl"),
            "backup_urls": best_stream.get("backupUrls"),
        },
    }

    if not minimal:
        image_list_raw = note.get("imageList") or []
        data["images"] = [_extract_image_record(img) for img in image_list_raw]
        data["video_meta"] = _extract_video_meta(video)
        data["at_users"] = _extract_at_users(note.get("atUserList") or [])
        data["tags_meta"] = _extract_tags_meta(note.get("tagList") or [])
        data["user_state"] = {
            "liked": interact.get("liked", False),
            "collected": interact.get("collected", False),
            "followed": interact.get("followed", False),
            "relation": interact.get("relation"),
        }
        data["interact"]["user_liked"] = interact.get("liked", False)
        data["interact"]["user_collected"] = interact.get("collected", False)
        data["interact"]["user_followed"] = interact.get("followed", False)
        data["interact"]["user_relation"] = interact.get("relation")
        data["user_xsec_token"] = user.get("xsecToken")
        data["note_xsec_token"] = note.get("xsecToken")
        data["last_update_time"] = note.get("lastUpdateTime")
        data["share_unshare"] = (note.get("shareInfo") or {}).get(
            "unShare", False
        )

    return data


def extract_user_data(
    state: Dict[str, Any], target_user_id: Optional[str] = None
) -> Dict[str, Any]:
    """用户主页：userPageData + 5-tab user.notes 列表。"""
    user_state = state.get("user", {}) or {}
    user_page_data = user_state.get("userPageData", {}) or {}

    basic_info = user_page_data.get("basicInfo", {}) or {}

    # 互动数据（关注/粉丝/点赞）
    interactions_raw = user_page_data.get("interactions", []) or []
    interactions: Dict[str, Any] = {}
    for item in interactions_raw:
        key = item.get("type")
        if key:
            interactions[key] = {
                "name": item.get("name"),
                "count": item.get("count"),
                "count_num": parse_count(item.get("count")),
                "i18n_count": item.get("i18nCount"),
            }

    # 5 个 tab 的笔记列表
    notes_raw = user_state.get("notes", []) or []
    tabs: List[Dict[str, Any]] = []
    for tab_idx, tab_cards in enumerate(notes_raw):
        # tab 元素结构: {id, noteCard, index, exposed, ssrRendered, xsecToken}
        # 实际数据在 noteCard 里
        cards: List[Dict[str, Any]] = []
        for entry in (tab_cards or []):
            if not isinstance(entry, dict):
                continue
            note_card = entry.get("noteCard")
            if not isinstance(note_card, dict):
                continue
            extracted = _extract_note_card(note_card)
            # 保留列表层的元信息
            extracted["xsec_token"] = (
                entry.get("xsecToken") or extracted.get("xsec_token")
            )
            extracted["index"] = entry.get("index")
            extracted["exposed"] = entry.get("exposed", False)
            extracted["ssr_rendered"] = entry.get("ssrRendered", False)
            cards.append(extracted)
        tabs.append(
            {
                "tab_index": tab_idx,
                "card_count": len(cards),
                "cards": cards,
            }
        )

    active_tab = user_state.get("activeTab", {}) or {}
    note_queries = user_state.get("noteQueries", []) or []

    return {
        "user_id": target_user_id or basic_info.get("redId"),
        "red_id": basic_info.get("redId"),
        "basic_info": basic_info,
        "interactions": interactions,
        "tags": user_page_data.get("tags", []),
        "tab_public": user_page_data.get("tabPublic", {}),
        "extra_info": user_page_data.get("extraInfo", {}),
        "result_summary": user_page_data.get("result", {}),
        "active_tab": active_tab,
        "note_queries": note_queries,
        "tabs": tabs,
        "user_state_meta": {
            "logged_in": user_state.get("loggedIn"),
            "activated": user_state.get("activated"),
            "is_fetching_notes": user_state.get("isFetchingNotes"),
            "user_fetching_status": user_state.get("userFetchingStatus"),
            "user_note_fetching_status": user_state.get("userNoteFetchingStatus"),
            "active_sub_tab": user_state.get("activeSubTab"),
            "is_own_board": user_state.get("isOwnBoard"),
            "page_scrolled": user_state.get("pageScrolled"),
        },
    }


def extract_search_data(state: Dict[str, Any]) -> Dict[str, Any]:
    """搜索结果：state.search 全字段捕获。"""
    search_state = state.get("search", {}) or {}

    # 搜索结果 feeds
    feeds_raw = search_state.get("feeds", []) or []
    feeds_cards: List[Dict[str, Any]] = []
    for f in feeds_raw:
        if isinstance(f, dict) and f.get("noteCard"):
            feeds_cards.append(_extract_note_card(f["noteCard"]))
        elif isinstance(f, dict):
            feeds_cards.append(f)

    return {
        "state": search_state.get("state"),
        "search_value": search_state.get("searchValue"),
        "search_context": search_state.get("searchContext", {}),
        "current_search_type": search_state.get("currentSearchType"),
        "suggestions": search_state.get("suggestions", []),
        "tag_search": search_state.get("tagSearch", {}),
        "active_tag_search": search_state.get("activeTagSearch", {}),
        "hint_word": search_state.get("hintWord", {}),
        "query_trending_info": search_state.get("queryTrendingInfo", {}),
        "query_trending_params": search_state.get("queryTrendingParams", {}),
        "query_trending_fetched": search_state.get("queryTrendingFetched"),
        "onebox_info": search_state.get("oneboxInfo", {}),
        "has_more": search_state.get("hasMore"),
        "first_enter_search_page": search_state.get("firstEnterSearchPage"),
        "user_lists": search_state.get("userLists", []),
        "fetch_user_lists_status": search_state.get("fetchUserListsStatus"),
        "is_fetching_user_lists": search_state.get("isFetchingUserLists"),
        "has_more_user": search_state.get("hasMoreUser"),
        "search_cpl_id": search_state.get("searchCplId"),
        "word_request_id": search_state.get("wordRequestId"),
        "history_list": search_state.get("historyList", []),
        "search_page_has_prev_route": search_state.get("searchPageHasPrevRoute"),
        "search_hot_spots": search_state.get("searchHotSpots", {}),
        "hotspot_query_note_step": search_state.get("hotspotQueryNoteStep"),
        "hotspot_query_note_index": search_state.get("hotspotQueryNoteIndex"),
        "feeds_count": len(feeds_cards),
        "feeds_cards": feeds_cards,
    }


# ==================== field_mapping + flat record ====================


def build_field_mapping() -> Dict[str, str]:
    return {
        # V1 原始
        "note_id": "note_id",
        "title": "title",
        "desc": "desc",
        "type": "type",
        "time": "time_ms",
        "ipLocation": "ip_location",
        "user.nickname": "user_nickname",
        "user.userId": "user_id",
        "user.avatar": "user_avatar",
        "interact.likedCount": "liked_count",
        "interact.collectedCount": "collected_count",
        "interact.commentCount": "comment_count",
        "interact.shareCount": "share_count",
        "video.media.videoId": "video_id",
        "video.media.video.duration": "video_duration",
        "video.stream.h264.masterUrl": "video_stream_url",
        # V2 扩展
        "user.xsecToken": "user_xsec_token",
        "note.xsecToken": "note_xsec_token",
        "note.lastUpdateTime": "last_update_time_ms",
        "note.shareInfo.unShare": "share_unshare",
        "interact.liked": "user_liked",
        "interact.collected": "user_collected",
        "interact.followed": "user_followed",
        "interact.relation": "user_relation",
        "imageList[].fileId": "image_file_ids",
        "imageList[].urlDefault": "image_urls_default",
        "imageList[].urlPre": "image_urls_pre",
        "imageList[].width": "image_widths",
        "imageList[].height": "image_heights",
        "imageList[].livePhoto": "image_live_photo",
        "imageList[].infoList[].imageScene": "image_scenes",
        "video.media.video.md5": "video_md5",
        "video.media.video.hdrType": "video_hdr_type",
        "video.media.video.drmType": "video_drm_type",
        "video.media.video.bizName": "video_biz_name",
        "video.media.video.bizId": "video_biz_id",
        "video.media.video.streamTypes": "video_stream_types",
        "video.capa.duration": "video_capa_duration",
        "video.image.firstFrameFileid": "video_first_frame_fileid",
        "video.image.thumbnailFileid": "video_thumbnail_fileid",
    }


def build_flat_record(
    data: Dict[str, Any], mode: str = "v2"
) -> Dict[str, Any]:
    """生成扁平化记录。

    mode:
      - 'v1': 仅 V1 原始字段（~26 字段），向后兼容 V1 脚本消费方
      - 'v2': V1 + V2 扩展（~60 字段），默认
    """
    user = data.get("user", {}) or {}
    interact = data.get("interact", {}) or {}
    video = data.get("video", {}) or {}
    images = data.get("images", []) or []
    video_meta = data.get("video_meta", {}) or {}
    at_users = data.get("at_users", []) or []

    flat: Dict[str, Any] = {
        # V1 原始字段（永远输出）
        "note_id": data.get("note_id"),
        "title": data.get("title"),
        "desc": data.get("desc"),
        "type": data.get("type"),
        "time_ms": data.get("time"),
        "time_iso_utc": to_iso_utc(data.get("time")),
        "ip_location": data.get("ip_location"),
        "user_nickname": user.get("nickname"),
        "user_id": user.get("user_id"),
        "user_avatar": user.get("avatar"),
        "liked_count": interact.get("liked_count"),
        "liked_count_num": interact.get("liked_count_num"),
        "collected_count": interact.get("collected_count"),
        "collected_count_num": interact.get("collected_count_num"),
        "comment_count": interact.get("comment_count"),
        "comment_count_num": interact.get("comment_count_num"),
        "share_count": interact.get("share_count"),
        "share_count_num": interact.get("share_count_num"),
        "video_id": video.get("video_id"),
        "video_duration": video.get("duration"),
        "video_width": video.get("width"),
        "video_height": video.get("height"),
        "video_fps": video.get("fps"),
        "video_size": video.get("size"),
        "video_format": video.get("format"),
        "video_stream_url": video.get("stream_url"),
    }

    if mode == "v1":
        return flat

    # V2 扩展（在 V1 基础上增加）
    flat.update(
        {
            "user_xsec_token": data.get("user_xsec_token"),
            "note_xsec_token": data.get("note_xsec_token"),
            "last_update_time_ms": data.get("last_update_time"),
            "last_update_time_iso_utc": to_iso_utc(
                data.get("last_update_time")
            ),
            "share_unshare": data.get("share_unshare", False),
            "user_liked": interact.get("user_liked", False),
            "user_collected": interact.get("user_collected", False),
            "user_followed": interact.get("user_followed", False),
            "user_relation": interact.get("user_relation"),
            "image_count": len(images),
            "image_urls_default": [
                img.get("url_default")
                for img in images
                if img.get("url_default")
            ],
            "image_urls_pre": [
                img.get("url_pre") for img in images if img.get("url_pre")
            ],
            "image_file_ids": [
                img.get("file_id") for img in images if img.get("file_id")
            ],
            "image_widths": [
                img.get("width") for img in images if img.get("width")
            ],
            "image_heights": [
                img.get("height") for img in images if img.get("height")
            ],
            "image_live_photo": [img.get("live_photo") for img in images],
            "image_scenes": [
                s.get("imageScene")
                for img in images
                for s in (img.get("info_list") or [])
                if s.get("imageScene")
            ],
            "video_md5": video_meta.get("md5"),
            "video_hdr_type": video_meta.get("hdr_type"),
            "video_drm_type": video_meta.get("drm_type"),
            "video_biz_name": video_meta.get("biz_name"),
            "video_biz_id": video_meta.get("biz_id"),
            "video_stream_types": video_meta.get("stream_types"),
            "video_capa_duration": video_meta.get("capa_duration"),
            "video_first_frame_fileid": video_meta.get("first_frame_fileid"),
            "video_thumbnail_fileid": video_meta.get("thumbnail_fileid"),
            "video_available_codecs": video_meta.get("available_codecs", []),
            "video_h264_url": (video_meta.get("codec_urls") or {}).get(
                "h264"
            ),
            "video_h265_url": (video_meta.get("codec_urls") or {}).get(
                "h265"
            ),
            "video_h266_url": (video_meta.get("codec_urls") or {}).get(
                "h266"
            ),
            "video_av1_url": (video_meta.get("codec_urls") or {}).get("av1"),
            "at_user_count": len(at_users),
            "at_user_ids": [
                u.get("user_id") for u in at_users if u.get("user_id")
            ],
            "at_user_nicknames": [
                u.get("nickname") for u in at_users if u.get("nickname")
            ],
        }
    )
    return flat


# ==================== 主流程 ====================


def run(
    raw_input: str,
    timeout: int = 20,
    minimal: bool = False,
    allow_keyword_search: bool = False,
) -> Dict[str, Any]:
    """主入口：分类 + 获取 + 解析 + 提取 + 包装。"""
    input_info = classify_input(
        raw_input, allow_keyword_search=allow_keyword_search
    )
    target_url = input_info["url"] or raw_input

    if input_info["input_type"] == "unknown" or not target_url:
        # 已知的不支持类型 / 缺 URL 的纯文本输入：直接返回，不 fetch
        raise ExtractError(
            input_info.get(
                "note",
                "Input is not a recognizable XHS URL. Pass a note URL, user profile URL, or search URL; or use --keyword-search for plain text.",
            )
        )

    final_url, html, status_code = fetch_url(target_url, timeout)
    if status_code >= 400:
        raise ExtractError(f"HTTP {status_code} for {final_url}")
    state = parse_initial_state(html)
    blocker_hint = detect_blocker_hint(html)

    # 跟随短链后再次判断类型（从 final_url 路径）
    if input_info["input_type"] == "note" and input_info.get("target") is None:
        m = re.search(
            r"/(?:discovery|explore)/item/([0-9a-f]+)", final_url, re.IGNORECASE
        )
        if m:
            input_info["target"] = m.group(1)
        else:
            m2 = re.search(
                r"/(?:user/profile)/([0-9a-f]+)", final_url, re.IGNORECASE
            )
            if m2:
                input_info["input_type"] = "user"
                input_info["target"] = m2.group(1)

    out: Dict[str, Any] = {
        "input_info": {
            **input_info,
            "final_url": final_url,
            "status_code": status_code,
        },
        "html_meta": parse_html_meta(html),
        "initial_state_summary": summarize_initial_state(state),
        "field_mapping": build_field_mapping(),
    }
    if blocker_hint:
        out["blocker_hint"] = blocker_hint

    # 始终保留 state.global（含 appSettings）
    out["state_global"] = _summarize_value(
        state.get("global", {}), max_depth=2
    )
    if "global" in state and isinstance(state["global"], dict):
        out["app_settings"] = state["global"].get("appSettings", {})

    # 按类型路由
    input_type = input_info["input_type"]

    # ===== V4: 不管什么类型，把 INITIAL_STATE 里能拿的关键 state 都暴露 =====
    # state.user（用户页笔记 tab 列表、登录态、userPageData）
    if "user" in state and isinstance(state["user"], dict):
        out["state_user_full"] = state["user"]
        # 用户主页 tab 0 (笔记) 的卡片列表 — 通常 30 张，V4 重点暴露
        user_notes = state["user"].get("notes", [])
        if user_notes and isinstance(user_notes, list) and user_notes:
            tab0 = user_notes[0] if len(user_notes) > 0 else []
            out["state_user_notes_tab0_cards"] = (
                [_extract_note_card(c.get("noteCard", c)) for c in tab0
                 if isinstance(c, dict)]
                if isinstance(tab0, list) else []
            )
            out["state_user_active_tab"] = state["user"].get("activeTab", {})
            out["state_user_note_queries"] = state["user"].get("noteQueries", [])

    # state.feed（推荐流元数据 + 25 keys 结构）
    if "feed" in state:
        out["state_feed_full"] = state["feed"]

    # state.search（搜索页 61 keys + tagSearch 等）
    if "search" in state:
        out["state_search_full"] = state["search"]

    # state.note（note 19 keys，即便 noteDetailMap 空也输出 — 含 serverRequestInfo）
    if "note" in state:
        out["state_note_full"] = state["note"]

    # ===== 原有类型路由 =====
    if input_type == "note":
        note_data = extract_note_data(state, minimal=minimal)
        # 始终输出 flat record，按 minimal 模式区分
        # V4: 当 note_map 空时（fallback），flat 输出空 dict 不报错
        flat_mode = "v1" if minimal else "v2"
        try:
            note_data["flat"] = build_flat_record(note_data, mode=flat_mode)
        except Exception:
            note_data["flat"] = {}
        out["extract"] = {"type": "note", "data": note_data}
        if not minimal:
            # note_entry 容器（comments 容器 + currentTime）
            note_map = state.get("note", {}).get("noteDetailMap", {})
            if note_map:
                _, note_entry = next(iter(note_map.items()))
                if isinstance(note_entry, dict):
                    out["note_entry_container"] = {
                        "comments": note_entry.get("comments", {}),
                        "current_time": note_entry.get("currentTime"),
                    }
            # V4: 暴露更多 INITIAL_STATE 上下文（layout、notification、red 频道等）
            for extra_key in ("layout", "notification", "red", "liveList", "board", "redBadge"):
                if extra_key in state and isinstance(state[extra_key], dict):
                    out[f"state_{extra_key}_full"] = state[extra_key]
    elif input_type == "user":
        user_data = extract_user_data(state, target_user_id=input_info.get("target"))
        out["extract"] = {"type": "user", "data": user_data}
    elif input_type == "search":
        search_data = extract_search_data(state)
        out["extract"] = {"type": "search", "data": search_data}
        # V4: state_search_full 已在统一区块输出，这里不需要再写
    elif input_type == "board":
        out["extract"] = {
            "type": "board",
            "data": {"note": "Board pages are not yet supported in V3."},
        }
    else:
        out["extract"] = {
            "type": "unknown",
            "data": {
                "note": "Could not classify input. Pass a note URL, user profile URL, or keyword."
            },
        }

    return out


def main() -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Extract Xiaohongshu (XHS) metadata from note URLs, user profile URLs, "
            "search URLs, or keywords. V3: full data capture across types."
        )
    )
    parser.add_argument(
        "input",
        help=(
            "XHS share URL, user profile URL, search URL, or a plain keyword / user_id"
        ),
    )
    parser.add_argument("--timeout", type=int, default=20, help="Request timeout (s)")
    parser.add_argument("--pretty", action="store_true", help="Pretty-print JSON output")
    parser.add_argument(
        "--output", help="Write output JSON to a file instead of stdout"
    )
    parser.add_argument(
        "--flat-only",
        action="store_true",
        help="Output only the flattened note record (note input only)",
    )
    parser.add_argument(
        "--minimal-v1",
        action="store_true",
        help="V1 behavior: only the original 11 top-level keys (notes only)",
    )
    parser.add_argument(
        "--minimal",
        action="store_true",
        help="V2 behavior: skip V2 image/video_meta/user_state extensions (notes only)",
    )
    parser.add_argument(
        "--error-json",
        action="store_true",
        help="Emit errors as JSON to stdout (or --output if provided)",
    )
    parser.add_argument(
        "--keyword-search",
        action="store_true",
        help=(
            "Treat plain-text input as a search keyword. "
            "By default plain text is rejected as ambiguous — pass a URL "
            "(note / user profile) instead."
        ),
    )

    args = parser.parse_args()

    final_url = None
    status_code = None
    try:
        result = run(
            args.input,
            timeout=args.timeout,
            minimal=(args.minimal or args.minimal_v1),
            allow_keyword_search=args.keyword_search,
        )
        final_url = result.get("input_info", {}).get("final_url")
        status_code = result.get("input_info", {}).get("status_code")

        # --flat-only 仅对 note 类型有意义
        if args.flat_only:
            extract = result.get("extract", {}) or {}
            if extract.get("type") == "note":
                payload = {
                    "flat": (extract.get("data") or {}).get("flat", {}),
                    "field_mapping": result.get("field_mapping", {}),
                }
            else:
                payload = {
                    "error": "flat-only applies to note input only",
                    "input_info": result.get("input_info", {}),
                }
        else:
            payload = result
    except (ExtractError, requests.RequestException) as exc:
        if args.error_json:
            payload = {
                "error": True,
                "message": str(exc),
                "type": exc.__class__.__name__,
                "input": args.input,
            }
            if final_url:
                payload["final_url"] = final_url
            if status_code is not None:
                payload["status_code"] = status_code
            if isinstance(exc, requests.RequestException) and exc.response is not None:
                if "final_url" not in payload and exc.response.url:
                    payload["final_url"] = exc.response.url
                if "status_code" not in payload:
                    payload["status_code"] = exc.response.status_code
            out = json.dumps(
                payload,
                ensure_ascii=False,
                indent=2 if args.pretty else None,
                separators=None if args.pretty else (",", ":"),
            )
            if args.output:
                with open(args.output, "w", encoding="utf-8") as f:
                    f.write(out + "\n")
            else:
                sys.stdout.write(out + "\n")
            return 2
        sys.stderr.write(f"Error: {exc}\n")
        return 2

    out = json.dumps(
        payload,
        ensure_ascii=False,
        indent=2 if args.pretty else None,
        separators=None if args.pretty else (",", ":"),
    )

    if args.output:
        with open(args.output, "w", encoding="utf-8") as f:
            f.write(out + "\n")
    else:
        sys.stdout.write(out + "\n")

    return 0


if __name__ == "__main__":
    sys.exit(main())
