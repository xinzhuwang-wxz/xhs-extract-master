# Atom Cheatsheet — xhs-extract-master (v6)

> Per-atom CLI flags + output schemas. Each atom is an independent script under `scripts/atoms/`.

**Invocation**:
```bash
# Through unified CLI (recommended)
python3 scripts/xhs <atom> [args...]

# Direct (for fine-grained use)
python3 scripts/atoms/<atom>.py [args...]
```

---

## Tier 1 — Primitives

### `resolve` — Short-link expand + URL classify

```bash
xhs resolve <url>          # auto-expand short links
xhs resolve <url> --no-expand   # classify without fetching
```

| Flag | Effect |
|------|--------|
| `<url>` (positional) | Any XHS URL (xhslink / /explore / /discovery / /user/profile / /topic) |
| `--no-expand` | Skip short-link expansion (just regex-classify) |
| `--output <path>` | Save result to file |

**Output**:
```json
{
  "input": "http://xhslink.com/o/7wUSqwhCGvG",
  "type": "note" | "user" | "topic" | "explore" | "search" | "unknown",
  "note_id": "6538dbf70000000025021f30",  // when type=note
  "user_id": "63c6b0ed00000000260102f6",  // when type=user
  "final_url": "https://www.xiaohongshu.com/discovery/item/6538dbf70000000025021f30?xsec_source=app_share&xsec_token=...",
  "source": "app_share",                  // xsec_source
  "xsec_token": "CBM_0yCcAHe5uGBp8mkNlwMJ9qPjMjDGyoAJqdVj-AU5A=",
  "classification": "discovery_item" | "explore" | "user_profile" | "topic" | "search_result" | "xhslink"
}
```

**Notes**:
- Pure offline-ish: only does HTTP GET to follow short-link redirect (1 request).
- No HTML parsing, no INITIAL_STATE extraction.

---

### `fetch` — HTTP GET → save HTML to disk

```bash
xhs fetch <url> [--html-dir /tmp/xhs_html]
```

| Flag | Effect |
|------|--------|
| `<url>` (positional) | Any XHS URL (auto-follows redirects) |
| `--html-dir <path>` | Where to save HTML (default `/tmp/xhs_html`) |
| `--output <path>` | Save result JSON to file |

**Output**:
```json
{
  "status": 200,
  "url": "https://www.xiaohongshu.com/explore",
  "final_url": "https://www.xiaohongshu.com/explore",
  "html_path": "/tmp/xhs_html/20260627_225959_explore.html",
  "size": 421800,
  "elapsed_ms": 1230,
  "redirected": false
}
```

**Notes**:
- Uses `XhsHttpClient` (PC User-Agent, no cookies).
- Auto-follows redirects.
- 200 with `INITIAL_STATE` = success. 200 with captcha = fail (no state).

---

### `parse` — HTML → INITIAL_STATE → JSON

```bash
xhs parse <html_path>                 # from local HTML
xhs parse --url <url>                 # fetch + parse in one shot
xhs parse <html_path> --no-raw        # metadata only, skip raw state
```

| Flag | Effect |
|------|--------|
| `<html_path>` (positional) | Local HTML file (auto-detected if URL is passed) |
| `--url <url>` | 2-in-1: fetch then parse |
| `--state-dir <path>` | Where to save state JSON (default `/tmp/xhs_state`) |
| `--no-raw` | Exclude `raw` field from output (saves stdout space) |
| `--output <path>` | Save result JSON to file |

**Output**:
```json
{
  "html_path": "/tmp/xhs_html/20260627_230159_6538dbf70000000025021f30.html",
  "state_path": "/tmp/xhs_state/20260627_230159_state.json",
  "state_size": 28406,
  "top_keys": ["global", "user", "feed", "note", ...],
  "has_feed": true,
  "has_note": true,
  "has_user": true,
  "raw": { ... full INITIAL_STATE ... }
}
```

**Notes**:
- Auto-detects: if positional arg starts with `http(s)://`, treats as URL.
- `raw` field is the full state (agent can use `--fields` or jq on it).

---

### `media` — Download image / video / audio

```bash
xhs media <url>                       # download a known media URL
xhs media <file_id>                   # resolve XHS file_id → URL → download
xhs media <url> --media-dir /tmp/img
```

| Flag | Effect |
|------|--------|
| `<url>` (positional) | Media URL (xhscdn.com / xhscdn.net) OR XHS file_id |
| `--media-dir <path>` | Save directory (default `/tmp/xhs_media`) |
| `--output <path>` | Save result JSON to file |

