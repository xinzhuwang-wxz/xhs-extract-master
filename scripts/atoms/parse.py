#!/usr/bin/env python3
"""
atom: parse - INITIAL_STATE 解析

Tier 1 原子能力。给定本地 HTML 文件路径，提取 window.__INITIAL_STATE__ 并保存为 JSON。
**不抓页面，不提取 note/user 等具体数据**。

Input:
  html_path (positional, required): 本地 HTML 文件路径
  OR
  --url URL: 自动 fetch 后再 parse（用 fetch 原子）

Output (JSON to stdout):
  {
    "html_path": "...",
    "state_path": "/tmp/xhs_state/20260627_xxx.json",
    "state_size": 42180,
    "top_keys": ["feed", "note", "user", ...],
    "has_feed": true,
    "has_note": true,
    "has_user": false,
    "raw": {...}  # 完整 state（agent 可用 jq 处理）
  }

Usage:
  python3 scripts/atoms/parse.py /tmp/xhs_html/xxx.html
  python3 scripts/atoms/parse.py /tmp/xhs_html/xxx.html --state-dir /tmp/xhs_state
  python3 scripts/atoms/parse.py --url "https://www.xiaohongshu.com/user/profile/xxx"
"""
import argparse
import json
import sys
import time
from pathlib import Path

SCRIPTS_DIR = Path(__file__).parent.parent
sys.path.insert(0, str(SCRIPTS_DIR))

from xhs_lib.state import parse_initial_state
from atoms.fetch import fetch as atom_fetch


def parse(html_path: str, state_dir: str = "/tmp/xhs_state") -> dict:
    """从本地 HTML 解析 INITIAL_STATE

    Args:
        html_path: HTML 文件路径
        state_dir: state JSON 保存目录

    Returns:
        dict with keys: html_path, state_path, state_size, top_keys,
                        has_feed, has_note, has_user, raw
    """
    html = Path(html_path).read_text(encoding="utf-8", errors="ignore")
    state = parse_initial_state(html)

    if state is None:
        return {
            "html_path": html_path,
            "state_path": None,
            "state_size": 0,
            "top_keys": [],
            "has_feed": False,
            "has_note": False,
            "has_user": False,
            "raw": None,
            "_error": "no_initial_state",
        }

    Path(state_dir).mkdir(parents=True, exist_ok=True)
    ts = time.strftime("%Y%m%d_%H%M%S")
    suffix = Path(html_path).stem.split("_", 1)[-1][:32] if "_" in Path(html_path).stem else ""
    fname = f"{ts}{('_' + suffix) if suffix else ''}.json"
    state_path = str(Path(state_dir) / fname)

    state_text = json.dumps(state, ensure_ascii=False, indent=2, default=str)
    Path(state_path).write_text(state_text, encoding="utf-8")

    top_keys = list(state.keys()) if isinstance(state, dict) else []
    return {
        "html_path": html_path,
        "state_path": state_path,
        "state_size": len(state_text),
        "top_keys": top_keys,
        "has_feed": "feed" in state,
        "has_note": "note" in state,
        "has_user": "user" in state,
        "raw": state,
    }


def main():
    parser = argparse.ArgumentParser(
        description="从 HTML 解析 XHS INITIAL_STATE → JSON"
    )
    parser.add_argument("html_path", nargs="?", help="HTML 文件路径")
    parser.add_argument(
        "--url",
        help="XHS URL（先 fetch 再 parse，2-in-1）"
    )
    parser.add_argument(
        "--state-dir", default="/tmp/xhs_state",
        help="state JSON 保存目录（默认 /tmp/xhs_state）"
    )
    parser.add_argument(
        "--no-raw", action="store_true",
        help="不输出 raw state（只输出元数据，省 stdout 空间）"
    )
    parser.add_argument("--output", help="结果 JSON 输出文件")
    args = parser.parse_args()

    if not args.html_path and not args.url:
        print("[!] 需要 html_path 或 --url", file=sys.stderr)
        sys.exit(1)

    # Auto-detect: 如果 positional 是 URL（包含 :// 或以 http 开头），自动当 --url 处理
    if args.html_path and not args.url and (
        args.html_path.startswith("http://")
        or args.html_path.startswith("https://")
        or "://" in args.html_path
    ):
        args.url = args.html_path
        args.html_path = None

    try:
        if args.url:
            print(f"[*] fetch {args.url}", file=sys.stderr)
            fetch_result = atom_fetch(args.url)
            if fetch_result["status"] != 200:
                print(
                    f"[!] fetch 失败: HTTP {fetch_result['status']}",
                    file=sys.stderr
                )
                sys.exit(1)
            html_path = fetch_result["html_path"]
        else:
            html_path = args.html_path

        result = parse(html_path, state_dir=args.state_dir)
        if args.no_raw:
            result["raw"] = None
    except Exception as e:
        print(f"[!] parse 失败: {e}", file=sys.stderr)
        sys.exit(1)

    if result.get("_error"):
        print(f"[!] {result['_error']}", file=sys.stderr)

    text = json.dumps(result, ensure_ascii=False, indent=2, default=str)
    if args.output:
        with open(args.output, "w", encoding="utf-8") as f:
            f.write(text)
        print(f"[*] saved to {args.output}", file=sys.stderr)
    else:
        print(text)


if __name__ == "__main__":
    main()
