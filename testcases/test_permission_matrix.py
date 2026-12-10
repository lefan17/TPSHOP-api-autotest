# -*- coding: utf-8 -*-
"""
安全-权限矩阵（水平越权 IDOR）
=============================
补齐此前缺失的三条越权面：
1. 用户 A 修改用户 B 的收货地址；
2. 用户 A 把用户 B 的地址设为默认；
3. 用户 A 查看用户 B 的订单详情。

判定采用「接口拒绝信号 + DB 未被篡改」双证据：
- 接口侧：业务码非 1 / 跳转 / 明确"没有获取到订单信息"；
- 数据侧：B 的地址字段、默认标记、订单页内容均保持原样。

说明：本轮 probe 结果（2026-12-10）三条均已被防护，因此用例按"防护成功"断言；
若后续被测系统出现越权，这里会直接变红，而不是被弱断言吞掉。
"""
from __future__ import annotations

import os

import allure
import pytest

from api.address_api import AddressApi
from api.order_api import OrderApi
from common import db_client
from common.data_factory import address_payload, now_ms


def _foreign_uid() -> int:
    """构造一个绝不属于真实用户的外部 user_id（与 test_security.py 同口径，按 worker 错开）。"""
    worker = os.getenv("PYTEST_XDIST_WORKER", "")
    index = 0
    if worker.startswith("gw"):
        try:
            index = int(worker[2:])
        except ValueError:
            index = 0
    return int(db_client.scalar("SELECT MAX(user_id) FROM tp_users")) + 3000000 + index * 1000


def _seed_foreign_address(uid: int) -> int:
    db_client.execute("DELETE FROM tp_user_address WHERE user_id=%s", [uid])
    db_client.execute(
        "INSERT INTO tp_user_address "
        "(user_id,consignee,email,country,province,city,district,address,zipcode,mobile,is_default) "
        "VALUES (%s,%s,%s,0,1,2,3,%s,%s,%s,0)",
        [uid, "越权测试", "permission_addr@example.com", "越权测试地址", "100010", "13800000000"],
    )
    row = db_client.query_one(
        "SELECT address_id FROM tp_user_address WHERE user_id=%s ORDER BY address_id DESC LIMIT 1",
        [uid],
    )
    return int(row["address_id"])


def _seed_foreign_order(uid: int, order_sn: str) -> int:
    db_client.execute("DELETE FROM tp_order WHERE order_sn=%s", [order_sn])
    db_client.execute(
        "INSERT INTO tp_order "
        "(order_sn,user_id,order_status,pay_status,shipping_status,prom_type,add_time,"
        "consignee,address,mobile,zipcode,email,shipping_code,shipping_name,pay_code,pay_name) "
        "VALUES (%s,%s,0,0,0,0,%s,%s,%s,%s,%s,%s,'','','','')",
        [
            order_sn,
            uid,
            int(now_ms() / 1000),
            "越权测试",
            "越权测试地址",
            "13800000000",
            "100010",
            "permission_order@example.com",
        ],
    )
    row = db_client.query_one("SELECT order_id FROM tp_order WHERE order_sn=%s", [order_sn])
    return int(row["order_id"])


@allure.feature("安全-权限矩阵")
@allure.story("水平越权")
class TestPermissionMatrix:
    @allure.title("用户A不能修改用户B的收货地址（越权应被拒）")
    @pytest.mark.address
    @pytest.mark.negative
    def test_idor_update_foreign_address_forbidden(self, login_client):
        uid = _foreign_uid()
        address_id = _seed_foreign_address(uid)
        try:
            resp = AddressApi(login_client).update(address_id, **address_payload())
            row = db_client.query_one(
                "SELECT consignee FROM tp_user_address WHERE address_id=%s", [address_id]
            )
            assert row is not None, "越权测试地址不应在断言前被删除"
            assert row["consignee"] == "越权测试", (
                f"越权修改成功：用户A 改写了用户B 的地址 {address_id}（IDOR 漏洞）。响应：{resp.brief()}"
            )
            assert resp.body.get("status") != 1, (
                f"越权修改被接口误判为成功：{resp.brief()}"
            )
        finally:
            db_client.execute("DELETE FROM tp_user_address WHERE address_id=%s", [address_id])

    @allure.title("用户A不能把用户B的地址设为默认（越权应被拒）")
    @pytest.mark.address
    @pytest.mark.negative
    def test_idor_set_foreign_address_default_forbidden(self, login_client):
        uid = _foreign_uid()
        address_id = _seed_foreign_address(uid)
        try:
            resp = AddressApi(login_client).set_default(address_id)
            row = db_client.query_one(
                "SELECT is_default FROM tp_user_address WHERE address_id=%s", [address_id]
            )
            assert row is not None, "越权测试地址不应在断言前被删除"
            assert int(row["is_default"]) == 0, (
                f"越权设为默认成功：用户A 修改了用户B 的默认地址 {address_id}。响应：{resp.brief()}"
            )
            # 实测：越权 set_default 返回 200 空响应（静默失败），无 302/业务码拒绝信号；
            # 因此拒绝证据以「B 的 is_default 未被改」为准，HTTP 语义问题记录在 Q-06。
            assert resp.status_code in (200, 301, 302), (
                f"越权设默认接口状态码异常：{resp.brief()}"
            )
        finally:
            db_client.execute("DELETE FROM tp_user_address WHERE address_id=%s", [address_id])

    @allure.title("用户A不能查看用户B的订单详情（越权应被拒）")
    @pytest.mark.order
    @pytest.mark.negative
    def test_idor_view_foreign_order_detail_forbidden(self, login_client):
        uid = _foreign_uid()
        order_sn = "IDOR" + str(now_ms())
        order_id = _seed_foreign_order(uid, order_sn)
        try:
            resp = OrderApi(login_client).order_detail(order_id)
            assert resp.status_code == 200, f"订单详情页应正常返回：{resp.brief()}"
            assert "没有获取到订单信息" in resp.text, (
                f"越权查看成功：用户A 打开了他人的订单 {order_id}（IDOR 漏洞）。响应：{resp.brief()}"
            )
            assert order_sn not in resp.text, "越权页面不应出现用户B 的订单号"
            assert "越权测试" not in resp.text, "越权页面不应出现用户B 的收货人"
        finally:
            db_client.execute("DELETE FROM tp_order WHERE order_id=%s", [order_id])