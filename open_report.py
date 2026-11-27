# -*- coding: utf-8 -*-
"""
打开测试报告
============
allure 报告是一个前端单页应用（SPA），用 file:// 双击打开时浏览器会因为
安全策略拦截它加载数据，页面可能是空白。所以要用一个本地小服务来打开。

用法：
    python open_report.py

它会：
    1. 在 127.0.0.1:8090 起一个只读的静态服务（不占用 8080，不影响被测系统）；
    2. 自动用默认浏览器打开报告；
    3. 按 Ctrl+C 关闭服务。
"""
from __future__ import annotations

import functools
import http.server
import socketserver
import threading
import time
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent
REPORT_DIR = ROOT / "reports" / "allure-report"


def pick_port(start: int = 8090, end: int = 8099) -> int:
    import socket

    for port in range(start, end + 1):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            if sock.connect_ex(("127.0.0.1", port)) != 0:
                return port
    raise RuntimeError(f"{start}-{end} 端口都被占用了")


def main() -> int:
    index = REPORT_DIR / "index.html"
    if not index.exists():
        print("[ERROR] 还没有测试报告，请先执行：python run.py")
        return 2

    port = pick_port()
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(REPORT_DIR))
    httpd = socketserver.TCPServer(("127.0.0.1", port), handler)
    httpd.allow_reuse_address = True

    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()

    url = f"http://127.0.0.1:{port}/index.html"
    print(f"[OK] 报告服务已启动：{url}")
    print("     浏览器会自动打开；看完了按 Ctrl+C 关闭。")
    webbrowser.open(url)

    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        print("\n[OK] 已关闭报告服务")
    finally:
        httpd.shutdown()
        httpd.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