**Output**:
```json
{
  "status": 200,
  "input": "http://sns-webpic-qc.xhscdn.com/.../1040g2sg31vugt8ds3qe05ou6m3mpi0nm3k8i23o!nd_dft_.jpg",
  "url": "http://sns-webpic-qc.xhscdn.com/.../...jpg",
  "local_path": "/tmp/xhs_media/20260627_225959_1040g2sg31vugt8ds3qe05ou6m3mpi0nm3k8i23o!nd_dft_.jpg",
  "size": 66278,
  "type": "image" | "video" | "audio",
  "elapsed_ms": 530
}
```

---

## Tier 2 — Domain

### `note` — Single note detail

```bash
xhs note <note_id> [xsec_token]        # from IDs
xhs note --url <url>                   # from any XHS URL
xhs note --url <url> --download        # + auto-download all media
xhs note --url <url> --state <path>    # reuse pre-parsed state
```

| Flag | Effect |
|------|--------|
| `<note_id>` (positional) | 24-char hex note id |
| `<xsec_token>` (positional) | xsec_token (optional for note, required for some sources) |
| `--url <url>` | Auto-resolve + fetch + parse + extract |
| `--state <path>` | Reuse pre-parsed state JSON (skip fetch) |
| `--source <name>` | xsec_source (default `app_share`) |
| `--fields "a.b,c[].d"` | jq-style field selector |
| `--raw-fields` | Use raw INITIAL_STATE paths (no flatten) |
| `--download` | Download all media files |
| `--media-dir <path>` | Download directory (default `/tmp/xhs_media`) |
| `--output <path>` | Save result JSON to file |

**Output (full)**:
```json
{
  "note_id": "6538dbf70000000025021f30",
  "type": "normal" | "video",
  "title": "是离愁，别是一番滋味在心头",
  "desc": "...",
  "time": 1698320400000,
  "last_update_time": 1698320400000,
  "user": {
    "user_id": "63c6b0ed00000000260102f6",
    "nickname": "时从今-",
    "avatar": "https://..."
  },
  "image_count": 6,
  "images": [
    {
      "file_id": "1040g2sg31vugt8ds3qe05ou6m3mpi0nm3k8i23o",
      "width": 1080,
      "height": 1440,
      "url": "http://sns-webpic-qc.xhscdn.com/.../...jpg",
      "url_default": "http://sns-webpic-qc.xhscdn.com/.../...!nd_dft_.jpg",
      "url_pre": "http://sns-webpic-qc.xhscdn.com/.../...!nd_prv_.jpg",
      "info_list": [
        {"image_scene": "WB_PRV", "url": "..."},
        {"image_scene": "WB_DFT", "url": "..."}
      ]
    }
  ],
  "video_url": null,  // or "http://sns-video-v6.xhscdn.com/.../...mp4" for video notes
  "video_duration": null,
  "tags": [{"id": "...", "name": "情感", "type": "topic"}],
  "at_users": [],
  "interact_info": {
    "liked_count": "804",
    "comment_count": "23",
    "share_count": "157",
    "collected_count": "412",
    "followed": false
  },
  "share_info": {"un_share": false},
  "xsec_token": "CBM_0yCcAHe5uGBp8mkNlwMJ9qPjMjDGyoAJqdVj-AU5A=",
  "source": "app_share"
}
```

**Notes**:
- Default: images are exposed as URLs, not downloaded. Use `--download` to save.
- 50% of notes are video; `video_url` will be populated for those.

---

### `user` — User profile + tab0 notes

```bash
xhs user <user_id>
xhs user --url <url>
xhs user --url <url> --no-notes       # profile only
```

| Flag | Effect |
|------|--------|
| `<user_id>` (positional) | 24-char hex user id |
| `--url <url>` | Auto-resolve + fetch + parse + extract |
| `--state <path>` | Reuse pre-parsed state JSON |
| `--fields "a.b,c[].d"` | jq-style field selector |
| `--raw-fields` | Use raw INITIAL_STATE paths |
| `--no-notes` | Skip notes/collect tabs (profile only) |
| `--output <path>` | Save result JSON to file |

