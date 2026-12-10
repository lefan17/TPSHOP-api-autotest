# -*- coding: utf-8 -*-
"""
一键运行入口
============
为什么不用直接敲 pytest？
初学者只要记住一条命令：

    python run.py

它会自动完成 4 件事：
    1. 打印当前环境信息（被测地址、测试账号、数据库），方便截图写报告；
    2. 检查被测系统是否启动（没启动会直接告诉你怎么启动，而不是 30 条用例全红）；
    3. 调用 pytest 执行用例（可以带参数，例如 python run.py -m smoke）；
    4. 把 allure 结果生成 HTML 报告，并打印报告路径。

常用示例：
    python run.py                     # 跑全部用例
    python run.py -m smoke            # 只跑冒烟用例
    python run.py -k login            # 只跑名字里带 login 的用例
    python run.py testcases/test_cart.py   # 只跑购物车模块
    python run.py --no-report         # 不生成 allure 报告（只看终端结果）
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
# 依赖装在项目内的 _libs 目录（本机 pip 受限，见 README），这里手动加进搜索路径
sys.path.insert(0, str(ROOT / "_libs"))
sys.path.insert(0, str(ROOT))

import pytest  # noqa: E402
import requests  # noqa: E402

from config.settings import cfg  # noqa: E402


def banner() -> None:
    print("=" * 78)
    print(" TPSHOP 商城接口自动化测试")
    print("=" * 78)
    print(f" 当前环境    : {cfg.env}")
    print(f" 被测地址    : {cfg.base_url}")
    print(f" 测试账号    : {cfg.account['username']}")
    print(f" 数据库      : {cfg.db.get('host')}:{cfg.db.get('port')}/{cfg.db.get('name')}")
    print("=" * 78)


def wait_service(timeout: int = 20) -> bool:
    """等被测系统起来；最多等 timeout 秒。"""
    import time

    url = cfg.url("/")
    for i in range(timeout):
        try:
            resp = requests.get(url, timeout=3)
            if resp.status_code in (200, 301, 302):
                print(f"[OK] 被测系统可访问：{url}（HTTP {resp.status_code}）")
                return True
        except Exception:
            pass
        if i == 0:
            print(f"[..] 正在等待被测系统启动：{url}")
        time.sleep(1)
    print(f"[ERROR] 无法访问被测系统：{url}")
    print("        请先在项目根目录执行 python start_server.py 启动 TPSHOP（php 内置服务器）。")
    return False


def build_allure(results_dir: Path, report_dir: Path) -> Path | None:
    """调用 allure 命令把结果目录生成可读的 HTML 报告。"""
    if not results_dir.exists() or not any(results_dir.iterdir()):
        print("[WARN] 没有 allure 结果，跳过报告生成")
        return None

    import shutil

    allure_cmd = shutil.which("allure") or "allure"
    # Windows 上 npm 安装的 allure 是 .cmd 批处理，必须经 cmd /c 调用
    cmd = [allure_cmd, "generate", str(results_dir), "-o", str(report_dir)]
    if str(allure_cmd).lower().endswith((".cmd", ".bat")):
        cmd = ["cmd", "/c"] + cmd

    # allure 3.x 没有 --clean 参数，先自己删掉旧报告目录
    shutil.rmtree(report_dir, ignore_errors=True)
    try:
        subprocess.run(
            cmd,
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        index = report_dir / "index.html"
        print(f"[OK] 报告已生成：{index}")
        return index
    except (FileNotFoundError, OSError):
        print("[WARN] 未安装 allure 命令，跳过报告生成（结果仍在 reports/allure-results）")
    except subprocess.CalledProcessError as exc:
        print(f"[WARN] allure 生成失败（退出码 {exc.returncode}），结果仍在 reports/allure-results")
    return None


def main() -> int:
    args = sys.argv[1:]
    banner()

    if not wait_service():
        return 2

    # --no-report 是 run.py 自己的参数，不能传给 pytest，先摘掉
    want_report = True
    if "--no-report" in args:
        args = [a for a in args if a != "--no-report"]
        want_report = False

    pytest_args = ["testcases", "-p", "no:cacheprovider"] + args
    print(f"\n[RUN] pytest {' '.join(pytest_args)}\n")
    code = pytest.main(pytest_args)

    if want_report:
        build_allure(ROOT / "reports" / "allure-results", ROOT / "reports" / "allure-report")

    print("\n" + "=" * 78)
    print(f" 执行结束，退出码 {code}（0=全部通过，1=有失败，5=没有收集到用例）")
    print("=" * 78)
    return int(code)


if __name__ == "__main__":
    raise SystemExit(main())
