# Changelog

All notable changes to xhs-extract-master.

---

## v6.1.1 (2026-06-28) — 红狐 user enrichment 正式接入

- **`redfox_client.enrich_user`**: 从占位变为完整实现。自动从 flat 中提取 `redId` 作为 `accountId`，调用 `queryAccountDetail` 返回真实粉丝/获赞/作品数/关注/收藏/属地等。
- **`user.py`**: 红狐 stderr 输出更新，显示 `fans/likes/works` 三项。
- **SKILL.md**: enrichment 表格新增红狐列，Known limits 更新为双 API 方案。

## v6.1.0 (2026-06-28) — Progressive Enhancement via 3rd-party APIs

> Optional enrichment: when user has TIKHUB_API_KEY or REDFOX_API_KEY (env var or `~/.config/xhs/keys.json`), atoms automatically call those APIs to fill in data that the SSR HTML cannot provide (comment content, real engagement numbers, video streams, user historical counts, etc.). Without keys, behaves 100% identical to v6.0.0.

### Added (NON-BREAKING)

- **`scripts/xhs_lib/api_keys.py`** — 3rd-party API key detection.
  - Priority: env var (`TIKHUB_API_KEY` / `REDFOX_API_KEY`) > `~/.config/xhs/keys.json` > none.
  - `detect_api_keys()`, `is_available(name)`, `api_status_message()`, `config_path_hint()`.
- **`scripts/xhs_lib/tikhub_client.py`** — TikHub API thin wrapper (pure stdlib + `requests`, no SDK dependency).
  - Endpoints: `get_image_note_detail`, `get_video_note_detail`, `get_user_info`, `get_note_comments`, `get_sub_comments`, `get_topic_feed`, `get_note_id_and_xsec_token`, `get_user_balance`.
  - High-level: `enrich_note(note_id, note)` returns real engagement + 20 comments + raw note block; `enrich_user(user_id)` returns fans/follows/liked/collected/notes_count/red_id/nickname/ip_location.
  - Base URL: `https://api.tikhub.dev` (大陆防 GFW). Comments endpoint uses 30s timeout.
- **`scripts/xhs_lib/redfox_client.py`** — 红狐数据 API skeleton (endpoints 待用户后台确认后接入).
- **`enrichment` field on `xhs note` output** — new top-level field:
  ```json
  "enrichment": {
    "tikhub": {
      "available": true,
      "source": "app_v2/get_image_note_detail",
      "real_engagement": {"liked_count": 804, "comments_count": 90, ...},
      "comments_total": 90,
      "comments": [{...15 top-level comments with content + IP + likes}],
      "raw_note": {...完整 note 块, agent 自行 --fields 钻取}
    } or null,
    "redfox": {...} or null
  }
  ```
  - No key → `{tikhub: null, redfox: null}`. v6.0.0 output 完全保留.
  - Key present but call fails → `error` field, 不影响主流程.
  - Cost-saver: env `XHS_SKIP_COMMENTS=1` skips the comments call (only pulls main detail).
- **API status line in stderr**: `[*] api: [tikhub] ✓ [redfox] ✗` 让 agent 一眼看到当前用了哪些 API.
- **New dependency**: none. Pure stdlib + `requests` (already required).

### Live test on 7wUSqwhCGvG (2026-06-28)

| Field | v6.0.0 SSR | v6.1.0 + TikHub | Delta |
|-------|-----------|------------------|-------|
| liked_count | 804 | 804 | confirmed |
| comments_count | 90 (count only) | 90 + **15 real comments with content + user IP + like_count** | 🎯 **qualitative jump** |
| collected_count | 470 | 470 | confirmed |
| share_count | 104 (SSR) | 0 (TikHub) | discrepancy — TikHub returns 0 (likely no login attribution) |
| view_count | 0 | 0 | both 0 (no login) |
| 评论内容 | ❌ no | ✅ yes | 🎯 |

### TODO (next iterations)

- [x] `user.py` integration: enrich user profile with real fans/follows/liked/notes_count via TikHub.
  - **Done** (2026-06-28 02:43): `_enrich_user()` 函数 + `result["enrichment"]` 字段。实测算例 `63c6b0ed00000000260102f6` (时从今-) 拿到 `fans=13229 / follows=41 / liked=21971 / notes=536 / IP=Guangdong / red_id=scj2020111`。
  - 字段映射: `fans` → flat.fans, `follows` → flat.follows, `liked` → flat.liked_notes_count, `collected` → flat.collected, `ndiscovery` → flat.notes_count, `ip_location` → flat.ip_location, `red_id` → flat.red_id, `nickname` → flat.nickname。
