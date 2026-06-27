---
name: xhs-extract-master
description: Extract structured data from Xiaohongshu (XHS / 小红书 / RedNote) public pages. Works with any XHS URL — xhslink short links, /explore/, /discovery/item/, /user/profile/, /topic/, search pages, and bare 24-char note/user IDs. Pulls note metadata (title/desc/tags/engagement counts), full image set (urlDefault/urlPre/infoList), video URL, user profile (redId/desc/fans/tags), home feed, topic sub-channels, appSettings. No login required; pure SSR scraper by default. v6.1.0+ adds **progressive enhancement**: if `TIKHUB_API_KEY` (env var or `~/.config/xhs/keys.json`) is set, atoms automatically call TikHub to fill in real comment content, real-time engagement numbers, full user profile stats, real search results, and topic feeds. Without keys, behaves 100% identical to v6.0.0. Default mode returns raw JSON; use --fields for jq-style dot-path selection (e.g. "title,interactInfo.likedCount,images[].url"). Use --download explicitly when you need local media files. Invoke when a user shares a xhslink / xiaohongshu.com URL and asks for content, engagement, images, or video, or when the task is "extract" / "pull" / "parse" / "analyze" / "summarize" / "screenshot script" / "storyboard" XHS data.
---

# xhs-extract-master

> XHS data extraction for agents. Atomic, composable, no login, no API, no third-party.

---

## What this skill is

A **library of independent atomic capabilities** for pulling structured data from public Xiaohongshu (小红书 / XHS / RedNote) pages. Each atom is a self-contained script that does one thing and emits JSON. Mix and match them; no auto-downloads, no auto-side-effects.

This skill does **not** pre-decide workflows — that is the calling agent's job. Use atoms like building blocks: pull a short link → resolve it → fetch HTML → parse state → extract fields → optionally download media → feed results into whatever analysis the agent is doing.

---

## When to invoke me

Trigger this skill when **any** of these is true:

- The user shares an `xhslink.com` / `xiaohongshu.com` URL (note / explore / discovery / user / topic / search).
- The user pastes a 24-char hex string that looks like a note_id or user_id.
- The user asks to "fetch / pull / parse / extract / analyze / summarize" any XHS content.
- The user wants images / videos / engagement stats / author info from XHS.
- A downstream task needs XHS data as input (storyboard generation, persona analysis, content review, reposting, archival).

**Do NOT invoke me** for: posting / liking / commenting (read-only), private accounts, comment content (counts only), real-time data, or anything requiring a logged-in session.

---

## Capability map (3 tiers)

```
┌─────────────────────────────────────────────────────────────┐
│ Tier 1 — Primitives (combine freely)                        │
│   resolve   Short-link expand + URL classify                │
│   fetch     HTTP GET → save HTML to disk                    │
│   parse     HTML → extract __INITIAL_STATE__ → JSON         │
│   media     Download image / video / audio (any URL)        │
├─────────────────────────────────────────────────────────────┤
│ Tier 2 — Domain atoms (built on Tier 1)                     │
│   note      One note: title / desc / images / video / tags  │
│   user      User profile + 32 notes from tab0               │
│   feed      Home page feed cards                            │
│   search    Search results (limited)                        │
│   topic     Topic page (12 sub-channels)                    │
├─────────────────────────────────────────────────────────────┤
│ Tier 3 — Convenience (composition shortcuts)               │
│   state     resolve + fetch + parse → state JSON            │
│   extract   Full INITIAL_STATE dump (5 whitewipe URLs)      │
│   categories  Channel categories from /explore              │
│   settings    appSettings from /explore                     │
├─────────────────────────────────────────────────────────────┤
│ Legacy (v5 compat — kept for back-compat)                   │
│   explore   alias for feed                                  │
│   zhagan    exhaustive INITIAL_STATE dumper (V4 demo)       │
│   sign      xhshow signing info                             │
│   version   print version info                              │
└─────────────────────────────────────────────────────────────┘
```

---

## Quick start (TL;DR)

```bash
# From any XHS URL → note data
xhs note --url "http://xhslink.com/o/7wUSqwhCGvG"

# Filter to specific fields (jq-style dot paths)
xhs note --url <url> --fields "title,interactInfo.likedCount,images[].url" --raw-fields

# Download media explicitly (NOT default)
xhs note --url <url> --download --output-dir /tmp/xhs_media

# Just resolve a short link (no fetch)
xhs resolve "http://xhslink.com/o/7wUSqwhCGvG"

# User profile (no media)
xhs user --url "https://www.xiaohongshu.com/user/profile/63c6b0ed00000000260102f6"

# Home feed
xhs feed --limit 10
```

