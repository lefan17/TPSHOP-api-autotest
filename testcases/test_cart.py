# -*- coding: utf-8 -*-
"""
购物车模块用例
==============
被测接口（application/mobile/controller/Cart.php）：
    POST /Mobile/Cart/add        加入购物车（必须登录；带规格商品要传 item_id）
    POST /Mobile/Cart/changeNum  修改数量（参数 cart[id]、cart[goods_num]）
    POST /Mobile/Cart/delete     删除（参数 cart_ids[]）
    GET  /Mobile/Cart/index      购物车页面（未登录会 302 跳登录页）

稳定性设计（这条很重要）：
- cart_api 夹具在每条用例前后都会清空购物车，用例之间互不影响；
- 加入购物车后同时校验接口返回和数据库，避免"接口说成功、库里没数据"。
"""
import allure
import pytest

from api.cart_api import CartApi
from common import db_client
from common.assert_util import check_biz, check_status
from config.settings import cfg
from data.testdata import MISSING_GOODS_ID, SPEC_GOODS_ID, SPEC_ITEM_ID


@allure.feature("购物车模块")
@allure.story("购物车增删改查")
class TestCart:
    @allure.title("登录后可以把商品加入购物车，并且数据库里真的有这条记录")
    @pytest.mark.smoke
    @pytest.mark.cart
    def test_add_cart_success(self, cart_api: CartApi):
        resp = cart_api.add(SPEC_GOODS_ID, goods_num=2, item_id=SPEC_ITEM_ID)

        check_status(resp, 200)
        check_biz(resp, 1, "加入购物车成功")

        # 数据库校验：确实写进了 tp_cart，且数量是 2
        items = db_client.get_cart_items(int(cfg.account["user_id"]))
        assert len(items) == 1, f"购物车应有 1 条记录，实际 {len(items)} 条"
        assert items[0]["goods_id"] == SPEC_GOODS_ID
        assert int(items[0]["goods_num"]) == 2

    @allure.title("带规格的商品不传 item_id 时，接口明确提示必须传规格")
    @pytest.mark.cart
    @pytest.mark.negative
    def test_add_cart_without_item(self, cart_api: CartApi):
        resp = cart_api.add(SPEC_GOODS_ID, goods_num=1)

        check_status(resp, 200)
        check_biz(resp, 0, "必须传递商品规格")

    @allure.title("不存在的商品不能加入购物车")
    @pytest.mark.cart
    @pytest.mark.negative
    def test_add_cart_goods_not_exist(self, cart_api: CartApi):
        resp = cart_api.add(MISSING_GOODS_ID, goods_num=1, item_id=SPEC_ITEM_ID)

        check_status(resp, 200)
        # 实测业务码 0 / msg「购买商品不存在」；再查 DB 确认没有多出购物车行
        check_biz(resp, 0, "购买商品不存在")
        items = db_client.get_cart_items(int(cfg.account["user_id"]))
        assert items == [], f"不存在的商品不应落库，实际 {len(items)} 条"

    @allure.title("未登录（游客）也可以加购，临时车不写入正式用户购物车")
    @pytest.mark.cart
    def test_add_cart_guest(self, guest_cart_api: CartApi):
        """TPSHOP 的移动端允许游客把商品放进"临时购物车"（存 session 或 cookie）。

        这是产品的真实行为，用例就按真实行为断言：
        - 接口返回成功（游客能看到购物车里有商品）；
        - 临时车存放在 tp_cart 中（user_id=0 + 当前 session_id），不会写进正式用户购物车。
        """
        resp = guest_cart_api.add(SPEC_GOODS_ID, goods_num=1, item_id=SPEC_ITEM_ID)

        check_status(resp, 200)
        check_biz(resp, 1, "加入购物车成功")

        session_id = guest_cart_api.client.cookie("PHPSESSID")
        assert session_id, "游客加购后应建立独立 PHP 会话"
        guest_rows = db_client.get_guest_cart_items(session_id, SPEC_GOODS_ID)
        assert len(guest_rows) == 1, "游客加购应只写入当前会话的临时购物车"

        rows = db_client.query(
            "SELECT * FROM tp_cart WHERE user_id = %s AND goods_id = %s",
            [int(cfg.account["user_id"]), SPEC_GOODS_ID],
        )
        assert rows == [], "游客加购不应写入正式用户的购物车表"

    @allure.title("未登录也可以查看购物车页面（游客购物车）")
    @pytest.mark.cart
    def test_cart_index_guest(self, guest_cart_api: CartApi):
        resp = guest_cart_api.index()

        check_status(resp, 200)
        assert "购物车" in resp.text, f"游客购物车页面内容异常：{resp.brief()}"

    @allure.title("加入数量为 0 时接口明确拒绝")
    @pytest.mark.cart
    @pytest.mark.negative
    def test_add_cart_zero_num(self, cart_api: CartApi):
        resp = cart_api.add(SPEC_GOODS_ID, 0, SPEC_ITEM_ID)

        check_status(resp, 200)
        body = check_biz(resp, -1)
        assert "数量" in str(body.get("msg")), f"应提示数量不能为 0：{resp.brief()}"

    @allure.title("加入数量超过库存时提示库存不足")
    @pytest.mark.cart
    @pytest.mark.negative
    def test_add_cart_over_stock(self, cart_api: CartApi):
        resp = cart_api.add(SPEC_GOODS_ID, 999, SPEC_ITEM_ID)

        check_status(resp, 200)
        body = check_biz(resp, 0)
        assert "库存不足" in str(body.get("msg")), f"应提示库存不足：{resp.brief()}"

    @allure.title("同一商品重复加购，数量会累加而不是新增一条")
    @pytest.mark.cart
    def test_add_same_goods_twice(self, cart_api: CartApi):
        cart_api.add(SPEC_GOODS_ID, 1, SPEC_ITEM_ID)
        cart_api.add(SPEC_GOODS_ID, 2, SPEC_ITEM_ID)

        items = db_client.get_cart_items(int(cfg.account["user_id"]))
        assert len(items) == 1, f"同一商品应只有一条记录，实际 {len(items)} 条"
        assert int(items[0]["goods_num"]) == 3, f"数量应累加为 3，实际 {items[0]['goods_num']}"

    @allure.title("购物车实时计算接口返回商品列表")
    @pytest.mark.cart
    def test_async_update_cart(self, cart_api: CartApi):
        cart_api.add(SPEC_GOODS_ID, 1, SPEC_ITEM_ID)

        resp = cart_api.async_update()

        check_status(resp, 200)
        body = check_biz(resp, 1, "计算成功")
        cart_list = body.get("result", {}).get("cart_list")
        assert cart_list, f"实时计算应返回商品列表：{resp.brief()}"

    @allure.title("登录后购物车页面正常显示")
    @pytest.mark.cart
    def test_cart_index_logged_in(self, cart_api: CartApi):
        resp = cart_api.index()

        check_status(resp, 200)
        assert "购物车" in resp.text, f"购物车页面内容异常：{resp.brief()}"

    @allure.title("负数数量应被拒绝（BUG-001 已修复回归）")
    @pytest.mark.cart
    @pytest.mark.negative
    def test_add_cart_negative_num(self, cart_api: CartApi):
        """回归：传 goods_num=-2 时接口必须拒绝，不得落库。

        原缺陷（BUG-001）：add 用 empty() 判空放过负数，落库后数量变成 0；
        修复后 Cart::add 对 !is_numeric($goods_num) || $goods_num < 1 返回失败。
        """
        resp = cart_api.add(SPEC_GOODS_ID, -2, SPEC_ITEM_ID)

        assert resp.body.get("status") != 1, f"负数数量不应加入成功：{resp.brief()}"

    @allure.title("修改购物车商品数量后，数据库数量同步变化")
    @pytest.mark.cart
    def test_change_num(self, cart_api: CartApi):
        cart_api.add(SPEC_GOODS_ID, goods_num=1, item_id=SPEC_ITEM_ID)
        items = db_client.get_cart_items(int(cfg.account["user_id"]))
        assert items, "前置失败：购物车没有商品"

        cart_id = items[0]["id"]
        resp = cart_api.change_num(cart_id, 3)

        check_status(resp, 200)
        assert resp.body.get("status") == 1, f"修改数量失败：{resp.brief()}"

        rows = db_client.query("SELECT goods_num FROM tp_cart WHERE id = %s", [cart_id])
        assert int(rows[0]["goods_num"]) == 3, "数据库里的数量没有更新为 3"

    @allure.title("游客可以修改自己会话中的购物车数量（D5 修复后合法路径回归）")
    @pytest.mark.cart
    def test_change_num_guest_own_cart(self, guest_cart_api: CartApi):
        add_resp = guest_cart_api.add(SPEC_GOODS_ID, goods_num=1, item_id=SPEC_ITEM_ID)
        check_status(add_resp, 200)
        check_biz(add_resp, 1, "加入购物车成功")

        session_id = guest_cart_api.client.cookie("PHPSESSID")
        assert session_id, "游客加购后应建立独立 PHP 会话"
        rows = db_client.get_guest_cart_items(session_id, SPEC_GOODS_ID)
        assert rows, "前置失败：游客临时购物车没有写入 tp_cart"
        cart_id = int(rows[0]["id"])
        resp = guest_cart_api.change_num(cart_id, 3)
        check_status(resp, 200)
        assert resp.body.get("status") == 1, f"游客修改自己的购物车失败：{resp.brief()}"
        row = db_client.query_one("SELECT goods_num FROM tp_cart WHERE id = %s", [cart_id])
        assert row is not None and int(row["goods_num"]) == 3, "游客临时购物车数量没有更新为 3"

    @allure.title("删除购物车商品后，数据库记录被清除")
    @pytest.mark.cart
    def test_delete_cart(self, cart_api: CartApi):
        cart_api.add(SPEC_GOODS_ID, goods_num=1, item_id=SPEC_ITEM_ID)
        items = db_client.get_cart_items(int(cfg.account["user_id"]))
        assert items, "前置失败：购物车没有商品"

        resp = cart_api.delete([items[0]["id"]])

        check_status(resp, 200)
        check_biz(resp, 1, "删除成功")
        assert db_client.get_cart_items(int(cfg.account["user_id"])) == [], "数据库里仍有购物车记录"
