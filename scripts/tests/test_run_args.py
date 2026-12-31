# -*- coding: utf-8 -*-
"""run.py 默认测试路径与筛选参数的单测。"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from run import has_explicit_test_path  # noqa: E402


class RunArgsTest(unittest.TestCase):
    def test_explicit_module_replaces_default_test_root(self) -> None:
        self.assertTrue(has_explicit_test_path(["testcases/test_cart.py"]))

    def test_nodeid_is_recognized_as_explicit_path(self) -> None:
        self.assertTrue(has_explicit_test_path([r"testcases\test_cart.py::TestCart::test_change_num"]))

    def test_filter_expressions_do_not_replace_default_test_root(self) -> None:
        self.assertFalse(has_explicit_test_path([
            "-k", "login", "-m", "smoke",
            "--ignore", "testcases/test_cart.py",
            "--deselect", "testcases/test_login.py::TestLogin::test_logout",
        ]))

    def test_filter_expression_equal_to_existing_directory_is_not_a_path(self) -> None:
        self.assertFalse(has_explicit_test_path(["-k", "testcases", "-m", "reports"]))


if __name__ == "__main__":
    unittest.main()
