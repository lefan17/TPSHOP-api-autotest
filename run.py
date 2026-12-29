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


# 这些是 pytest 自己的「只看不跑」选项：显式传入时不必等被测服务，也不用生成报告。
_INFO_OPTIONS = ("--collect-only", "--co", "--help", "-h", "--version")


def split_run_args(args: list[str]) -> tuple[list[str], bool, bool, bool]:
    """分离 run.py 自己的开关，返回 (传给 pytest 的参数, 是否生成报告, 是否允许缺报告, 是否只看不跑)。

    只认 `--` 之前的选项：`--` 之后的内容归 pytest 当位置参数处理。
    """
    sep = args.index("--") if "--" in args else len(args)
    head, tail = args[:sep], args[sep:]
    want_report = True
    allow_missing_report = False
    kept: list[str] = []
    for arg in head:
        if arg == "--no-report":
            want_report = False
        elif arg == "--allow-missing-report":
            allow_missing_report = True
        else:
            kept.append(arg)
    info_mode = any(arg in _INFO_OPTIONS for arg in head)
    return kept + tail, want_report, allow_missing_report, info_mode


def main() -> int:
    args = sys.argv[1:]
    banner()

    args, want_report, allow_missing_report, info_mode = split_run_args(args)

    if not info_mode and not wait_service():
        return 2

    if info_mode:
        # --help/-h 会在解析到该选项时立刻执行 pytest_configure，
        # pytest.ini 的 --clean-alluredir 会清掉 reports/allure-results；
        # 信息类选项把 allure 目录指到临时目录，避免动到已有的报告结果。
        import tempfile

        info_allure_dir = tempfile.mkdtemp(prefix="tpshop-info-allure-")
        pytest_args = ["testcases", "-p", "no:cacheprovider", "--alluredir", info_allure_dir] + args
    else:
        info_allure_dir = None
        pytest_args = ["testcases", "-p", "no:cacheprovider"] + args
    print(f"\n[RUN] pytest {' '.join(pytest_args)}\n")
    try:
        code = pytest.main(pytest_args)
    finally:
        if info_allure_dir:
            import shutil

            shutil.rmtree(info_allure_dir, ignore_errors=True)

    report_ok = True
    if want_report and not info_mode:
        report_ok = build_allure(ROOT / "reports" / "allure-results", ROOT / "reports" / "allure-report") is not None

    print("\n" + "=" * 78)
    print(f" 执行结束，退出码 {code}（0=全部通过，1=有失败，5=没有收集到用例）")
    print("=" * 78)
    # 测试失败优先保留 pytest 退出码；测试通过但必需的报告生成失败才返回 3
    if code == 0 and not report_ok and not allow_missing_report:
        print("[ERROR] 测试通过，但必需的 Allure 报告生成失败（退出码 3）。如允许缺报告，请加 --allow-missing-report")
        return 3
    return int(code)


if __name__ == "__main__":
    raise SystemExit(main())
