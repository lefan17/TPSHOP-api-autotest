# -*- coding: utf-8 -*-
"""
pytest 全局夹具（fixture）
==========================
fixture 是 pytest 里"提前准备好东西、用完自动收拾"的机制。
本文件提供 4 类夹具 + 3 个专属用户辅助函数：

1. anon_client    ：未登录的 HTTP 客户端（测"未登录"场景）
2. login_client   ：配置账号的已登录客户端（整个会话复用一次登录，供只读类用例）
3. cart_api       ：购物车接口对象，每条用例一个专属用户，用例后连同用户删除
4. address_api    ：地址接口对象，每条用例一个专属用户，用例后连同用户删除

> 为什么购物车/地址要用"专属用户"而不是共用 user_id？
> 共用账号时，多条用例或两个进程会互相删对方的购物车/地址，表现为
> "单跑通过、并发偶发假红"。每条用例复制一个专属用户后，彼此数据不重叠，
> 既可重复连跑，也可两进程同库并行。
"""
from __future__ import annotations

import time

import pytest

from api.address_api import AddressApi
from api.cart_api import CartApi
from api.login_api import LoginApi
from common import data_factory, db_client
from common.http_client import HttpClient
from common.logger import get_logger
from config.settings import cfg

log = get_logger("conftest")


# ======================================================================
# 专属测试用户：复制配置账号整行，改成随机手机号，得到互不干扰的独立用户
# ======================================================================
def create_isolated_user(nickname: str = "autotest_isolated") -> tuple[int, str]:
    """复制配置账号整行，生成一个新的专属用户，返回 (user_id, mobile)。

    整行复制是因为 tp_users 有一堆 NOT NULL 列，只插三两个字段会直接报错；
    密码沿用原账号，便于直接登录。
    """
    src_id = int(cfg.account["user_id"])
    src = db_client.query_one("SELECT * FROM tp_users WHERE user_id = %s", [src_id])
    if not src:
        raise RuntimeError(f"复制来源用户 user_id={src_id} 不存在，无法创建专属测试用户")

    last_err = None
    for _ in range(5):  # 手机号极小概率撞库，撞了就换一个重试
        mobile = data_factory.random_mobile()
        if db_client.query_one("SELECT 1 FROM tp_users WHERE mobile = %s", [mobile]):
            continue
        row = dict(src)
        row.pop("user_id", None)
        row["mobile"] = mobile
        row["email"] = f"autotest_{data_factory.unique_suffix()}@example.com"
        row["nickname"] = nickname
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
        uid = db_client.scalar("SELECT user_id FROM tp_users WHERE mobile = %s", [mobile])
        if uid:
            log.info("创建专属测试用户 user_id=%s mobile=%s nickname=%s", uid, mobile, nickname)
            return int(uid), mobile
    raise RuntimeError(f"创建专属测试用户失败：{last_err}")


def cleanup_isolated_user(user_id: int) -> None:
    """删除专属用户的购物车、地址和用户本身（清理失败只记录，不掩盖用例结果）。"""
    try:
        db_client.execute("DELETE FROM tp_cart WHERE user_id = %s", [user_id])
        db_client.execute("DELETE FROM tp_user_address WHERE user_id = %s", [user_id])
        db_client.execute("DELETE FROM tp_users WHERE user_id = %s", [user_id])
    except Exception as exc:
        log.warning("清理专属用户 %s 失败：%s", user_id, exc)


def _login_as(mobile: str) -> HttpClient:
    """用专属用户的手机号登录，返回带会话的客户端。"""
    client = HttpClient()
    LoginApi(client).login_ok(username=mobile, password=cfg.account["password"])
    return client


@pytest.fixture()
def isolated_user() -> dict:
    """专属用户 + 已登录客户端（供“确认某用户没有数据”这类场景使用）。"""
    user_id, mobile = create_isolated_user("autotest_guest")
    try:
        yield {"user_id": user_id, "mobile": mobile, "client": _login_as(mobile)}
    finally:
        cleanup_isolated_user(user_id)


# ----------------------------------------------------------------------
# 会话级：测前健康检查
# ----------------------------------------------------------------------
@pytest.fixture(scope="session", autouse=True)
def service_health_check():
    """开跑前先确认被测系统是活的。"""
    url = cfg.url("/")
    try:
        resp = HttpClient().get("/", allow_redirects=False)
        if resp.status_code == 0:
            raise RuntimeError("HTTP 请求失败（连接被拒绝或超时）")
    except Exception as exc:
        pytest.exit(
            f"\n[ERROR] 被测系统不可访问：{url}\n"
            f"        原因：{exc}\n"
            f"        请先执行：python start_server.py\n",
            returncode=2,
        )
    log.info("健康检查通过：%s", url)


@pytest.fixture(scope="session", autouse=True)
def cleanup_guest_cart(service_health_check):
    """会话结束清理“游客购物车桶”(tp_cart.user_id=0)。

    TPSHOP 允许游客加购，会把数据写进 user_id=0 的公共桶；不清理的话
    tp_cart 会随每次跑测试不断累积。这里在整轮测试结束后统一删除。
    """
    yield
    try:
        n = db_client.execute("DELETE FROM tp_cart WHERE user_id = 0")
        if n:
            log.info("清理游客购物车 %s 行", n)
    except Exception as exc:
        log.warning("清理游客购物车失败：%s", exc)


# ----------------------------------------------------------------------
# 函数级：未登录客户端
# ----------------------------------------------------------------------
@pytest.fixture()
def anon_client() -> HttpClient:
    """全新的、没有登录态的客户端（每条用例一个，避免会话被污染）。"""
    return HttpClient()


# ----------------------------------------------------------------------
# 会话级：登录客户端（配置账号，整个测试会话只登录一次）
# ----------------------------------------------------------------------
@pytest.fixture(scope="session")
def login_client() -> HttpClient:
    """用配置里的测试账号登录一次，后续只读类用例共享这个会话。"""
    client = HttpClient()
    login_api = LoginApi(client)
    login_api.login_ok()
    log.info("测试账号登录成功：%s", cfg.account["username"])
    return client


# ----------------------------------------------------------------------
# 函数级：购物车（专属用户 + 自带清理）
# ----------------------------------------------------------------------
@pytest.fixture()
def cart_api() -> CartApi:
    """返回购物车接口对象，绑定一个专属用户。

    前置：复制专属用户并登录（购物车天然为空，不依赖别人数据）；
    后置：删除该用户的购物车、地址和用户本身（无论成功失败都清理）。
    """
    user_id, mobile = create_isolated_user("autotest_cart")
    api = CartApi(_login_as(mobile))
    api.user_id = user_id  # 用例用它做数据库断言
    api.mobile = mobile
    try:
        yield api
    finally:
        cleanup_isolated_user(user_id)


# ----------------------------------------------------------------------
# 函数级：地址（专属用户 + 自带清理）
# ----------------------------------------------------------------------
@pytest.fixture()
def address_api():
    """返回地址接口对象，绑定一个专属用户，结束后连同用户一起删除。"""
    user_id, mobile = create_isolated_user("autotest_address")
    api = AddressApi(_login_as(mobile))
    api.user_id = user_id
    api.mobile = mobile
    api.created_ids = []
    try:
        yield api
    finally:
        cleanup_isolated_user(user_id)
