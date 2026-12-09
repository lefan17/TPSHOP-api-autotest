# -*- coding: utf-8 -*-
"""
登录接口封装
============
对应被测系统：application/mobile/controller/User.php::do_login()
请求：POST /index.php?s=/Mobile/User/do_login
参数：username（手机号/邮箱）、password
返回：JSON，status=1 成功；-1 账号不存在；-2 密码错误；0 参数为空
"""
from __future__ import annotations

from typing import Any, Dict, Optional

from api.base_api import BaseApi
from common.http_client import ApiResponse
from config.settings import cfg


class LoginApi(BaseApi):
    prefix = "/Mobile/User"

    def do_login(self, username: str, password: str) -> ApiResponse:
        """提交登录请求（不判断成功失败，交给用例断言）。"""
        return self.post("/do_login", data={"username": username, "password": password})

    def login(self, username: Optional[str] = None, password: Optional[str] = None) -> ApiResponse:
        """用配置里的测试账号登录。"""
        account = cfg.account
        return self.do_login(username or account["username"], password or account["password"])

    def logout(self) -> ApiResponse:
        return self.get("/logout")

    def user_info(self) -> ApiResponse:
        return self.get("/userinfo")

    def ajax_address_list(self) -> ApiResponse:
        return self.get("/ajaxAddressList")
