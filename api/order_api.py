# -*- coding: utf-8 -*-
"""
订单接口封装
============
对应被测系统：application/mobile/controller/Order.php
- order_list    我的订单列表（HTML）
- order_detail  订单详情（HTML）
- cancel_order  取消订单（登录后可用）
说明：下单链路依赖库存、地址、运费、支付方式，属于"重"流程，
      本项目只做只读查询 + 取消这类安全操作，避免测试数据污染。
"""
from __future__ import annotations

from api.base_api import BaseApi
from common.http_client import ApiResponse


class OrderApi(BaseApi):
    prefix = "/Mobile/Order"

    def order_list(self, status: int = 0) -> ApiResponse:
        return self.get("/order_list", params={"status": status} if status else None)

    def order_detail(self, order_id: int) -> ApiResponse:
        return self.get("/order_detail", params={"id": order_id})

    def cancel(self, order_id: int) -> ApiResponse:
        return self.post("/cancel_order", data={"id": order_id})
