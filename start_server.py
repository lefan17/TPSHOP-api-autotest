# -*- coding: utf-8 -*-
"""
启动/停止被测系统（TPSHOP + PHP 内置服务器）
============================================
用法：
    python start_server.py          启动（后台隐藏窗口，不弹黑框）
    python start_server.py --stop   停止
    python start_server.py --status 查看状态

为什么要这个脚本？
被测项目是 PHP 写的，跑接口测试前必须先有一个能访问的 HTTP 服务。
PHP 自带内置服务器（php -S），不需要装 Nginx/Apache，适合本地测试。
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
import time
from pathlib import Path

# 环境依赖优先，_libs 仅作末位回退；让 bundled CI 的启动/停止步骤也能导入 requests。
ROOT = Path(__file__).resolve().parent
BUNDLED_LIBS = ROOT / "_libs"
if BUNDLED_LIBS.exists():
    sys.path.append(str(BUNDLED_LIBS))

import requests

HOST = os.getenv("TPSHOP_HOST", "127.0.0.1")
PORT = int(os.getenv("TPSHOP_PORT", "8080"))
BASE_URL = f"http://{HOST}:{PORT}"
APP_DIR = ROOT / "_app" / "www"
PHP_EXE = ROOT / "_runtime" / "php74" / "php.exe"
PHP_INI = ROOT / "_runtime" / "php74" / "php.ini"
PHP_EXT_DIR = ROOT / "_runtime" / "php74" / "ext"
PHP_ERROR_LOG = ROOT / "_runtime" / "php-error.log"
PHP_SESSION_DIR = ROOT / "_runtime" / "php-session"
PID_FILE = ROOT / "_runtime" / ("server.pid" if PORT == 8080 else f"server-{PORT}.pid")
LOG_FILE = ROOT / "_runtime" / ("php-server.log" if PORT == 8080 else f"php-server-{PORT}.log")


def is_up() -> bool:
    """确认目标端口是真正的 TPSHOP，而不是 Vite 等其他 HTTP 服务。"""
    try:
        resp = requests.get(BASE_URL + "/index.php?s=/Mobile/Goods/ajax_category", timeout=3)
        return resp.status_code == 200 and isinstance(resp.json(), (dict, list))
    except Exception:
        return False


def start() -> int:
    if is_up():
        print(f"[OK] 服务已在运行：{BASE_URL}")
        return 0
    for path, desc in ((APP_DIR, "被测项目目录"), (PHP_EXE, "PHP 可执行文件")):
        if not path.exists():
            print(f"[ERROR] 找不到{desc}：{path}")
            return 2

    creationflags = 0
    if sys.platform == "win32":
        # CREATE_NO_WINDOW：后台隐藏窗口启动，不打扰用户
        creationflags = subprocess.CREATE_NO_WINDOW

    PHP_SESSION_DIR.mkdir(parents=True, exist_ok=True)

    cmd = [
        str(PHP_EXE),
        "-c", str(PHP_INI),
        "-d", f"extension_dir={PHP_EXT_DIR.as_posix()}",
        "-d", f"error_log={PHP_ERROR_LOG.as_posix()}",
        "-d", f"session.save_path={PHP_SESSION_DIR.as_posix()}",
        "-S", f"{HOST}:{PORT}",
        str(APP_DIR / "router.php"),
    ]
    with open(LOG_FILE, "ab") as log:
        proc = subprocess.Popen(
            cmd,
            cwd=str(APP_DIR),
            stdout=log,
            stderr=log,
            creationflags=creationflags,
        )
    PID_FILE.write_text(str(proc.pid), encoding="utf-8")
    print(f"[..] 正在启动 PHP 内置服务器（PID {proc.pid}），日志：{LOG_FILE}")

    for _ in range(20):
        if is_up():
            print(f"[OK] 启动成功：{BASE_URL}")
            return 0
        time.sleep(0.5)
    print("[ERROR] 启动超时，请查看日志：", LOG_FILE)
    return 1


def stop() -> int:
    if not PID_FILE.exists():
        print("[WARN] 没有找到 PID 文件，服务可能不是本脚本启动的")
        return 1
    pid = int(PID_FILE.read_text(encoding="utf-8").strip())
    subprocess.run(["taskkill", "/PID", str(pid), "/F"], capture_output=True)
    PID_FILE.unlink(missing_ok=True)
    print(f"[OK] 已停止服务（PID {pid}）")
    return 0


def status() -> int:
    print(f"服务状态：{'运行中' if is_up() else '未启动'}  {BASE_URL}")
    return 0 if is_up() else 1


def main() -> int:
    parser = argparse.ArgumentParser(description="启动/停止 TPSHOP 被测服务")
    parser.add_argument("--stop", action="store_true", help="停止服务")
    parser.add_argument("--status", action="store_true", help="查看状态")
    args = parser.parse_args()

    if args.stop:
        return stop()
    if args.status:
        return status()
    return start()


if __name__ == "__main__":
    raise SystemExit(main())
