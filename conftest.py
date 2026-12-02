# -*- coding: utf-8 -*-
"""
仓库根 conftest.py
==================
两件很轻的「首次运行自愈」，让干净 clone 下来也能被 IDE 绿色三角和裸 pytest 直接用：

1. 把项目根目录放进 sys.path —— 裸 `pytest` 时能 import config / common / api 这些包。
   （pytest.ini 里的 pythonpath = . 已做同一件事，这里是双保险，老版本 pytest 也生效。）

2. config/config.yaml 不存在时，从 config/config.example.yaml 复制一份并打印提示。
   原因：config.yaml 含真实口令、被 .gitignore 忽略，clone 出来必然不存在，
   直接跑会在 config/settings.py 的 open() 处 FileNotFoundError，
   连 `pytest --collect-only` 都失败（退出码 4）。

注意：这不是「把账号口令塞进仓库」。示例配置里的账号/数据库口令是空值，
真实值仍要靠环境变量注入（TPSHOP_USERNAME / TPSHOP_PASSWORD / TPSHOP_DB_PASSWORD）。
本地已经有 config/config.yaml 时，下面这段完全不触发、不覆盖、不修改。
"""
from __future__ import annotations

import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

_cfg = ROOT / "config" / "config.yaml"
_example = ROOT / "config" / "config.example.yaml"

if not _cfg.exists() and _example.exists():
    try:
        shutil.copyfile(_example, _cfg)
        print(
            "[INIT] 未找到 config/config.yaml，已从 config.example.yaml 复制一份。\n"
            "       示例里的账号与数据库口令为空，请用环境变量注入后再跑用例：\n"
            "       TPSHOP_USERNAME / TPSHOP_PASSWORD / TPSHOP_DB_PASSWORD（见 README「如何运行」）"
        )
    except OSError as exc:
        print(
            f"[INIT] 自动复制示例配置失败：{exc}\n"
            "       请手动执行：copy config\\config.example.yaml config\\config.yaml"
        )
