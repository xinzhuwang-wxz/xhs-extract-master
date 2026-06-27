# Field Selector (`--fields`) — xhs-extract-master (v6)

> jq-style dot-path syntax for `--fields` flag, with array indexing / iteration support.

---

## Syntax overview

```
field_spec := field ("," field)*
field      := path | path "[" index_or_iter "]"
path       := identifier ("." identifier)*
index_or_iter := <int> | "*" | "<int>:<int>"  (slice)
```

| Element | Meaning | Example |
|---------|---------|---------|
| `identifier` | Object key | `title`, `interactInfo` |
| `.` | Nested access | `interactInfo.likedCount` |
| `[N]` | Array element at index N | `images[0]` |
| `[]` | Iterate array, return list | `images[].url` |
| `[*]` | Same as `[]` | `feeds[*].id` |
| `[N:M]` | Array slice | `notes[0:10]` |

Multiple fields are comma-separated: `"title,interactInfo.likedCount,images[].url"`

---

## Examples

### Scalar

```bash
xhs note --url <url> --fields "title"
# → "是离愁，别是一番滋味在心头"
```

### Nested

```bash
xhs note --url <url> --fields "interactInfo.likedCount"
# → "804"
```

```bash
xhs note --url <url> --fields "user.nickname"
# → "时从今-"
```

### Array element (single index)

```bash
xhs note --url <url> --fields "images[0].url"
# → "http://sns-webpic-qc.xhscdn.com/.../!nd_dft_.jpg"
```

```bash
xhs note --url <url> --fields "images[2].width"
# → 1080
```

### Array iteration (all elements)

```bash
xhs note --url <url> --fields "images[].url"
# → ["http://...", "http://...", ...]
```

```bash
xhs feed --fields "feeds[*].noteCard.displayTitle"
# → ["title1", "title2", "title3", ...]
```

### Array slice

```bash
xhs feed --fields "feeds[0:10].id"
# → ["id1", "id2", ..., "id10"]
```

```bash
xhs feed --fields "feeds[5:].noteCard.user.nickname"
# → ["author6", "author7", ...]
```

### Multi-field

```bash
xhs note --url <url> --fields "title,interactInfo.likedCount,images[].url"
# →
# {
#   "title": "...",
#   "interactInfo.likedCount": "804",
#   "images[].url": ["http://...", "http://..."]
# }
```

### Deep nesting

```bash
xhs feed --fields "feeds[0].noteCard.cover.urlDefault"
# → "http://sns-webpic-qc.xhscdn.com/.../!nd_dft_.jpg"
```

```bash
xhs note --url <url> --fields "imageList[0].infoList[1].url"
# → "http://..." (WB_DFT scene URL)
```

---

## Edge cases

### Missing key

```bash
# If 'foo' doesn't exist in the data
xhs note --url <url> --fields "foo"
# → null
```

```bash
# If 'images' is missing (video note)
xhs note --url <video_url> --fields "images[].url"
# → null
```

### Out-of-range index

```bash
# If note has 6 images, asking for [10]
xhs note --url <url> --fields "images[10].url"
# → null
```

### Mixed types

```bash
# Some cards are video, some are image
xhs feed --fields "feeds[*].noteCard.video.media.stream.h264.url"
# → [url, null, url, null, ...]  (null for image notes)
```

---

## `--raw-fields` mode

By default, `--fields` operates on the **flattened** output of the atom (e.g., `images` instead of `imageList`, `url_default` instead of `urlDefault`).

Pass `--raw-fields` to use the **raw INITIAL_STATE** paths:

```bash
# Flattened (default)
xhs note --url <url> --fields "images[].url_default"
# → ["http://...", "http://..."]

# Raw
xhs note --url <url> --fields "imageList[].urlDefault" --raw-fields
# → ["http://...", "http://..."]
```

**When to use `--raw-fields`**:
- You need fields not exposed in the flatten (e.g., deep `infoList[2].url`).
- You want the exact INITIAL_STATE structure for downstream parsing.

---

## Performance

| Fields | Time (approx) | Notes |
|--------|---------------|-------|
| 1 field | ~5 ms | Just dict lookup |
| 5 fields | ~10 ms | Multiple lookups |
| `--fields` on full note (~58 fields) | ~30 ms | With flatten |
| `--fields` with `[*]` on 30 feed cards | ~15 ms | Array iteration |

`--fields` always returns **faster** than the full output, since less JSON is serialized.

---

## Implementation (`scripts/atoms/fields.py`)

```python
def _tokenize(path: str) -> List[Tuple[str, str]]:
    """Hand-written tokenizer: avoids regex pitfalls with `.` inside `[]`."""
    # Splits "images[].url" into [("images", "[]"), ("", "."), ("url", "")]
    ...


def _resolve(path: str, obj: Any) -> Any:
    """Walk the path against obj, supporting scalar / array index / iteration."""
    ...


def select_fields(obj: Any, fields_spec: str) -> Any:
    """Main entry: comma-separated paths → filtered dict."""
    fields = [f.strip() for f in fields_spec.split(",") if f.strip()]
    if len(fields) == 1:
        return _resolve(fields[0], obj)
    return {f: _resolve(f, obj) for f in fields}
```

**Why hand-written**: regex on `images[].url` (mix of `.` and `[]`) is fragile. The tokenizer splits on `[]` first, then `.` on the remaining text.

---

*Last updated: 2026-06-27 (v6.0.0)*
