# -*- coding: utf-8 -*-
"""
复杂鉴权场景：App Token 流程
============================
覆盖四步（对应 TPSHOP 移动端 `app=1&user_id&token` 鉴权链路）：
1) 获取 token：登录后服务端签发 token（写入 cookie 与 tp_users.token）；
2) 带 token 访问受保护接口成功：无会话客户端仅凭 token 命中 order_list → 200；
3) 无 / 错 token 被拒：token 不一致 → 302 跳登录；
4) token 再造 / 刷新后可用：重新登录轮换出新 token，旧 token 失效、新 token 可用。

说明：TPSHOP 未登录访问受保护页面是 302 跳登录（不是 401），因此“被拒”判据用
status in (301, 302)；token 合法时返回 200。
"""
import allure
import pytest

from api.auth_api import AuthApi, TokenAuth
from common import db_client
from common.http_client import HttpClient
from config.settings import cfg

REJECTED = (301, 302)


@allure.feature("复杂鉴权-Token 流程")
class TestTokenAuth:
    @allure.title("步骤1：登录后能获取到服务端签发的 token（且与数据库一致）")
    def test_get_token(self, isolated_user):
        client = isolated_user["client"]
        token = AuthApi(client).issued_token()
        assert token, "登录后应拿到服务端签发的 token"
        db_token = db_client.scalar(
            "SELECT token FROM tp_users WHERE user_id=%s", [isolated_user["user_id"]]
        )
        assert db_token == token, f"cookie token 应与数据库 tp_users.token 一致：cookie={token} db={db_token}"

    @allure.title("步骤2：携带有效 token 可访问受保护接口（order_list 返回 200）")
    def test_access_with_token_success(self, isolated_user):
        token = AuthApi(isolated_user["client"]).issued_token()
        resp = TokenAuth(isolated_user["user_id"], token).access()
        assert resp.status_code == 200, f"带有效 token 应成功访问受保护接口，实际：{resp.brief()}"

    @allure.title("步骤3a：错误 token 被拒绝（跳登录 302）")
    def test_reject_wrong_token(self, isolated_user):
        resp = TokenAuth(isolated_user["user_id"], "deadbeef-not-a-real-token").access()
        assert resp.status_code in REJECTED, f"错误 token 应被拒绝，实际：{resp.brief()}"

    @allure.title("步骤3b：缺失 token 被拒绝（跳登录 302）")
    def test_reject_missing_token(self, isolated_user):
        # 全新无会话客户端，token 传空串
        resp = TokenAuth(isolated_user["user_id"], "").access()
        assert resp.status_code in REJECTED, f"缺失 token 应被拒绝，实际：{resp.brief()}"

    @allure.title("步骤4：token 刷新/再造后，旧 token 失效、新 token 可用")
    def test_token_refresh(self, isolated_user):
        uid = isolated_user["user_id"]
        old_token = AuthApi(isolated_user["client"]).issued_token()

        # 用同一账号重新登录，触发服务端 token 轮换
        fresh = HttpClient()
        AuthApi(fresh).login_ok(isolated_user["mobile"], cfg.account["password"])
        new_token = fresh.cookie("token")

        assert new_token, "重新登录后应拿到新 token"
        assert new_token != old_token, "重新登录应轮换出不同的 token"

        # 旧 token 失效
        assert TokenAuth(uid, old_token).access().status_code in REJECTED, "轮换后旧 token 应失效"
        # 新 token 可用
        assert TokenAuth(uid, new_token).access().status_code == 200, "轮换后新 token 应可访问"
