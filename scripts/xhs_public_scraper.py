#!/usr/bin/env python3
"""
XHS Public Scraper - 纯 INITIAL_STATE 白嫖工具
================================================
无登录、无 API 签名、无 X-s。
直接抓公开页面 HTML，解析 window.__INITIAL_STATE__。

核心白嫖路径（来自 RSSHub + 实测）：
  - /explore                       → 首页 25-28 个 feed item（含 noteId + xsecToken）
  - /explore/{noteId}?xsec_token=  → 单个笔记详情（带完整数据 + 评论）
  - /discovery/item/{noteId}?xsec_token= → 同上
  - /user/profile/{userId}         → 用户主页（5 tab × 32 卡）
  - /search_result?keyword=        → 搜索结果（INITIAL_STATE 里有，但 feeds 通常空）
  - /tag/{tag}                     → 标签页（可能 captcha）
  - /topic/{topic}                 → 话题页

未登录状态能拿到的字段：
  ✓ 笔记: title / desc / type / time / imageList / video stream / tagList
  ✓ 笔记: likedCount / collectedCount / commentCount / shareCount（真实数字）
  ✓ 笔记: comments（评论列表，含 user.nickname + content）
  ✓ 用户: nickname / redId / desc / 5 tab × 32 笔记卡片
  ✗ 用户: fans / notes 数（脱敏为 null）
  ✗ 笔记: noteId / xsecToken 在 user 主页脱敏（但在 explore 首页不脱敏）
"""
import json
import re
import sys
import time
import os
import argparse
from typing import Any
import requests

DEFAULT_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
}

INITIAL_STATE_RE = re.compile(
    r'window\.__INITIAL_STATE__\s*=\s*(\{.*?\})\s*;?\s*</script>',
    re.DOTALL,
)


def parse_initial_state(html: str) -> dict | None:
    """从 XHS 页面 HTML 提取并解析 window.__INITIAL_STATE__"""
    match = INITIAL_STATE_RE.search(html)
    if not match:
        return None
    raw = match.group(1)
    # XHS INITIAL_STATE 含 undefined 字面量，JSON 不允许。
    # 用 eval 前替换 undefined / null + 注册为 None
    cleaned = re.sub(r'(?<!["\\])undefined(?!["\\])', 'None', raw)
    cleaned = re.sub(r'\bnull\b', 'None', cleaned)
    try:
        return eval(
            cleaned,
            {"None": None, "true": True, "false": False},
        )
    except Exception:
        return None


def _unwrap_mobx(value: Any) -> Any:
    """Mobx-like 包装（{_value: ..., _context: ...}）解包为真实值"""
    if isinstance(value, dict):
        # 常见包装：只包含 _value 键
        if set(value.keys()) <= {"_value", "_context", "_proxy"} and "_value" in value:
            return value["_value"]
    return value


