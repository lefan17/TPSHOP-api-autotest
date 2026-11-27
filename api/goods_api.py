# -*- coding: utf-8 -*-
"""
商品接口封装
============
对应被测系统：application/mobile/controller/Goods.php
- goodsInfo       商品详情（返回 HTML 页面，断言用页面里的标题/价格文本）
- ajax_category   商品分类（JSON）
- search          商品搜索（HTML）
- ajax_goods_list 分类商品列表（HTML 片段）
"""
from __future__ import annotations

from typing import Any, Optional

from api.base_api import BaseApi
from common.http_client import ApiResponse


class GoodsApi(BaseApi):
    prefix = "/Mobile/Goods"

    def goods_info(self, goods_id: int) -> ApiResponse:
        """商品详情页，id 为商品 ID。"""
        return self.get("/goodsInfo", params={"id": goods_id})

    def ajax_category(self) -> ApiResponse:
        """商品分类列表（JSON，前端下拉框用）。"""
        return self.get("/ajax_category")

    def ajax_goods_list(self, cat_id: int = 0) -> ApiResponse:
        """按分类取商品列表（返回 HTML 片段）。"""
        return self.get("/ajaxGoodsList", params={"id": cat_id})

    def search(self, keyword: str) -> ApiResponse:
        """商品搜索（返回 HTML 页面）。"""
        return self.get("/search", params={"keyword": keyword})

    def goods_list(self, cat_id: int = 0, page: int = 1) -> ApiResponse:
        """商品列表页（HTML）。"""
        params: dict[str, Any] = {"p": page}
        if cat_id:
            params["id"] = cat_id
        return self.get("/goodsList", params=params)
