# -*- coding: utf-8 -*-
"""
契约测试（JSON Schema）
=======================
用 JSON Schema 约束核心接口的响应结构，防止后端改字段/改类型导致前端或下游静默崩坏。
schema 文件统一放在 schemas/ 目录，本文件加载后对真实响应做校验。

当前覆盖的核心接口：
1) 登录 POST /Mobile/User/do_login      —— schemas/login_success.json
2) 购物车实时计算 GET /Mobile/Cart/AsyncUpdateCart —— schemas/cart_calc_success.json
"""
import json
from pathlib import Path

import allure

from api.login_api import LoginApi
from common.assert_util import check_schema, check_status
from common.http_client import HttpClient

SCHEMA_DIR = Path(__file__).resolve().parent.parent / "schemas"


def load_schema(name: str) -> dict:
    """读取 schemas/ 下的 JSON Schema 文件。"""
    return json.loads((SCHEMA_DIR / name).read_text(encoding="utf-8"))


@allure.feature("契约测试")
class TestContract:
    @allure.title("契约：登录成功响应符合 login_success.json 结构")
    def test_login_response_contract(self):
        resp = LoginApi(HttpClient()).login()
        check_status(resp, 200)
        check_schema(resp, load_schema("login_success.json"))

    @allure.title("契约：购物车实时计算响应符合 cart_calc_success.json 结构")
    def test_cart_calc_response_contract(self):
        resp = HttpClient().get("/Mobile/Cart/AsyncUpdateCart", params={})
        check_status(resp, 200)
        check_schema(resp, load_schema("cart_calc_success.json"))