**Output (full)**:
```json
{
  "user_id": "63c6b0ed00000000260102f6",
  "nickname": "时从今-",
  "red_id": "272203972",
  "gender": 1,
  "ip_location": "中国",
  "desc": "嘻嘻 发现这里了吗...",
  "avatar": "https://sns-avatar-qc.xhscdn.com/...",
  "avatar_big": "https://sns-avatar-qc.xhscdn.com/...",
  "interactions": [
    {"type": "follows", "name": "关注", "count": "10+"},
    {"type": "fans", "name": "粉丝", "count": "1万+"},
    {"type": "interaction", "name": "获赞与收藏", "count": "1万+"}
  ],
  "tags": [
    {"name": "中国", "tag_type": "location"},
    {"name": "美食博主", "tag_type": "profession"}
  ],
  "tab_public": {
    "collection": true,
    "collection_note": {"count": 0, "lock": false},
    "collection_board": {"count": 0, "lock": false}
  },
  "notes": [
    {
      "note_id": "...",
      "type": "normal" | "video",
      "title": "...",
      "cover": {"url_default": "...", "width": 1080, "height": 1440},
      "interact_info": {"liked_count": "804"},
      "xsec_token": "..."
    }
    // ...up to 32 notes from tab0
  ],
  "collect": []
}
```

---

### `feed` — Home /explore feeds

```bash
xhs feed
xhs feed --limit 10
xhs feed --fields "feeds[*].noteCard.displayTitle"
```

| Flag | Effect |
|------|--------|
| `--fields "..."` | jq-style field selector |
| `--raw-fields` | Use raw INITIAL_STATE paths |
| `--output <path>` | Save result JSON to file |

**Output (truncated)**:
```json
{
  "feeds": [
    {
      "id": "6538dbf70000000025021f30",
      "xsec_token": "...",
      "model_type": "note",
      "track_id": "...",
      "index": 0,
      "note_card": {
        "type": "normal",
        "display_title": "是离愁，别是一番滋味在心头",
        "user": {
          "user_id": "63c6b0ed00000000260102f6",
          "nickname": "时从今-",
          "avatar": "...",
          "xsec_token": "..."
        },
        "cover": {"file_id": "...", "width": 1080, "height": 1440, "url_default": "..."},
        "interact_info": {"liked": false, "liked_count": "804"},
        "video": null
      }
    }
  ],
  "channels": [
    {"name": "推荐", "oid": "..."},
    {"name": "美食", "oid": "..."}
    // ...11 categories total
  ],
  "app_settings": {
    "notification_interval": 30,
    "prefetch_timeout": 3001
    // ...20 keys total
  }
}
```

**Notes**:
- ~25-30 feed cards per fetch.
- `feeds[i].note_card.video` is populated for ~50% of cards.
- `xsec_token` per card is required to call `note <id> <token>`.

---

### `search` — Search results (limited)

```bash
xhs search <keyword> [--page 1]
```

| Flag | Effect |
|------|--------|
| `<keyword>` (positional) | Search keyword |
| `--page <int>` | Page number (default 1) |
| `--output <path>` | Save result JSON to file |

**Notes**:
- Search is XHR-only; INITIAL_STATE has limited search data.
- For full search, use xhshow to sign `/api/sns/web/v1/search/notes`.

---

### `topic` — Topic page

```bash
xhs topic <topic_name>
```

| Flag | Effect |
|------|--------|
| `<topic>` (positional) | Topic name (Chinese / English) |
| `--output <path>` | Save result JSON to file |

**Output (truncated)**:
```json
{
  "topic_name": "美妆",
  "home": {
    "page": 1,
    "is_over": false,
    "filters": [
      {"name": "全部", "oid": "..."},
      {"name": "视频", "oid": "..."}
      // ...12 sub-channels
    ],
    "video": [...],
    "category": {"name": "美妆", "oid": "..."}
  },
  "profile": {
    "tab": [...],
    "active_tab": 0,
    "show_bottom_bar": true
  },
  "exp_flags": {
    "flags": [...],
    "server_flags": [...],
    "exp_groups": [...]
  }
}
```

**Notes**:
- 12 sub-channels per topic.
- `home.notes` is XHR-only; not in INITIAL_STATE.

---

## Tier 3 — Convenience

| Atom | Description |
|------|-------------|
| `state` | `resolve` + `fetch` + `parse` in one shot. Returns `state_path` + `raw`. Reusable. |
| `extract` | Full INITIAL_STATE dump across 5 whitewipe URLs (V5 compat). |
| `categories` | Channel categories from /explore (alias for `feed` field). |
| `settings` | appSettings from /explore (20 keys). |

---

## Legacy (v5 compat)

| Atom | Description |
|------|-------------|
| `explore` | Alias for `feed` |
| `zhagan` | Exhaustive INITIAL_STATE dumper (V4 demo) |
| `sign` | xhshow signing info |
| `version` | Print version info |

---

*Last updated: 2026-06-27 (v6.0.0)*
