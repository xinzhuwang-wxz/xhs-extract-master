#!/usr/bin/env python3
"""
xhs_signer.py — XHS X-s / X-s-common / X-t / X-t / X-rap-param / XYW 签名生成器

基于 Cloxl/xhshow (MIT License, https://github.com/Cloxl/xhshow) 的纯算法实现
白嫖路径 B 落地：把 xhshow 库整合进 V4 技能，无需登录态即可生成 XHS API 完整签名头。

核心能力：
1. **a1 生成**：`Xhshow.generate_a1()` 客户端生成 52 位 a1（不依赖登录）
2. **XYS 签名**：`client.sign_headers_get/post(...)` 生成 XYS_ 完整签名（mnsv2 = 144 字节 payload → RC4 → 自定义 Base64 → JSON 包装）
3. **XYW 签名**（2026-03+ 强制）：`sign_format='xyw'` AES-128-CBC 路径，调数据接口（user_posted 等）必须
4. **x-s-common**：`client.sign_xs_common(cookie_dict)` 独立生成
5. **x-rap-param**：`x_rap=True` 风控头（feed/搜索/笔记发布接口需要）
6. **解码验证**：`client.decode_xs("XYS_...")` 反解验证 X-s 是否对

来源：fetch_web http://m.toutiao.com/group/7618904572316910090/ + http://m.toutiao.com/group/7621860797836313115/
     git clone https://gitcode.com/gh_mirrors/xh/xhshow.git

限制：
- 算法白嫖成功，但 XHS 服务端**可能**校验登录态 / TLS 指纹 / 风控
- 调通 XHS API 实际取决于服务端校验，不在算法本身
- 纯算库无 Node.js 依赖，无浏览器依赖
- 解码 X-s 是为了**验证我们抓的 45 对数据**，不保证 X-s 真有效
"""
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

# 让 wrapper 能 import 内部的 _xhshow_lib 包
_LIB_DIR = Path(__file__).parent / "_xhshow_lib"
if str(_LIB_DIR.parent) not in sys.path:
    sys.path.insert(0, str(_LIB_DIR.parent))

# 优先用 pip 装的 xhshow（更标准），fallback 到内置 _xhshow_lib
try:
    from xhshow import Xhshow, SessionManager  # type: ignore
    _LIB_SOURCE = "pip:xhshow"
except ImportError:
    from _xhshow_lib.client import Xhshow  # type: ignore
    from _xhshow_lib.session import SessionManager  # type: ignore
    _LIB_SOURCE = "vendored:_xhshow_lib"


__all__ = [
    "XhsSigner",
    "sign_xs",
    "sign_xyw",
    "generate_a1",
    "generate_web_id",
    "decode_xs",
    "LIB_SOURCE",
]


def LIB_SOURCE() -> str:  # type: ignore[no-redef]
    return _LIB_SOURCE


def generate_a1() -> str:
    """生成 52 位 a1 cookie（客户端算法，不依赖登录态）"""
    return Xhshow.generate_a1()


def generate_web_id(a1: str) -> str:
    """由 a1 生成 32 位 web_id（MD5 算法）"""
    return Xhshow.generate_web_id(a1)


def decode_xs(xs: str) -> dict:
    """反解 XYS_ 签名：返回 {x0, x1, x2, x3, x4}"""
    client = Xhshow()
    return client.decode_xs(xs)