**Important defaults**:
- **No auto-download.** Media is exposed as URLs in the output. Pass `--download` to save to disk.
- **No field filtering by default.** Full INITIAL_STATE tree is returned. Use `--fields "a.b,c[].d"` to pick.
- **HTML + state cached in `/tmp/xhs_html/` and `/tmp/xhs_state/`.** Reusable across atoms in the same session.

---

## Atomic CLI cheatsheet

### Tier 1 — primitives

| Atom | Usage | Returns |
|------|-------|---------|
| `resolve` | `xhs resolve <url>` | `{type, note_id\|user_id, final_url, source, classification}` |
| `fetch` | `xhs fetch <url> --output-dir /tmp/xhs_html` | `{status, html_path, final_url, size, elapsed_ms}` |
| `parse` | `xhs parse <html_path>` or `xhs parse --url <url>` | `{state_path, top_keys, has_note/user/feed, raw}` |
| `media` | `xhs media <url\|file_id> --output-dir /tmp/xhs_media` | `{status, local_path, size, type}` |

### Tier 2 — domain

| Atom | Usage | Returns |
|------|-------|---------|
| `note` | `xhs note <id> [xsec_token]` or `xhs note --url <url>` | Note dict (13 top-level fields, 58 leaves) |
| `user` | `xhs user <id>` or `xhs user --url <url>` | User profile + 32 notes from tab0 |
| `feed` | `xhs feed --limit 25` | Home feed cards |
| `search` | `xhs search <keyword>` | Limited search results |
| `topic` | `xhs topic <name>` | Topic page (12 sub-channels) |

### Common flags

| Flag | Effect | Applies to |
|------|--------|------------|
| `--url <url>` | Accept full XHS URL (auto-resolve short links + fetch) | note, user, parse |
| `--fields "a.b,c[].d"` | jq-style dot path; return only matching fields | note, user, feed, search, topic |
| `--raw-fields` | Disable automatic MobX unwrap / normalization | note, user, feed, search, topic |
| `--download` | Save media files locally (otherwise URL-only) | note, user |
| `--output-dir <path>` | Where to save media (default `/tmp/xhs_media/`) | note, user, media |
| `--state <path>` | Reuse pre-parsed INITIAL_STATE JSON (skip re-fetch) | note, user |
| `--output <path>` | Save result JSON to file (otherwise stdout) | all |

See `references/atom-cheatsheet.md` for full per-atom reference.

---

## Optional API Enhancement (v6.1.0+)

By default this skill is a **pure SSR scraper** — no API calls, no third-party dependencies. But if you provide API keys, the 4 domain atoms (`note` / `user` / `search` / `topic`) automatically enrich their output via third-party APIs. **This is optional, non-breaking, and free-tier friendly** (TikHub charges ~$0.0036/call).

### Key detection priority

1. **Env var** (highest priority): `TIKHUB_API_KEY=tk_xxx` or `REDFOX_API_KEY=ak_xxx`
2. **Config file**: `~/.config/xhs/keys.json` (format: `{"tikhub": "tk_xxx", "redfox": "ak_xxx"}`)
3. **None** → atom runs as pure scraper, output is identical to v6.0.0 (only adds `enrichment: {tikhub: null, redfox: null}` placeholder).

### What gets enriched

| Atom | Without key (v6.0.0) | With TikHub key (v6.1.0+) | With 红狐 key (v6.1.0+) |
|------|----------------------|---------------------------|--------------------------|
| `note` | `comments_count` as string; no comment content | Real `comments_count` (int) + 15 top-level comments with content + user IP + `like_count` + full raw note block | Real engagement (liked/collected/comments/shared/read) + title/desc via `queryWorkDetail` |
| `user` | `fans` / `follows` / `liked` shown as "10+", "1万+" buckets | Real `fans=13229` / `follows=41` / `liked=21971` / `notes=536` / `IP=Guangdong` / `red_id=scj2020111` | Real `fans` / `likes` / `total_works` / `follows` / `collectes` / `ip_location` / `gender` via `queryAccountDetail` (auto-maps redId→accountId) |
| `search` | `feeds=[]` (XHR-only on XHS, SSR empty) | 20 real results/page from TikHub App V2 search; full pagination via `next_page` | Real search results via `searchArticle` (keyword→list, with engagement) |
| `topic` | Topic page sub-channels only (no notes) | Real notes from `get_topic_feed` (note: page_id required; 24hex; no name→page_id lookup) | N/A (红狐无 topic feed 接口) |