class XhsPublicScraper:
    """XHS 公开页面 INITIAL_STATE 白嫖工具"""

    BASE = "https://www.xiaohongshu.com"

    def __init__(self, timeout: int = 15, user_agent: str | None = None):
        self.session = requests.Session()
        self.session.headers.update(DEFAULT_HEADERS)
        if user_agent:
            self.session.headers["User-Agent"] = user_agent
        self.timeout = timeout

    def _get(self, url: str) -> tuple[int, str, str]:
        """GET 页面，返回 (status, final_url, html)"""
        resp = self.session.get(url, timeout=self.timeout, allow_redirects=True)
        return resp.status_code, resp.url, resp.text

    def _fetch_state(self, url: str) -> dict | None:
        """GET + 解析 INITIAL_STATE"""
        status, final, html = self._get(url)
        if status != 200:
            return {"_error": f"http {status}", "_final_url": final, "_html_size": len(html)}
        state = parse_initial_state(html)
        if not state:
            return {"_error": "no_initial_state", "_final_url": final, "_html_size": len(html)}
        return state

    # ==================== 首页 ====================
    def get_explore_feeds(self, source: str = "pc_feed") -> list[dict]:
        """抓首页 /explore 的 25-28 个 feed item

        每个 item 含:
          - id (noteId)
          - xsecToken (top-level)
          - noteCard.displayTitle / type / user / interactInfo / cover
        """
        url = f"{self.BASE}/explore"
        state = self._fetch_state(url)
        if not state or "_error" in state:
            return []
        feeds = _unwrap_mobx(state.get("feed", {}).get("feeds", []))
        if not isinstance(feeds, list):
            return []
        return feeds

    def get_explore_categories(self) -> list[dict]:
        """抓首页 INITIAL_STATE 里的 11 个频道分类元数据

        返回 [{"id": "homefeed.fashion_v3", "name": "穿搭"}, ...]
        不需要登录。完全白嫖。
        """
        url = f"{self.BASE}/explore"
        state = self._fetch_state(url)
        if not state or "_error" in state:
            return []
        channels = _unwrap_mobx(state.get("feed", {}).get("channels", {}))
        if not isinstance(channels, dict):
            return []
        cats = channels.get("categories", [])
        return cats if isinstance(cats, list) else []

    def get_app_settings(self) -> dict:
        """抓首页 INITIAL_STATE 里的 global.appSettings 配置

        包含 ICPInfoList / webPlayerConfig / aiSearchConfig / signConfig 等
        """
        url = f"{self.BASE}/explore"
        state = self._fetch_state(url)
        if not state or "_error" in state:
            return {}
        return state.get("global", {}).get("appSettings", {}) or {}

    # ==================== 笔记详情 ====================
    def get_note_detail(
        self, note_id: str, xsec_token: str | None = None, source: str = "app_share"
    ) -> dict | None:
        """抓单条笔记详情（需要 xsec_token，否则 404）

        返回 INITIAL_STATE 里 note.noteDetailMap[note_id].note 的内容

        Args:
            note_id: 24 位 hex 笔记 ID
            xsec_token: 短链 token（必填）
            source: xsec_source，默认 app_share
                    - app_share: 短链 / 微信 / app 分享的 token
                    - pc_feed: 首页 feed 的 token
                    - 自动探测：根据 token 长度 / 来源自动选（不推荐）

        P0 修复（2026-06-27）：原默认 pc_feed 错误——短链 token 必须配 app_share，
        否则 XHS 302 到 /404。改成默认 app_share 兼容所有来源。
        """
        if not xsec_token:
            return {"_error": "xsec_token_required"}
        url = f"{self.BASE}/explore/{note_id}?xsec_token={xsec_token}&xsec_source={source}"
        state = self._fetch_state(url)
        if not state or "_error" in state:
            return None
        note_data = state.get("note", {})
        ndm = _unwrap_mobx(note_data.get("noteDetailMap", {}))
        if not isinstance(ndm, dict) or note_id not in ndm:
            return {"_error": "note_not_in_detail_map", "_final_url": state.get("_final_url")}
        item = ndm[note_id]
        if isinstance(item, dict):
            return item.get("note", item)
        return None

    # ==================== 用户主页 ====================
    def get_note_with_comments(
        self, note_id: str, xsec_token: str | None = None, source: str = "app_share"
    ) -> dict | None:
        """抓单条笔记详情 + 评论列表 + 作者

        返回 {"note": {...}, "comments": [...], "author": {...}, "comments_has_more": bool}
        评论需要登录态才能拿到真实列表，INITIAL_STATE 默认评论为空 list
        """
        state = self._fetch_state(f"{self.BASE}/explore/{note_id}?xsec_token={xsec_token}&xsec_source={source}")
        if not state or "_error" in state:
            return None
        ndm = _unwrap_mobx(state.get("note", {}).get("noteDetailMap", {}))
        if not isinstance(ndm, dict) or note_id not in ndm:
            return {"_error": "note_not_in_detail_map"}
        item = ndm[note_id]
        note = item.get("note", item) if isinstance(item, dict) else {}
        comments_data = item.get("comments", {}) if isinstance(item, dict) else {}
        cl = comments_data.get("list", []) if isinstance(comments_data, dict) else []
        author = note.get("user", {}) if isinstance(note, dict) else {}
        return {
            "note": note,
            "comments": cl if isinstance(cl, list) else [],
            "comments_has_more": comments_data.get("hasMore", False) if isinstance(comments_data, dict) else False,
            "comments_cursor": comments_data.get("cursor", "") if isinstance(comments_data, dict) else "",
            "author": author,
        }

    def get_user_profile(self, user_id: str) -> dict:
        """抓用户主页 /user/profile/{user_id}

        返回 userPageData（含 basicInfo + interactions + tags）+ notes（5 tab × 32 卡）+ collect
        """
        url = f"{self.BASE}/user/profile/{user_id}"
        state = self._fetch_state(url)
        if not state or "_error" in state:
            return state or {}
        user = state.get("user", {})
        return {
            "userPageData": _unwrap_mobx(user.get("userPageData", {})),
            "notes": _unwrap_mobx(user.get("notes", [])),
            "collect": _unwrap_mobx(user.get("collect", [])),
            "activeTab": user.get("activeTab"),
            "isFetchingNotes": user.get("isFetchingNotes"),
        }

    def flatten_user_profile(self, profile: dict) -> dict:
        """把 userPageData 压平到顶层，方便直接读"""
        if not isinstance(profile, dict):
            return {}
        upd = profile.get("userPageData", {}) or {}
        if not isinstance(upd, dict):
            upd = {}
        bi = upd.get("basicInfo", {}) or {}
        interactions = upd.get("interactions", []) or []
        tags = upd.get("tags", []) or []
        return {
            "user_id": bi.get("userId", "") or bi.get("id", ""),
            "nickname": bi.get("nickname", ""),
            "red_id": bi.get("redId", ""),
            "desc": bi.get("desc", ""),
            "gender": bi.get("gender"),
            "imageb": bi.get("imageb", ""),
            "fans_count": next((i.get("count") for i in interactions if isinstance(i, dict) and i.get("type") == "fans"), None),
            "follows_count": next((i.get("count") for i in interactions if isinstance(i, dict) and i.get("type") == "follows"), None),
            "interaction_count": next((i.get("count") for i in interactions if isinstance(i, dict) and i.get("type") == "interaction"), None),
            "tags": [t.get("name") for t in tags if isinstance(t, dict) and t.get("name")],
            "notes_tab_count": sum(len(tab) for tab in profile.get("notes", []) if isinstance(tab, list)),
            "collect_tab_count": sum(len(tab) for tab in profile.get("collect", []) if isinstance(tab, list)),
        }

    # ==================== 搜索结果 ====================
    def get_search_results(self, keyword: str, page: int = 1) -> list[dict]:
        """抓搜索结果 /search_result/?keyword=xxx

        注: INITIAL_STATE 里 search.feeds 通常是 []（XHR 加载），需要登录态才能拿
        未登录兜底：直接返 INITIAL_STATE 里能拿到的所有非空数据
        """
        import urllib.parse
        kw_enc = urllib.parse.quote(keyword)
        url = f"{self.BASE}/search_result?keyword={kw_enc}&source=web_explore_feed&page={page}"
        state = self._fetch_state(url)
        if not state or "_error" in state:
            return []
        search = state.get("search", {})
        feeds = _unwrap_mobx(search.get("feeds", []))
        suggestions = _unwrap_mobx(search.get("suggestions", []))
        return {
            "feeds": feeds if isinstance(feeds, list) else [],
            "suggestions": suggestions if isinstance(suggestions, list) else [],
            "query": _unwrap_mobx(search.get("query", "")),
        }

    # ==================== 标签/话题页 ====================
    def get_tag_notes(self, tag: str) -> dict:
        """抓标签页 /tag/{tag}（可能触发 captcha）"""
        import urllib.parse
        tag_enc = urllib.parse.quote(tag)
        url = f"{self.BASE}/tag/{tag_enc}"
        state = self._fetch_state(url)
        if not state or "_error" in state:
            return state or {}
        return state.get("noteData", state)

    def get_topic_notes(self, topic: str) -> dict:
        """抓话题页 /topic/{topic}"""
        import urllib.parse
        topic_enc = urllib.parse.quote(topic)
        url = f"{self.BASE}/topic/{topic_enc}"
        state = self._fetch_state(url)
        if not state or "_error" in state:
            return state or {}
        return state

    # ==================== 批量工具 ====================
    def batch_note_details(
        self, note_ids: list[str], xsec_tokens: list[str | None] | None = None,
        delay: float = 0.3,
    ) -> list[dict]:
        """批量抓笔记详情

        Args:
            note_ids: 笔记 ID 列表
            xsec_tokens: 对应的 xsec_token 列表（可与 note_ids 不等长，None 跳过）
            delay: 每次请求间隔（秒）

        Returns:
            笔记详情列表
        """
        results = []
        for i, nid in enumerate(note_ids):
            xt = xsec_tokens[i] if xsec_tokens and i < len(xsec_tokens) else None
            r = self.get_note_detail(nid, xt)
            results.append({"note_id": nid, "xsec_token": xt, "data": r})
            if delay > 0 and i < len(note_ids) - 1:
                time.sleep(delay)
        return results

    def flatten_note(self, note: dict) -> dict:
        """把 INITIAL_STATE 里的复杂 note 压平成扁平记录（保存/导出友好）"""
        if not isinstance(note, dict):
            return {}
        user = note.get("user", {}) or {}
        interact = note.get("interactInfo", {}) or {}
        cover = note.get("cover", {}) or {}
        cover_url = ""
        if cover.get("infoList"):
            for info in cover["infoList"]:
                if info.get("imageScene") == "WB_DFT":
                    cover_url = info.get("url", "")
                    break
            if not cover_url:
                cover_url = cover["infoList"][-1].get("url", "")
        # video
        video = note.get("video", {}) or {}
        video_url = ""
        if isinstance(video, dict):
            media = video.get("media", {}) or {}
            stream = media.get("stream", {}) or {}
            h264 = stream.get("h264", []) or []
            if h264:
                # 选最高码率
                video_url = max(h264, key=lambda x: x.get("avgBitrate", 0) or 0).get("masterUrl", "")
        # images
        image_list = note.get("imageList", []) or []
        images = []
        for img in image_list:
            if isinstance(img, dict):
                for info in img.get("infoList", []):
                    if info.get("imageScene") == "WB_DFT":
                        images.append(info.get("url", ""))
                        break
        # tags
        tag_list = note.get("tagList", []) or []
        tags = [t.get("name", "") for t in tag_list if isinstance(t, dict)]
        # time
        ts = note.get("time")
        time_str = ""
        if ts:
            try:
                from datetime import datetime, timezone
                time_str = datetime.fromtimestamp(ts / 1000, tz=timezone.utc).isoformat()
            except Exception:
                time_str = str(ts)
        return {
            "note_id": note.get("noteId", ""),
            "type": note.get("type", ""),
            "title": note.get("title", ""),
            "desc": note.get("desc", ""),
            "time": time_str,
            "time_ts": ts,
            "user_nickname": user.get("nickname", ""),
            "user_id": user.get("userId", ""),
            "user_red_id": user.get("redId", ""),
            "liked_count": interact.get("likedCount", ""),
            "collected_count": interact.get("collectedCount", ""),
            "comment_count": interact.get("commentCount", ""),
            "share_count": interact.get("shareCount", ""),
            "cover_url": cover_url,
            "video_url": video_url,
            "images": images,
            "tags": tags,
        }


