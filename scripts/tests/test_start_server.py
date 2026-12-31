# -*- coding: utf-8 -*-
"""被测服务健康探测的单元回归。"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import start_server  # noqa: E402


class ServiceHealthTest(unittest.TestCase):
    @patch("start_server.requests.get")
    def test_vite_html_is_not_accepted_as_tpshop(self, get: Mock) -> None:
        response = Mock(status_code=200)
        response.json.side_effect = ValueError("not JSON")
        get.return_value = response
        self.assertFalse(start_server.is_up())

    @patch("start_server.requests.get")
    def test_tpshop_json_endpoint_is_accepted(self, get: Mock) -> None:
        response = Mock(status_code=200)
        response.json.return_value = {"status": 1, "result": []}
        get.return_value = response
        self.assertTrue(start_server.is_up())
        self.assertIn("/Mobile/Goods/ajax_category", get.call_args.args[0])

    @patch("start_server.requests.get")
    def test_http_error_is_not_accepted(self, get: Mock) -> None:
        response = Mock(status_code=404)
        response.json.return_value = {"status": 0}
        get.return_value = response
        self.assertFalse(start_server.is_up())


if __name__ == "__main__":
    unittest.main()
