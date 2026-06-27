"""
tikhub_client - TikHub API 薄封装

按 skill 最佳实践：纯 stdlib + requests，不依赖 pip SDK（SDK 也是开源 HTTP 封装）。

设计原则:
  - 所有方法返回 (success: bool, data: any) 元组
  - 失败不抛异常，调用方按 success 判断
  - 网络/JSON/非200 都被翻译成 (False, {"error": ...})
  - 完整 raw body 在 data["raw"] 里（调试用）

支持的小红书端点 (v6.1.0):
  图文:    get_image_note_detail(note_id)
  视频:    get_video_note_detail(note_id)
  用户:    get_user_info(user_id)
  一级评论: get_note_comments(note_id, cursor="")
  子评论:   get_sub_comments(note_id, comment_id, cursor="")
  话题笔记: get_topic_feed(page_id, sort="trend", ...)
  搜索笔记: search_notes(keyword, page=1, sort_type="general", ...)
  分享链接: get_note_id_and_xsec_token(share_text)
  余额:    get_user_balance()    # 调试/启动时自检
"""
import requests
from .api_keys import get_api_key

# 大陆用 .dev 避免 GFW；.io 也可以但被限速
BASE_URL_DEFAULT = "https://api.tikhub.dev"
TIMEOUT = 15
TIMEOUT_COMMENTS = 30  # 评论接口较慢，单独给 30s


# ========== 内部 ==========

def _check_available() -> tuple[bool, str | None]:
    """检查 TikHub 是否可用（key 存在性）"""
    key = get_api_key("tikhub")
    if not key:
        return False, "TIKHUB_API_KEY not set"
    return True, key


def _call(path: str, params: dict | None = None, timeout: int = TIMEOUT) -> tuple[bool, dict]:
    """统一 TikHub GET 调用

    Returns:
        (success, data)
        - success=True:  data = body["data"]        业务数据
        - success=False: data = {"error": str, "code": int, "raw": body}
    """
    ok, key = _check_available()
    if not ok:
        return False, {"error": key}

    url = f"{BASE_URL_DEFAULT}{path}"
    headers = {"Authorization": f"Bearer {key}"}

    try:
        r = requests.get(url, headers=headers, params=params or {}, timeout=timeout)
        r.raise_for_status()
        body = r.json()
    except requests.RequestException as e:
        return False, {"error": f"network: {e}"}
    except ValueError as e:
        return False, {"error": f"json parse: {e}"}

    if body.get("code") != 200:
        return False, {
            "error": body.get("message_zh") or body.get("message") or "code != 200",
            "code": body.get("code"),
            "raw": body,
        }

    return True, body.get("data")


def _parse_note_block(data: dict) -> dict | None:
    """从 TikHub app_v2 返回里提取主 note block

    结构: data.data[0].note_list[0]  (data 是 list)
    """
    try:
        return data["data"][0]["note_list"][0]
    except (KeyError, IndexError, TypeError):
        return None


# ========== 小红书 App V2 接口（推荐最稳） ==========

def get_image_note_detail(note_id: str) -> tuple[bool, dict]:
    """图文笔记详情

    返回 data 结构:
        {
            "success": true,
            "data": [{"note_list": [{...full note...}], "comment_list": []}],
            ...
        }

    关键字段（在 note_list[0]）:
        comments_count, liked_count, collected_count, share_count, view_count
    """
    return _call(
        "/api/v1/xiaohongshu/app_v2/get_image_note_detail",
        {"note_id": note_id},
    )


def get_video_note_detail(note_id: str) -> tuple[bool, dict]:
    """视频笔记详情（含视频流地址）"""
    return _call(
        "/api/v1/xiaohongshu/app_v2/get_video_note_detail",
        {"note_id": note_id},
    )


