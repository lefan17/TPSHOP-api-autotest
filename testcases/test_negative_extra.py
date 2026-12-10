# -*- coding: utf-8 -*-
"""
逆向补测（ADD-T2）
==================
补充 changeNum 不存在记录、删除空/不存在记录、订单状态非法三类逆向。
购物车「不存在商品」的精确业务码已由 test_cart.py::test_add_cart_goods_not_exist 收紧，这里不重复。
预期均来自 2026-12-10 probe 的真实返回。
"""
from __future__ import annotations

import allure
import pytest

from api.cart_api import CartApi
from api.order_api import OrderApi
from common import db_client
from common.assert_util import check_status
from config.settings import cfg
from data.testdata import MISSING_CART_ID


@allure.feature("逆向补测")
@allure.story("购物车与订单异常参数")
class TestNegativeExtra:
    @allure.title("修改不存在的购物车记录应返回业务失败且不产生新行")
    @pytest.mark.cart
    @pytest.mark.negative
    def test_change_num_missing_cart(self, login_client):
        api = CartApi(login_client)
        resp = api.change_num(MISSING_CART_ID, 2)

        # 判定：接口返回码（status=0） + DB 字段（该 id 不存在）
        check_status(resp, 200)
        assert resp.body.get("status") == 0, f"不存在的购物车记录应被拒绝：{resp.brief()}"
        row = db_client.query_one("SELECT id FROM tp_cart WHERE id=%s", [MISSING_CART_ID])
        assert row is None, "不存在的购物车记录不应被创建"

    @allure.title("删除空列表/不存在记录时接口不 500 且不影响其他行")
    @pytest.mark.cart
    @pytest.mark.negative
    @pytest.mark.parametrize("cart_ids", [[], [MISSING_CART_ID]])
    def test_delete_empty_or_missing_cart(self, cart_api: CartApi, cart_ids):
        before = len(db_client.get_cart_items(int(cfg.account["user_id"])))
        resp = cart_api.delete(cart_ids)
        # 判定：接口返回码（HTTP 200，不 500） + DB 字段（购物车行数不变）
        check_status(resp, 200)
        after = len(db_client.get_cart_items(int(cfg.account["user_id"])))
        assert after == before, f"删除空/不存在记录不应影响其他行：{before} -> {after}"

    @allure.title("订单列表传非法状态值 99 时返回正常页而不是异常页")
    @pytest.mark.order
    @pytest.mark.negative
    def test_order_list_invalid_status(self, login_client):
        resp = OrderApi(login_client).order_list(status=99)
        # 判定：页面文案（正常订单页 + 无异常提示）
        check_status(resp, 200)
        assert "我的订单" in resp.text, f"非法状态值应平稳返回订单页：{resp.brief()}"
        assert "系统错误" not in resp.text and "Exception" not in resp.text, (
            f"非法状态值不应出现异常页：{resp.brief()}"
        )