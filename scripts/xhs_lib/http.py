"""
http.py - XHS HTTP 客户端

封装 requests.Session，添加 XHS 公开页面所需的：
  - PC User-Agent
  - Cookie (空，不登录态)
  - Referer (xhs 站内)
  - Accept-Language

agent 无关：纯 stdlib + requests。
"""
import json
from typing import Optional, Tuple
from urllib.parse import urlparse

try:
    import requests
except ImportError:
    requests = None  # type: ignore


# PC 端 Chrome User-Agent
DEFAULT_USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)


class XhsHttpClient:
    """XHS 公开页面 HTTP 客户端

    特点:
      - 不带任何 Cookie（不登录态）
      - 标准 PC User-Agent
      - 自动 follow redirect
      - 5-15s timeout（公开页慢）

    Usage:
        client = XhsHttpClient(timeout=15)
        status, final_url, html = client.get("https://www.xiaohongshu.com/explore")
    """

    def __init__(
        self,
        timeout: int = 15,
        user_agent: Optional[str] = None,
    ):
        if requests is None:
            raise ImportError("requests is required. pip install requests")
        self.timeout = timeout
        self.session = requests.Session()
        self.session.headers.update(
            {
                "User-Agent": user_agent or DEFAULT_USER_AGENT,
                "Accept": (
                    "text/html,application/xhtml+xml,application/xml;q=0.9,"
                    "image/avif,image/webp,*/*;q=0.8"
                ),
                "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
                "Cache-Control": "no-cache",
                "Pragma": "no-cache",
            }
        )

    def get(self, url: str) -> Tuple[int, str, str]:
        """GET 一个 URL

        Args:
            url: 目标 URL

        Returns:
            (status_code, final_url, html_body)
            status_code 是 HTTP 状态码（0 表示网络错误）
        """
        try:
            r = self.session.get(
                url,
                timeout=self.timeout,
                allow_redirects=True,
            )
            return r.status_code, r.url, r.text
        except Exception as e:
            return 0, url, str(e)

    def get_json(self, url: str) -> Tuple[int, str, Optional[dict]]:
        """GET 并尝试解析 JSON"""
        status, final_url, body = self.get(url)
        if status != 200:
            return status, final_url, None
        try:
            return status, final_url, json.loads(body)
        except Exception:
            return status, final_url, None
