# Field Reference — xhs-extract-master (v6)

> Semantic reference for the fields exposed by each atom. Use this when deciding which `--fields` to extract.

---

## Note fields (58)

### Identity

| Field | Type | Example | Notes |
|-------|------|---------|-------|
| `note_id` | string | `6538dbf70000000025021f30` | 24-char hex, globally unique |
| `type` | string | `normal` \| `video` | `video` = has `video_url` populated |
| `title` | string | `是离愁，别是一番滋味在心头` | May be empty for some notes |
| `desc` | string | `...` | Full text body |
| `time` | int (ms) | `1698320400000` | First publish time (epoch ms) |
| `last_update_time` | int (ms) | `1698320400000` | Last edit time |
| `xsec_token` | string | `CBM_0yCcAHe5uGBp8mkNlwMJ9qPjMjDGyoAJqdVj-AU5A=` | Required for some downstream calls |
| `source` | string | `app_share` | xsec_source value |

### Author

| Field | Type | Example | Notes |
|-------|------|---------|-------|
| `user.user_id` | string | 24-char hex | |
| `user.nickname` | string | `时从今-` | |
| `user.avatar` | string | URL | 360px avatar |

### Media

| Field | Type | Example | Notes |
|-------|------|---------|-------|
| `image_count` | int | `6` | Number of images |
| `images[i].file_id` | string | `1040g2sg31vugt8ds3qe05ou6m3mpi0nm3k8i23o` | CDN file id |
| `images[i].width` | int | `1080` | px |
| `images[i].height` | int | `1440` | px |
| `images[i].url_default` | string | URL | Original quality |
| `images[i].url_pre` | string | URL | Preview quality (smaller) |
| `images[i].info_list[0].image_scene` | string | `WB_PRV` \| `WB_DFT` | `WB_PRV` = preview, `WB_DFT` = default |
| `images[i].info_list[0].url` | string | URL | Scene-specific URL |
| `video_url` | string | URL | Null for image notes |
| `video_duration` | int | `30` | Seconds, null for image notes |

### Tags

| Field | Type | Example | Notes |
|-------|------|---------|-------|
| `tags[i].id` | string | 24-char hex | Topic id |
| `tags[i].name` | string | `情感` | |
| `tags[i].type` | string | `topic` \| `custom` | |

### Engagement

| Field | Type | Example | Notes |
|-------|------|---------|-------|
| `interact_info.liked_count` | string | `804` | **String** (may be desensitized) |
| `interact_info.comment_count` | string | `23` | **String** |
| `interact_info.share_count` | string | `157` | **String** |
| `interact_info.collected_count` | string | `412` | **String** |
| `interact_info.liked` | bool | `false` | Current user state (always `false` for anon) |
| `interact_info.collected` | bool | `false` | Current user state |
| `interact_info.followed` | bool | `false` | Current user follows author? |

**Important**: All `*_count` fields are **strings** (XHS returns `"8.5万"`, `"10+"`, etc.). Convert with regex if you need integer.

---

## User profile fields (80+)

### Identity

| Field | Type | Example | Notes |
|-------|------|---------|-------|
| `user_id` | string | 24-char hex | |
| `nickname` | string | `时从今-` | |
| `red_id` | string | `272203972` | Numeric "小红书号" |
| `gender` | int | `1` \| `0` \| `-1` | `1`=female, `0`=male, `-1`=unknown |
| `ip_location` | string | `中国` | May be empty |
| `desc` | string | `嘻嘻 发现这里了吗...` | Bio |
| `avatar` | string | URL | 360px |
| `avatar_big` | string | URL | 540px |

### Counts (desensitized strings)

| Field | Type | Example | Notes |
|-------|------|---------|-------|
| `interactions[?type=follows].count` | string | `10+` | |
| `interactions[?type=fans].count` | string | `1万+` | |
| `interactions[?type=interaction].count` | string | `1万+` | Likes + saves combined |

### Tags

| Field | Type | Example | Notes |
|-------|------|---------|-------|
| `tags[?tag_type=info].name` | string | (gender) | `info` = built-in info tag |
| `tags[?tag_type=location].name` | string | `中国` | |
| `tags[?tag_type=profession].name` | string | `美食博主` | |
| `tags[?tag_type=college].name` | string | (school) | Optional |

### Tab0 notes (32 cards)

Each note card is the same shape as a `note` atom output (with `note_id`, `title`, `cover`, `interact_info`).

**Note**: `tab1` (收藏) requires login.

---

## Feed fields (per card)

Same as `note` summary fields:

| Field | Notes |
|-------|-------|
| `id` | note_id |
| `xsec_token` | Required for `note <id> <token>` |
| `model_type` | Always `note` |
| `index` | Position in feed (0-indexed) |
| `note_card.display_title` | |
| `note_card.user.nickname` | |
| `note_card.cover.url_default` | |
| `note_card.interact_info.liked_count` | |
| `note_card.video` | `null` for image notes, populated for video notes |

**Top-level extras** (in `feed` output):
- `channels[11]` = 11 channel categories (推荐 / 美食 / 旅行 / etc.)
- `app_settings[20]` = 20 app config keys

---

## Topic fields (12 sub-channels + meta)

| Field | Type | Notes |
|-------|------|-------|
| `topic_name` | string | Echo of the requested topic |
| `home.page` | int | Current page |
| `home.is_over` | bool | No more notes? |
| `home.filters[12]` | array | 12 sub-channels, each `{name, oid}` |
| `home.video[4]` | array | Top-4 video metadata |
| `home.category.{name, oid}` | object | Current category |
| `profile.tab` | array | UI tabs |
| `profile.active_tab` | int | 0-indexed |
| `profile.show_bottom_bar` | bool | |
| `exp_flags.{flags, server_flags, exp_groups}` | object | A/B test config |

**Note**: `home.notes` is XHR-only; not in INITIAL_STATE.

---

## Category fields (11)

```json
{
  "name": "美食",
  "oid": "...",
  "icon": "..."
}
```

**Default channels**: 推荐 / 视频 / 直播 / 美食 / 旅行 / 健身 / 影视 / 情感 / 家居 / 母婴 / 科技 (11 total)

---

## appSettings fields (20)

| Key | Type | Example |
|-----|------|---------|
| `notificationInterval` | int | `30` |
| `prefetchTimeout` | int | `3001` |
| `prefetchRedisExpires` | int | `259200000` |
| `webLabRedisExpires` | int | `864000000` |
| `searchFilterGuideConfig` | object | nested |
| `ICPInfoList` | array | 12 license entries |
| `webPlayerConfig` | object | 13 keys |
| `aiSearchConfig` | object | 4 keys |
| `liveFeatureSwitchConfig` | object | 3 keys |
| `signConfig` | object | |
| `abDeployments` | array | |
| `abTestConfig` | object | |

---

*Last updated: 2026-06-27 (v6.0.0)*