class XhsSigner:
    """
    XHS 签名生成器（白嫖路径 B 落地版）

    用法：
        signer = XhsSigner()
        a1 = signer.generate_a1()                          # 客户端生成
        cookies = {"a1": a1, "webId": signer.generate_web_id(a1)}

        # 调非数据接口（XYS_ 格式）
        headers = signer.sign_get(
            uri="/api/sns/web/v1/search/notes",
            cookies=cookies,
            params={"keyword": "AI"},
        )

        # 调数据接口（XYW_ 格式，2026-03+ 强制）
        headers = signer.sign_get(
            uri="/api/sns/web/v1/user_posted",
            cookies=cookies,
            params={"num": "30", "user_id": "..."},
            sign_format="xyw",
        )

        # feed/搜索/笔记发布接口需要 x_rap=True
        headers = signer.sign_post(
            uri="/api/sns/web/v1/feed",
            cookies=cookies,
            payload={"source_note_id": "..."},
            x_rap=True,
        )
    """

    def __init__(self, auto_generate_a1: bool = True):
        """
        Args:
            auto_generate_a1: 是否自动生成 a1（默认 True，白嫖模式）
        """
        self.client = Xhshow()
        self.a1 = Xhshow.generate_a1() if auto_generate_a1 else None
        self.web_id = Xhshow.generate_web_id(self.a1) if self.a1 else None
        self._session = SessionManager()

    @property
    def cookies(self) -> dict:
        """当前默认 cookies（含生成的 a1 + web_id + 占位 web_session）"""
        if not self.a1:
            return {}
        return {
            "a1": self.a1,
            "webId": self.web_id,
            # web_session 服务端校验时会卡；可设为空让服务端自行生成
            "web_session": "04000placeholder",
        }

    def sign_get(
        self,
        uri: str,
        cookies: dict | None = None,
        params: dict | None = None,
        sign_format: str = "xys",
        user_id: str | None = None,
        x_rap: bool = False,
        timestamp: float | None = None,
    ) -> dict:
        """生成 GET 请求签名头"""
        return self.client.sign_headers_get(
            uri=uri,
            cookies=cookies or self.cookies,
            params=params,
            sign_format=sign_format,  # type: ignore[arg-type]
            user_id=user_id,
            x_rap=x_rap,
            timestamp=timestamp,
            session=self._session,
        )

    def sign_post(
        self,
        uri: str,
        cookies: dict | None = None,
        payload: dict | None = None,
        sign_format: str = "xys",
        user_id: str | None = None,
        x_rap: bool = False,
        timestamp: float | None = None,
    ) -> dict:
        """生成 POST 请求签名头"""
        return self.client.sign_headers_post(
            uri=uri,
            cookies=cookies or self.cookies,
            payload=payload,
            sign_format=sign_format,  # type: ignore[arg-type]
            user_id=user_id,
            x_rap=x_rap,
            timestamp=timestamp,
            session=self._session,
        )

    def verify_xs(self, xs: str) -> dict:
        """反解 XYS_ 签名"""
        return self.client.decode_xs(xs)


# === CLI: 快速生成 X-s 用于 curl 调 XHS API ===

def _cli_get(uri: str, a1: str, params: dict | None = None, sign_format: str = "xys") -> None:
    signer = XhsSigner(auto_generate_a1=False)
    cookies = {"a1": a1, "webId": Xhshow.generate_web_id(a1)}
    headers = signer.sign_get(uri=uri, cookies=cookies, params=params, sign_format=sign_format)
    print(json.dumps(headers, indent=2, ensure_ascii=False))


def _cli_decode(xs: str) -> None:
    signer = XhsSigner(auto_generate_a1=False)
    print(json.dumps(signer.verify_xs(xs), indent=2, ensure_ascii=False))


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(
        description="XHS X-s 签名生成器 (白嫖路径 B 落地版)",
    )
    parser.add_argument("--info", action="store_true", help="打印 xhshow 库信息")
    parser.add_argument("--generate-a1", action="store_true", help="生成 52 位 a1")
    parser.add_argument("--decode", type=str, metavar="XYS_...", help="反解 XYS_ 签名")
    parser.add_argument("--get", type=str, metavar="URI", help="生成 GET X-s")
    parser.add_argument("--a1", type=str, default=None, help="a1 值（默认自动生成）")
    parser.add_argument("--sign-format", type=str, default="xys", choices=["xys", "xyw"], help="签名格式")
    parser.add_argument(
        "--params", type=str, default="{}", help="GET 参数（JSON 字符串）",
    )

    args = parser.parse_args()

    if args.info:
        print(f"lib source: {_LIB_SOURCE}")
        print(f"a1 charset: 52 chars (客户端生成)")
        print(f"XYS path: mns0301_ 256 字节 base64")
        print(f"XYW path: 2026-03+ 强制，AES-128-CBC")
    elif args.generate_a1:
        a1 = Xhshow.generate_a1()
        print(f"a1: {a1}")
        print(f"web_id: {Xhshow.generate_web_id(a1)}")
    elif args.decode:
        _cli_decode(args.decode)
    elif args.get:
        params = json.loads(args.params)
        _cli_get(args.get, args.a1 or Xhshow.generate_a1(), params, args.sign_format)
    else:
        parser.print_help()
