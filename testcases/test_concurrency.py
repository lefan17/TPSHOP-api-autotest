# -*- coding: utf-8 -*-
"""真实并发时序回归：与 xdist 的数据隔离验证分开记录。"""
from __future__ import annotations

import threading
from concurrent.futures import ThreadPoolExecutor

import allure
import pytest

from api.login_api import LoginApi
from api.order_api import OrderApi
from common import db_client
from common.assert_util import check_biz
from common.http_client import HttpClient
from config.settings import cfg


@allure.feature("并发与时序")
@allure.story("订单取消")
class TestOrderConcurrency:
    @allure.title("两个独立会话同时取消同一订单，仅一个请求成功")
    @pytest.mark.order
    @pytest.mark.slow
    def test_concurrent_cancel_only_one_success(self, cancellable_order):
        # 分别登录以取得两个 PHPSESSID，避免共享会话锁把请求隐式串行化。
        clients = [HttpClient(), HttpClient()]
        for client in clients:
            check_biz(
                LoginApi(client).do_login(cfg.account["username"], cfg.account["password"]),
                1,
                "登陆成功",
            )

        barrier = threading.Barrier(len(clients))

        def cancel(client: HttpClient):
            barrier.wait(timeout=5)
            return OrderApi(client).cancel(cancellable_order)

        with ThreadPoolExecutor(max_workers=len(clients)) as executor:
            responses = list(executor.map(cancel, clients))

        assert all(resp.status_code == 200 for resp in responses), (
            f"并发取消应正常返回 HTTP 200：{[resp.brief() for resp in responses]}"
        )
        statuses = [resp.body.get("status") for resp in responses]
        assert statuses.count(1) == 1, (
            f"同一订单只允许一个取消请求成功，实际业务码：{statuses}；"
            f"响应：{[resp.brief() for resp in responses]}"
        )
        final_status = db_client.scalar(
            "SELECT order_status FROM tp_order WHERE order_id=%s", [cancellable_order]
        )
        assert int(final_status) == 3, f"并发取消后订单最终应为已取消(3)，实际 {final_status}"
