# -*- coding: utf-8 -*-
"""
收货地址接口封装
================
对应被测系统：application/mobile/controller/User.php
- ajaxAddressList  地址列表（JSON 数组，未登录返回空/跳转）
- addressSave      新增/编辑地址（JSON）
- set_default      设为默认地址
- del_address      删除地址
"""
from __future__ import annotations

from typing import Any, Dict

from api.base_api import BaseApi
from common.http_client import ApiResponse


class AddressApi(BaseApi):
    prefix = "/Mobile/User"

    def address_list(self) -> ApiResponse:
        return self.get("/ajaxAddressList")

    def save(self, **payload: Any) -> ApiResponse:
        """新增地址：传入 consignee/mobile/province/city/district/address 等字段。"""
        return self.post("/addressSave", data=payload)

    def update(self, address_id: int, **payload: Any) -> ApiResponse:
        """编辑地址：address_id + 新字段。"""
        data: Dict[str, Any] = {"address_id": address_id}
        data.update(payload)
        return self.post("/addressSave", data=data)

    def set_default(self, address_id: int) -> ApiResponse:
        """设为默认地址（控制器用 GET 参数 id，不是 POST）。"""
        return self.get("/set_default", params={"id": address_id})

    def delete(self, address_id: int) -> ApiResponse:
        """删除地址（控制器用 GET 参数 id，成功后 302 跳地址列表）。"""
        return self.get("/del_address", params={"id": address_id})
