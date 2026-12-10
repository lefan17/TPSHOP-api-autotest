# -*- coding: utf-8 -*-
"""
边界值补测（ADD-T1）
====================
补充此前未覆盖的边界：商品 id、商品列表分页、手机号位数。
说明：购物车数量边界（0/999/负数）已由 test_cart.py 覆盖，这里不重复造用例。
所有预期均来自 2026-12-10 probe 的真实返回，判定类型标注在断言旁。
"""
from __future__ import annotations

import allure
import pytest

from api.address_api import AddressApi
from api.cart_api import CartApi
from api.goods_api import GoodsApi
from common import db_client
from common.assert_util import check_status
from config.settings import cfg
from common.data_factory import address_payload
from data.testdata import SPEC_GOODS_ID, SPEC_ITEM_ID


@allure.feature("边界值")
@allure.story("商品与地址边界")
class TestBoundary:
    @allure.title("商品 id 为 0/-1/非数字时返回「此商品不存在」而不是 500")
    @pytest.mark.goods
    @pytest.mark.negative
    @pytest.mark.parametrize("goods_id", [0, -1, "abc"])
    def test_goods_id_boundary(self, anon_client, goods_id):
        resp = GoodsApi(anon_client).goods_info(goods_id)
        # 判定：页面文案（HTTP 状态码 + 提示语）
        check_status(resp, 200)
        assert "此商品不存在" in resp.text, f"边界 id 应提示商品不存在：{resp.brief()}"

    @allure.title("商品列表分页 0/-1/超大页码时返回正常页而不是异常页")
    @pytest.mark.goods
    @pytest.mark.negative
    @pytest.mark.parametrize("page", [0, -1, 999999])
    def test_goods_page_boundary(self, anon_client, page):
        resp = GoodsApi(anon_client).goods_list(page=page)
        # 判定：页面文案（正常列表页 + 无异常提示）
        check_status(resp, 200)
        assert "商品" in resp.text, f"分页边界应返回正常列表页：{resp.brief()}"
        assert "系统错误" not in resp.text and "Exception" not in resp.text, (
            f"分页边界不应出现异常页：{resp.brief()}"
        )

    @allure.title("手机号 10 位/12 位应被地址校验拒绝且不落库")
    @pytest.mark.address
    @pytest.mark.negative
    @pytest.mark.parametrize("mobile", ["1380000000", "138000000001"])
    def test_address_mobile_length_boundary(self, address_api: AddressApi, mobile):
        uid = int(cfg.account["user_id"])
        before = len(db_client.get_addresses(uid))
        payload = address_payload()
        payload["mobile"] = mobile

        resp = address_api.save(**payload)
        # 判定：接口返回码（status=0 + result.mobile 提示） + DB 字段（地址数不变）
        check_status(resp, 200)
        body = resp.body
        assert body.get("status") == 0, f"位数非法的手机号应被拒绝：{resp.brief()}"
        assert "手机" in str(body.get("result")), f"应提示手机号格式问题：{resp.brief()}"
        after = len(db_client.get_addresses(uid))
        assert after == before, f"校验失败不应落库：新增前 {before} 条，新增后 {after} 条"

    @allure.title("购物车数量传非数字时应被拒绝且不落库")
    @pytest.mark.cart
    @pytest.mark.negative
    def test_cart_num_non_numeric(self, cart_api: CartApi):
        uid = int(cfg.account["user_id"])
        resp = cart_api.add(SPEC_GOODS_ID, "abc", SPEC_ITEM_ID)
        # 判定：接口返回码（status=-1 + msg 含「数量」） + DB 字段（无新增）
        check_status(resp, 200)
        assert resp.body.get("status") != 1, f"非数字数量不应加购成功：{resp.brief()}"
        assert "数量" in str(resp.body.get("msg")), f"应提示数量非法：{resp.brief()}"
        assert db_client.get_cart_items(uid) == [], "非数字数量不应落库"