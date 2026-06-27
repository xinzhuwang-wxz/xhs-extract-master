#!/usr/bin/env python3
"""
atom: fetch - HTML 抓取

Tier 1 原子能力。给定 XHS URL，把 HTML 保存到本地。**不解析** INITIAL_STATE。

Input:
  url (positional, required): XHS URL

Output (JSON to stdout):
  {
    "input_url": "...",
    "final_url": "...",
    "status": 200,
    "html_path": "/tmp/xhs_html/20260627_xxx.html",
    "bytes": 482910,
    "duration_ms": 312
  }

Usage:
  python3 scripts/atoms/fetch.py "https://www.xiaohongshu.com/user/profile/5f0a..."
  python3 scripts/atoms/fetch.py <url> --output /tmp/my.html
  python3 scripts/atoms/fetch.py <url> --html-dir /tmp/xhs_html
"""
import argparse
import json
import sys
import time
from pathlib import Path

SCRIPTS_DIR = Path(__file__).parent.parent
sys.path.insert(0, str(SCRIPTS_DIR))

from xhs_lib.http import XhsHttpClient


def fetch(url: str, html_dir: str = "/tmp/xhs_html") -> dict:
    """抓 URL HTML 保存到本地

    Args:
        url: 任意 XHS URL
        html_dir: HTML 保存目录

    Returns:
        dict with keys: input_url, final_url, status, html_path, bytes, duration_ms
    """
    Path(html_dir).mkdir(parents=True, exist_ok=True)

    client = XhsHttpClient(timeout=15)
    t0 = time.time()
    status, final_url, html = client.get(url)
    duration_ms = int((time.time() - t0) * 1000)

    # 文件名：timestamp + final_url 末段
    ts = time.strftime("%Y%m%d_%H%M%S")
    suffix = ""
    if "/" in final_url:
        last = final_url.rstrip("/").split("/")[-1].split("?")[0]
        if last and len(last) < 64:
            suffix = f"_{last[:32]}"
    fname = f"{ts}{suffix}.html"
    html_path = str(Path(html_dir) / fname)

    with open(html_path, "w", encoding="utf-8") as f:
        f.write(html)

    return {
        "input_url": url,
        "final_url": final_url,
        "status": status,
        "html_path": html_path,
        "bytes": len(html),
        "duration_ms": duration_ms,
    }


def main():
    parser = argparse.ArgumentParser(
        description="抓 XHS URL HTML 到本地（不解析）"
    )
    parser.add_argument("url", help="XHS URL")
    parser.add_argument(
        "--html-dir", default="/tmp/xhs_html",
        help="HTML 保存目录（默认 /tmp/xhs_html）"
    )
    parser.add_argument(
        "--output", help="结果 JSON 输出文件（默认 stdout）"
    )
    args = parser.parse_args()

    try:
        result = fetch(args.url, html_dir=args.html_dir)
    except Exception as e:
        print(f"[!] fetch 失败: {e}", file=sys.stderr)
        sys.exit(1)

    if result["status"] != 200:
        print(
            f"[!] HTTP {result['status']} | final={result['final_url'][:120]}",
            file=sys.stderr,
        )
        # 还是输出结果（agent 可以看到 error）

    text = json.dumps(result, ensure_ascii=False, indent=2, default=str)
    if args.output:
        with open(args.output, "w", encoding="utf-8") as f:
            f.write(text)
        print(f"[*] saved to {args.output}", file=sys.stderr)
    else:
        print(text)


if __name__ == "__main__":
    main()
