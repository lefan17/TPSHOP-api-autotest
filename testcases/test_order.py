# -*- coding: utf-8 -*-
"""
订单模块用例
============
被测接口（application/mobile/controller/Order.php）：
    GET /Mobile/Order/order_list  我的订单列表（HTML）

说明：下单链路依赖库存、地址、运费、支付方式，容易产生脏数据，
本项目只覆盖"只读"的订单列表接口；下单流程放在后续版本用专门的测试环境做。
"""
import allure
import pytest

from api.order_api import OrderApi
from common.assert_util import check_status
from data.testdata import MISSING_ORDER_ID


@allure.feature("订单模块")
@allure.story("订单查询")
class TestOrder:
    @allure.title("登录后可以打开我的订单页面")
    @pytest.mark.order
    def test_order_list(self, login_client):
        api = OrderApi(login_client)
        resp = api.order_list()

        check_status(resp, 200)
        assert "我的订单" in resp.text, f"订单列表页标题异常：{resp.brief()}"
        assert "系统错误" not in resp.text and "Exception" not in resp.text, (
            f"订单列表页出现异常提示：{resp.brief()}"
        )

    @allure.title("未登录访问订单列表会被重定向到登录页")
    @pytest.mark.order
    @pytest.mark.negative
    def test_order_list_without_login(self, anon_client):
        api = OrderApi(anon_client)
        resp = api.order_list()

        assert resp.status_code in (301, 302), f"未登录应跳转，实际：{resp.brief()}"

    @allure.title("查看不存在的订单时提示没有获取到订单信息")
    @pytest.mark.order
    @pytest.mark.negative
    def test_order_detail_not_exist(self, login_client):
        api = OrderApi(login_client)
        resp = api.order_detail(MISSING_ORDER_ID)

        check_status(resp, 200)
        assert "没有获取到订单信息" in resp.text, f"应提示订单不存在：{resp.brief()}"

    @allure.title("订单列表支持按状态筛选（待付款）")
    @pytest.mark.order
    def test_order_list_by_status(self, login_client):
        api = OrderApi(login_client)
        resp = api.order_list(status=1)

        check_status(resp, 200)
        assert "待付款" in resp.text, f"按状态筛选后应出现待付款页签：{resp.brief()}"
        assert "系统错误" not in resp.text and "Exception" not in resp.text, (
            f"状态筛选页出现异常提示：{resp.brief()}"
        )

    @allure.title("未登录查看订单详情会被重定向")
    @pytest.mark.order
    @pytest.mark.negative
    def test_order_detail_without_login(self, anon_client):
        api = OrderApi(anon_client)
        resp = api.order_detail(1)

        assert resp.status_code in (301, 302), f"未登录应跳转，实际：{resp.brief()}"