def get_user_info(user_id: str) -> tuple[bool, dict]:
    """用户信息（昵称、粉丝、关注、笔记数、ip 属地等）

    返回 data 结构:
        {"basic_info": {nickname, red_id, fans, follows, ...}, "interactions": [...]}
    """
    return _call(
        "/api/v1/xiaohongshu/app_v2/get_user_info",
        {"user_id": user_id},
    )


def get_topic_feed(
    page_id: str,
    sort: str = "trend",
    cursor_score: str | None = None,
    last_note_id: str | None = None,
    last_note_ct: str | None = None,
    session_id: str | None = None,
    first_load_time: str | None = None,
) -> tuple[bool, dict]:
    """话题页笔记列表

    Args:
        page_id: 话题页面 ID (24位 hex，从 note 数据里 topics[].id 拿)
        sort: "trend" 最热 (default) / "time" 最新
        cursor_score/last_note_id/last_note_ct: 翻页游标
        session_id/first_load_time: 翻页会话
    """
    params = {"page_id": page_id, "sort": sort}
    for k, v in {
        "cursor_score": cursor_score,
        "last_note_id": last_note_id,
        "last_note_ct": last_note_ct,
        "session_id": session_id,
        "first_load_time": first_load_time,
    }.items():
        if v is not None:
            params[k] = v
    return _call("/api/v1/xiaohongshu/app_v2/get_topic_feed", params)


def search_notes(
    keyword: str,
    page: int = 1,
    sort_type: str = "general",
    note_type: str = "不限",
    time_filter: str = "不限",
    search_id: str | None = None,
    search_session_id: str | None = None,
) -> tuple[bool, dict]:
    """搜索笔记 (App V2，零登录即可用)

    Args:
        keyword: 搜索关键词（必填）
        page: 页码（从 1 开始）
        sort_type: 排序方式
            - "general" 综合（默认）
            - "time_descending" 最新
            - "popularity_descending" 最多点赞
            - "comment_descending" 最多评论
            - "collect_descending" 最多收藏
        note_type: "不限" / "视频笔记" / "普通笔记" / "直播笔记"
        time_filter: "不限" / "一天内" / "一周内" / "半年内"
        search_id / search_session_id: 翻页时从首次响应取

    返回 data 结构:
        {
            "code": 0,
            "data": {
                "items": [{"note": {...full note...}}, ...],
                "ai_mode_enable": ..., "cur_cut_number": ..., ...
            },
            "search_id": "...",
            "search_session_id": "...",
            "page": 1,
            "next_page": 2,
        }
    """
    params = {
        "keyword": keyword,
        "page": page,
        "sort_type": sort_type,
        "note_type": note_type,
        "time_filter": time_filter,
    }
    if search_id:
        params["search_id"] = search_id
    if search_session_id:
        params["search_session_id"] = search_session_id
    return _call("/api/v1/xiaohongshu/app_v2/search_notes", params)


# ========== 小红书 Web V2 接口（评论） ==========
def get_note_comments(note_id: str, cursor: str = "") -> tuple[bool, dict]:
    """笔记一级评论列表

    返回 data 结构:
        {
            "all_sort_strategies", "comment_count", "comment_count_l1",
            "comments": [...], "current_sort_strategy",
            "cursor", "has_more", "page_context", "user_id"
        }
    """
    return _call(
        "/api/v1/xiaohongshu/web_v2/fetch_note_comments",
        {"note_id": note_id, "cursor": cursor},
        timeout=TIMEOUT_COMMENTS,
    )


def get_sub_comments(
    note_id: str, comment_id: str, cursor: str = ""
) -> tuple[bool, dict]:
    """子评论列表（某条一级评论下的回复）"""
    return _call(
        "/api/v1/xiaohongshu/web_v2/fetch_sub_comments",
        {"note_id": note_id, "comment_id": comment_id, "cursor": cursor},
    )


# ========== 工具接口 ==========

