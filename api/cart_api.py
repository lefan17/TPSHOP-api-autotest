# -*- coding: utf-8 -*-
"""
购物车接口封装
==============
对应被测系统：application/mobile/controller/Cart.php
- add         加入购物车（POST /Mobile/Cart/add，参数 goods_id、goods_num、item_id）
- change_num  修改数量（POST /Mobile/Cart/changeNum，参数 cart[id]、cart[goods_num]）
- delete      删除商品（POST /Mobile/Cart/delete，参数 cart_ids[]）
- index       购物车页面（HTML，需要登录）
- async_update 购物车实时计算（JSON）
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from api.base_api import BaseApi
from common.http_client import ApiResponse


class CartApi(BaseApi):
    prefix = "/Mobile/Cart"

    def add(self, goods_id: int, goods_num: int = 1, item_id: Optional[int] = None) -> ApiResponse:
        """加入购物车。带规格的商品必须传 item_id，否则接口返回"必须传递商品规格"。"""
        data: Dict[str, Any] = {"goods_id": goods_id, "goods_num": goods_num}
        if item_id is not None:
            data["item_id"] = item_id
        return self.post("/add", data=data)

    def change_num(self, cart_id: int, goods_num: int) -> ApiResponse:
        """修改购物车中某条记录的数量。"""
        return self.post("/changeNum", data={"cart[id]": cart_id, "cart[goods_num]": goods_num})

    def delete(self, cart_ids: List[int]) -> ApiResponse:
        """删除购物车记录，支持批量（cart_ids[0]=1&cart_ids[1]=2）。"""
        data = {f"cart_ids[{index}]": cid for index, cid in enumerate(cart_ids)}
        return self.post("/delete", data=data)

    def index(self) -> ApiResponse:
        """购物车页面（HTML）。"""
        return self.get("/index")

    def async_update(self, cart: Optional[Dict[str, Any]] = None) -> ApiResponse:
        """购物车实时计算，返回选中的商品和价格信息（JSON）。"""
        return self.post("/AsyncUpdateCart", data={} if cart is None else cart)
