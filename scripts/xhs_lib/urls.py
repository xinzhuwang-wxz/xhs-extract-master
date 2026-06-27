"""
urls.py - XHS URL 构造 + 模式常量

集中管理所有 XHS URL 模板和模式常量，避免散落在各处。
"""
from typing import Dict, Tuple
import re

BASE_URL = "https://www.xiaohongshu.com"

# 首页
EXPLORE_URL = f"{BASE_URL}/explore"

# 笔记详情
NOTE_URL_TEMPLATE = f"{BASE_URL}/explore/{{note_id}}?xsec_token={{xsec_token}}&xsec_source={{xsec_source}}"
DISCOVERY_ITEM_URL_TEMPLATE = (
    f"{BASE_URL}/discovery/item/{{note_id}}?xsec_token={{xsec_token}}&xsec_source={{xsec_source}}"
)

# 用户主页
USER_PROFILE_URL_TEMPLATE = f"{BASE_URL}/user/profile/{{user_id}}"

# 频道
TOPIC_URL_TEMPLATE = f"{BASE_URL}/topic/{{topic_name}}"

# URL 识别 patterns
URL_PATTERNS: Dict[str, Tuple[str, str]] = {
    # (regex, type)
    "explore": (r"xiaohongshu\.com/explore/?$", "explore"),  # 首页（顶层）
    "note": (r"xiaohongshu\.com/explore/([a-f0-9]{24})", "note"),
    "discovery_item": (r"xiaohongshu\.com/discovery/item/([a-f0-9]{24})", "note"),
    "user_profile": (r"xiaohongshu\.com/user/profile/([a-f0-9]{24})", "user"),
    "topic": (r"xiaohongshu\.com/topic/([^/?]+)", "topic"),
    "search_result": (r"xiaohongshu\.com/search_result\?keyword=([^&]+)", "search"),
    "xhslink": (r"xhslink\.com/([^/?]+)", "note"),  # 短链
}

# 5 个白嫖成功 URL 模式（V5 验证）
WHITEWIPE_URL_PATTERNS = [
    EXPLORE_URL,
    f"{BASE_URL}/explore/{{note_id}}?xsec_token=...&xsec_source=pc_feed",
    f"{BASE_URL}/discovery/item/{{note_id}}?xsec_token=...&xsec_source=pc_feed",
    f"{BASE_URL}/user/profile/{{user_id}}",
    f"{BASE_URL}/topic/{{topic_name}}",
]

# 12 个 fallback URL（INITIAL_STATE 仅有 UI config）
FALLBACK_URL_PATTERNS = [
    f"{BASE_URL}/search_result",
    f"{BASE_URL}/keyword",
    f"{BASE_URL}/channel",
    f"{BASE_URL}/live",
    f"{BASE_URL}/trending",
    f"{BASE_URL}/hot",
    f"{BASE_URL}/recommend",
    f"{BASE_URL}/notes",
    f"{BASE_URL}/home",
    f"{BASE_URL}/follow",
    f"{BASE_URL}/msg",
    f"{BASE_URL}/me",
]


def detect_url_type(url: str) -> Tuple[str, str]:
    """检测 URL 类型

    Returns:
        (type, captured_groups_str)
        type: 'note' / 'user' / 'topic' / 'search' / 'explore' / 'unknown'
    """
    for type_name, (pattern, type_) in URL_PATTERNS.items():
        m = re.search(pattern, url)
        if m:
            # 某些 pattern（如 explore）无 capture group
            try:
                captured = m.group(1) if m.lastindex else ""
            except (IndexError, AttributeError):
                captured = ""
            return type_, captured
    return "unknown", ""


def classify_url(url: str) -> str:
    """URL 分类（短链自动展开）

    给定任意 XHS URL（含 xhslink 短链），返回标准化类型。
    自动 follow 短链 302 redirect。

    Returns:
        'note' / 'user' / 'topic' / 'search' / 'explore' / 'unknown'
    """
    # 先看是不是 xhslink
    m = re.search(URL_PATTERNS["xhslink"][0], url)
    if m:
        # 短链：get 一次拿 final_url
        try:
            import requests
            r = requests.head(url, allow_redirects=True, timeout=10)
            url = r.url
        except Exception:
            return "unknown"

    return detect_url_type(url)[0]


def expand_short_url(short_url: str, timeout: int = 10) -> Tuple[str, bool]:
    """展开 xhslink 短链到最终 URL

    Args:
        short_url: 短链 URL
        timeout: 超时秒数

    Returns:
        (final_url, success)
        success=False 表示展开失败
    """
    try:
        import requests
        # 用 GET 拿 status，避免 HEAD 被部分 CDN 拒
        r = requests.get(
            short_url,
            timeout=timeout,
            allow_redirects=True,
            headers={"User-Agent": "Mozilla/5.0"},
        )
        return r.url, r.status_code == 200
    except Exception:
        return short_url, False


def make_note_url(note_id: str, xsec_token: str, source: str = "pc_feed") -> str:
    """构造笔记详情 URL"""
    return NOTE_URL_TEMPLATE.format(
        note_id=note_id, xsec_token=xsec_token, xsec_source=source
    )


def make_user_url(user_id: str) -> str:
    """构造用户主页 URL"""
    return USER_PROFILE_URL_TEMPLATE.format(user_id=user_id)


def make_topic_url(topic_name: str) -> str:
    """构造频道 URL"""
    return TOPIC_URL_TEMPLATE.format(topic_name=topic_name)
