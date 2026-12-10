# -*- coding: utf-8 -*-
"""
覆盖补齐用例：三个此前"零用例"的接口
====================================
前一轮覆盖盘点发现 Login.user_info、Goods.ajax_goods_list、Order.cancel 三个接口完全没有用例，
这里补齐各自的正向 + 反向：

1. Login.user_info
   - 正向：登录后能拿到个人信息页，页面包含当前登录手机号；
   - 反向：未登录访问被重定向到登录页（不会把信息裸露给游客）。
2. Goods.ajax_goods_list
   - 正向：分类商品列表接口应返回商品 HTML 片段；
   - 边界：不存在的分类不 500，平稳返回。
3. Order.cancel
   - 正向：用户能取消自己可取消的订单，订单状态变为"已取消(3)"；
   - 反向：取消不存在的订单返回"订单不存在"。

说明：
- ajaxGoodsList 实测恒返回空内容，根因是模板 ajaxGoodsList.html 遍历的变量名是 goods_list，
  而控制器 assign 的变量名是 lists（名字不匹配），属被测系统真 bug，正向用例用 xfail 标注，
  修复后会自动 XPASS 提醒去掉标记。
"""
from __future__ import annotations

import allure
import pytest

from api.goods_api import GoodsApi
from api.login_api import LoginApi
from api.order_api import OrderApi
from common import db_client
from common.assert_util import check_biz, check_status
from common.data_factory import now_ms, unique_suffix
from data.testdata import MISSING_ORDER_ID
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
        [order_sn, uid, int(now_ms() / 1000), "补齐测试", "补齐测试地址", "13800000000", "100010", "gap@example.com"],
    )
    row = db_client.query_one("SELECT order_id FROM tp_order WHERE order_sn=%s", [order_sn])
    return int(row["order_id"])


@allure.feature("覆盖补齐")
@allure.story("零用例接口")
class TestCoverageGaps:
    # ---------------- Login.user_info ----------------
    @allure.title("登录后可获取个人信息页（user_info 正向）")
    @pytest.mark.login
    def test_user_info_positive(self, login_client):
        resp = LoginApi(login_client).user_info()
        check_status(resp, 200)
        assert len(resp.text) > 500, f"个人信息页内容过短，疑似异常页：{resp.brief()}"
        assert cfg.account["username"] in resp.text, (
            "个人信息页应展示当前登录手机号，实际未包含"
        )

    @allure.title("未登录访问 user_info 应跳转登录页（user_info 反向）")
    @pytest.mark.login
    @pytest.mark.negative
    def test_user_info_requires_login(self, anon_client):
        resp = LoginApi(anon_client).user_info()
        assert resp.status_code in (301, 302), (
            f"未登录访问个人信息应被重定向到登录页，实际 {resp.brief()}"
        )

    # ---------------- Goods.ajax_goods_list ----------------
    @allure.title("分类商品列表接口返回商品 HTML 片段（ajaxGoodsList 正向）")
    @pytest.mark.goods
    @pytest.mark.xfail(
        reason="已知缺陷：模板 ajaxGoodsList.html 遍历 goods_list，但控制器 assign 的变量名是 lists，接口恒返回空内容",
        strict=True,
    )
    def test_ajax_goods_list_positive(self, anon_client):
        resp = GoodsApi(anon_client).ajax_goods_list(0)
        check_status(resp, 200)
        assert len(resp.text) > 0, (
            "分类商品列表应返回商品 HTML 片段，实际为空（goods_list 与 lists 变量名不匹配）"
        )

    @allure.title("不存在的分类不应 500（ajaxGoodsList 边界）")
    @pytest.mark.goods
    @pytest.mark.negative
    def test_ajax_goods_list_invalid_category(self, anon_client):
        resp = GoodsApi(anon_client).ajax_goods_list(99999999)
        assert resp.status_code == 200, f"不存在的分类应平稳返回 200，实际 {resp.status_code}"
        assert "Exception" not in resp.text and "系统错误" not in resp.text, (
            f"不存在的分类不应抛异常页：{resp.brief()}"
        )

    # ---------------- Order.cancel ----------------
    @allure.title("用户能成功取消自己可取消的订单（cancel_order 正向）")
    @pytest.mark.order
    def test_order_cancel_positive(self, login_client):
        user_id = int(cfg.account["user_id"])
        order_id = _seed_order(user_id, _unique_text("COV"))
        try:
            resp = OrderApi(login_client).cancel(order_id)
            check_biz(resp, 1, "操作成功")
            status = db_client.scalar(
                "SELECT order_status FROM tp_order WHERE order_id=%s", [order_id]
            )
            assert int(status) == 3, f"取消后订单状态应为3（已取消），实际 {status}"
        finally:
            db_client.execute("DELETE FROM tp_order_action WHERE order_id=%s", [order_id])
            db_client.execute("DELETE FROM tp_order WHERE order_id=%s", [order_id])

    @allure.title("取消不存在的订单返回订单不存在（cancel_order 反向）")
    @pytest.mark.order
    @pytest.mark.negative
    def test_order_cancel_not_exist(self, login_client):
        resp = OrderApi(login_client).cancel(MISSING_ORDER_ID)
        check_status(resp, 200)
        check_biz(resp, -1, "订单不存在")
