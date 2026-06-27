"""
fields.py - jq 风格字段选择器

按 dot path 从嵌套 dict/list 中提取字段。
agent 可以用 --fields "title,interactInfo.likedCount,images[].url" 拿精简数据。

Path 语法:
  "title"                          → obj["title"]
  "interactInfo.likedCount"        → obj["interactInfo"]["likedCount"]
  "images[0].url"                  → obj["images"][0]["url"]
  "images[].url"                   → [img["url"] for img in obj["images"]]
  "notes[*].displayTitle"          → [n["displayTitle"] for n in obj["notes"]]
  "notes.*.displayTitle"           → 同上（XPath 风格，等价 [*]）
  ""                               → 整个对象
"""
from typing import Any, List, Tuple


def _tokenize(path: str) -> List[Tuple[str, str]]:
    """把 dot path 解析为 token 列表

    Token 格式:
      ("key", "name")       字典 key
      ("arr", "*")          数组所有元素
      ("idx", "0")          数组索引
    """
    tokens: List[Tuple[str, str]] = []
    pos = 0
    n = len(path)
    while pos < n:
        ch = path[pos]
        if ch == ".":
            pos += 1
            continue
        elif ch == "[":
            end = path.find("]", pos)
            if end == -1:
                raise ValueError(f"unclosed '[' at {pos}: {path!r}")
            content = path[pos + 1:end]
            if content == "" or content == "*":
                tokens.append(("arr", "*"))
            elif content.isdigit():
                tokens.append(("idx", content))
            elif ":" in content:
                tokens.append(("slc", content))
            else:
                raise ValueError(f"invalid [...] at {pos}: {path!r}")
            pos = end + 1
        else:
            # 读 key（直到 . 或 [ 或结尾）
            end = pos
            while end < n and path[end] not in ".[":
                end += 1
            tokens.append(("key", path[pos:end]))
            pos = end
    return tokens


def _resolve(path: str, obj: Any) -> Any:
    """按 path 解析 obj，返回结果（可能是值/列表）

    关键规则：arr + key → 展开 list 并对每个元素取 key，合并到一个 token 步里。
    """
    tokens = _tokenize(path)
    current: Any = obj
    i = 0
    while i < len(tokens):
        kind, val = tokens[i]
        if current is None:
            return None
        if kind == "key":
            if isinstance(current, dict):
                current = current.get(val)
            else:
                return None
        elif kind == "arr":
            if not isinstance(current, list):
                return None
            # arr 之后可能跟 1+ 个 key（嵌套路径），逐层展开 list + 取 key
            while i + 1 < len(tokens) and tokens[i + 1][0] == "key":
                key = tokens[i + 1][1]
                current = [
                    item.get(key) if isinstance(item, dict) else None
                    for item in current
                ]
                i += 1
            # 后面跟 idx/slc: 不动 current（list），交给下个 token 处理
        elif kind == "idx":
            if isinstance(current, list):
                idx = int(val)
                if 0 <= idx < len(current):
                    current = current[idx]
                else:
                    return None
            else:
                return None
        elif kind == "slc":
            if not isinstance(current, list):
                return None
            parts = val.split(":")
            start = int(parts[0]) if parts[0] else 0
            stop = int(parts[1]) if (len(parts) > 1 and parts[1]) else len(current)
            current = current[start:stop]
            # 切片后可能跟 1+ 个 key（嵌套路径），逐层展开 list + 取 key
            while i + 1 < len(tokens) and tokens[i + 1][0] == "key":
                key = tokens[i + 1][1]
                current = [
                    item.get(key) if isinstance(item, dict) else None
                    for item in current
                ]
                i += 1
        i += 1
    return current


def select_fields(obj: Any, fields_spec: str) -> Any:
    """根据 fields 规格从 obj 提取字段

    Args:
        obj: 任意 dict/list
        fields_spec: 逗号分隔的 path 列表
                     空字符串 → 整个 obj
                     "a.b" → {"a.b": obj["a"]["b"]}

    Returns:
        单个 path: 解析后的值
        多个 path: dict {path: resolved_value}
    """
    if not fields_spec or not fields_spec.strip():
        return obj

    paths = [p.strip() for p in fields_spec.split(",") if p.strip()]
    if len(paths) == 1:
        return _resolve(paths[0], obj)
    return {p: _resolve(p, obj) for p in paths}


# 简单自测
if __name__ == "__main__":
    sample = {
        "title": "测试",
        "interactInfo": {"likedCount": "100"},
        "images": [
            {"url": "http://a", "w": 100},
            {"url": "http://b", "w": 200},
        ],
        "notes": [
            {"displayTitle": "n1"},
            {"displayTitle": "n2"},
        ],
    }
    print("title →", select_fields(sample, "title"))
    print("interactInfo.likedCount →", select_fields(sample, "interactInfo.likedCount"))
    print("images[].url →", select_fields(sample, "images[].url"))
    print("images[0].url →", select_fields(sample, "images[0].url"))
    print("notes[*].displayTitle →", select_fields(sample, "notes[*].displayTitle"))
    print("notes.*.displayTitle →", select_fields(sample, "notes.*.displayTitle"))
    print("multi →", select_fields(sample, "title,interactInfo.likedCount,images[].url"))
    print("empty →", select_fields(sample, "") == sample)