# ==================== CLI ====================
def main():
    parser = argparse.ArgumentParser(
        description="XHS 公开页面 INITIAL_STATE 白嫖工具（无需登录）"
    )
    sub = parser.add_subparsers(dest="cmd")

    # explore
    p_exp = sub.add_parser("explore", help="抓首页 /explore feeds")
    p_exp.add_argument("--limit", type=int, default=5, help="前 N 条详情（0=只列 feeds）")
    p_exp.add_argument("--flat", action="store_true", help="扁平化输出")
    p_exp.add_argument("--output", help="输出文件")

    # categories
    p_cat = sub.add_parser("categories", help="抓首页 11 个频道分类元数据")
    p_cat.add_argument("--output", help="输出文件")

    # settings
    p_set = sub.add_parser("settings", help="抓首页 appSettings 配置（ICP/aiSearchConfig/webPlayerConfig）")
    p_set.add_argument("--output", help="输出文件")

    # note
    p_note = sub.add_parser("note", help="抓笔记详情")
    p_note.add_argument("note_id", nargs="?", help="24 位 hex 笔记 ID（短链可省略）")
    p_note.add_argument("xsec_token", nargs="?", help="xsec_token（短链可省略）")
    p_note.add_argument(
        "--url",
        help="xhslink 短链（自动解析 noteId + xsec_token + source）",
    )
    p_note.add_argument(
        "--source",
        default="app_share",
        help="xsec_source (default: app_share, 短链 token 配 app_share)",
    )
    p_note.add_argument("--flat", action="store_true")
    p_note.add_argument("--output")

    # user
    p_user = sub.add_parser("user", help="抓用户主页")
    p_user.add_argument("user_id")
    p_user.add_argument("--output")

    # search
    p_se = sub.add_parser("search", help="抓搜索结果")
    p_se.add_argument("keyword")
    p_se.add_argument("--output")

    # topic
    p_t = sub.add_parser("topic", help="抓话题页")
    p_t.add_argument("topic")
    p_t.add_argument("--output")

    args = parser.parse_args()
    if not args.cmd:
        parser.print_help()
        sys.exit(1)

    scraper = XhsPublicScraper()

    if args.cmd == "explore":
        feeds = scraper.get_explore_feeds()
        print(f"[*] /explore: got {len(feeds)} feeds")
        # 先对 feed 做 MobX unwrap（feed.feeds 拿回来可能有 observable 包装）
        feeds_clean = [_unwrap_mobx(f) for f in feeds if isinstance(f, dict)]
        out = feeds_clean
        if args.limit > 0:
            if args.flat:
                # --flat 模式：直接从 feed.noteCard 提取，不调详情（避免触发反爬）
                out = []
                for i, f in enumerate(feeds_clean[: args.limit]):
                    nc = f.get("noteCard", {}) or {}
                    # 构造一个 note-like dict 给 flatten_note
                    note_like = {
                        "noteId": f.get("id", ""),
                        "type": nc.get("type", ""),
                        "title": nc.get("displayTitle", ""),
                        "desc": "",
                        "time": None,
                        "user": nc.get("user", {}) or {},
                        "interactInfo": nc.get("interactInfo", {}) or {},
                        "cover": nc.get("cover", {}) or {},
                        "video": nc.get("video", {}) or {},
                        "imageList": [],
                        "tagList": [],
                    }
                    out.append({"feed_index": i, **scraper.flatten_note(note_like)})
            else:
                # 默认模式：调详情
                ids = [f.get("id") for f in feeds_clean[: args.limit]]
                tokens = [f.get("xsecToken") for f in feeds_clean[: args.limit]]
                print(f"[*] 抓前 {args.limit} 条详情...")
                details = scraper.batch_note_details(ids, tokens)
                out = details
        result = {"feeds_count": len(feeds_clean), "data": out}

    elif args.cmd == "note":
        # 支持三种调用方式:
        # 1. xhs note <noteId> <xsec_token>        (传统)
        # 2. xhs note --url <xhslink短链>           (新增，自动解析)
        # 3. xhs note --url <discovery_url>         (新增，自动解析)
        note_id = args.note_id
        xsec_token = args.xsec_token
        source = args.source

        if args.url:
            # 短链 / 详情 URL 自动展开
            from urllib.parse import urlparse, parse_qs
            status, final_url, _ = scraper._get(args.url)
            if status != 200:
                print(f"[!] 短链展开失败: HTTP {status}", file=sys.stderr)
                sys.exit(1)
            parsed = urlparse(final_url)
            qs = parse_qs(parsed.query)
            # 从 path 提取 noteId: 24位 hex
            # 支持 /discovery/item/{id} 和 /explore/{id}
            m = re.search(r"/(?:discovery/item|explore)/([a-f0-9]{24})", parsed.path)
            if m:
                note_id = m.group(1)
            # xsec_token 从 query 拿
            if "xsec_token" in qs:
                xsec_token = qs["xsec_token"][0]
            if "xsec_source" in qs:
                source = qs["xsec_source"][0]
            if not note_id or not xsec_token:
                print(f"[!] 短链解析失败: noteId={note_id}, xsec_token={'有' if xsec_token else '无'}", file=sys.stderr)
                print(f"    final_url: {final_url[:200]}", file=sys.stderr)
                sys.exit(1)
            print(f"[*] 短链解析: noteId={note_id} | source={source}")

        if not note_id or not xsec_token:
            print(
                "[!] 需要 note_id + xsec_token（或传 --url 短链自动解析）",
                file=sys.stderr,
            )
            sys.exit(1)
        detail = scraper.get_note_detail(note_id, xsec_token, source)
        if args.flat and isinstance(detail, dict):
            result = scraper.flatten_note(detail)
        else:
            result = detail

    elif args.cmd == "categories":
        cats = scraper.get_explore_categories()
        print(f"[*] 频道分类: {len(cats)} 个")
        for c in cats:
            print(f"  - {c.get('id')}  {c.get('name')}")
        result = cats

    elif args.cmd == "settings":
        settings = scraper.get_app_settings()
        print(f"[*] appSettings: {len(settings)} keys")
        for k, v in settings.items():
            sample = v if not isinstance(v, (list, dict)) else f"{type(v).__name__}({len(v)})"
            print(f"  - {k}: {sample}")
        result = settings

    elif args.cmd == "user":
        result = scraper.get_user_profile(args.user_id)
        # 摘要
        upd = result.get("userPageData", {}) or {}
        bi = upd.get("basicInfo", {}) or {}
        print(f"[*] 用户: {bi.get('nickname', 'N/A')} (redId: {bi.get('redId', 'N/A')})")
        notes = result.get("notes", [])
        if isinstance(notes, list):
            for i, tab in enumerate(notes[:5]):
                if isinstance(tab, list):
                    print(f"    tab{i}: {len(tab)} cards")
        collect = result.get("collect", [])
        if isinstance(collect, list):
            for i, tab in enumerate(collect[:5]):
                if isinstance(tab, list):
                    print(f"    collect tab{i}: {len(tab)} cards")

    elif args.cmd == "search":
        result = scraper.get_search_results(args.keyword)
        if isinstance(result, dict):
            print(f"[*] feeds: {len(result.get('feeds', []))}, suggestions: {len(result.get('suggestions', []))}")

    elif args.cmd == "topic":
        result = scraper.get_topic_notes(args.topic)
        print(f"[*] topic {args.topic} keys: {list(result.keys())[:10] if isinstance(result, dict) else type(result).__name__}")

    # 输出
    text = json.dumps(result, ensure_ascii=False, indent=2, default=str)
    if args.output:
        with open(args.output, "w", encoding="utf-8") as f:
            f.write(text)
        print(f"[*] saved to {args.output}")
    else:
        print(text)


if __name__ == "__main__":
    main()