def get_note_id_and_xsec_token(share_text: str) -> tuple[bool, dict]:
    """从分享链接抽取 (note_id, xsec_token)

    输入: xhslink 短链 / discovery URL / app share 链接
    输出: {"note_id": "...", "xsec_token": "..."}
    """
    return _call(
        "/api/v1/xiaohongshu/web/get_note_id_and_xsec_token",
        {"share_text": share_text},
    )


def get_user_balance() -> tuple[bool, dict]:
    """查 key 余额 + 邮箱验证状态（启动时自检用）

    该端点 data 字段为 null，实际信息在 api_key_data / user_data 顶层。
    所以直接拿原始 body 出去。
    """
    ok, key = _check_available()
    if not ok:
        return False, {"error": key}
    url = f"{BASE_URL_DEFAULT}/api/v1/tikhub/user/get_user_info"
    try:
        r = requests.get(url, headers={"Authorization": f"Bearer {key}"}, timeout=TIMEOUT)
        r.raise_for_status()
        body = r.json()
    except Exception as e:
        return False, {"error": str(e)}
    if body.get("code") != 200:
        return False, body
    return True, {
        "email": (body.get("user_data") or {}).get("email"),
        "balance_usd": (body.get("user_data") or {}).get("balance"),
        "is_active": (body.get("user_data") or {}).get("is_active"),
        "email_verified": (body.get("user_data") or {}).get("email_verified"),
        "expires_at": (body.get("api_key_data") or {}).get("expires_at"),
        "scopes_count": len((body.get("api_key_data") or {}).get("api_key_scopes") or []),
    }


# ========== 高层封装（给 atom 用的） ==========

def enrich_note(note_id: str, note: dict | None = None) -> dict:
    """一次性拉真实互动数据 + 1 页评论

    Args:
        note_id: 24位 hex
        note: 已有的 v6.0.0 note dict（用来判断是 video 还是 image，节省一次试错调用）

    Returns:
        {
            "available": bool,
            "source": "app_v2/get_image_note_detail" | ...,
            "real_engagement": {"liked_count": int, "comments_count": int, ...} | None,
            "comments": [top-level dicts] | None,    # 一级评论（前 20 条）
            "raw_note": dict | None,                  # 完整 note 块（agent 自行用 --fields 钻取）
            "error": str | None,
        }
    """
    out = {
        "available": bool(get_api_key("tikhub")),
        "source": None,
        "real_engagement": None,
        "comments": None,
        "raw_note": None,
        "error": None,
    }
    if not out["available"]:
        return out

    # 1) 主笔记详情
    is_video = False
    if isinstance(note, dict):
        is_video = note.get("type") == "video" or bool(
            (note.get("video") or {}).get("media")
        )
    if is_video:
        ok, data = get_video_note_detail(note_id)
        out["source"] = "app_v2/get_video_note_detail"
    else:
        ok, data = get_image_note_detail(note_id)
        out["source"] = "app_v2/get_image_note_detail"

    if not ok:
        out["error"] = data.get("error", "unknown")
        return out

    block = _parse_note_block(data)
    if not block:
        out["error"] = "parse: note block not found in TikHub response"
        return out

    out["raw_note"] = block
    out["real_engagement"] = {
        "liked_count": block.get("liked_count"),
        "collected_count": block.get("collected_count"),
        "comments_count": block.get("comments_count"),
        "share_count": block.get("share_count", 0),
        "view_count": block.get("view_count", 0),
    }

    # 2) 一级评论（前 20 条）
    ok2, cdata = get_note_comments(note_id)
    if ok2 and isinstance(cdata, dict):
        # 实际字段名是 "comments"，不是 "comment_list"
        comments = cdata.get("comments") or []
        out["comments"] = comments[:20]
        # 真实评论总数（与 get_image_note_detail 的 comments_count 一致）
        out["comments_total"] = cdata.get("comment_count") or cdata.get("comment_count_l1")
    elif not ok2:
        out["error"] = (out["error"] or "") + f" | comments: {cdata.get('error', '?')}"

    return out


