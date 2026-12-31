# -*- coding: utf-8 -*-
"""配置中心的进程级单元回归，不访问 TPSHOP 或 MySQL。"""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from config.settings import Settings  # noqa: E402


class SettingsAccountTest(unittest.TestCase):
    def setUp(self) -> None:
        # 显式放在项目内，兼容只允许写工作区的沙箱；运行结束自动回收。
        self._temp_dir = tempfile.TemporaryDirectory(dir=ROOT)
        self.addCleanup(self._temp_dir.cleanup)
        self.config_path = Path(self._temp_dir.name) / "config.yaml"

    def _write_config(self, *, with_pool: bool = True) -> None:
        pool = """
account_pool:
  - {username: pool-user-0, password: pool-pass-0, user_id: 100}
  - {username: pool-user-1, password: pool-pass-1, user_id: 101}
""" if with_pool else ""
        self.config_path.write_text(
            "env: local\n"
            "environments:\n"
            "  local:\n"
            "    base_url: http://127.0.0.1:8080\n"
            "account:\n"
            "  username: single-user\n"
            "  password: single-pass\n"
            "  user_id: 99\n"
            f"{pool}",
            encoding="utf-8",
        )

    def test_serial_run_allows_single_account_env_override(self) -> None:
        self._write_config()
        env = {
            "TPSHOP_USERNAME": "ci-user",
            "TPSHOP_PASSWORD": "ci-pass",
            "TPSHOP_USER_ID": "4575",
        }
        with patch.dict(os.environ, env, clear=True):
            account = Settings(self.config_path).account
        self.assertEqual(account["username"], "ci-user")
        self.assertEqual(account["password"], "ci-pass")
        self.assertEqual(account["user_id"], 4575)

    def test_xdist_worker_keeps_own_pool_account(self) -> None:
        self._write_config()
        env = {
            "PYTEST_XDIST_WORKER": "gw1",
            "TPSHOP_USERNAME": "ci-user",
            "TPSHOP_PASSWORD": "ci-pass",
            "TPSHOP_USER_ID": "4575",
        }
        with patch.dict(os.environ, env, clear=True):
            account = Settings(self.config_path).account
        self.assertEqual(account["username"], "pool-user-1")
        self.assertEqual(account["password"], "pool-pass-1")
        self.assertEqual(account["user_id"], 101)

    def test_xdist_without_pool_rejects_single_account_override(self) -> None:
        self._write_config(with_pool=False)
        env = {
            "PYTEST_XDIST_WORKER": "gw0",
            "TPSHOP_USERNAME": "ci-user",
        }
        with patch.dict(os.environ, env, clear=True):
            with self.assertRaisesRegex(ValueError, "account_pool"):
                _ = Settings(self.config_path).account

    def test_xdist_worker_count_cannot_exceed_pool_size(self) -> None:
        self._write_config()
        env = {
            "PYTEST_XDIST_WORKER": "gw2",
            "PYTEST_XDIST_WORKER_COUNT": "3",
        }
        with patch.dict(os.environ, env, clear=True):
            with self.assertRaisesRegex(ValueError, "超过 account_pool"):
                _ = Settings(self.config_path).account


if __name__ == "__main__":
    unittest.main()