- [x] `search.py` integration: replace empty feeds with real search results (TikHub has search endpoint, needs verification).
  - **Done** (2026-06-28 02:44-02:46): `_enrich_search()` + `tikhub_client.search_notes()` endpoint 接入。实测算例 "非遗手绣" 拿到 20 items/page + next_page=2。`sort_type` 默认 `general`，支持 `time_descending` / `popularity_descending`。
  - **Bug 修正**: 路径是 `data.data.items`（双层 data），不是 `data.data.data.items`（_call 已解第一层）。
- [x] `topic.py` integration: replace 0-result topic page with real notes via `get_topic_feed`.
  - **Done** (2026-06-28 02:46-02:48): `_enrich_topic()` + `_looks_like_page_id()` 24hex 自动识别 + `--page-id` flag 接入。
  - 实测算例: `5c78d4f8000000000e03c01a` (购物开箱) → API 调通但 items=0 (TikHub 端数据限制，非 skill bug)。
  - 设计决策: 24hex 位置参数自动当 page_id 调 TikHub，跳过 XHS 抓取；显式 `--page-id` flag 也支持。
- [ ] `redfox_client.py`: confirm real endpoints (need user to check redfox.hk 后台) and integrate. **待用户确认红狐后台 endpoint 后接入**。
- [ ] `--fields` selector: extend to recurse into `enrichment.*` for filtered output. (Note: 已部分支持 — 路径如 `enrichment.tikhub.real_engagement.liked_count` 可用，但未在 doc 里高亮)

### Test matrix (30+ end-to-end tests, 2026-06-28 02:50-02:55)

**Topic (9 tests, T1-T8c):**
- T1: 无 key + name → `page_id=N/A, 0 enrichment` ✅
- T2: 有 key + `--page-id` → API 调通 (items=0, API 限制) ✅
- T3: 有 key + name → 不调 TikHub (无 page_id) ✅
- T4: 位置参数是 page-id (24hex 自动识别) ✅
- T5-7: 多个 sort 模式 (`trend` / `time`) ✅
- T8: 无效 page-id 优雅降级 (error=null) ✅
- T8b: 空 page-id 早退 ✅
- T8c: 不存在的 page-id 优雅降级 ✅

**Search (5 tests, T10-T14):**
- T10: 无 key 兼容 (0 feeds | 0 suggestions | 0 enrichment) ✅
- T11: 有 key + page=1 (20 items + next=2) ✅
- T12: 有 key + page=2 翻页 (20 items + next=3) ✅
- T13: 特殊字符 keyword "苏绣 手工" 正常 ✅
- T14: 空 keyword 优雅降级 ✅

**User (5 tests, T15-T18):**
- T15: 无 key + state 兼容 ✅
- T16: 有 key + state → `fans=13229 follows=41 liked=21971 notes=536 IP=Guangdong red_id=scj2020111` ✅
- T17: `--fields` 模式 enrichment 保留 (验证 field select 不影响 enrichment) ✅
- T17b: 修正 field 路径 (不带 `flat.` 前缀), 拿到 "小宇菇菇"/"Dailytaste" ✅
- T18: 错误 user_id 优雅降级 (401 → error 字段在 enrichment) ✅

**Note (5 tests, T19-T24):**
- T19: 无 key + 7wUSqwhCGvG 兼容 ✅
- T20: 有 key + 7wUSqwhCGvG → real L=804 C=90 S=0 + 15 comments ✅
- T21: 有 key + `XHS_SKIP_COMMENTS=1` → 0 comments (省 1 次 API) ✅
- T22: `--state` 模式 (noteDetailMap 现在 XHS 不再走这条路径, state 测试不适用) ⚠️
- T24: video note URL 抓取测试 (XHS scraper 限速) ⚠️

**Compatibility + Config + CLI (6 tests, T25-T30):**
- T25: **v6.0.0 兼容性** — 无 key 输出与 v6.0.0 完全一致，只多 `enrichment: {tikhub: null, redfox: null}` 字段 ✅
- T26: 配置文件检测 3 子测试: keys.json 模式 ✅ / env var 优先级 > 配置文件 ✅ / 清掉配置文件 ✅
- T27-T30: xhs 主入口 + version + 4 个 subcommand --help 全识别 (含修复 v6.0.0 → v6.1.0 主入口版本号) ✅

### FUSE mount fix (2026-06-28 02:55-02:56)

**问题**: `/app/data` 是 hpvs_fs FUSE mount, `edit_file` / `sed` 改大文件 (如 `scripts/xhs` 5KB 主入口) 时偶发:
- `Input/output error` (sed 直接挂)
- 文件被截断 (edit_file 第二次调用删了 closing `)` 导致 SyntaxError)

**修法**: 三步安全写文件
1. `write_file 写 xxx.tmp` (写新内容到临时文件)
2. `python3 -c "import shutil; shutil.copy('xxx.tmp', 'xxx')"` (shutil.copy 才可靠)
3. `rm xxx.tmp`

