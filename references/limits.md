# Known Limits + Graceful Fallback

> What this skill cannot do + how to handle each case.

---

## 1. Comment content (`comments.list`)

**Limit**: XHS INITIAL_STATE does NOT include comment content. Only the **count** is exposed via `interactInfo.commentCount`.

```json
{
  "interactInfo": {
    "commentCount": "815",
    "comments": {}            // ← empty (login required)
  }
}
```

**Fallback**: Use xhshow (Path B) to sign a request to `/api/sns/web/v2/comment/page`. This requires an `a1` fingerprint (which can be generated client-side) but is **rate-limited and may trigger captcha**.

```python
from _xhshow_lib.client import Xhshow

client = Xhshow()
xs = client.sign_xs(
    url="/api/sns/web/v2/comment/page",
    method="POST",
    data={"note_id": "xxx", "cursor": ""},
    a1="generated_a1",
)
# Use xs["X-s"], xs["X-t"], xs["X-s-common"] as request headers
```

---

## 2. User interaction counts (desensitized)

**Limit**: XHS desensitizes user interaction counts in INITIAL_STATE to short strings: `"10+"`, `"1万+"`, `"10K+"`, `"100+"`, etc.

```json
{
  "interactions": [
    {"type": "follows", "count": "10+", "i18nCount": "10+"},
    {"type": "fans", "count": "1万+", "i18nCount": "10K+"},
    {"type": "interaction", "count": "1万+", "i18nCount": "10K+"}
  ]
}
```

**Fallback**: No way to get exact counts without login. Accept `"10+"`/`"1万+"` as buckets.

**Workaround regex** (if you need approximate integer):
```python
import re
def parse_count(s: str) -> int | None:
    if "+" in s:
        # "1万+" → 10000, "10K+" → 10000
        m = re.match(r"(\d+)([万千K])?", s)
        if m:
            n, unit = int(m.group(1)), m.group(2)
            if unit in ("万", "w", "W"):
                return n * 10000
            if unit in ("千", "k", "K"):
                return n * 1000
            return n
    return None
```

---

## 3. Search results

**Limit**: Search results are XHR-only, not in INITIAL_STATE. The `/search_result?keyword=...` page renders an empty SSR shell.

**Fallback**: Use xhshow to sign a request to `/api/sns/web/v1/search/notes`. The endpoint allows client-side signing with `a1`, but is rate-limited.

```python
xs = client.sign_xs(
    url="/api/sns/web/v1/search/notes",
    method="POST",
    data={"keyword": "美妆", "page": 1, "page_size": 20, "search_id": "..."},
    a1="generated_a1",
)
```

The `xhs search <keyword>` atom returns whatever's in INITIAL_STATE (mostly empty). For real search results, use xhshow.

---

## 4. Tag pages (`/tag/{name}`)

**Limit**: Most `/tag/{name}` URLs trigger a captcha (no INITIAL_STATE).

**Fallback**: Use the related `topic` page (`/topic/{name}`) which exposes 12 sub-channels. Or scrape individual notes via the home feed and filter by tag name.

```bash
# Bad: triggers captcha
curl https://www.xiaohongshu.com/tag/美妆

# Good: works without captcha
xhs topic 美妆
```

---

## 5. Private / restricted content

**Limit**: No login = no access to:
- Follow-only content
- Private accounts
- "Only me" visibility notes
- Blocked users

**Fallback**: Not possible without a logged-in session. The skill is read-only public data.

---

## 6. Posting / interaction

**Limit**: This skill is read-only. No posting, liking, commenting, following, sharing.

**Fallback**: Use a separate automation framework (e.g., a logged-in session manager) for write actions.

---

## 7. Real-time data

**Limit**: INITIAL_STATE is a server-rendered snapshot at page load. Counters are not updated in real-time.

**Fallback**: For near-real-time, re-fetch the page periodically. Note that this triggers rate-limiting / captcha at high frequency.

---

## 8. Rate limiting / captcha

**Limit**: XHS rate-limits anonymous requests. After ~20-30 requests in a short window, you may see:
- Captcha pages (HTML 200 with captcha content, no INITIAL_STATE)
- HTTP 429
- IP-level block

**Fallback**:
- Add `time.sleep(1-2)` between requests
- Use `xhs_public_scraper.batch_note_details(..., delay=2.0)` for batch
- Rotate User-Agent strings
- Respect the 5 whitewipe URLs (don't try obscure endpoints)

**Atom-level check**: `xhs fetch <url>` will return `status=200` but `xhs parse <html>` will fail with `_error: no_initial_state` if the response is a captcha page.

---

## 9. URL redirect chains

**Limit**: Some XHS URLs redirect. `xhslink.com/o/...` short links redirect to `/explore/{id}` or `/discovery/item/{id}`.

**Fallback**: `XhsHttpClient` follows redirects automatically (`allow_redirects=True`). The returned `final_url` is the resolved URL.

```python
status, final_url, html = client.get("http://xhslink.com/o/xxx")
# final_url might be: https://www.xiaohongshu.com/explore/645786b100000000130067cf?...
```

The `xhs resolve` atom handles this and extracts `note_id` + `xsec_token` from the final URL.

---

## 10. Skill ID compatibility

**Limit**: The previous `xiaohongshu-extract` skill (skill_id 7655954747907653668) is now superseded by `xhs-extract-master`. Both work, but new development should use master.

**Fallback**: Use `xhs-extract-master` for all new code. Old references to `xiaohongshu-extract` will continue to work but are deprecated.

---

## Summary table

| Limit | Workaround | Path |
|-------|-----------|------|
| Comment content | xhshow sign `/comment/page` | B |
| Exact follower count | None — accept `"10+"`/`"1万+"` | A |
| Search results | xhshow sign `/search/notes` | B |
| Tag pages | Use topic page instead | A |
| Private content | Login required (out of scope) | — |
| Posting | Login required (out of scope) | — |
| Real-time | Re-fetch periodically | A |
| Rate limit | Sleep + batch | A/B |
| xhslink redirect | Auto-followed by client | A |
| Old skill_id | Use `xhs-extract-master` | — |

---

*Last updated: 2026-06-27 (v6.0.0)*
