# -*- coding: utf-8 -*-
"""
接口规范用例（对应知识点文档第 14 章「接口测试与接口自动化」）
==============================================================
第 14 章讲了两件本项目原先没落地的事，这里各补一条：

1. 14.7 断言四层中的「数据层契约」——用 JSON Schema 校验响应结构，
   而不是逐个字段写 assert。字段改名、类型变化、必填缺失都会立刻失败。
2. 14.7 的例子明确写了 `assert "password" not in body["data"]`——
   敏感字段不能出现在响应里。此前 TPSHOP 会返回 password 哈希（BUG-003），
   已在服务端修复并剔除，本用例转为真实通过。
"""
import json
from pathlib import Path

import allure
import pytest

from api.login_api import LoginApi
from common.assert_util import check_field, check_schema, check_status

ROOT = Path(__file__).resolve().parents[1]
SCHEMA_DIR = ROOT / "schemas"


@allure.feature("接口规范")
@allure.story("响应契约与敏感信息")
class TestApiBasics:
    @allure.title("登录成功响应符合 JSON Schema 契约")
    @pytest.mark.login
    def test_login_response_matches_schema(self, anon_client):
        """契约测试：只校验「结构」，不逐个字段写断言。

        这样接口改字段名、改类型、少返回必填字段时，这条会先红，
        不用等到前端联调才发现。
        """
        schema = json.loads((SCHEMA_DIR / "login_success.json").read_text(encoding="utf-8"))

        resp = LoginApi(anon_client).login()
        check_status(resp, 200)
        check_schema(resp, schema)
        check_field(resp, "status", 1)

    @allure.title("登录响应不应返回 password 等敏感字段")
    @pytest.mark.login
    @pytest.mark.negative
    def test_login_response_should_not_leak_password(self, anon_client):
        """安全底线：密码（哪怕是哈希）与加盐盐值不应出现在响应体里（BUG-003 已修复）。

        原缺陷：登录成功响应 `result.password` 有值，属敏感信息泄露；修复后
        `User.php:248` 一次剔除 password / paypwd / salt 三个字段，本用例由
        xfail 转为真实通过。

        判据用 `key in result` 而不是 `result.get(key)`：后者遇到空串 / 0 会漏检，
        字段只要「存在但不合格」就该算泄露。
        """
        resp = LoginApi(anon_client).login()
        check_status(resp, 200)

        result = resp.body.get("result", {})
        leaked = [key for key in ("password", "paypwd", "salt") if key in result]
        assert not leaked, f"响应体泄露了敏感字段：{leaked}，请后端裁剪返回字段"
