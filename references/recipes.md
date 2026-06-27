# Recipes — xhs-extract-master (v6)

> Real-world combination recipes for common agent tasks. Each recipe is copy-paste runnable.

---

## 1. Analyze XHS video → storyboard (no download)

**Use case**: Agent needs video metadata + thumbnail URLs to feed into a video-analysis skill that generates a storyboard script.

```bash
# Get video URL + title + cover (no download, no full state)
xhs note --url "http://xhslink.com/o/16jJJsWzkhC" \
  --fields "title,desc,video_url,image_count,images[0].url_default"
```

**Returns**:
```json
{
  "title": "然后你的人生会像被熨斗熨过一样",
  "desc": "...",
  "video_url": "http://sns-video-v6.xhscdn.com/stream/1/110/258/01e9fece5518425f010370019e0b56e208_258.mp4",
  "image_count": 0,
  "images[0].url_default": null
}
```

**Then**: Feed `video_url` into a video-analysis skill. The thumbnail URL is the first image for video notes (which have 0 images but may have a cover).

---

## 2. Get top-10 trending notes' titles + authors

```bash
xhs feed --fields "feeds[0:10].noteCard.displayTitle,feeds[0:10].noteCard.user.nickname"
```

**Returns**:
```json
{
  "feeds[0:10].noteCard.displayTitle": ["title1", "title2", ..., "title10"],
  "feeds[0:10].noteCard.user.nickname": ["author1", "author2", ..., "author10"]
}
```

---

## 3. Download all images from a note

```bash
xhs note --url <url> --download --media-dir /tmp/xhs_note_media
```

**Saves**:
```
/tmp/xhs_note_media/
├── 6538dbf70000000025021f30_0.jpg
├── 6538dbf70000000025021f30_1.jpg
├── 6538dbf70000000025021f30_2.jpg
├── ...
```

**Note**: For video notes, the video file is also saved (`.mp4`).

---

## 4. Save state once, query many times (skip re-fetch)

```bash
# Step 1: pull state once
STATE_PATH=$(xhs state --url "http://xhslink.com/o/7wUSqwhCGvG" | python3 -c "import json,sys; print(json.load(sys.stdin)['state_path'])")

# Step 2: use same state for multiple atoms
xhs note --url "http://xhslink.com/o/7wUSqwhCGvG" --state "$STATE_PATH"
xhs user --url "http://xhslink.com/o/7wUSqwhCGvG" --state "$STATE_PATH"  # if same page has user
```

**Benefit**: 1 HTTP fetch, 0 re-parses. Useful when the same XHS page has multiple data points (e.g., a user post includes user info).

---

## 5. Resolve short link + classify without fetching

```bash
xhs resolve "http://xhslink.com/o/7wUSqwhCGvG"
```

**Returns**:
```json
{
  "input": "http://xhslink.com/o/7wUSqwhCGvG",
  "type": "note",
  "note_id": "6538dbf70000000025021f30",
  "final_url": "https://www.xiaohongshu.com/discovery/item/6538dbf70000000025021f30?xsec_source=app_share&xsec_token=CBM_...",
  "source": "app_share",
  "xsec_token": "CBM_0yCcAHe5uGBp8mkNlwMJ9qPjMjDGyoAJqdVj-AU5A=",
  "classification": "discovery_item"
}
```

**Use case**: Agent needs to decide downstream behavior (note vs user vs topic) BEFORE committing to a full fetch.

---

## 6. Pull a user profile + archive their first 32 notes' titles

```bash
xhs user --url "https://www.xiaohongshu.com/user/profile/63c6b0ed00000000260102f6" \
  --fields "nickname,red_id,fans_count,notes[*].title"
```

**Returns**:
```json
{
  "nickname": "时从今-",
  "red_id": "272203972",
  "fans_count": "1万+",
  "notes[*].title": ["title1", "title2", ...]
}
```

---

## 7. Filter to image-only notes from home feed

```bash
# Get notes with their image count
xhs feed --fields "feeds[*].id,feeds[*].noteCard.imageCount" \
  | python3 -c "
import json, sys
data = json.load(sys.stdin)
image_only = [nid for nid, ic in zip(data['feeds[*].id'], data['feeds[*].noteCard.imageCount']) if ic > 0]
print('\n'.join(image_only))
"
```

**Then**: Pipe the IDs into batch note extraction.

---

## 8. Compare two XHS notes (engagement only)

```bash
# Note 1
N1=$(xhs note --url <url1> --fields "title,interactInfo.likedCount,interactInfo.commentCount,interactInfo.shareCount,interactInfo.collectedCount")

# Note 2
N2=$(xhs note --url <url2> --fields "title,interactInfo.likedCount,interactInfo.commentCount,interactInfo.shareCount,interactInfo.collectedCount")

# Now the agent compares the two dicts directly
```

---

## 9. Get raw INITIAL_STATE for custom downstream parsing

```bash
# Pull raw state (full 26 top-level keys)
xhs state --url <url> --output /tmp/xhs_state.json

# Then jq / python parsing
jq '.feed.feeds | length' /tmp/xhs_state.json
python3 -c "import json; d=json.load(open('/tmp/xhs_state.json')); print(d['note']['noteDetailMap'])"
```

---

## 10. Pull a video note's metadata for reposting

```bash
# Step 1: get note metadata
xhs note --url <url> --fields "title,desc,video_url,user.nickname"

# Step 2: download video to a known location
VIDEO_URL=$(... extract from step 1 ...)
xhs media "$VIDEO_URL" --media-dir /tmp/xhs_repost

# Step 3: agent now has title + desc + local video for reposting workflow
```

---

## 11. Verify a short link is still valid

```bash
# Just check if it resolves to a 200 (no parse)
xhs fetch "http://xhslink.com/o/7wUSqwhCGvG"
# If status=200 and html_path is set, link is valid.
```

---

## 12. Pull all media URLs from a note (no download)

```bash
xhs note --url <url> --fields "images[*].url_default,images[*].url_pre,video_url"
```

**Returns**:
```json
{
  "images[*].url_default": ["url1", "url2", ...],
  "images[*].url_pre": ["url1_preview", "url2_preview", ...],
  "video_url": null
}
```

**Use case**: Agent wants to pass URLs to another tool (image classifier, content reviewer, etc.) without downloading.

---

*Last updated: 2026-06-27 (v6.0.0)*
