# xhs-extract-master

> XHS (小红书 / Xiaohongshu) data extraction — atomic, composable, agent-first.

## 项目简介

**xhs-extract-master** 是一个小红书（XHS）公开数据提取工具，设计上**原子化、可组合、面向 Agent**。它把抓取能力拆成 9 个互相独立的「原子」（`resolve` / `fetch` / `parse` / `media` + `note` / `user` / `feed` / `search` / `topic`），每个原子各管一件事、单独可用，统一输出 JSON，方便自由拼装成你需要的流程。

核心路径**无需登录、无需 API Key、无需任何第三方依赖**：通过解析页面的 `INITIAL_STATE` 数据，配合逆向得到的 `mnsv2` `X-s` 签名（来自 xhshow），即可使用 5 种公开 URL 模式的数据（笔记 / 用户 / 信息流 / 搜索 / 话题），覆盖约 580 个字段。TikHub、红狐等第三方 API 只是**可选增强**——配了就用、没配自动降级，永远不是硬依赖。仅依赖 `requests` 一个库，适合在脚本或 AI Agent 工作流中直接调用。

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
