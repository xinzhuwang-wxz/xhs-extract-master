"""
xhs_lib - 核心库 for XHS extraction

按 skill 最佳实践拆出可复用模块：
  - state.py: INITIAL_STATE 解析（XHS MobX-aware）
  - http.py: HTTP 客户端
  - urls.py: URL 构造 + 模式常量
  - types.py: 数据类型
  - api_keys.py: 第三方 API key 检测（v6.1.0+）
  - tikhub_client.py: TikHub API 薄封装（v6.1.0+）
  - redfox_client.py: 红狐数据 API 薄封装（v6.1.0+）

零外部依赖：纯 stdlib + requests。Agent 无关。

v6.1.0 新增 progressive enhancement：
  - 检测到 TIKHUB_API_KEY → 自动用 TikHub 补全评论/真实互动数
  - 检测到 REDFOX_API_KEY → 自动用红狐补全账号/作品详情
  - 没 key → 完全跑 v6.0.0 流程，结果一模一样
"""
from .state import parse_initial_state, INITIAL_STATE_RE, _unwrap_mobx
from .http import XhsHttpClient
from .urls import (
    BASE_URL,
    EXPLORE_URL,
    NOTE_URL_TEMPLATE,
    USER_PROFILE_URL_TEMPLATE,
    TOPIC_URL_TEMPLATE,
    DISCOVERY_ITEM_URL_TEMPLATE,
    URL_PATTERNS,
    WHITEWIPE_URL_PATTERNS,
    detect_url_type,
    classify_url,
    expand_short_url,
)
from .types import (
    NoteDict,
    UserProfileDict,
    FlatNoteDict,
    FlatUserDict,
    AppSettingsDict,
)
# v6.1.0 第三方 API
from .api_keys import (
    get_api_key,
    detect_api_keys,
    is_available,
    api_status_message,
    config_path_hint,
    SUPPORTED_APIS,
)
from . import tikhub_client
from . import redfox_client

__all__ = [
    # 解析/客户端
    "parse_initial_state",
    "INITIAL_STATE_RE",
    "_unwrap_mobx",
    "XhsHttpClient",
    "BASE_URL",
    "EXPLORE_URL",
    "NOTE_URL_TEMPLATE",
    "USER_PROFILE_URL_TEMPLATE",
    "TOPIC_URL_TEMPLATE",
    "DISCOVERY_ITEM_URL_TEMPLATE",
    "URL_PATTERNS",
    "WHITEWIPE_URL_PATTERNS",
    "detect_url_type",
    "classify_url",
    "expand_short_url",
    "NoteDict",
    "UserProfileDict",
    "FlatNoteDict",
    "FlatUserDict",
    "AppSettingsDict",
    # v6.1.0 第三方 API
    "get_api_key",
    "detect_api_keys",
    "is_available",
    "api_status_message",
    "config_path_hint",
    "SUPPORTED_APIS",
    "tikhub_client",
    "redfox_client",
]

__version__ = "6.1.0"
