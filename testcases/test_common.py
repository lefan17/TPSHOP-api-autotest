# -*- coding: utf-8 -*-
"""
通用健壮性用例
==============
这一组不针对某个业务，而是检查"系统作为一个整体是否稳"：
    - 首页会不会跳转、跳到哪里
    - 不存在的地址返回 404 而不是 500
    - 用错 HTTP 方法时接口能不能兜住
    - 关键接口的响应时间是否在可接受范围

这类用例数量不多，但能挡住很多"上线后才发现"的低级问题。
"""
import allure
import pytest

from api.goods_api import GoodsApi
from api.login_api import LoginApi
from common.assert_util import check_biz, check_elapsed, check_status
from data.testdata import SPEC_GOODS_ID


@allure.feature("通用健壮性")
@allure.story("页面与路由")
class TestCommon:
    @allure.title("访问根路径会跳转到移动端首页")
    @pytest.mark.smoke
    def test_homepage_redirect(self, anon_client):
        """TPSHOP 的根路径不直接返回页面，而是 302 跳到移动端首页。

        这里必须关掉自动跟随跳转（allow_redirects=False），否则看到的是
        跳转后的 200，就测不到"跳转"这个行为了。
        """
        resp = anon_client.get("/", allow_redirects=False)

        assert resp.status_code == 302, f"首页应返回 302 跳转，实际：{resp.brief()}"
        location = resp.headers.get("Location", "")
        assert "Mobile/Index" in location, f"跳转地址不符合预期：{location}"

    @allure.title("访问不存在的路由返回 404，而不是 500")
    @pytest.mark.negative
    def test_not_found_route(self, anon_client):
        resp = anon_client.get("/Mobile/NoSuch/action")

        assert resp.status_code == 404, f"不存在的路由应返回 404，实际：{resp.brief()}"

    @allure.title("用 GET 访问只接受 POST 的登录接口，接口能正常兜住")
    @pytest.mark.negative
    def test_wrong_http_method(self, anon_client):
        """真实用户/爬虫可能用错方法。接口不应该 500，而应返回业务提示。"""
        api = LoginApi(anon_client)
        resp = api.get("/do_login")

        check_status(resp, 200)
        check_biz(resp, 0, "请填写账号或密码")


@allure.feature("通用健壮性")
@allure.story("响应性能")
class TestPerformance:
    @allure.title("商品详情接口响应时间在 3 秒以内")
    @pytest.mark.slow
    @pytest.mark.goods
    def test_goods_info_elapsed(self, anon_client):
        api = GoodsApi(anon_client)
        resp = api.goods_info(SPEC_GOODS_ID)

        check_status(resp, 200)
        check_elapsed(resp, 3000)

    @allure.title("商品分类接口响应时间在 2 秒以内")
    @pytest.mark.slow
    @pytest.mark.goods
    def test_category_elapsed(self, anon_client):
        api = GoodsApi(anon_client)
        resp = api.ajax_category()

        check_status(resp, 200)
        check_elapsed(resp, 2000)