def enrich_user(user_id: str) -> dict:
    """拉用户真实粉丝/关注/笔记数 等

    Returns:
        {
            "available": bool,
            "raw": dict | None,
            "fans": int | None,           # 粉丝数
            "follows": int | None,        # 关注数
            "liked": int | None,          # 获赞数
            "collected": int | None,      # 收藏数
            "notes_count": int | None,    # 笔记数 (ndiscovery)
            "red_id": str | None,
            "nickname": str | None,
            "ip_location": str | None,
            "desc": str | None,
            "level_name": str | None,
            "error": str | None,
        }
    """
    out = {
        "available": bool(get_api_key("tikhub")),
        "raw": None,
        "fans": None,
        "follows": None,
        "liked": None,
        "collected": None,
        "notes_count": None,
        "red_id": None,
        "nickname": None,
        "ip_location": None,
        "desc": None,
        "level_name": None,
        "error": None,
    }
    if not out["available"]:
        return out

    ok, data = get_user_info(user_id)
    if not ok:
        out["error"] = data.get("error", "unknown")
        return out

    out["raw"] = data
    # 实际结构: data["data"] 是用户对象
    # 字段名: fans / follows / liked / collected / ndiscovery / red_id / nickname / ip_location / desc
    u = data.get("data", {}) or {}
    out["fans"] = u.get("fans")
    out["follows"] = u.get("follows")
    out["liked"] = u.get("liked")
    out["collected"] = u.get("collected")
    out["notes_count"] = u.get("ndiscovery")
    out["red_id"] = u.get("red_id")
    out["nickname"] = u.get("nickname")
    out["ip_location"] = u.get("ip_location")
    out["desc"] = u.get("desc")
    out["level_name"] = (u.get("level") or {}).get("level_name")
    return out


def enrich_topic(
    page_id: str,
    sort: str = "trend",
    cursor_score: str | None = None,
    last_note_id: str | None = None,
    last_note_ct: str | None = None,
) -> dict:
    """话题页笔记列表（一次性拿 1 页 + 翻页 token）

    解决 v6.0.0 topic.py 拿不到 0 条真实笔记的问题（无登录 SSR 数据不全）。

    Args:
        page_id: 话题 ID（24位 hex，从 note tagList[].id 里拿 type=topic 的）
        sort: "trend" 最热 (default) / "time" 最新 / "popularity_descending" 最多点赞
        cursor_score/last_note_id/last_note_ct: 翻页游标（首次响应取）

    Returns:
        {
            "available": bool,
            "page_id": str,
            "sort": str,
            "items": [
                {
                    "note_id": str,
                    "title": str,
                    "type": "normal"/"video",
                    "liked_count": int | None,
                    "comments_count": int | None,
                    "collected_count": int | None,
                    "shared_count": int | None,
                    "user": {"user_id", "nickname", "red_id"},
                    "cover_url": str | None,
                    "image_count": int,
                },
                ...
            ],
            "has_more": bool,
            "cursor": dict,  # 翻页用游标
            "raw": dict | None,
            "error": str | None,
        }
    """
    out = {
        "available": bool(get_api_key("tikhub")),
        "page_id": page_id,
        "sort": sort,
        "items": [],
        "has_more": False,
        "cursor": {},
        "raw": None,
        "error": None,
    }
    if not out["available"]:
        return out

    ok, data = get_topic_feed(
        page_id=page_id,
        sort=sort,
        cursor_score=cursor_score,
        last_note_id=last_note_id,
        last_note_ct=last_note_ct,
    )
    if not ok:
        out["error"] = data.get("error", "unknown")
        return out

    out["raw"] = data
    # data["data"] 才是业务数据（_call 已解一层）
    inner = data.get("data") or {}
    items_raw = inner.get("items") or []
    out["has_more"] = bool(inner.get("has_more", False))
    out["cursor"] = {
        k: inner.get(k)
        for k in ("cursor_score", "last_note_id", "last_note_ct",
                  "session_id", "first_load_time")
        if inner.get(k) is not None
    }

    cleaned = []
    for it in items_raw:
        n = (it or {}).get("note") or {}
        u = n.get("user") or {}
        imgs = n.get("images_list") or []
        cover = None
        if imgs:
            cover = imgs[0].get("url_size_large") or imgs[0].get("url")
        cleaned.append({
            "note_id": n.get("id"),
            "title": n.get("title", ""),
            "type": n.get("type", "normal"),
            "liked_count": n.get("liked_count"),
            "comments_count": n.get("comments_count"),
            "collected_count": n.get("collected_count"),
            "shared_count": n.get("shared_count"),
            "user": {
                "user_id": u.get("userid"),
                "nickname": u.get("nickname"),
                "red_id": u.get("red_id"),
                "avatar": u.get("images"),
            },
            "cover_url": cover,
            "image_count": len(imgs),
        })
    out["items"] = cleaned
    return out


