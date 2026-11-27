# -*- coding: utf-8 -*-
"""
日志模块
========
职责：统一日志格式与落盘位置（logs/api_automation.log，按天切分）。
用法：
    from common.logger import get_logger
    log = get_logger(__name__)
    log.info("xxx")
"""
from __future__ import annotations

import logging
import sys
from logging.handlers import TimedRotatingFileHandler
from pathlib import Path

from config.settings import cfg

_LOG_FORMAT = "%(asctime)s [%(levelname)s] %(name)s: %(message)s"
_DATE_FORMAT = "%Y-%m-%d %H:%M:%S"
_initialized: set[str] = set()


def get_logger(name: str = "api-test") -> logging.Logger:
    """获取带控制台 + 文件双输出的 logger，重复调用不会重复加 handler。"""
    logger = logging.getLogger(name)
    if name in _initialized:
        return logger

    logger.setLevel(getattr(logging, str(cfg.log["level"]).upper(), logging.INFO))
    logger.propagate = False

    formatter = logging.Formatter(_LOG_FORMAT, _DATE_FORMAT)

    # 控制台
    console = logging.StreamHandler(sys.stdout)
    console.setFormatter(formatter)
    logger.addHandler(console)

    # 文件（按天切割，保留 N 天）
    log_dir = Path(cfg.log["abs_dir"])
    log_dir.mkdir(parents=True, exist_ok=True)
    file_handler = TimedRotatingFileHandler(
        filename=str(log_dir / "api_automation.log"),
        when="midnight",
        interval=1,
        backupCount=int(cfg.log.get("keep_days", 7)),
        encoding="utf-8",
    )
    file_handler.setFormatter(formatter)
    logger.addHandler(file_handler)

    _initialized.add(name)
    return logger
