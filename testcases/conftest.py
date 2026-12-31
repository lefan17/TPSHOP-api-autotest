# -*- coding: utf-8 -*-
"""
pytest 全局夹具（fixture）
==========================
fixture 是 pytest 里"提前准备好东西、用完自动收拾"的机制。
本文件提供 5 类夹具：

1. anon_client    ：未登录的 HTTP 客户端（测"未登录"场景）
2. login_client   ：已登录的 HTTP 客户端（整个测试会话复用一次登录）
3. cart_api       ：购物车接口对象，并在用例前后自动清空购物车，保证用例互不影响
4. guest_cart_api ：游客购物车接口对象，只按当前 PHP 会话清理自己的临时车
5. address_api    ：地址接口对象，并在用例后自动删除本次新增的地址
6. cancellable_order：可取消订单造数，用例后精确清理订单与动作日志

> 初学者理解要点：
> - scope="session" 的夹具只执行一次，速度快，但要注意"数据不要互相污染"；
> - yield 之前是准备，yield 之后是清理，即使用例失败也会执行。
"""
from __future__ import annotations

import pytest

from api.address_api import AddressApi
from api.cart_api import CartApi
from api.login_api import LoginApi
from common import db_client
from common.assert_util import check_biz
from common.http_client import HttpClient
from common.logger import get_logger
from common.data_factory import now_ms, unique_suffix
from config.settings import cfg

log = get_logger("conftest")


# ----------------------------------------------------------------------
# 会话级：测前健康检查
# ----------------------------------------------------------------------
@pytest.fixture(scope="session", autouse=True)
def service_health_check():
    """开跑前先确认被测系统是活的。

    没有这个检查时，如果服务没启动，30 条用例会全部连接失败，
    初学者很难看出"其实是服务没开"。这里直接给出可执行的解决办法。
    """
    url = cfg.url("/Mobile/Goods/ajax_category")
    try:
        resp = HttpClient().get("/Mobile/Goods/ajax_category")
        if resp.status_code != 200 or not isinstance(resp.json(), (dict, list)):
            raise RuntimeError(f"目标端口不是可用的 TPSHOP：{resp.brief()}")
    except Exception as exc:
        pytest.exit(
            f"\n[ERROR] 被测系统不可访问：{url}\n"
            f"        原因：{exc}\n"
            f"        请先执行：python start_server.py\n",
            returncode=2,
        )
    log.info("健康检查通过：%s", url)


# ----------------------------------------------------------------------
# 函数级：可取消订单（自带造数与精确清理）
# ----------------------------------------------------------------------
@pytest.fixture()
def cancellable_order(login_client: HttpClient) -> int:
    user_id = int(cfg.account["user_id"])
    order_sn = ("CO" + str(now_ms()) + unique_suffix(4))[:20]
    db_client.execute(
        "INSERT INTO tp_order "
        "(order_sn,user_id,order_status,pay_status,shipping_status,prom_type,add_time,"
        "consignee,address,mobile,zipcode,email,shipping_code,shipping_name,pay_code,pay_name) "
        "VALUES (%s,%s,0,0,0,0,%s,%s,%s,%s,%s,%s,'','','','')",
        [order_sn, user_id, int(now_ms() / 1000), "自动化测试", "自动化测试地址", "13800000000", "100010", "autotest@example.com"],
    )
    row = db_client.query_one("SELECT order_id FROM tp_order WHERE order_sn=%s", [order_sn])
    order_id = int(row["order_id"])
    try:
        yield order_id
    finally:
        db_client.execute("DELETE FROM tp_order_action WHERE order_id=%s", [order_id])
        db_client.execute("DELETE FROM tp_order WHERE order_id=%s", [order_id])


# ----------------------------------------------------------------------
# 会话级：未登录客户端
# ----------------------------------------------------------------------
@pytest.fixture()
def anon_client() -> HttpClient:
    """全新的、没有登录态的客户端。

    这里刻意用函数级（每条用例一个），因为登录用例会产生会话 cookie，
    如果整个会话共用一个客户端，"未登录"场景就会被污染。
    """
    return HttpClient()


@pytest.fixture()
def guest_cart_api(anon_client: HttpClient) -> CartApi:
    """游客车用例结束后，只删除当前 PHPSESSID 拥有的临时车。

    清理异常不再吞掉：失败会让 pytest 明确报告清理错误，避免残留数据
    悄悄影响后续执行，也不会误删其他 worker 或其他访客的购物车。
    """
    yield CartApi(anon_client)
    session_id = anon_client.cookie("PHPSESSID")
    if not session_id:
        log.info("游客用例未产生 PHPSESSID，无游客车需要清理")
        return
    removed = db_client.clear_guest_cart(session_id)
    log.info("已按当前会话回收游客购物车行：%s", removed)


# ----------------------------------------------------------------------
# 会话级：登录客户端（整个测试会话只登录一次）
# ----------------------------------------------------------------------
@pytest.fixture(scope="session")
def login_client() -> HttpClient:
    """用配置里的测试账号登录一次，后续用例共享这个会话。

    这样做的好处：登录接口本身很慢（要写登录日志、清理超时订单），
    没必要每条用例都登录一遍。
    """
    client = HttpClient()
    login_api = LoginApi(client)
    # 分层约定：api 层只发请求，业务成功断言放在夹具/用例层（原 login_ok 已从 api 层移除）
    check_biz(login_api.do_login(cfg.account["username"], cfg.account["password"]), 1, "登陆成功")
    log.info("测试账号登录成功：%s", cfg.account["username"])
    return client


# ----------------------------------------------------------------------
# 函数级：购物车（自带清理）
# ----------------------------------------------------------------------
@pytest.fixture()
def cart_api(login_client: HttpClient) -> CartApi:
    """返回购物车接口对象。

    前置：清空测试账号的购物车（避免上一条用例留下的数据干扰）；
    后置：再清一次（无论用例成功失败都清理）。
    """
    user_id = int(cfg.account["user_id"])
    db_client.clear_cart(user_id)
    yield CartApi(login_client)
    db_client.clear_cart(user_id)


# ----------------------------------------------------------------------
# 函数级：地址（自带清理）
# ----------------------------------------------------------------------
@pytest.fixture()
def address_api(login_client: HttpClient):
    """返回地址接口对象，并记录用例新增的地址，结束后删除。

    用法：在用例里调用 address_api.save(...) 后，把返回的 address_id 追加到
    address_api.created_ids（本夹具已经帮你挂好列表）。
    """
    user_id = int(cfg.account["user_id"])
    before_ids = {row["address_id"] for row in db_client.get_addresses(user_id)}
    api = AddressApi(login_client)
    api.created_ids = []  # 兼容用例手动登记；实际清理以"新增差集"为准，忘记 append 也会清
    yield api
    # 自动差集清理：删除本用例期间新增的所有地址，不依赖用例手动 append（F5）
    after_ids = {row["address_id"] for row in db_client.get_addresses(user_id)}
    to_delete = set(api.created_ids) | (after_ids - before_ids)
    for address_id in to_delete:
        try:
            api.delete(address_id)
        except Exception as exc:  # 清理失败只记录，不掩盖用例本身的失败
            log.warning("清理地址 %s 失败：%s", address_id, exc)
