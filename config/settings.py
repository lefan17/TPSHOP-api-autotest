# -*- coding: utf-8 -*-
"""
配置中心
========
职责：把 config/config.yaml 读进来，并支持用环境变量覆盖（CI / 换机器时不用改文件）。
供 common / api / testcases 统一通过 `from config.settings import cfg` 使用。
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Dict

import yaml

# 项目根目录：本文件在 config/ 下，所以上一级就是根目录
ROOT_DIR = Path(__file__).resolve().parent.parent


class Settings:
    """配置单例：加载一次，全局复用。

    对外暴露的属性：
        cfg.env            当前环境名
        cfg.base_url       被测系统根地址，如 http://127.0.0.1:8080
        cfg.entry          接口入口前缀，如 /index.php?s=
        cfg.account        测试账号信息 dict
        cfg.http           HTTP 客户端参数 dict
        cfg.db             数据库参数 dict
        cfg.log / cfg.report
    """

    def __init__(self, config_path: Path | None = None) -> None:
        self._path = Path(config_path) if config_path else ROOT_DIR / "config" / "config.yaml"
        if not self._path.exists():
            # 干净检出（CI / clone 后）没有本地真实配置，回落到模板，
            # 保证 collect 与只读用例不因缺文件直接崩；需要真跑用例时按提示建 config.yaml。
            example = ROOT_DIR / "config" / "config.example.yaml"
            if example.exists():
                self._path = example
            else:
                raise FileNotFoundError(
                    f"缺少配置文件 {self._path}，也没有模板 {example}。"
                    f"请复制 config/config.example.yaml 为 config/config.yaml 并填入本机环境值。"
                )
        with open(self._path, "r", encoding="utf-8") as f:
            self._raw: Dict[str, Any] = yaml.safe_load(f) or {}

        # 环境名优先级：环境变量 > yaml
        self.env: str = os.getenv("TPSHOP_ENV", self._raw.get("env", "local"))
        envs = self._raw.get("environments", {})
        if self.env not in envs:
            raise ValueError(f"配置文件里没有环境 [{self.env}]，可选：{list(envs)}")
        self._env_conf: Dict[str, Any] = envs[self.env]

    # ------------------------------------------------------------------
    # 基础地址
    # ------------------------------------------------------------------
    @property
    def base_url(self) -> str:
        return os.getenv("TPSHOP_BASE_URL", self._env_conf["base_url"]).rstrip("/")

    @property
    def entry(self) -> str:
        return self._env_conf.get("entry", "/index.php?s=")

    def url(self, path: str) -> str:
        """拼出完整 URL。

        path 既可以是 '/Mobile/User/do_login'（业务路径），
        也可以是 '/index.php'（直接指定入口），避免重复拼 entry。
        """
        if path.startswith("http://") or path.startswith("https://"):
            return path
        if path.startswith("/index.php") or path.startswith("/static"):
            return self.base_url + path
        return self.base_url + self.entry + path

    # ------------------------------------------------------------------
    # 账号
    # ------------------------------------------------------------------
    @property
    def account(self) -> Dict[str, Any]:
        """返回当前测试账号。

        并行执行（pytest-xdist）时，每个 worker 用账号池里各自独立的账号，
        避免多个进程操作同一账号的购物车 / 地址而互相覆盖（数据竞争）。
        非并行时（worker=master）使用池里第一个。
        单账号环境变量只允许覆盖串行/master，避免把全部并行 worker
        重新覆盖成同一账号；并行运行必须配置 account_pool。
        """
        pool = self._raw.get("account_pool") or []
        worker = os.getenv("PYTEST_XDIST_WORKER", "master")
        is_xdist_worker = worker.startswith("gw")
        if is_xdist_worker and not pool:
            raise ValueError(
                "pytest-xdist worker 必须配置至少一个 account_pool 账号，"
                "不能用单个 account 或 TPSHOP_USERNAME 让所有 worker 共享数据。"
            )
        if pool:
            if is_xdist_worker:
                try:
                    index = int(worker[2:])
                except ValueError:
                    index = 0
                worker_count = int(os.getenv("PYTEST_XDIST_WORKER_COUNT", "0"))
                if worker_count > len(pool):
                    raise ValueError(
                        f"pytest-xdist worker 数({worker_count})超过 account_pool 账号数({len(pool)})；"
                        "请减少 -n 或补足账号，禁止取模后静默共享账号。"
                    )
            else:
                index = 0
            acc = dict(pool[index % len(pool)])
        else:
            acc = dict(self._raw.get("account", {}))

        if not is_xdist_worker:
            if os.getenv("TPSHOP_USERNAME"):
                acc["username"] = os.getenv("TPSHOP_USERNAME")
            if os.getenv("TPSHOP_PASSWORD"):
                acc["password"] = os.getenv("TPSHOP_PASSWORD")
            if os.getenv("TPSHOP_USER_ID"):
                acc["user_id"] = int(os.getenv("TPSHOP_USER_ID"))
        return acc

    # ------------------------------------------------------------------
    # HTTP
    # ------------------------------------------------------------------
    @property
    def http(self) -> Dict[str, Any]:
        conf = dict(self._raw.get("http", {}))
        conf.setdefault("timeout", 15)
        conf.setdefault("retry", 2)
        conf.setdefault("retry_delay", 0.5)
        conf.setdefault("verify_ssl", False)
        return conf

    # ------------------------------------------------------------------
    # 数据库
    # ------------------------------------------------------------------
    @property
    def db(self) -> Dict[str, Any]:
        conf = dict(self._raw.get("database", {}))
        # 环境变量优先级更高，方便 CI 里注入密码
        for key, env_name in (
            ("host", "TPSHOP_DB_HOST"),
            ("port", "TPSHOP_DB_PORT"),
            ("user", "TPSHOP_DB_USER"),
            ("password", "TPSHOP_DB_PASSWORD"),
            ("name", "TPSHOP_DB_NAME"),
        ):
            if os.getenv(env_name):
                conf[key] = os.getenv(env_name)
        conf.setdefault("charset", "utf8mb4")
        return conf

    # ------------------------------------------------------------------
    # 日志 / 报告目录
    # ------------------------------------------------------------------
    @property
    def log(self) -> Dict[str, Any]:
        conf = dict(self._raw.get("log", {}))
        conf.setdefault("level", "INFO")
        conf.setdefault("dir", "logs")
        conf.setdefault("keep_days", 7)
        conf["abs_dir"] = str(ROOT_DIR / conf["dir"])
        return conf

    @property
    def report(self) -> Dict[str, Any]:
        conf = dict(self._raw.get("report", {}))
        conf.setdefault("dir", "reports")
        conf.setdefault("allure_results", "reports/allure-results")
        conf.setdefault("html", "reports/report.html")
        for key in ("dir", "allure_results", "html"):
            conf[f"abs_{key}"] = str(ROOT_DIR / conf[key])
        return conf

    def summary(self) -> str:
        """启动时打印一行配置摘要，排查问题时非常有用。"""
        return (
            f"env={self.env} base_url={self.base_url} "
            f"db={self.db.get('host')}:{self.db.get('port')}/{self.db.get('name')} "
            f"user={self.account.get('username')}"
        )


# 全局唯一实例
cfg = Settings()
