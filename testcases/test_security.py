# -*- coding: utf-8 -*-
"""
安全用例：水平越权（IDOR）防护
==============================
场景：用户 A（配置里的自动化账号）去操作"用户 B"的资源（他人收货地址 / 他人购物车 / 他人订单），
      服务端必须按 user_id 归属校验并拒绝，不能因为知道 id 就动到别人数据。

为什么需要它：
- 现有用例只测了"未登录重定向"，属于纵向越权；完全没有"登录用户之间的水平越权"；
- 越权一旦漏测，用户改个 id 就能删/改别人的地址、购物车、订单，是隐私与资金高风险。

造数方式（关键）：
- 用数据库直接插入一条归属"外部用户"的资源行（外部 user_id 取当前最大 user_id + 1000000，
  保证不与真实用户碰撞），再让用户 A 去访问它；
- 这样绝不会触碰任何真实用户的数据，且用例结束按 user_id 精确清理。
- 断言以"数据库里该行是否仍存在 / 状态是否被改"为准，而不是只看接口返回的 success，
  因为有些接口即使 0 行受影响也会返回 status=1。
"""
from __future__ import annotations

import os

import allure
import pytest

from api.address_api import AddressApi
from api.cart_api import CartApi
from api.order_api import OrderApi
from common import db_client
from common.data_factory import now_ms, unique_suffix
from config.settings import cfg
from data.testdata import SPEC_GOODS_ID, SPEC_ITEM_ID


def _foreign_uid() -> int:
    """构造一个绝不属于真实用户的外部 user_id，用于承载"别人的资源"。

    并行执行（pytest-xdist）时按 worker 序号错开，避免两个 worker 算出同一个 uid、
    各自在 finally 里把对方刚种下的行删掉（会表现为并行专属假失败）。
    """
    worker = os.getenv("PYTEST_XDIST_WORKER", "")
    index = 0
    if worker.startswith("gw"):
        try:
            index = int(worker[2:])
        except ValueError:
            index = 0
    return int(db_client.scalar("SELECT MAX(user_id) FROM tp_users")) + 1000000 + index * 1000


def _unique_text(prefix: str) -> str:
    return (prefix + str(now_ms()) + unique_suffix(4))[:20]


def _seed_foreign_address(uid: int) -> int:
    db_client.execute("DELETE FROM tp_user_address WHERE user_id=%s", [uid])
    db_client.execute(
        "INSERT INTO tp_user_address "
        "(user_id,consignee,email,country,province,city,district,address,zipcode,mobile,is_default) "
        "VALUES (%s,%s,%s,0,1,2,3,%s,%s,%s,0)",
        [uid, "越权测试", "idor_addr@example.com", "越权测试地址", "100010", "13800000000"],
    )
    row = db_client.query_one(
        "SELECT address_id FROM tp_user_address WHERE user_id=%s ORDER BY address_id DESC LIMIT 1",
        [uid],
    )
    return int(row["address_id"])


def _seed_foreign_cart(uid: int) -> int:
    db_client.execute("DELETE FROM tp_cart WHERE user_id=%s", [uid])
    db_client.execute(
        "INSERT INTO tp_cart (user_id,goods_id,goods_num,item_id) VALUES (%s,%s,%s,%s)",
        [uid, SPEC_GOODS_ID, 2, SPEC_ITEM_ID],
    )
    row = db_client.query_one(
        "SELECT id FROM tp_cart WHERE user_id=%s ORDER BY id DESC LIMIT 1", [uid]
    )
    return int(row["id"])


def _seed_foreign_order(uid: int, order_sn: str) -> int:
    db_client.execute("DELETE FROM tp_order WHERE order_sn=%s", [order_sn])
    db_client.execute(
        "INSERT INTO tp_order "
        "(order_sn,user_id,order_status,pay_status,shipping_status,prom_type,add_time,"
        "consignee,address,mobile,zipcode,email,shipping_code,shipping_name,pay_code,pay_name) "
        "VALUES (%s,%s,0,0,0,0,%s,%s,%s,%s,%s,%s,'','','','')",
        [order_sn, uid, int(now_ms() / 1000), "越权测试", "越权测试地址", "13800000000", "100010", "idor_order@example.com"],
    )
    row = db_client.query_one("SELECT order_id FROM tp_order WHERE order_sn=%s", [order_sn])
    return int(row["order_id"])