### Config examples

```bash
# Option 1: env var (recommended for one-off runs)
TIKHUB_API_KEY=tk_xxx xhs note --url "http://xhslink.com/o/7wUSqwhCGvG"

# Option 2: config file (recommended for persistent use)
mkdir -p ~/.config/xhs
cat > ~/.config/xhs/keys.json <<'EOF'
{
  "tikhub": "tk_your_key_here",
  "redfox": "ak_your_key_here"
}
EOF
chmod 600 ~/.config/xhs/keys.json

# Cost-saver: skip comment content call (only pull main note detail)
TIKHUB_API_KEY=tk_xxx XHS_SKIP_COMMENTS=1 xhs note --url <url>
```

### Output shape

When enrichment is active, each domain atom returns an extra `enrichment` top-level key:

```json
{
  "title": "...",
  "interactInfo": {...},         // v6.0.0 fields — unchanged
  ...,
  "enrichment": {
    "tikhub": {
      "available": true,
      "source": "app_v2/get_image_note_detail",
      "real_engagement": {"liked_count": 804, "comments_count": 90, ...},
      "comments_total": 90,
      "comments": [{...15 comments with content + IP + likes}],
      "raw_note": {...完整 note 块, agent 自行 --fields 钻取}
    },
    "redfox": null               // 没 key 或没调用
  }
}
```

Failure modes are **non-breaking**:
- Key set but API call fails (network/401/timeout) → `enrichment.tikhub = {"available": false, "error": "..."}`, main result still complete.
- `XHS_SKIP_COMMENTS=1` → comments call is skipped, `comments` and `comments_total` are absent.
- `--fields` filter still applies; path syntax works inside `enrichment.*` too: `--fields "enrichment.tikhub.real_engagement.liked_count"`.

---

## Field selection: `--fields` syntax

Inspired by `jq` dot paths, with array support.

```bash
# Scalar field
xhs note --url <url> --fields "title"
# → "是离愁，别是一番滋味在心头"

# Nested field (dot path)
xhs note --url <url> --fields "interactInfo.likedCount"
# → "804"

# Array element (single)
xhs note --url <url> --fields "images[0].url"
# → "http://sns-webpic-qc.xhscdn.com/..."

# Array element (all)
xhs note --url <url> --fields "images[].url"
# → ["http://...", "http://..."]

# Multiple fields
xhs note --url <url> --fields "title,interactInfo.likedCount,images[].url"
# → {"title": "...", "interactInfo.likedCount": "804", "images[].url": [...]}

# Nested in array of objects
xhs feed --fields "feeds[*].noteCard.displayTitle"
# → ["title1", "title2", ...]
```

For full path syntax + edge cases, see `references/field-selector.md`.

---

## Combination recipes (copy-paste ready)

### 1. Analyze XHS video → storyboard (no download)

Use case: agent needs video metadata to generate a storyboard script for another skill.

```bash
# Pull just the video URL + title + duration
xhs note --url "http://xhslink.com/o/16jJJsWzkhC" \
  --fields "title,desc,video.media.stream.h264.url,duration"
# → Feed result into video-analysis skill
```

### 2. Get top-10 trending notes' titles only

```bash
xhs feed --limit 10 --fields "feeds[*].noteCard.displayTitle"
# → ["title1", "title2", ...]
```

### 3. Download all images from a note

```bash
xhs note --url <url> --download --output-dir /tmp/xhs_media
# → /tmp/xhs_media/<note_id>_0.jpg, _1.jpg, ...
```

### 4. Save state once, query many times

```bash
STATE=$(xhs state --url <url> | jq -r .state_path)
xhs note --url <url> --state "$STATE"   # skip re-fetch
xhs user --url <url> --state "$STATE"   # if same page has user data
```

### 5. Resolve short link + classify without fetching

```bash
xhs resolve "http://xhslink.com/o/7wUSqwhCGvG"
# → {type: "note", note_id: "6538dbf7...", final_url: "https://...", source: "app_share"}
```

### 6. Pull a user profile + archive their first 32 notes

```bash
xhs user --url <user_url> \
  --fields "userPageData.basicInfo,userPageData.interactions,userPageData.notes[0:32].noteCard.displayTitle"
```

### 7. Pull a note WITH real comments and real engagement (TikHub-enhanced, v6.1.0+)

Use case: agent needs actual comment text + accurate counts for sentiment analysis, storyboard, persona, or moderation — not just the count from SSR.

