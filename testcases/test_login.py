# -*- coding: utf-8 -*-
"""
登录模块用例
============
被测接口：POST /index.php?s=/Mobile/User/do_login
覆盖场景：
    1. 正确账号 + 正确密码 -> 登录成功
    2. 正确账号 + 错误密码 -> 密码错误
    3. 不存在的账号        -> 账号不存在
    4. 账号或密码为空      -> 参数校验失败
    5. 邮箱登录            -> 登录成功
    6. 登录后会话保持      -> 能访问需要登录的接口
    7. 退出登录            -> 会话失效
"""
import allure
import pytest

from api.login_api import LoginApi
from common.assert_util import check_biz, check_elapsed, check_status
from config.settings import cfg


@allure.feature("登录模块")
@allure.story("账号密码登录")
class TestLogin:
    """登录接口的正面 + 反面场景。"""

    @allure.title("正确的手机号和密码可以登录成功")
    @pytest.mark.smoke
    @pytest.mark.login
    def test_login_success(self, anon_client):
        """核心正向用例：登录成功，且返回的 user_id 与测试账号一致。"""
        api = LoginApi(anon_client)
        resp = api.do_login(cfg.account["username"], cfg.account["password"])

        check_status(resp, 200)
        body = check_biz(resp, 1, "登陆成功")

        # user_id 在 JSON 里可能是数字也可能是字符串，统一转 int 比较，避免"类型不同"误报
        assert int(body["result"]["user_id"]) == int(cfg.account["user_id"]), (
            f"登录返回的 user_id 与配置不一致：{body['result']['user_id']}"
        )
        # 登录成功后服务端必须下发会话 cookie，否则后续接口无法保持登录态
        assert anon_client.cookie("PHPSESSID"), "登录成功后应写入 PHPSESSID 会话 cookie"
        check_elapsed(resp, 5000)

    @allure.title("密码错误时返回 -2 且提示密码错误")
    @pytest.mark.login
    @pytest.mark.negative
    def test_login_wrong_password(self, anon_client):
        api = LoginApi(anon_client)
        resp = api.do_login(cfg.account["username"], "wrong_password_123")

        check_status(resp, 200)
        check_biz(resp, -2, "密码错误")

    @allure.title("账号不存在时返回 -1 且提示账号不存在")
    @pytest.mark.login
    @pytest.mark.negative
    def test_login_user_not_exist(self, anon_client):
        api = LoginApi(anon_client)
        resp = api.do_login("19900000000", "123456")

        check_status(resp, 200)
        check_biz(resp, -1, "账号不存在")

    @allure.title("账号或密码为空时返回 0 并提示填写")
    @pytest.mark.login
    @pytest.mark.negative
    @pytest.mark.parametrize(
        "username, password",
        [
            ("", "123456"),
            ("13800000001", ""),
            ("", ""),
        ],
        ids=["用户名为空", "密码为空", "都为空"],
    )
    def test_login_empty_params(self, anon_client, username, password):
        api = LoginApi(anon_client)
        resp = api.do_login(username, password)

        check_status(resp, 200)
        check_biz(resp, 0, "请填写账号或密码")

    @allure.title("支持使用邮箱登录")
    @pytest.mark.login
    def test_login_by_email(self, anon_client):
        """TPSHOP 的登录逻辑允许手机号或邮箱，这里验证邮箱通道。"""
        api = LoginApi(anon_client)
        resp = api.do_login("autotest@example.com", cfg.account["password"])

        check_status(resp, 200)
        check_biz(resp, 1, "登陆成功")

    @allure.title("登录后会话保持，可以访问需要登录的地址列表接口")
    @pytest.mark.smoke
    @pytest.mark.login
    def test_login_keeps_session(self, anon_client):
        api = LoginApi(anon_client)
        # 分层约定：登录成功由用例层断言；账号由用例层从配置显式传入
        check_biz(api.do_login(cfg.account["username"], cfg.account["password"]), 1, "登陆成功")

        resp = api.ajax_address_list()
        check_status(resp, 200)
        # 地址列表返回的是 JSON 数组（可能为空），必须能解析成 list
        assert isinstance(resp.json(), list), f"登录后访问地址列表应返回数组，实际：{resp.brief()}"

    @allure.title("退出登录后会话失效")
    @pytest.mark.login
    def test_logout(self, anon_client):
        api = LoginApi(anon_client)
        check_biz(api.do_login(cfg.account["username"], cfg.account["password"]), 1, "登陆成功")

        resp = api.logout()
        # 退出登录通常是 200 系统提示页或 302 跳转首页
        assert resp.status_code in (200, 302), f"退出登录状态码异常：{resp.brief()}"

        # 只断言退出接口返回不够：必须验证原会话真的失效
        after = api.ajax_address_list()
        # 实测 TPSHOP 的 302 响应不带 Location 头，因此按状态码判定“被拒”
        assert after.status_code in (301, 302), (
            f"登出后原会话仍可访问受保护接口（会话未失效）：{after.brief()}"
        )
        if after.text:
            assert not isinstance(after.json(), list), "登出后受保护接口不应返回正常数据"
