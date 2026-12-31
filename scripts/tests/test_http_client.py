# -*- coding: utf-8 -*-
"""HTTP 异常与重试边界单元回归，不访问真实服务。"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest.mock import Mock

import requests

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from common.http_client import HttpClient  # noqa: E402


def response(status: int = 200) -> requests.Response:
    raw = requests.Response()
    raw.status_code = status
    raw.encoding = "utf-8"
    raw._content = b'{"status":1}'
    return raw


class HttpRetryTest(unittest.TestCase):
    def client(self, retry: int = 2) -> HttpClient:
        client = HttpClient(timeout=0.01, retry=retry)
        client.retry_delay = 0
        return client

    def test_post_read_timeout_is_not_retried(self) -> None:
        client = self.client()
        client.session.request = Mock(side_effect=requests.ReadTimeout("slow"))
        resp = client.post("/Mobile/Order/cancel_order", data={"id": 1})
        self.assertEqual(resp.status_code, 0)
        self.assertEqual(client.session.request.call_count, 1)

    def test_connection_error_can_be_retried(self) -> None:
        client = self.client()
        client.session.request = Mock(side_effect=[requests.ConnectionError("refused"), response()])
        resp = client.post("/Mobile/Order/cancel_order", data={"id": 1})
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(client.session.request.call_count, 2)

    def test_get_503_is_retried(self) -> None:
        client = self.client(retry=1)
        client.session.request = Mock(side_effect=[response(503), response(200)])
        resp = client.get("/Mobile/Goods/ajax_category")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(client.session.request.call_count, 2)


if __name__ == "__main__":
    unittest.main()