```bash
# Set key once (or save to ~/.config/xhs/keys.json)
export TIKHUB_API_KEY=tk_xxx

# Pull everything in one shot
xhs note --url "http://xhslink.com/o/7wUSqwhCGvG" --output /tmp/note_full.json

# Real engagement + comment content lives under .enrichment.tikhub
jq '.enrichment.tikhub.real_engagement' /tmp/note_full.json
# → {"liked_count": 804, "comments_count": 90, "collected_count": 470, ...}

jq '.enrichment.tikhub.comments[].content' /tmp/note_full.json
# → ["是离愁，别是一番...", "...", ...]   (15 actual comments)

# Or filter via --fields (works on enrichment too)
xhs note --url "http://xhslink.com/o/7wUSqwhCGvG" \
  --fields "enrichment.tikhub.real_engagement,enrichment.tikhub.comments[].content"
```

### 8. Search a keyword and get real results (TikHub-enhanced, v6.1.0+)

```bash
export TIKHUB_API_KEY=tk_xxx

# Page 1
xhs search "非遗手绣" --output /tmp/search_p1.json
jq '.enrichment.tikhub.items | length' /tmp/search_p1.json   # 20
jq '.enrichment.tikhub.next_page' /tmp/search_p1.json         # 2

# Page 2 (TikHub needs page number, not cursor)
xhs search "非遗手绣" --output /tmp/search_p2.json
# (use --page flag if your keyword needs pagination)
```

For more recipes, see `references/recipes.md`.

---

## Known limits

| Limit | Why | Workaround |
|-------|-----|-----------|
| No comment content (SSR only) | `comments.list` is XHR-only | **v6.1.0+**: set `TIKHUB_API_KEY` → real comments with content + IP + likes via enrichment. Or sign `/api/sns/web/v2/comment/page` with xhshow. |
| User counts desensitized (SSR only) | XHS returns "10+", "1万+" | **v6.1.0+**: set `TIKHUB_API_KEY` or `REDFOX_API_KEY` → real `fans` / `follows` / `liked` / `notes_count` / `ip_location` via enrichment. 红狐 auto-maps redId→accountId. Or accept bucket labels. |
| Search results empty in SSR | Search is XHR-only | **v6.1.0+**: set `TIKHUB_API_KEY` → 20 real results/page from TikHub App V2 search. Or set `REDFOX_API_KEY` → real results via 红狐 searchArticle. Or sign `/api/sns/web/v1/search/notes` with xhshow. |
| Tag pages return captcha | XHS triggers captcha on `/tag/` | Use `/topic/` instead |
| No private / restricted content | No login session | Out of scope |
| Read-only | No write actions | Use a separate automation framework |
| Captcha at ~20-30 req/min | Anonymous rate limit | Sleep 1-2s between requests |
| Topic notes limited | `get_topic_feed` requires 24hex `page_id`; TikHub has no name→page_id lookup | Use `xhs topic --page-id <24hex>` (auto-detect from positional arg also works). Some page_ids return `items=[]` (TikHub API limit, not skill bug). |

See `references/limits.md` for full details.

---

## See also

| File | Purpose |
|------|---------|
| `references/atom-cheatsheet.md` | Full per-atom CLI flags + examples |
| `references/recipes.md` | 6+ real-world combination recipes |
| `references/url-patterns.md` | URL recognition + short-link expansion |
| `references/state-structure.md` | INITIAL_STATE top-level keys + parse strategy |
| `references/field-reference.md` | Note / user / feed / topic field semantics |
| `references/field-selector.md` | `--fields` dot-path syntax + edge cases |
| `references/limits.md` | Limits + fallback strategies |
| `CHANGELOG.md` | v1 → v6 evolution |

---

## Library use (Python)

```python
from xhs_lib import parse_initial_state, _unwrap_mobx, XhsHttpClient

client = XhsHttpClient(timeout=15)
status, final_url, html = client.get("https://www.xiaohongshu.com/explore")
state = parse_initial_state(html)
feeds = _unwrap_mobx(state.get("feed", {}).get("feeds", []))
```

Or import the atoms directly (each is a Python module):

```python
import sys; sys.path.insert(0, "scripts")
from atoms.note import extract_note
note = extract_note("http://xhslink.com/o/7wUSqwhCGvG")
```

---

## License

MIT. `_xhshow_lib/` derived from [Cloxl/xhshow](https://github.com/Cloxl/xhshow) (mnsv2 reverse-engineered).
