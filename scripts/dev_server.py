#!/usr/bin/env python3
"""Local static server for development with cache disabled."""

from __future__ import annotations

import argparse
import os
import platform
import subprocess
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer


class NoCacheHTTPRequestHandler(SimpleHTTPRequestHandler):
    """Serve static files while disabling browser/proxy cache."""

    def end_headers(self) -> None:
        self.send_header("Cache-Control", "no-store, no-cache, must-revalidate, max-age=0")
        self.send_header("Pragma", "no-cache")
        self.send_header("Expires", "0")
        super().end_headers()

    def send_head(self):
        # Ignore conditional requests so local development always gets fresh content.
        for header_name in ("If-Modified-Since", "If-None-Match"):
            if header_name in self.headers:
                del self.headers[header_name]
        return super().send_head()


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run local static server with cache disabled")
    parser.add_argument("port", nargs="?", type=int, default=8000, help="Port to listen on")
    parser.add_argument("--host", default="0.0.0.0", help="Host/IP to bind")
    return parser.parse_args()


def detect_wsl_ip() -> str | None:
    """在 WSL 里返回 Windows 可访问的地址；非 WSL 返回 None。"""
    if "microsoft" not in platform.release().lower():
        return None
    try:
        out = subprocess.run(
            ["hostname", "-I"], capture_output=True, text=True, timeout=3
        ).stdout.split()
    except (OSError, subprocess.SubprocessError):
        return None
    return out[0] if out else None


def print_access_urls(port: int) -> None:
    wsl_ip = detect_wsl_ip()
    if wsl_ip:
        # WSL2 的 localhost 端口转发有时不生效（端口落在 Hyper-V 保留区间、
        # 或转发规则未建立），此时只能通过 WSL 自身的地址访问。
        print(f"访问地址: http://{wsl_ip}:{port}/index.html   (WSL 直连，推荐)")
        print(f"备用地址: http://localhost:{port}/index.html   (需 localhost 转发生效)")
    else:
        print(f"访问地址: http://localhost:{port}/index.html")


def main() -> None:
    args = parse_args()
    root_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    os.chdir(root_dir)

    server = ThreadingHTTPServer((args.host, args.port), NoCacheHTTPRequestHandler)

    print("=" * 42)
    print("  个人简历本地开发服务器（禁缓存）")
    print("=" * 42)
    print(f"项目目录: {os.getcwd()}")
    print_access_urls(args.port)
    print("按 Ctrl+C 停止服务器")
    print("=" * 42)

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n服务器已停止")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
