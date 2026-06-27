# xhs-extract-master

> XHS (小红书 / Xiaohongshu) data extraction — atomic, composable, agent-first.

9 independent **atoms** (`resolve` / `fetch` / `parse` / `media` + `note` / `user` /
`feed` / `search` / `topic`) that each emit JSON. No login, no API key, and no
third-party dependency required for the core path — it whitewipes 5 public URL
patterns via `INITIAL_STATE` parsing plus `mnsv2` `X-s` signing (xhshow,
reverse-engineered).

Version `6.1.1` · Python `>=3.8` · License **MIT**

## Install

The only hard dependency is `requests`:

```bash
pip install "requests>=2.25.0"
```

## Quick start

```bash
# CLI entry point
scripts/xhs --help

# v4-compatible extractor
python scripts/xiaohongshu_extract.py

# v5 public scraper
python scripts/xhs_public_scraper.py
```

## Layout

| Path | What |
| --- | --- |
| `scripts/xhs` | CLI entry point |
| `scripts/atoms/` | The 9 composable atoms |
| `scripts/xhs_lib/` | Python API (clients, state, urls, types) |
| `scripts/_xhshow_lib/` | Reverse-engineered `mnsv2` signing core |
| `references/` | Field reference, recipes, URL patterns, limits |
| `examples/` | Sample JSON outputs (note / user / topic / home) |
| `SKILL.md` | Full skill documentation |
| `CHANGELOG.md` | Version history |

## Optional API enhancement

Third-party APIs are **optional** — never a dependency. When configured they
enhance results; when absent the tool silently falls back to the public path.

- `TIKHUB_API_KEY` → TikHub
- `REDFOX_API_KEY` → 红狐数据 (Redfox)

Keys are read from environment variables or `~/.config/xhs/keys.json`
(`{"tikhub": "...", "redfox": "..."}`). **Never commit your keys.**

## License

[MIT](LICENSE) © 2026 Chin-Zhu Wang
