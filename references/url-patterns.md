# URL Patterns — xhs-extract-master (v6)

> How XHS URLs are recognized, classified, and expanded.

---

## URL categories (5 whitewipe patterns)

| Pattern | Type | Example |
|---------|------|---------|
| `https://www.xiaohongshu.com/explore` | Home (feeds + categories + appSettings) | `/explore` |
| `https://www.xiaohongshu.com/explore/{noteId}?xsec_token=...` | Note detail | `/explore/6538dbf70000000025021f30?xsec_token=CBM_...` |
| `https://www.xiaohongshu.com/discovery/item/{noteId}?xsec_token=...` | Note detail (alt URL) | `/discovery/item/6538dbf70000000025021f30?xsec_token=CBM_...` |
| `https://www.xiaohongshu.com/user/profile/{userId}` | User profile | `/user/profile/63c6b0ed00000000260102f6` |
| `https://www.xiaohongshu.com/topic/{topicName}` | Topic page | `/topic/美妆` |

---

## Short-link expansion

XHS short links come in multiple flavors. `resolve` atom auto-expands all of them.

| Short-link pattern | Resolves to |
|-------------------|-------------|
| `http://xhslink.com/o/{6-char}` | `/explore/{noteId}` or `/discovery/item/{noteId}` (app_share) |
| `http://xhslink.com/a/{6-char}` | Same as above |
| `https://www.xiaohongshu.com/discovery/item/{noteId}?...` | Already expanded |

**Mechanism**: HTTP GET follows the 302/301 redirect; the resolved URL is in `final_url` and the note_id / xsec_token is extracted via regex.

**Output**:
```json
{
  "input": "http://xhslink.com/o/7wUSqwhCGvG",
  "type": "note",
  "note_id": "6538dbf70000000025021f30",
  "final_url": "https://www.xiaohongshu.com/discovery/item/6538dbf70000000025021f30?xsec_source=app_share&xsec_token=CBM_0yCcAHe5uGBp8mkNlwMJ9qPjMjDGyoAJqdVj-AU5A=",
  "source": "app_share",
  "xsec_token": "CBM_0yCcAHe5uGBp8mkNlwMJ9qPjMjDGyoAJqdVj-AU5A=",
  "classification": "discovery_item"
}
```

**Note**: `xsec_token` is the "sharing key" that the original sharer generated. It's part of the URL and is required for some `note` API calls (depends on `xsec_source`).

---

## ID format

XHS uses 24-char hex IDs for both notes and users.

| Type | Format | Example |
|------|--------|---------|
| `note_id` | 24-char hex | `6538dbf70000000025021f30` |
| `user_id` | 24-char hex | `63c6b0ed00000000260102f6` |

**Validation regex** (from `xhs_lib/urls.py`):
```python
NOTE_ID_RE = re.compile(r'^[0-9a-f]{24}$')
USER_ID_RE = re.compile(r'^[0-9a-f]{24}$')
```

**Note**: A 24-char hex string can be ambiguous (could be note OR user). Use context (URL path) to disambiguate. `resolve` does this automatically.

---

## xsec_source values

The `xsec_source` query param is the original sharing source. Different sources have different rate-limit / access policies.

| `xsec_source` | Meaning | Where it appears |
|---------------|---------|------------------|
| `app_share` | Shared from XHS app | Mobile app share (most common) |
| `pc_feed` | From PC web feed | Web `/explore` page |
| `pc_search` | From PC web search | Web search results |
| `user_post` | From user profile | Click on user post |

**Default**: `app_share` is used when the source is unknown (most lenient).

---

## Tag pages vs topic pages

| URL | Works without login? | Notes |
|-----|----------------------|-------|
| `https://www.xiaohongshu.com/topic/{name}` | ✅ | 12 sub-channels exposed |
| `https://www.xiaohongshu.com/tag/{name}` | ❌ (captcha) | Most `/tag/` URLs trigger captcha |

**Recommendation**: Use `/topic/` for any tag-like URL.

---

## Search URLs

| URL | Works without login? | Notes |
|-----|----------------------|-------|
| `https://www.xiaohongshu.com/search_result?keyword={kw}` | ❌ (empty SSR) | Search is XHR-only; INITIAL_STATE has minimal data |

**Recommendation**: Use `xhs search` (returns limited data) or sign search API with xhshow (full data, rate-limited).

---

## classify_url() — internal classifier

`xhs_lib/urls.py: classify_url(url)` returns the URL category.

| Category | Returns |
|----------|---------|
| `explore_home` | `/explore` (home) |
| `explore_note` | `/explore/{noteId}` |
| `discovery_item` | `/discovery/item/{noteId}` |
| `user_profile` | `/user/profile/{userId}` |
| `topic` | `/topic/{name}` |
| `search_result` | `/search_result?...` |
| `xhslink` | `xhslink.com/...` |
| `unknown` | None of the above |

Used internally by `resolve` and the `note` / `user` atoms to decide which INITIAL_STATE key to read.

---

## detect_url_type() — 5-tier detection

`xhs_lib/urls.py: detect_url_type(input_str)` is a 5-priority regex chain that handles:

1. Full XHS URL (any of the 5 patterns)
2. `xhslink.com/...` short link
3. Bare 24-char hex → ambiguous (note or user)
4. Topic name (Chinese / English)
5. Plain text → unknown

Returns `(url_type, target_id)`.

---

*Last updated: 2026-06-27 (v6.0.0)*
