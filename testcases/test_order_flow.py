# -*- coding: utf-8 -*-
"""
订单全链路用例（下单 -> 数据库校验 -> 取消 -> 库存回基线）
==========================================================
被测链路（application/mobile/controller 下）：
    1) POST /Mobile/User/do_login     登录
    2) POST /Mobile/Cart/add          加入购物车
    3) POST /Mobile/User/addressSave  新增收货地址
    4) POST /Mobile/Cart/cart3        提交订单（必须带 act=submit_order）
    5) GET  /Mobile/Order/cancel_order 取消订单（控制器读 GET id，不是 POST）
    6) 直连 MySQL 断言 tp_order / tp_order_goods / 库存

设计要点（也是初学者最该学的三点）：
- 数据隔离：每条用例自己复制一个专属用户（手机号随机），全程只用这个用户，
  结束后连同订单、购物车、地址、用户一起删掉。这样并行/连跑都不会互相污染。
- 断言双保险：既看接口返回（HTTP 200 + 业务 status=1），又查数据库确认真落库。
- 库存自适应：库存扣减规则由 tp_config 的 reduce 决定（reduce=1 下单扣、取消回补；
  reduce=2 支付时才扣、下单/取消都不动）。用例先读配置再决定断言，避免写死。
"""
from __future__ import annotations

import time
from decimal import Decimal

import allure
import pytest

from api.address_api import AddressApi
from api.cart_api import CartApi
from api.login_api import LoginApi
from api.order_api import OrderApi
from common import data_factory, db_client
from common.assert_util import check_biz, check_status
from common.http_client import HttpClient
from common.logger import get_logger
from config.settings import cfg

log = get_logger("test_order_flow")

GOODS_ID = 13          # 测试商品：华为畅享8 Plus
ITEM_ID = 1            # 规格 item_id（spec_key=9_11_15）
SPEC_KEY = "9_11_15"
GOODS_PRICE = Decimal("1699.00")


# ----------------------------------------------------------------------
# 测试数据准备：复制一个专属用户
# ----------------------------------------------------------------------
def _create_isolated_user() -> tuple[int, str]:
    """复制配置账号（4575）整行，改成新的手机号/邮箱，得到专属测试用户。

    为什么要整行复制：tp_users 有一堆 NOT NULL 列（last_ip/qq/push_id 等），
    只插三两个字段会直接报错；复制现成账号最稳，密码沿用原账号的密码（仍是配置里的测试密码）。
    """
    src_id = int(cfg.account["user_id"])
    src = db_client.query_one("SELECT * FROM tp_users WHERE user_id=%s", [src_id])
    if not src:
        raise AssertionError(f"复制来源用户 user_id={src_id} 不存在")

    last_err = None
    for _ in range(5):  # 手机号撞库时重试
        mobile = data_factory.random_mobile()
        if db_client.query_one("SELECT 1 FROM tp_users WHERE mobile=%s", [mobile]):
            continue
        row = dict(src)
        row.pop("user_id", None)
        row["mobile"] = mobile
        row["email"] = f"autotest_flow_{data_factory.unique_suffix()}@example.com"
        row["nickname"] = "autotest_order_flow"
        row["reg_time"] = int(time.time())
        row["last_login"] = 0
        row["token"] = ""
        cols = list(row.keys())
        sql = (
            "INSERT INTO tp_users (" + ",".join("`" + c + "`" for c in cols) + ") VALUES ("
            + ",".join(["%s"] * len(cols)) + ")"
        )
        try:
            db_client.execute(sql, [row[c] for c in cols])
        except Exception as exc:  # 唯一键冲突等，换手机号重试
            last_err = exc
            continue
        uid = db_client.scalar("SELECT user_id FROM tp_users WHERE mobile=%s", [mobile])
        if uid:
            return int(uid), mobile
    raise AssertionError(f"创建隔离测试用户失败：{last_err}")


