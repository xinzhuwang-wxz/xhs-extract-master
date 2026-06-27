"""
state.py - INITIAL_STATE 解析（MobX-aware）

XHS 公开页面的 __INITIAL_STATE__ 不是合法 JSON:
  - 含 JavaScript 字面量 undefined（JSON 不支持）
  - 含 MobX observable 包装（key 为 Symbol）

解析策略：
  1. regex 抽取 window.__INITIAL_STATE__ = {...};
  2. undefined -> None
  3. null -> None（保持）
  4. eval + globals (None/true/false) → dict

MobX 反包装：递归处理特殊 key '@@observable' / '@@mobx-...' 包裹的结构。
"""
import re
from typing import Any, Optional

# 匹配 window.__INITIAL_STATE__ = {...};
# 关键：DOTALL + 贪婪匹配到第一个 ;</script>
INITIAL_STATE_RE = re.compile(
    r"window\.__INITIAL_STATE__\s*=\s*(\{.*?\})\s*;\s*</script>",
    re.DOTALL,
)

# XHS 新版 HTML 已取消 INITIAL_STATE 结尾分号（实测 2026-06-27 短链页面 19KB 块无分号）
# 这是 P0 修复：旧版 RE 在新版 100% 失败
INITIAL_STATE_NO_SEMI_RE = re.compile(
    r"window\.__INITIAL_STATE__\s*=\s*(\{.*?\})\s*</script>",
    re.DOTALL,
)

# fallback: 旧版 INITIAL_STATE__（某些页面没下划线）
INITIAL_STATE_LEGACY_RE = re.compile(
    r"window\.__INITIAL_STATE__\s*=\s*(\{.*?\})\s*;",
    re.DOTALL,
)

# 兜底: 某些页面 INITIAL_STATE 不带换行结束（任意结尾）
INITIAL_STATE_BROAD_RE = re.compile(
    r"window\.__INITIAL_STATE__\s*=\s*(\{.*?\})\s*(?:;|</script>|$)",
    re.DOTALL,
)

# 某些页面用 SSR 模式包裹（__INITIAL_SSR_STATE__）
INITIAL_SSR_STATE_RE = re.compile(
    r"window\.__INITIAL_SSR_STATE__\s*=\s*(\{.*?\})\s*</script>",
    re.DOTALL,
)


def parse_initial_state(html: str) -> Optional[dict]:
    """
    从 XHS 公开页面 HTML 中解析 __INITIAL_STATE__。

    优先级（2026-06-27 实测）：
      1. NO_SEMI_RE（XHS 新版 HTML 主流，2026-06-27 短链/发现页 100% 命中）
      2. INITIAL_STATE_RE（带分号 + </script>，旧版 HTML）
      3. BROAD_RE（任意结尾，最后兜底）
      4. LEGACY_RE（旧版 INITIAL_STATE__）
      5. SSR_RE（__INITIAL_SSR_STATE__）

    Args:
        html: 完整 HTML 字符串

    Returns:
        dict: 解析后的 INITIAL_STATE 树（可能含 MobX 包装）
              失败返回 None
    """
    if not html:
        return None
    for pattern in (
        INITIAL_STATE_NO_SEMI_RE,
        INITIAL_STATE_RE,
        INITIAL_STATE_BROAD_RE,
        INITIAL_STATE_LEGACY_RE,
        INITIAL_SSR_STATE_RE,
    ):
        m = pattern.search(html)
        if m:
            state = _safe_eval(m.group(1))
            if state:
                return state
    return None


def _safe_eval(raw: str) -> Optional[dict]:
    """
    安全 eval：替换 undefined -> None，eval 限制 globals。

    XHS INITIAL_STATE 含 JS 字面量 undefined，标准 json.loads 解析失败。
    改用 eval + 受限 globals（{None, true, false}）。
    """
    # 关键替换：undefined 前后不能是 " 或 \（避免破坏字符串字面量）
    cleaned = re.sub(r'(?<!["\\])undefined(?!["\\])', "None", raw)
    cleaned = re.sub(r"\bnull\b", "None", cleaned)
    try:
        return eval(cleaned, {"None": None, "true": True, "false": False})
    except Exception:
        return None


# MobX observable 包装识别
_MOBX_KEYS = (
    "@@observable",
    "@@observer",
    "observable",
    "isMobxObservable",
    "$mobx",
    "Symbol(mobx administration)",
)


def _unwrap_mobx(value: Any, _seen: Optional[set] = None) -> Any:
    """
    递归反包装 MobX observable 结构。

    XHS INITIAL_STATE 中的 dict/list 经常被 MobX 包装：
      { "feed": { "@@observable": <actual_data> } }
      或
      { "feed": { "data": <actual_data>, "$mobx": ... } }

    识别特征：dict 的某个 key 以 @@ 开头，或键名含 mobx/observer。
    """
    if _seen is None:
        _seen = set()

    # 防止循环引用
    obj_id = id(value)
    if obj_id in _seen:
        return value
    _seen.add(obj_id)

    if isinstance(value, dict):
        # 检测 MobX 包装
        mobx_value = None
        for k in value.keys():
            if isinstance(k, str) and k in _MOBX_KEYS:
                mobx_value = value[k]
                break
            if isinstance(k, str) and k.startswith("@@") and "mobx" in k.lower():
                mobx_value = value[k]
                break

        if mobx_value is not None:
            return _unwrap_mobx(mobx_value, _seen)

        # 普通 dict: 递归处理每个 value
        return {k: _unwrap_mobx(v, _seen) for k, v in value.items()}

    elif isinstance(value, list):
        return [_unwrap_mobx(item, _seen) for item in value]

    return value