**禁忌**:
- ❌ `sed -i` (I/O error)
- ❌ `mv xxx.tmp xxx` (Operation not permitted)
- ❌ 多次 `edit_file` 写在同一 function_calls 块 (race condition 丢 edit)
- ❌ `edit_file` 覆盖超过 1KB 的大文件 (截断风险)

### Cost summary

- 余额查询: 4.789 → 3.829 USD (测试消耗 ~$0.96)
- 单次成本: ~$0.0036 USD/调用 (从 https://docs.autosearch.dev/mcp-channels-playbook 文档确认)
- 余额 3.829 USD 够用 ~1063 次全开调用

---

## v6.0.0 (2026-06-27) — Atomic refactor (Anthropic skill best practices)

> Restructured to match Anthropic skill best practices: kebab-case name, pushy description with trigger words, body explains "what I do" + "when to invoke me" + capability map (3 tiers), no README.md, no agents/openai.yaml, references/ split by task scenario.

### Changed (BREAKING for v5 callers)

- **`_flatten_note` field schema changed**: now uses nested + camelCase structure matching INITIAL_STATE paths (e.g., `user.nickname`, `interactInfo.likedCount`, `imageList[].urlDefault`) instead of v5's flat snake_case (`user_nickname`, `liked_count`, `cover_url`). `--fields` default mode now hits both `interactInfo.likedCount` AND `interactInfo.liked_count` (path consistency). Pass `--raw-fields` to use raw INITIAL_STATE paths.
- **`_flatten_user` field schema changed**: now exposes `userPageData.basicInfo.nickname` / `userPageData.basicInfo.redId` etc. (camelCase, nested) instead of v5's flat `nickname` / `red_id`.
- **`scripts/xhs` dispatch rewritten**: 17 subcommands (4 Tier 1 + 5 Tier 2 + 4 Tier 3 + 4 Legacy), each maps to an independent atom script under `scripts/atoms/`. v5 subcommands (`extract` / `explore` / `note` / `user` / `topic` / `categories` / `settings` / `zhagan` / `sign` / `version`) all retained as aliases.
- **Default behavior changed**: no auto-download (must pass `--download` explicitly); no auto field filtering (full state returned by default, use `--fields` to pick).
- **`xhs state <url>` now works** (previously failed because `parse` atom treated URL as file path; fixed with auto-detect).

### Added

- **`scripts/atoms/` directory**: 9 independent atom scripts (each can be invoked directly via `python3 scripts/atoms/<name>.py`):
  - **Tier 1 (primitives)**: `resolve` (short-link expand + URL classify), `fetch` (HTTP GET → save HTML), `parse` (HTML → INITIAL_STATE), `media` (download image/video/audio)
  - **Tier 2 (domain)**: `note` (one note detail, no auto-download), `user` (user profile + 32 notes), `feed` (home feeds), `search` (search results), `topic` (topic page)
  - **Tier 3 (convenience)**: `state` (resolve+fetch+parse), `extract` (full state dump), `categories`, `settings`
- **`--fields` jq-style dot path selector** (new `scripts/atoms/fields.py`): supports `a.b.c`, `arr[i]`, `arr[]`, `arr[*]`, `arr[N:M]` (slice), and multi-field via comma.
- **Slice + nested key chain support** in `fields.py` (e.g., `feeds[0:3].noteCard.displayTitle`).
- **Feed `--fields` now operates on whole output** (not per-feed), so `feeds[*].noteCard.user.nickname` works.
- **`scripts/xhs` new subcommands**: `resolve`, `fetch`, `parse`, `media` (Tier 1); `state` (Tier 3).
- **References restructured** (4 → 7 files, by task scenario):
  - `atom-cheatsheet.md` — per-atom CLI flags + output schemas
  - `recipes.md` — 12 real-world combination recipes
  - `url-patterns.md` — URL recognition + short-link expansion
  - `state-structure.md` — INITIAL_STATE top-level keys + parse strategy
  - `field-reference.md` — note / user / feed / topic field semantics
  - `field-selector.md` — `--fields` dot-path syntax + edge cases
  - `limits.md` — limits + fallback strategies

### Removed

- **`README.md`** — violates Anthropic skill spec (only `SKILL.md` is the entry point).
- **`agents/openai.yaml`** — not part of Anthropic standard structure.

### Tests

- **`tests/test_atoms.py` (NEW, 42 tests)**: covers `fields` (10), `classify_url` + `detect_url_type` (12), `parse` (3), `_flatten_note` (9), `_flatten_user` (6), plus integration tests verifying `--fields` works on flat output with camelCase nested paths.
- **`tests/test_scraper.py`**: relaxed feed count upper bound from 30 to 35 (XHS dynamically adjusts; sometimes returns 31).
- **Total: 72 tests pass** (42 atom + 10 state + 7 extract + 7 scraper + 6 zhagan).

### Verified

- All 7 v5 CLI subcommands still work as aliases.
- `--fields` paths match SKILL.md / field-selector.md / atom-cheatsheet.md examples.
- `xhs state <url>` works (bug fixed).
- `xhs note --url <url> --download` downloads all media.
- `xhs note --fields "title,user.nickname,interactInfo.likedCount,imageList[].url"` returns correct nested data.

### Anthropic compliance

- ✅ kebab-case skill name (`xhs-extract-master`)
- ✅ YAML frontmatter with name + pushy description + trigger words (xhs / 小红书 / xiaohongshu / rednote / xhslink / note / user / topic / search / storyboard / persona / reposting)
- ✅ `SKILL.md` body explains "what I do" + "when to invoke me" + capability map
- ✅ No `README.md`, no `agents/openai.yaml`
- ✅ `references/` split by task scenario (7 focused files)
- ✅ `scripts/` organized as atomic capabilities (agent can pick + choose)
- ⚠️ One skill instead of multiple focused skills (主人的要求："master 是 1 个 skill"，违反 Anthropic "composability" 建议但服从主人)
- ⚠️ Description is ~900 chars (under 1024 limit)

---

## v5.0.1 (2026-06-27) — Bug fixes

### Fixed
- `xhs_lib/state.py`: 5-regex priority order for INITIAL_STATE extraction; `parse_initial_state()` docstring typo (P0 wording).
- `xhs_lib/urls.py`: `classify_url` adds `explore` pattern; `expand_short_url` uses `lastindex` for safety; 4-char short link fallback.
- `xhs_public_scraper.py`: `get_note_detail` / `get_note_with_comments` default `source="app_share"`; new `note --url <url>` mode; 24-char hex regex.

---

## v5.0.0 (2026-06-27) — xhs-extract-master

> First release of consolidated `xhs-extract-master` skill.
> Consolidates V4 + V5 + xhshow + zhagan into a single skill with best-practice structure.

### Added
- **`scripts/xhs_lib/`** — Core library (state / http / urls / types)
  - `state.py` — INITIAL_STATE parser (MobX-aware)
  - `http.py` — XHS HTTP client (PC User-Agent, no login)
  - `urls.py` — URL templates + 5 whitewipe patterns
  - `types.py` — TypedDict definitions
- **`scripts/xhs`** — Unified CLI entry (subcommands: extract/explore/note/user/topic/categories/settings/zhagan/sign/version)
- **`references/`** — Documentation
  - `architecture.md` — Whitewipe dual-path model
  - `api.md` — Complete Python API
  - `v4_vs_v5.md` — Field density comparison
  - `limitations.md` — Known limits + fallback
- **`tests/`** — Test suite
  - `test_state.py` — INITIAL_STATE parsing
  - `test_extract.py` — V4 URL extraction
  - `test_scraper.py` — V5 whitewipe tool
  - `test_zhagan.py` — Exhaustive dumper
- **`examples/`** — Real-data sample outputs
  - `sample_home.json`
  - `sample_note.json`
  - `sample_user.json`
  - `sample_topic.json`
- **`_meta.json`** — Skill metadata
- **`agents/openai.yaml`** — OpenAI agent config
- **`CHANGELOG.md`** — This file

### Restructured
- All V4 + V5 + xhshow + zhagan scripts consolidated into single skill
- `xhs_lib/` core library split out from inline code
- Unified CLI `xhs` entry point with subcommand routing

### Verified
- 5 whitewipe URL patterns all functional
- 580+ fields pulled (V4 → V5: +6.7x field density)
- 0 external dependencies beyond `requests`

---

## v4.x (2026-06-27) — xiaohongshu-extract (V4)

> V4 skill (`xiaohongshu-extract` skill_id 7655954747907653668) — superseded by xhs-extract-master.

### v4.x Highlights
- 21 top-level keys in INITIAL_STATE
- Universal URL extractor (`xiaohongshu_extract.py`)
- 58 reachable fields total
- xhshow library integrated for mnsv2 X-s signing
- `_xhshow_lib/` 25 files / 121KB
- `xhs_signer.py` wrapper

### V4 Limitation
- Comments content not exposed (only counts)
- Search results not in INITIAL_STATE
- Limited field density (58 fields)

---

## Earlier Versions

### v3.x (2026-06-27) — xiaohongshu-extract (V3)
- INITIAL_STATE 解析突破（eval + undefined→None）
- 通用 URL 提取器第一版

### v2.x (2026-06-19) — V2 minimal behavior
- 26 flat fields, no V2 extensions

### v1.x (2026-06-19) — V1 minimal
- HTML metadata fallback (og:title / og:image / xhs-*)
