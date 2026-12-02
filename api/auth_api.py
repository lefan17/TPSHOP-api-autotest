# -*- coding: utf-8 -*-
"""
鉴权接口封装 + Token 鉴权访问辅助
==================================
对应被测系统：
- 登录：POST /Mobile/User/do_login（application/mobile/controller/User.php::do_login）
- 受保护接口：GET /Mobile/Order/order_list（Order.php::_initialize 中无 session 会跳登录）

TPSHOP 的移动端有两套鉴权：
1) Cookie/Session 鉴权：正常登录后靠 PHPSESSID 维持会话（普通用例走这套）。
2) App Token 鉴权：请求带 `app=1&user_id=X&token=Y` 时，MobileBase::isApp()
   会用 `M('users')->where(['user_id'=>user_id,'token'=>token])->find()` 命中即
   把用户写进 session，从而“免登录”访问受保护接口。本文件封装这套 token 流程。

注意点（实测得出，避免踩坑）：
- do_login 会在服务端重新生成一个 token 写入 tp_users.token，并 setcookie('token', 新token)。
  所以“当前有效 token”以 登录客户端 cookie('token') 为准（与 DB 值一致）；
  响应体里 result.token 是登录前的旧值，不可作为有效 token 使用。
- TPSHOP 未登录访问受保护页面返回 302 跳登录（不是 401），断言“被拒”用 status in (301, 302)。
"""
from __future__ import annotations

from typing import Optional

from api.base_api import BaseApi
from common.http_client import ApiResponse, HttpClient
from config.settings import cfg


class AuthApi(BaseApi):
    """登录相关接口。"""

    prefix = "/Mobile/User"

    def login(self, username: Optional[str] = None, password: Optional[str] = None) -> ApiResponse:
        """提交登录请求（不判断成功失败，交给用例断言）。"""
        account = cfg.account
        return self.post(
            "/do_login",
            data={"username": username or account["username"], "password": password or account["password"]},
        )

    def login_ok(self, username: Optional[str] = None, password: Optional[str] = None) -> ApiResponse:
        """登录并确认成功；失败直接抛异常，避免后续用例带着无效会话继续跑。"""
        resp = self.login(username, password)
        if resp.body.get("status") != 1:
            raise AssertionError(f"登录失败，无法继续：{resp.brief()}")
        return resp

    def issued_token(self) -> str:
        """取服务端本次登录签发的有效 token（来自 cookie('token')，与 tp_users.token 一致）。"""
        token = self.client.cookie("token")
        if not token:
            raise AssertionError("登录后未拿到 token cookie，无法进行 token 鉴权")
        return token


class TokenAuth:
    """用 user_id + token 以“无会话”的全新客户端访问受保护接口，模拟 App 携带 token。

    每次 access() 都新建一个 HttpClient（不带任何 cookie），这样才真正验证
    “仅凭 token 能否访问”，而不会沾到登录态。
    """

    # 一个典型受保护接口：订单列表（未登录会 302 跳登录）
    PROTECTED_PATH = "/Mobile/Order/order_list"

    def __init__(self, user_id, token: str) -> None:
        self.user_id = user_id
        self.token = token

    def access(self, path: Optional[str] = None, token: Optional[str] = None) -> ApiResponse:
        """带 app=1&user_id&token 访问受保护接口；token 传 None 时用构造时的 token。"""
        client = HttpClient()
        return client.get(
            path or self.PROTECTED_PATH,
            params={
                "app": 1,
                "user_id": self.user_id,
                "token": self.token if token is None else token,
            },
        )
