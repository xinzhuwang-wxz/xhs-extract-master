"""
api_keys - 第三方 API key 检测

按 skill 最佳实践：第三方 API 永远是可选能力，不是依赖。
- env var > 配置文件 > 都没有 → 跳过增强
- 配错/调用失败 → 静默降级，不影响主流程

支持 2 个第三方 API（v6.1.0）：
  - TIKHUB_API_KEY  → TikHub  (多平台聚合, 小红书最稳)
  - REDFOX_API_KEY  → 红狐数据 (新媒体数据, 国内直连)

文件位置: ~/.config/xhs/keys.json
文件格式: {"tikhub": "tk_xxx", "redfox": "ak_xxx"}

使用:
    from xhs_lib.api_keys import get_api_key, detect_api_keys, api_status_message

    key = get_api_key("tikhub")            # str | None
    keys = detect_api_keys()               # {"tikhub": ..., "redfox": ...}
    print(api_status_message())            # "api: [tikhub] ✓ [redfox] ✗"
"""
import json
import os
from pathlib import Path

CONFIG_PATH = Path.home() / ".config" / "xhs" / "keys.json"

# 支持的 API 服务名
SUPPORTED_APIS = ("tikhub", "redfox")


def _load_config_file() -> dict:
    """从 ~/.config/xhs/keys.json 读 key，容错"""
    if not CONFIG_PATH.exists():
        return {}
    try:
        return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def get_api_key(name: str) -> str | None:
    """取某个 API 的 key

    优先级: env var > 配置文件

    Args:
        name: "tikhub" 或 "redfox"

    Returns:
        key 字符串 or None
    """
    if name not in SUPPORTED_APIS:
        raise ValueError(f"unknown API: {name}, supported: {SUPPORTED_APIS}")
    env_name = f"{name.upper()}_API_KEY"
    return os.environ.get(env_name) or _load_config_file().get(name)


def detect_api_keys() -> dict[str, str | None]:
    """一次性扫所有 API key"""
    return {name: get_api_key(name) for name in SUPPORTED_APIS}


def is_available(name: str) -> bool:
    """简写：某 API 是否可用"""
    return bool(get_api_key(name))


def api_status_message(detected: dict | None = None) -> str:
    """生成 1 行人类可读状态摘要

    Examples:
        "api: [tikhub] ✗ [redfox] ✗"
        "api: [tikhub] ✓ [redfox] ✓"
    """
    if detected is None:
        detected = detect_api_keys()
    parts = []
    for name in SUPPORTED_APIS:
        parts.append(f"[{name}] {'✓' if detected.get(name) else '✗'}")
    return "api: " + " ".join(parts)


def config_path_hint() -> str:
    """返回配置文件路径提示（给用户看的）"""
    return str(CONFIG_PATH)
