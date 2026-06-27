#!/usr/bin/env python3
"""
atom: media - 媒体下载（图片/视频）

Tier 1 原子能力。给定媒体 URL 或 XHS file_id，下载到本地。**不抓 XHS 页面**。

Input:
  url (positional, required): 完整 URL（含 http://） 或 XHS file_id
  --kind: image|video (auto-detect by extension if not specified)

Output (JSON to stdout):
  {
    "input": "...",
    "kind": "image|video",
    "local_path": "/tmp/xhs_media/20260627_xxx.jpg",
    "bytes": 320184,
    "status": 200,
    "content_type": "image/jpeg"
  }

Usage:
  python3 scripts/atoms/media.py "http://sns-img-qc.xhscdn.com/..."
  python3 scripts/atoms/media.py "1040g2sg30ql67t1bgkdg5p5m7e92k5gbq2fa590"  # file_id
  python3 scripts/atoms/media.py <url> --output /tmp/my.jpg
  python3 scripts/atoms/media.py <url> --media-dir /tmp/xhs_media
"""
import argparse
import json
import sys
import time
import re
import requests
from pathlib import Path

SCRIPTS_DIR = Path(__file__).parent.parent
sys.path.insert(0, str(SCRIPTS_DIR))

DEFAULT_UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
)

# file_id → 默认 XHS CDN URL prefix
XHS_FILE_ID_HOSTS = {
    "image": "http://sns-img-qc.xhscdn.com/",
    "video": "http://sns-video-qc.xhscdn.com/",
}


def _detect_kind(input_str: str) -> str:
    """根据 URL 后缀或 file_id 形式判断 image/video"""
    if input_str.startswith("http"):
        lower = input_str.lower()
        if any(ext in lower for ext in [".mp4", ".mov", ".webm", "/video", "video-stream"]):
            return "video"
        if any(ext in lower for ext in [".mp3", ".aac", "/audio"]):
            return "audio"
        return "image"
    # file_id: 24位 hex + (g)xxxxx (image) 或 (v)xxxxx (video)
    if "v" in input_str[:4].lower() or "video" in input_str.lower():
        return "video"
    return "image"


def _extension(input_str: str, kind: str) -> str:
    """根据 URL/file_id 推断扩展名"""
    if input_str.startswith("http"):
        m = re.search(r"\.(jpg|jpeg|png|gif|webp|mp4|mov|webm|mp3|aac)(\?|$)", input_str.lower())
        if m:
            return "." + m.group(1)
    return {  # 默认
        "image": ".jpg",
        "video": ".mp4",
        "audio": ".mp3",
    }.get(kind, ".bin")


def download(
    input_str: str,
    media_dir: str = "/tmp/xhs_media",
    timeout: int = 30,
) -> dict:
    """下载媒体到本地

    Args:
        input_str: URL 或 XHS file_id
        media_dir: 保存目录
        timeout: HTTP 超时秒数

    Returns:
        dict with keys: input, kind, local_path, bytes, status, content_type
    """
    Path(media_dir).mkdir(parents=True, exist_ok=True)

    kind = _detect_kind(input_str)
    ext = _extension(input_str, kind)

    # 拼 URL（file_id 走 XHS CDN）
    if input_str.startswith("http"):
        url = input_str
    else:
        host = XHS_FILE_ID_HOSTS.get(kind, XHS_FILE_ID_HOSTS["image"])
        url = host + input_str

    ts = time.strftime("%Y%m%d_%H%M%S")
    suffix = ""
    if "/" in url:
        last = url.split("?")[0].rstrip("/").split("/")[-1]
        if last and len(last) < 64:
            suffix = f"_{last[:48]}"
    fname = f"{ts}{suffix}{ext}"
    local_path = str(Path(media_dir) / fname)

    headers = {"User-Agent": DEFAULT_UA, "Referer": "https://www.xiaohongshu.com/"}
    resp = requests.get(url, headers=headers, timeout=timeout, allow_redirects=True)
    status = resp.status_code
    content_type = resp.headers.get("Content-Type", "")
    body = resp.content

    if status == 200 and body:
        Path(local_path).write_bytes(body)

    return {
        "input": input_str,
        "kind": kind,
        "url": url,
        "local_path": local_path if status == 200 else None,
        "bytes": len(body),
        "status": status,
        "content_type": content_type,
    }


def main():
    parser = argparse.ArgumentParser(
        description="下载 XHS 媒体（图片/视频/音频）到本地"
    )
    parser.add_argument("url", help="媒体 URL 或 XHS file_id")
    parser.add_argument(
        "--media-dir", default="/tmp/xhs_media",
        help="保存目录（默认 /tmp/xhs_media）"
    )
    parser.add_argument(
        "--output", help="结果 JSON 输出文件（默认 stdout）"
    )
    args = parser.parse_args()

    try:
        result = download(args.url, media_dir=args.media_dir)
    except Exception as e:
        print(f"[!] download 失败: {e}", file=sys.stderr)
        sys.exit(1)

    if result["status"] != 200:
        print(
            f"[!] HTTP {result['status']} | url={result['url'][:120]}",
            file=sys.stderr,
        )
    else:
        print(
            f"[✓] {result['kind']} → {result['local_path']} "
            f"({result['bytes']} bytes)",
            file=sys.stderr,
        )

    text = json.dumps(result, ensure_ascii=False, indent=2, default=str)
    if args.output:
        with open(args.output, "w", encoding="utf-8") as f:
            f.write(text)
        print(f"[*] saved to {args.output}", file=sys.stderr)
    else:
        print(text)


if __name__ == "__main__":
    main()
