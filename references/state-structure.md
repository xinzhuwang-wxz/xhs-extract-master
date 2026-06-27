# INITIAL_STATE Structure — xhs-extract-master (v6)

> The `window.__INITIAL_STATE__` object that XHS embeds in every public HTML page. The single source of truth for the data behind this skill.

---

## 1. Where it lives in the HTML

```html
<script>
  window.__INITIAL_STATE__ = {
    feed: { ... },
    note: { ... },
    user: { ... },
    global: { ... },
    // ...24-26 top-level keys
  };
</script>
```

The exact position varies, but it's always inside a `<script>` tag and assigned to `window.__INITIAL_STATE__`.

**Regex** (from `xhs_lib/state.py`):
```python
INITIAL_STATE_RE = re.compile(
    r"window\.__INITIAL_STATE__\s*=\s*(\{.*?\})\s*;\s*</script>",
    re.DOTALL,
)
```

---

## 2. Top-level keys (26 typical)

| Key | Present on | Type | Field count |
|-----|-----------|------|-------------|
| `global` | all pages | `{appSettings: {...}}` | 120 |
| `feed` | home | `{feeds: [...], channels: {categories: [...]}}` | 183 |
| `note` | note detail | `{noteDetailMap: {id: {...}}}` | 58 |
| `user` | user profile | `{userPageData: {...}, notes: [[...]]}` | 80+ |
| `home` | topic | `{filters: [...], page, isOver, video: [...]}` | 12 |
| `profile` | topic | `{tab: [...], activeTab, showBottomBar}` | 4 |
| `expFlags` | topic | `{flags: [...], serverFlags: [...], expGroups: [...]}` | 3 |
| `login` | all | `{state, userInfo: {}}` | 5 |
| `layout` | all | `{headerFixed: false, ...}` | 5 |
| `aiAbExp` | home | experiment flags | small |
| `search` | search | mostly empty in SSR | 0 |
| `conversation` | user | empty | 0 |
| `traceSourceStore` | all | tracking | small |
| `AiSugDataForChat` | all | AI suggestion | 0 |
| `activity` | all | empty | 0 |
| `sportSearchOnebox` | all | empty | 0 |
| `worldCup26` | all | empty | 0 |
| `nioStore` | all | empty | 0 |
| `liveList` | all | empty | 0 |
| `liveAbExp` | all | empty | 0 |
| `redAbExp` | all | empty | 0 |
| `chatData` | all | empty | 0 |
| `groupData` | all | empty | 0 |
| `redBadge` | all | empty | 0 |
| `red` | all | empty | 0 |
| `notification` | all | empty | 0 |
| `redMoji` | all | empty | 0 |

**Total reachable fields per page**: ~580

---

## 3. Key structures (deepest)

### `feed.feeds[i]` (home feed card)

```json
{
  "id": "6538dbf70000000025021f30",
  "xsecToken": "CBM_0yCcAHe5uGBp8mkNlwMJ9qPjMjDGyoAJqdVj-AU5A=",
  "trackId": "...",
  "index": 0,
  "modelType": "note",
  "exposed": false,
  "ssrRendered": true,
  "ignore": false,
  "noteCard": {
    "type": "normal" | "video",
    "displayTitle": "是离愁，别是一番滋味在心头",
    "user": {
      "userId": "63c6b0ed00000000260102f6",
      "nickname": "时从今-",
      "avatar": "https://sns-avatar-qc.xhscdn.com/...",
      "xsecToken": "..."
    },
    "cover": {
      "fileId": "1040g2sg31vugt8ds3qe05ou6m3mpi0nm3k8i23o",
      "width": 1080,
      "height": 1440,
      "url": "",
      "urlDefault": "http://sns-webpic-qc.xhscdn.com/.../!nd_dft_.jpg",
      "urlPre": "http://sns-webpic-qc.xhscdn.com/.../!nd_prv_.jpg",
      "infoList": [
        {"imageScene": "WB_PRV", "url": "..."},
        {"imageScene": "WB_DFT", "url": "..."}
      ]
    },
    "interactInfo": {
      "liked": false,
      "likedCount": "804"
    },
    "video": null  // or {media: {stream: {h264: {url: "..."}}}, duration: 30}
  }
}
```

### `note.noteDetailMap[id]` (note detail)

```json
{
  "noteId": "6538dbf70000000025021f30",
  "type": "normal",
  "title": "是离愁，别是一番滋味在心头",
  "desc": "...",
  "time": 1698320400000,
  "lastUpdateTime": 1698320400000,
  "user": {
    "userId": "63c6b0ed00000000260102f6",
    "nickname": "时从今-",
    "avatar": "...",
    "xsecToken": "..."
  },
  "imageList": [
    {
      "fileId": "1040g2sg31vugt8ds3qe05ou6m3mpi0nm3k8i23o",
      "width": 1080,
      "height": 1440,
      "url": "",
      "urlDefault": "http://...",
      "urlPre": "http://...",
      "infoList": [
        {"imageScene": "WB_PRV", "url": "..."},
        {"imageScene": "WB_DFT", "url": "..."}
      ]
    }
    // ...6 images for a 6-image note
  ],
  "tagList": [
    {"id": "...", "name": "情感", "type": "topic"}
    // ...14 tags
  ],
  "atUserList": [],
  "interactInfo": {
    "liked": false,
    "likedCount": "804",
    "commentCount": "23",
    "shareCount": "157",
    "collected": false,
    "collectedCount": "412",
    "followed": false,
    "relation": "none"
  },
  "shareInfo": {"unShare": false},
  "comments": {
    "list": [],
    "cursor": "",
    "hasMore": false,
    "total": 0
  }
}
```