@allure.feature("安全-越权防护")
@allure.story("水平越权 IDOR")
class TestHorizontalPrivilege:
    @allure.title("用户A不能删除用户B的收货地址（越权应被拒）")
    @pytest.mark.address
    @pytest.mark.negative
    def test_idor_delete_foreign_address_forbidden(self, login_client):
        uid = _foreign_uid()
        address_id = _seed_foreign_address(uid)
        try:
            resp = AddressApi(login_client).delete(address_id)
            row = db_client.query_one(
                "SELECT address_id FROM tp_user_address WHERE address_id=%s", [address_id]
            )
            assert row is not None, (
                f"越权删除成功：用户A 删除了用户B 的地址 {address_id}（IDOR 漏洞）。响应：{resp.brief()}"
            )
            assert resp.status_code != 500, f"接口不应 500：{resp.brief()}"
        finally:
            db_client.execute("DELETE FROM tp_user_address WHERE address_id=%s", [address_id])

    @allure.title("用户A不能删除用户B的购物车记录（越权应被拒）")
    @pytest.mark.cart
    @pytest.mark.negative
    def test_idor_delete_foreign_cart_forbidden(self, login_client):
        uid = _foreign_uid()
        cart_id = _seed_foreign_cart(uid)
        try:
            resp = CartApi(login_client).delete([cart_id])
            row = db_client.query_one("SELECT id FROM tp_cart WHERE id=%s", [cart_id])
            assert row is not None, (
                f"越权删除成功：用户A 删除了用户B 的购物车记录 {cart_id}（IDOR 漏洞）。响应：{resp.brief()}"
            )
        finally:
            db_client.execute("DELETE FROM tp_cart WHERE id=%s", [cart_id])

    @allure.title("游客不能修改他人购物车数量（越权应被拒）")
    @pytest.mark.cart
    @pytest.mark.negative
    def test_idor_change_foreign_cart_forbidden(self, cart_api, anon_client):
        """未登录游客凭 cart_id 改他人购物车数量。

        与上面三条的区别：那三条是"登录用户 A 动登录用户 B"，
        这条是"完全没有登录态的人动登录用户"——攻击面更大，因为 cart_id 是自增整数。
        """
        uid = int(cfg.account["user_id"])
        cart_api.add(SPEC_GOODS_ID, goods_num=2, item_id=SPEC_ITEM_ID)
        items = db_client.get_cart_items(uid)
        assert items, "前置失败：购物车没有商品"
        cart_id = items[0]["id"]
        resp = CartApi(anon_client).change_num(cart_id, 7)
        row = db_client.query_one("SELECT goods_num FROM tp_cart WHERE id=%s", [cart_id])
        assert int(row["goods_num"]) == 2, (
            f"越权修改成功：游客把购物车 {cart_id} 的数量从 2 改成了 {row['goods_num']}"
            f"（IDOR 漏洞）。响应：{resp.brief()}"
        )
        assert resp.body.get("status") != 1, (
            f"游客改他人购物车应返回业务失败，实际 {resp.body}"
        )

    @allure.title("用户A不能修改用户B的购物车数量（登录态水平越权应被拒）")
    @pytest.mark.cart
    @pytest.mark.negative
    def test_idor_change_foreign_cart_for_logged_in_user_forbidden(self, login_client):
        uid = _foreign_uid()
        cart_id = _seed_foreign_cart(uid)
        try:
            resp = CartApi(login_client).change_num(cart_id, 7)
            row = db_client.query_one("SELECT goods_num FROM tp_cart WHERE id=%s", [cart_id])
            actual = int(row["goods_num"]) if row else None
            assert actual == 2, (
                f"越权修改成功：登录用户A把用户B的购物车 {cart_id} 数量从 2 改成了 "
                f"{actual}（IDOR 漏洞）。响应：{resp.brief()}"
            )
            assert resp.body.get("status") != 1, (
                f"登录用户A改用户B购物车应返回业务失败，实际 {resp.body}"
            )
        finally:
            db_client.execute("DELETE FROM tp_cart WHERE id=%s", [cart_id])

    @allure.title("用户A不能取消用户B的订单（越权应被拒）")
    @pytest.mark.order
    @pytest.mark.negative
    def test_idor_cancel_foreign_order_forbidden(self, login_client):
        uid = _foreign_uid()
        order_id = _seed_foreign_order(uid, _unique_text("IDOR"))
        try:
            resp = OrderApi(login_client).cancel(order_id)
            row = db_client.query_one(
                "SELECT order_status FROM tp_order WHERE order_id=%s", [order_id]
            )
            assert int(row["order_status"]) == 0, (
                f"越权取消成功：用户A 取消了用户B 的订单 {order_id}（IDOR 漏洞）"
            )
            assert resp.body.get("status") == -1, (
                f"越权取消他人订单应返回业务失败(-1)，实际 {resp.body}"
            )
        finally:
            db_client.execute("DELETE FROM tp_order_action WHERE order_id=%s", [order_id])
            db_client.execute("DELETE FROM tp_order WHERE order_id=%s", [order_id])