def _cleanup(uid: int, order_sns: list[str]) -> None:
    """删除本用例造出来的所有数据，保证连跑不脏。"""
    for sn in order_sns:
        try:
            oid = db_client.scalar("SELECT order_id FROM tp_order WHERE order_sn=%s", [sn])
            if oid:
                db_client.execute("DELETE FROM tp_order_goods WHERE order_id=%s", [oid])
                db_client.execute("DELETE FROM tp_order WHERE order_id=%s", [oid])
        except Exception as exc:  # 清理失败只记录，不掩盖用例本身结果
            log.warning("清理订单 %s 失败：%s", sn, exc)
    try:
        db_client.execute("DELETE FROM tp_cart WHERE user_id=%s", [uid])
        db_client.execute("DELETE FROM tp_user_address WHERE user_id=%s", [uid])
        db_client.execute("DELETE FROM tp_users WHERE user_id=%s", [uid])
    except Exception as exc:
        log.warning("清理用户 %s 失败：%s", uid, exc)


@pytest.fixture()
def isolated_user() -> dict:
    """专属用户 + 已登录客户端 + 订单号收集器（供清理用）。"""
    uid, mobile = _create_isolated_user()
    client = HttpClient()
    LoginApi(client).login_ok(username=mobile, password=cfg.account["password"])
    ctx = {"user_id": uid, "mobile": mobile, "client": client, "orders": []}
    try:
        yield ctx
    finally:
        _cleanup(uid, ctx["orders"])


def _stock(goods_id: int, item_id: int) -> tuple[int, int]:
    goods = db_client.get_goods(goods_id)
    spec = db_client.query_one(
        "SELECT store_count FROM tp_spec_goods_price WHERE goods_id=%s AND item_id=%s",
        [goods_id, item_id],
    )
    assert goods and spec, "商品或规格不存在"
    return int(goods["store_count"]), int(spec["store_count"])


