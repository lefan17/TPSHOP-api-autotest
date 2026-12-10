# -*- coding: utf-8 -*-
"""
商品模块用例
============
被测接口（application/mobile/controller/Goods.php）：
    GET  /Mobile/Goods/goodsInfo?id=xx   商品详情（HTML）
    GET  /Mobile/Goods/ajax_category     商品分类（JSON）
    GET  /Mobile/Goods/search?keyword=xx 商品搜索（HTML）
    GET  /Mobile/Goods/ajaxGoodsList?id=xx 分类商品列表（HTML 片段）

商品模块是"读"接口，天然幂等、不产生脏数据，是最适合做冒烟的一层。
"""
import allure
import pytest

from api.goods_api import GoodsApi
from common import db_client
from common.assert_util import check_contains, check_status
from data.testdata import MISSING_GOODS_ID, SPEC_GOODS_ID


@allure.feature("商品模块")
@allure.story("商品查询")
class TestGoods:
    @allure.title("商品详情页可以正常打开，并显示数据库里的商品名")
    @pytest.mark.smoke
    @pytest.mark.goods
    def test_goods_info_ok(self, anon_client):
        """不只看状态码：还要确认页面里真的出现了数据库里的商品名。"""
        goods = db_client.get_goods(13)
        assert goods, "测试前置数据缺失：数据库里没有 goods_id=13 的商品"

        api = GoodsApi(anon_client)
        resp = api.goods_info(SPEC_GOODS_ID)

        check_status(resp, 200)
        check_contains(resp, goods["goods_name"])

    @allure.title("查询不存在的商品时给出明确提示")
    @pytest.mark.goods
    @pytest.mark.negative
    def test_goods_info_not_exist(self, anon_client):
        api = GoodsApi(anon_client)
        resp = api.goods_info(MISSING_GOODS_ID)

        check_status(resp, 200)
        check_contains(resp, "此商品不存在或者已下架")

    @allure.title("商品分类接口返回一级分类列表")
    @pytest.mark.goods
    def test_goods_category(self, anon_client):
        api = GoodsApi(anon_client)
        resp = api.ajax_category()

        check_status(resp, 200)
        data = resp.json()
        # 实际返回结构：{"category1": [...一级分类...], "status": 1}
        assert isinstance(data, dict), f"分类接口应返回对象，实际：{resp.brief()}"
        assert data.get("status") == 1, f"分类接口 status 应为 1：{resp.brief()}"
        categories = data.get("category1")
        assert isinstance(categories, list) and categories, f"一级分类列表为空：{resp.brief()}"
        assert "mobile_name" in categories[0], f"分类字段缺少 mobile_name：{categories[0]}"

    @allure.title("商品搜索有关键字时返回结果页")
    @pytest.mark.goods
    def test_goods_search(self, anon_client):
        api = GoodsApi(anon_client)
        resp = api.search("手机")

        check_status(resp, 200)
        # 实测：搜索页返回 200 与完整模板（约 35KB），页面含「商品」且无异常页。
        # Q-10 未确认「命中」以什么为锚点（商品名/价格/销量），因此不写死具体商品名。
        assert "商品" in resp.text, f"搜索页应包含商品区，实际：{resp.brief()}"
        assert "系统错误" not in resp.text and "Exception" not in resp.text, (
            f"搜索页出现异常提示：{resp.brief()}"
        )

    @allure.title("商品列表页可以打开")
    @pytest.mark.goods
    def test_goods_list(self, anon_client):
        api = GoodsApi(anon_client)
        resp = api.goods_list(page=1)

        check_status(resp, 200)
        assert "商品" in resp.text, f"商品列表页内容异常：{resp.brief()}"

    @allure.title("商品详情不传 id 时给出明确提示，而不是 500")
    @pytest.mark.goods
    @pytest.mark.negative
    def test_goods_info_without_id(self, anon_client):
        api = GoodsApi(anon_client)
        resp = api.get("/goodsInfo")

        check_status(resp, 200)
        check_contains(resp, "此商品不存在")

    @allure.title("搜索特殊字符不会导致 500")
    @pytest.mark.goods
    @pytest.mark.negative
    def test_goods_search_special_chars(self, anon_client):
        api = GoodsApi(anon_client)
        resp = api.search("%_&'\"<script>")

        check_status(resp, 200)
        assert resp.text, f"特殊字符搜索返回了空内容：{resp.brief()}"

    @allure.title("商品列表第 2 页可以正常打开")
    @pytest.mark.goods
    def test_goods_list_page2(self, anon_client):
        api = GoodsApi(anon_client)
        resp = api.goods_list(page=2)

        check_status(resp, 200)
        assert len(resp.text) > 500, f"第 2 页内容过短：{resp.brief()}"
