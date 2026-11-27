# -*- coding: utf-8 -*-
"""
数据驱动示例：登录接口
======================
"数据驱动"的意思是：用例逻辑只写一份，测试数据放在外部文件（这里是 YAML），
想加场景就改数据文件，不用碰代码。

好处：
- 产品、测试新手都能看懂并补充场景；
- 同一个接口的正反用例集中在一处，评审时一眼看清覆盖了哪些情况。

运行：python run.py testcases/test_login_data_driven.py
"""
from pathlib import Path

import allure
import pytest
import yaml

from api.login_api import LoginApi
from common.assert_util import check_biz, check_status

DATA_FILE = Path(__file__).resolve().parent.parent / "data" / "login_cases.yaml"


def load_cases():
    with open(DATA_FILE, encoding="utf-8") as fp:
        return yaml.safe_load(fp)


CASES = load_cases()


@allure.feature("登录模块")
@allure.story("数据驱动场景")
class TestLoginDataDriven:
    @allure.title("登录场景：{case}")
    @pytest.mark.login
    @pytest.mark.parametrize("data", CASES, ids=[c["case"] for c in CASES])
    def test_login_cases(self, anon_client, data):
        api = LoginApi(anon_client)
        resp = api.do_login(data["username"], data["password"])

        check_status(resp, 200)
        body = check_biz(resp, data["status"])
        assert data["msg"] in body.get("msg", ""), (
            f"提示语不符：期望包含「{data['msg']}」，实际「{body.get('msg')}」"
        )
