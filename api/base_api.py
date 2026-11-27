# -*- coding: utf-8 -*-
"""
接口层基类
==========
把"一个接口"抽象成一个 Python 类，好处是：
- 用例里只写 login_api.do_login(...)，不用关心 URL 和请求方法；
- 接口地址变了，只改一个地方；
- 同一个接口被多条用例复用时，不会出现"这份用例写对了、那份写错了"。

这和 UI 自动化里的 PO（Page Object）是同一种思想，只是把"页面"换成了"接口"。
"""
from __future__ import annotations

from typing import Any, Dict, Optional

from common.http_client import ApiResponse, HttpClient


class BaseApi:
    # 接口路径前缀，子类按模块覆盖
    prefix: str = ""

    def __init__(self, client: Optional[HttpClient] = None) -> None:
        self.client = client or HttpClient()

    # 子类里用这两个方法发请求，URL 会自动拼上 prefix
    def get(self, path: str = "", **kwargs: Any) -> ApiResponse:
        return self.client.get(f"{self.prefix}{path}", **kwargs)

    def post(self, path: str = "", data: Optional[Dict[str, Any]] = None, **kwargs: Any) -> ApiResponse:
        return self.client.post(f"{self.prefix}{path}", data=data, **kwargs)
