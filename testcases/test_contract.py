# -*- coding: utf-8 -*-
"""
契约测试：用 JSON Schema 校验核心接口的响应结构
=================================================
契约测试只校验「结构」（字段名 / 类型 / 是否必填），不逐个断言值：
当接口把 user_id 改名成 uid、字段类型变化、少返回必填字段时，这里会第一时间报警，
而不是等到前端联调才发现——这就是把「接口偷偷变」的问题前移。

登录接口的契约用例在 testcases/test_api_basics.py（test_login_response_matches_schema，
使用 schemas/login_success.json）；本文件补齐另外 4 个核心 JSON 接口：
    GET  /Mobile/Goods/ajax_category   商品分类
    GET  /Mobile/User/ajaxAddressList  收货地址列表
    POST /Mobile/Cart/add              加入购物车
    POST /Mobile/User/addressSave      新增地址
"""
import json
from pathlib import Path

import allure
import pytest

from api.address_api import AddressApi
from api.cart_api import CartApi
from api.goods_api import GoodsApi
from common.assert_util import check_schema, check_status
from data.testdata import SPEC_GOODS_ID, SPEC_ITEM_ID
from common.data_factory import address_payload

ROOT = Path(__file__).resolve().parents[1]
SCHEMA_DIR = ROOT / "schemas"


def _load(name: str) -> dict:
    return json.loads((SCHEMA_DIR / name).read_text(encoding="utf-8"))


@allure.feature("接口契约")
@allure.story("核心接口响应结构")
class TestContract:
    @allure.title("商品分类接口响应符合 JSON Schema 契约")
    @pytest.mark.goods
    def test_goods_category_contract(self, anon_client):
        resp = GoodsApi(anon_client).ajax_category()
        check_status(resp, 200)
        check_schema(resp, _load("goods_category_success.json"))

    @allure.title("地址列表接口响应符合 JSON Schema 契约")
    @pytest.mark.address
    def test_address_list_contract(self, login_client):
        resp = AddressApi(login_client).address_list()
        check_status(resp, 200)
        check_schema(resp, _load("address_list_success.json"))

    @allure.title("加入购物车接口响应符合 JSON Schema 契约")
    @pytest.mark.cart
    def test_cart_add_contract(self, cart_api: CartApi):
        resp = cart_api.add(SPEC_GOODS_ID, goods_num=1, item_id=SPEC_ITEM_ID)
        check_status(resp, 200)
        check_schema(resp, _load("cart_add_success.json"))

    @allure.title("新增地址接口响应符合 JSON Schema 契约")
    @pytest.mark.address
    def test_address_save_contract(self, address_api: AddressApi):
        resp = address_api.save(**address_payload())
        check_status(resp, 200)
        check_schema(resp, _load("address_save_success.json"))
        address_api.created_ids.append(int(resp.body["result"]["address_id"]))