@allure.feature("订单模块")
@allure.story("下单-取消全链路")
class TestOrderFlow:
    @allure.title("登录→加购→设地址→提交订单→取消：接口+数据库全链路断言")
    @pytest.mark.order
    @pytest.mark.smoke
    def test_submit_and_cancel_order(self, isolated_user):
        uid = isolated_user["user_id"]
        client = isolated_user["client"]
        cart_api = CartApi(client)
        order_api = OrderApi(client)
        address_api = AddressApi(client)

        base_goods, base_item = _stock(GOODS_ID, ITEM_ID)
        reduce = int(db_client.scalar("SELECT value FROM tp_config WHERE name='reduce'") or 0)
        log.info("初始库存 goods=%s item=%s reduce=%s", base_goods, base_item, reduce)

        # 1) 加入购物车
        with allure.step("加入购物车"):
            resp = cart_api.add(GOODS_ID, goods_num=1, item_id=ITEM_ID)
            check_status(resp, 200)
            check_biz(resp, 1)
            items = db_client.get_cart_items(uid)
            assert len(items) == 1, f"购物车应有 1 条，实际 {len(items)}"
            assert int(items[0]["goods_id"]) == GOODS_ID
            assert int(items[0]["goods_num"]) == 1

        # 2) 新增收货地址
        with allure.step("新增收货地址"):
            payload = data_factory.address_payload()
            resp = address_api.save(**payload)
            check_status(resp, 200)
            body = check_biz(resp, 1)
            address_id = body["result"]["address_id"]
            assert address_id, f"未返回 address_id：{resp.brief()}"

        # 3) 提交订单
        with allure.step("提交订单"):
            user_note = "autotest-order-flow"
            resp = cart_api.submit_order(address_id=address_id, user_note=user_note)
            check_status(resp, 200)
            body = check_biz(resp, 1, "提交订单成功")
            order_sn = str(body["result"])
            assert order_sn, f"未返回订单号：{resp.brief()}"
            isolated_user["orders"].append(order_sn)  # 先登记，失败也能清理

        with allure.step("数据库断言：订单主表 + 明细"):
            order = db_client.query_one("SELECT * FROM tp_order WHERE order_sn=%s", [order_sn])
            assert order, f"订单 {order_sn} 未落库"
            order_id = int(order["order_id"])
            assert int(order["user_id"]) == uid
            assert int(order["order_status"]) == 0
            assert int(order["pay_status"]) == 0
            assert Decimal(str(order["goods_price"])) == GOODS_PRICE
            assert Decimal(str(order["order_amount"])) == (
                Decimal(str(order["goods_price"])) + Decimal(str(order["shipping_price"]))
            ), f"订单总额应等于商品价+运费，实际 {order['order_amount']}"
            # 收货信息按地址回填
            assert order["consignee"] == payload["consignee"]
            assert order["mobile"] == payload["mobile"]
            assert int(order["province"]) == 1 and int(order["city"]) == 2 and int(order["district"]) == 3
            assert order["address"] == payload["address"]
            assert order["user_note"] == user_note

            goods_rows = db_client.query("SELECT * FROM tp_order_goods WHERE order_id=%s", [order_id])
            assert len(goods_rows) == 1, f"订单明细应有 1 条，实际 {len(goods_rows)}"
            og = goods_rows[0]
            assert int(og["goods_id"]) == GOODS_ID
            assert int(og["item_id"]) == ITEM_ID
            assert int(og["goods_num"]) == 1
            assert og["spec_key"] == SPEC_KEY
            assert Decimal(str(og["goods_price"])) == GOODS_PRICE

        with allure.step("库存断言：下单后（按 reduce 规则自适应）"):
            goods_after, item_after = _stock(GOODS_ID, ITEM_ID)
            if reduce == 1:
                assert goods_after == base_goods - 1, f"reduce=1 下单应扣减，期望 {base_goods-1}，实际 {goods_after}"
                assert item_after == base_item - 1
            else:
                assert goods_after == base_goods, f"reduce={reduce} 下单不应扣库存，期望 {base_goods}，实际 {goods_after}"
                assert item_after == base_item

        # 4) 取消订单
        with allure.step("取消订单"):
            resp = order_api.cancel(order_id)
            check_status(resp, 200)
            check_biz(resp, 1, "操作成功")
            row = db_client.query_one("SELECT order_status FROM tp_order WHERE order_id=%s", [order_id])
            assert int(row["order_status"]) == 3, f"取消后订单状态应为 3，实际 {row['order_status']}"

        with allure.step("库存断言：取消后回到下单前基线"):
            goods_final, item_final = _stock(GOODS_ID, ITEM_ID)
            assert goods_final == base_goods, f"取消后库存应回到 {base_goods}，实际 {goods_final}"
            assert item_final == base_item, f"取消后规格库存应回到 {base_item}，实际 {item_final}"

        with allure.step("重复取消被拒绝（异常场景）"):
            resp = order_api.cancel(order_id)
            check_status(resp, 200)
            body = resp.body
            assert body.get("status") == -1, f"重复取消应失败，实际 {resp.brief()}"
            assert "已取消" in str(body.get("msg", "")), f"提示语不符：{body.get('msg')!r}"

    @allure.title("取消不存在的订单提示订单不存在")
    @pytest.mark.order
    @pytest.mark.negative
    def test_cancel_nonexistent_order(self, isolated_user):
        order_api = OrderApi(isolated_user["client"])
        resp = order_api.cancel(99999999)
        check_status(resp, 200)
        body = resp.body
        assert body.get("status") == -1
        assert "订单不存在" in str(body.get("msg", "")), f"提示语不符：{body.get('msg')!r}"

    @allure.title("未登录提交订单被拦截（status=-100 登录超时）")
    @pytest.mark.order
    @pytest.mark.negative
    def test_submit_order_without_login(self, anon_client):
        cart_api = CartApi(anon_client)
        resp = cart_api.submit_order(address_id=0)
        check_status(resp, 200)
        body = resp.body
        assert body.get("status") == -100, f"未登录下单应返回 -100，实际 {resp.brief()}"