def enrich_search(
    keyword: str,
    page: int = 1,
    sort_type: str = "general",
    note_type: str = "不限",
    time_filter: str = "不限",
) -> dict:
    """搜索笔记（一次性拿 1 页 + 翻页 token）

    解决 v6.0.0 search.py feeds=[] 的问题（无登录时 SSR 拿不到搜索结果）。

    Returns:
        {
            "available": bool,
            "keyword": str,
            "page": int,
            "next_page": int | None,
            "search_id": str | None,        # 翻页用
            "search_session_id": str | None, # 翻页用
            "items": [
                {
                    "note_id": str,
                    "title": str,
                    "type": "normal"/"video",
                    "liked_count": int | None,
                    "comments_count": int | None,
                    "collected_count": int | None,
                    "shared_count": int | None,
                    "user": {"user_id", "nickname", "red_id", "avatar"},
                    "cover_url": str | None,
                    "image_count": int,
                },
                ...
            ],
            "raw": dict | None,            # 完整 data（agent 自行用 --fields 钻取）
            "error": str | None,
        }
    """
    out = {
        "available": bool(get_api_key("tikhub")),
        "keyword": keyword,
        "page": page,
        "next_page": None,
        "search_id": None,
        "search_session_id": None,
        "items": [],
        "raw": None,
        "error": None,
    }
    if not out["available"]:
        return out

    ok, data = search_notes(
        keyword=keyword,
        page=page,
        sort_type=sort_type,
        note_type=note_type,
        time_filter=time_filter,
    )
    if not ok:
        out["error"] = data.get("error", "unknown")
        return out

    out["raw"] = data
    out["page"] = data.get("page", page)
    out["next_page"] = data.get("next_page")
    out["search_id"] = data.get("search_id")
    out["search_session_id"] = data.get("search_session_id")

    # _call 已经解了第一层 body["data"]，所以这里 data["data"] 就是业务数据
    inner = data.get("data") or {}
    items_raw = inner.get("items") or []
    cleaned = []
    for it in items_raw:
        n = (it or {}).get("note") or {}
        u = n.get("user") or {}
        imgs = n.get("images_list") or []
        # 拿 cover url（第一个图）
        cover = None
        if imgs:
            cover = imgs[0].get("url_size_large") or imgs[0].get("url")
        cleaned.append({
            "note_id": n.get("id"),
            "title": n.get("title", ""),
            "type": n.get("type", "normal"),
            "liked_count": n.get("liked_count"),
            "comments_count": n.get("comments_count"),
            "collected_count": n.get("collected_count"),
            "shared_count": n.get("shared_count"),
            "user": {
                "user_id": u.get("userid"),
                "nickname": u.get("nickname"),
                "red_id": u.get("red_id"),
                "avatar": u.get("images"),
            },
            "cover_url": cover,
            "image_count": len(imgs),
        })
    out["items"] = cleaned
    return out