### `user.userPageData` (user profile)

```json
{
  "basicInfo": {
    "nickname": "时从今-",
    "redId": "272203972",
    "gender": 1,
    "ipLocation": "中国",
    "desc": "嘻嘻 发现这里了吗...",
    "images": "https://sns-avatar-qc.xhscdn.com/avatar/...jpg?imageView2/2/w/360/format/webp",
    "imageb": "https://sns-avatar-qc.xhscdn.com/avatar/...jpg?imageView2/2/w/540/format/webp"
  },
  "interactions": [
    {"type": "follows", "name": "关注", "count": "10+", "i18nCount": "10+"},
    {"type": "fans", "name": "粉丝", "count": "1万+", "i18nCount": "10K+"},
    {"type": "interaction", "name": "获赞与收藏", "count": "1万+", "i18nCount": "10K+"}
  ],
  "tags": [
    {"icon": "http://ci.xiaohongshu.com/icons/user/gender-female-v1.png", "tagType": "info"},
    {"name": "中国", "tagType": "location"},
    {"name": "美食博主", "tagType": "profession"}
  ],
  "extraInfo": {"fstatus": "none", "blockType": "DEFAULT"},
  "tabPublic": {
    "collection": true,
    "collectionNote": {"lock": false, "count": 0, "display": true},
    "collectionBoard": {"display": true, "lock": false, "count": 0},
    "collectionFile": {"display": true, "lock": false, "count": 0}
  },
  "result": {"success": true, "code": 0, "message": "成功"}
}
```

Plus `user.notes[0]` = list of up to 32 note cards from tab0.

### `global.appSettings` (20 keys)

```json
{
  "notificationInterval": 30,
  "prefetchTimeout": 3001,
  "prefetchRedisExpires": 259200000,
  "webLabRedisExpires": 864000000,
  "searchFilterGuideConfig": {
    "maxDailyShow": 1, "maxTotalShow": 3, "showInterval": 1,
    "validDays": 15, "autoCloseDelay": 5000
  },
  "ICPInfoList": [...],          // 12 license entries
  "webPlayerConfig": {...},       // 13 video player settings
  "aiSearchConfig": {...},        // 4 AI search settings
  "liveFeatureSwitchConfig": {},  // 3 live settings
  "signConfig": {...},
  "abDeployments": [...],
  "abTestConfig": {...}
  // ...~20 keys total
}
```

---

## 4. Parse strategy (3 challenges)

### Challenge 1: JS literal `undefined`

XHS embeds `undefined` as a JS literal in INITIAL_STATE. JSON parsers reject it.

**Fix**: `re.sub(r'(?<!["\\])undefined(?!["\\])', 'None', raw)`

### Challenge 2: JS literal `null`

XHS uses `null` (JS-native), not `None` (Python). Python `eval` doesn't recognize `null`.

**Fix**: `re.sub(r'\bnull\b', 'None', cleaned)`

### Challenge 3: MobX observable wrappers

Some nested objects are wrapped in observable proxies. JSON output gets ugly.

**Fix**: `_unwrap_mobx(value)` recursively unwraps keys like `@@observable`, `$mobx`, `Symbol(mobx administration)`.

---

## 5. Code: the parser

```python
# xhs_lib/state.py
import re
from typing import Optional

INITIAL_STATE_RE = re.compile(
    r"window\.__INITIAL_STATE__\s*=\s*(\{.*?\})\s*;\s*</script>",
    re.DOTALL,
)

_MOBX_KEYS = ("@@observable", "$mobx", "Symbol(mobx administration)")


def parse_initial_state(html: str) -> Optional[dict]:
    match = INITIAL_STATE_RE.search(html)
    if not match:
        return None
    raw = match.group(1)
    # 1. undefined -> None (careful: don't break string literals)
    cleaned = re.sub(r'(?<!["\\])undefined(?!["\\])', 'None', raw)
    # 2. null -> None (Python eval needs None)
    cleaned = re.sub(r'\bnull\b', 'None', cleaned)
    # 3. eval with restricted globals
    return eval(cleaned, {"None": None, "true": True, "false": False})


def _unwrap_mobx(value):
    if isinstance(value, dict):
        for k in value.keys():
            if isinstance(k, str) and k in _MOBX_KEYS:
                return _unwrap_mobx(value[k])
        return {k: _unwrap_mobx(v) for k, v in value.items()}
    elif isinstance(value, list):
        return [_unwrap_mobx(item) for item in value]
    return value
```

**Why this works**: `eval` is restricted to no builtins. `None`/`true`/`false` are whitelisted explicitly. The regex preprocessing handles `undefined`/`null` literals.

**Security note**: The INPUT is trusted (XHS HTML). If you start evaluating untrusted HTML, use `ast.literal_eval` after more aggressive cleaning.

---

*Last updated: 2026-06-27 (v6.0.0)*
