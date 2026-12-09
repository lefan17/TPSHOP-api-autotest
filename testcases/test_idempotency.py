# -*- coding: utf-8 -*-
"""
幂等性用例
==========
背景：HTTP 写操作可能因网络重试/用户手抖被重复提交（见 F10 修复：非幂等写不再自动重试，
      但"客户端重复提交"依然会发生）。这里验证：同一写操作重复执行时，结果一致、不产生脏数据。

覆盖：
1. 重复取消同一订单：第一次成功取消，第二次返回"已取消"，订单状态始终是"已取消"，不重复处理；
2. 重复把同一地址设为默认：无论调用几次，最终只有一个默认地址；
3. 重复删除同一地址：第二次不报 500，数据保持"已删除"。

数据准备与清理全部自包含，不依赖其它用例执行顺序。
"""
from __future__ import annotations

import allure
import pytest

from api.address_api import AddressApi
from api.order_api import OrderApi
from common import db_client
from common.assert_util import check_biz
from common.data_factory import address_payload, now_ms, unique_suffix
from config.settings import cfg


def _unique_text(prefix: str) -> str:
    return (prefix + str(now_ms()) + unique_suffix(4))[:20]


def _seed_order(uid: int, order_sn: str) -> int:
    db_client.execute("DELETE FROM tp_order WHERE order_sn=%s", [order_sn])
    db_client.execute(
        "INSERT INTO tp_order "
        "(order_sn,user_id,order_status,pay_status,shipping_status,prom_type,add_time,"
        "consignee,address,mobile,zipcode,email,shipping_code,shipping_name,pay_code,pay_name) "
        "VALUES (%s,%s,0,0,0,0,%s,%s,%s,%s,%s,%s,'','','','')",
        [order_sn, uid, int(now_ms() / 1000), "幂等测试", "幂等测试地址", "13800000000", "100010", "idem@example.com"],
    )
    row = db_client.query_one("SELECT order_id FROM tp_order WHERE order_sn=%s", [order_sn])
    return int(row["order_id"])


@allure.feature("幂等性")
@allure.story("重复操作结果一致")
class TestIdempotency:
    @allure.title("重复取消同一订单：结果一致且不会重复处理")
    @pytest.mark.order
    def test_repeat_cancel_order_consistent(self, login_client):
        user_id = int(cfg.account["user_id"])
        order_id = _seed_order(user_id, _unique_text("IDEM"))
        api = OrderApi(login_client)
        try:
            first = api.cancel(order_id)
            check_biz(first, 1, "操作成功")
            st1 = db_client.scalar("SELECT order_status FROM tp_order WHERE order_id=%s", [order_id])
            assert int(st1) == 3, f"首次取消后订单状态应为3（已取消），实际 {st1}"

            second = api.cancel(order_id)
            assert second.status_code != 500, f"重复取消不应 500：{second.brief()}"
            assert second.body.get("status") == -1 and "已取消" in str(second.body.get("msg")), (
                f"重复取消应返回『该订单已取消』，实际 {second.body}"
            )
            st2 = db_client.scalar("SELECT order_status FROM tp_order WHERE order_id=%s", [order_id])
            assert int(st2) == 3, f"重复取消后订单状态应仍为3，实际 {st2}"
        finally:
            db_client.execute("DELETE FROM tp_order_action WHERE order_id=%s", [order_id])
            db_client.execute("DELETE FROM tp_order WHERE order_id=%s", [order_id])

    @allure.title("重复把同一地址设为默认：始终只有一个默认地址")
    @pytest.mark.address
    def test_repeat_set_default_stable(self, address_api):
        user_id = int(cfg.account["user_id"])
        r1 = address_api.save(**address_payload())
        check_biz(r1, 1)
        id1 = int(r1.body["result"]["address_id"])
        address_api.created_ids.append(id1)

        r2 = address_api.save(**address_payload())
        check_biz(r2, 1)
        id2 = int(r2.body["result"]["address_id"])
        address_api.created_ids.append(id2)

        address_api.set_default(id1)
        address_api.set_default(id1)

        rows = db_client.query(
            "SELECT address_id,is_default FROM tp_user_address WHERE address_id IN (%s,%s)",
            [id1, id2],
        )
        state = {int(r["address_id"]): int(r["is_default"]) for r in rows}
        assert state.get(id1) == 1, f"地址 {id1} 应为默认，实际 {state}"
        assert state.get(id2) == 0, f"地址 {id2} 不应为默认，实际 {state}"

    @allure.title("重复删除同一地址：第二次不报错且数据已不存在")
    @pytest.mark.address
    @pytest.mark.negative
    def test_repeat_delete_address_no_error(self, address_api):
        created = address_api.save(**address_payload())
        check_biz(created, 1)
        address_id = int(created.body["result"]["address_id"])

        address_api.delete(address_id)
        assert (
            db_client.query_one("SELECT address_id FROM tp_user_address WHERE address_id=%s", [address_id])
            is None
        ), "首次删除后地址应不存在"

        again = address_api.delete(address_id)
        assert again.status_code != 500, f"重复删除不应 500：{again.brief()}"
        assert (
            db_client.query_one("SELECT address_id FROM tp_user_address WHERE address_id=%s", [address_id])
            is None
        ), "重复删除后地址仍应不存在"
