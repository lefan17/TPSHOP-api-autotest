# -*- coding: utf-8 -*-
"""
数据库工具
==========
接口测试为什么需要数据库？
1. 校验数据真的落库了（接口返回成功 ≠ 数据库写成功）；
2. 准备/清理测试数据（比如购物车、收货地址）；
3. 定位问题（接口返回异常时，直接查库看数据是否正常）。

注意：这里只读为主；写操作请只在测试数据清理场景使用，并且必须带 where 条件。

P6 可维护性：所有表名/列名集中成常量（TBL_* / COL_*），且把用例常用的查询/写入封装成函数，
用例里不再直接拼接硬编码表名/列名——改表结构只改本文件一处。
"""
from __future__ import annotations

import time
from contextlib import contextmanager
from typing import Any, Dict, Iterable, List, Optional

import pymysql

from common.logger import get_logger
from config.settings import cfg

log = get_logger("db")

# ----------------------------------------------------------------------
# 表名 / 列名常量（P6：唯一出处，禁止在用例里硬编码表名/列名）
# ----------------------------------------------------------------------
TBL_USERS = "tp_users"
TBL_CART = "tp_cart"
TBL_ADDRESS = "tp_user_address"
TBL_GOODS = "tp_goods"
TBL_SPEC = "tp_spec_goods_price"
TBL_ORDER = "tp_order"
TBL_ORDER_GOODS = "tp_order_goods"
TBL_CONFIG = "tp_config"

COL_USER_ID = "user_id"
COL_MOBILE = "mobile"
COL_GOODS_ID = "goods_id"
COL_ITEM_ID = "item_id"
COL_ORDER_SN = "order_sn"
COL_ORDER_ID = "order_id"
COL_SPEC_KEY = "spec_key"


@contextmanager
def connection():
    """获取一个数据库连接（用完自动关闭）。"""
    conn = pymysql.connect(
        host=cfg.db["host"],
        port=int(cfg.db["port"]),
        user=cfg.db["user"],
        password=cfg.db["password"],
        database=cfg.db["name"],
        charset=cfg.db.get("charset", "utf8mb4"),
        cursorclass=pymysql.cursors.DictCursor,
        autocommit=True,
    )
    try:
        yield conn
    finally:
        conn.close()


def query(sql: str, args: Optional[Iterable[Any]] = None) -> List[Dict[str, Any]]:
    """查询多条，返回 [{列名: 值}, ...]。参数用 %s 占位，防 SQL 注入。"""
    log.info("SQL: %s | args=%s", " ".join(sql.split()), args)
    with connection() as conn, conn.cursor() as cur:
        cur.execute(sql, tuple(args) if args else None)
        return list(cur.fetchall())


def query_one(sql: str, args: Optional[Iterable[Any]] = None) -> Optional[Dict[str, Any]]:
    """查询一条，没有则返回 None。"""
    rows = query(sql, args)
    return rows[0] if rows else None


def scalar(sql: str, args: Optional[Iterable[Any]] = None, default: Any = None) -> Any:
    """查询单个值，例如 select count(*) ..."""
    row = query_one(sql, args)
    if not row:
        return default
    return list(row.values())[0]


def execute(sql: str, args: Optional[Iterable[Any]] = None) -> int:
    """执行写操作，返回影响行数。仅用于测试数据准备/清理。"""
    log.info("EXEC: %s | args=%s", " ".join(sql.split()), args)
    with connection() as conn, conn.cursor() as cur:
        affected = cur.execute(sql, tuple(args) if args else None)
        conn.commit()
        return affected


# ----------------------------------------------------------------------
# 用户
# ----------------------------------------------------------------------
def get_user_by_mobile(mobile: str) -> Optional[Dict[str, Any]]:
    return query_one(f"SELECT * FROM {TBL_USERS} WHERE mobile = %s", [mobile])


def get_user_by_id(user_id: int) -> Optional[Dict[str, Any]]:
    return query_one(f"SELECT * FROM {TBL_USERS} WHERE user_id = %s", [user_id])


def mobile_exists(mobile: str) -> bool:
    """手机号是否已被占用（造隔离用户时防撞库）。"""
    return bool(query_one(f"SELECT 1 FROM {TBL_USERS} WHERE mobile = %s", [mobile]))


def clone_user(src_id: int, mobile: str, email: str, nickname: str,
               reg_time: Optional[int] = None) -> int:
    """复制一个现成账号整行、替换手机号/邮箱/昵称，插入一个新用户，返回新 user_id。

    为什么要整行复制：tp_users 有一堆 NOT NULL 列（last_ip/qq/push_id 等），
    只插三两个字段会直接报错；复制现成账号最稳，密码沿用原账号的密码。
    """
    src = get_user_by_id(src_id)
    if not src:
        raise AssertionError(f"复制来源用户 user_id={src_id} 不存在")
    row = dict(src)
    row.pop("user_id", None)
    row["mobile"] = mobile
    row["email"] = email
    row["nickname"] = nickname
    row["reg_time"] = int(reg_time if reg_time is not None else time.time())
    row["last_login"] = 0
    row["token"] = ""
    cols = list(row.keys())
    sql = (
        f"INSERT INTO {TBL_USERS} (" + ",".join("`" + c + "`" for c in cols) + ") VALUES ("
        + ",".join(["%s"] * len(cols)) + ")"
    )
    execute(sql, [row[c] for c in cols])
    return int(scalar(f"SELECT user_id FROM {TBL_USERS} WHERE mobile=%s", [mobile]))


def delete_user_all(user_id: int) -> None:
    """删除某个测试用户及其购物车、地址（测试数据清理用）。"""
    execute(f"DELETE FROM {TBL_CART} WHERE user_id = %s", [user_id])
    execute(f"DELETE FROM {TBL_ADDRESS} WHERE user_id = %s", [user_id])
    execute(f"DELETE FROM {TBL_USERS} WHERE user_id = %s", [user_id])


# ----------------------------------------------------------------------
# 购物车
# ----------------------------------------------------------------------
def get_cart_items(user_id: int) -> List[Dict[str, Any]]:
    return query(
        f"SELECT * FROM {TBL_CART} WHERE user_id = %s ORDER BY id DESC",
        [user_id],
    )


def get_cart_items_by_user_goods(user_id: int, goods_id: int) -> List[Dict[str, Any]]:
    return query(
        f"SELECT * FROM {TBL_CART} WHERE user_id = %s AND goods_id = %s",
        [user_id, goods_id],
    )


def get_guest_cart_items(goods_id: int) -> List[Dict[str, Any]]:
    """游客购物车桶（user_id=0）里是否存在某商品。"""
    return query(
        f"SELECT id FROM {TBL_CART} WHERE user_id = 0 AND goods_id = %s",
        [goods_id],
    )


def get_cart_goods_num(cart_id: int) -> Optional[int]:
    """取某条购物车记录的数量；记录不存在返回 None。"""
    v = scalar(f"SELECT goods_num FROM {TBL_CART} WHERE id = %s", [cart_id])
    return int(v) if v is not None else None


def clear_cart(user_id: int) -> int:
    """清空某个用户的购物车（测试数据清理用）。"""
    return execute(f"DELETE FROM {TBL_CART} WHERE user_id = %s", [user_id])


# ----------------------------------------------------------------------
# 收货地址
# ----------------------------------------------------------------------
def get_addresses(user_id: int) -> List[Dict[str, Any]]:
    return query(
        f"SELECT * FROM {TBL_ADDRESS} WHERE user_id = %s ORDER BY address_id DESC",
        [user_id],
    )


def delete_address(address_id: int) -> int:
    return execute(f"DELETE FROM {TBL_ADDRESS} WHERE address_id = %s", [address_id])


# ----------------------------------------------------------------------
# 商品 / 规格
# ----------------------------------------------------------------------
def get_goods(goods_id: int) -> Optional[Dict[str, Any]]:
    return query_one(f"SELECT * FROM {TBL_GOODS} WHERE goods_id = %s", [goods_id])


def get_spec_item(goods_id: int) -> Optional[Dict[str, Any]]:
    """取一个可售规格（购物车接口要求传 item_id）。"""
    return query_one(
        f"SELECT * FROM {TBL_SPEC} WHERE goods_id = %s LIMIT 1",
        [goods_id],
    )


def get_spec_store_count(goods_id: int, item_id: int) -> Optional[int]:
    """某规格的库存数量；规格不存在返回 None。"""
    row = query_one(
        f"SELECT store_count FROM {TBL_SPEC} WHERE goods_id=%s AND item_id=%s",
        [goods_id, item_id],
    )
    return int(row["store_count"]) if row else None


# ----------------------------------------------------------------------
# 配置项
# ----------------------------------------------------------------------
def get_config_value(name: str) -> Any:
    """取 tp_config 里某个配置项的值（如 reduce：下单是否扣库存）。"""
    return scalar(f"SELECT value FROM {TBL_CONFIG} WHERE name = %s", [name])


# ----------------------------------------------------------------------
# 订单
# ----------------------------------------------------------------------
def get_order_by_sn(order_sn: str) -> Optional[Dict[str, Any]]:
    return query_one(f"SELECT * FROM {TBL_ORDER} WHERE order_sn = %s", [order_sn])


def get_order_id_by_sn(order_sn: str) -> Optional[int]:
    oid = scalar(f"SELECT order_id FROM {TBL_ORDER} WHERE order_sn = %s", [order_sn])
    return int(oid) if oid is not None else None


def get_order_goods(order_id: int) -> List[Dict[str, Any]]:
    return query(f"SELECT * FROM {TBL_ORDER_GOODS} WHERE order_id = %s", [order_id])


def delete_order(order_id: int) -> None:
    """删除订单及其明细（测试数据清理用）。先删明细再删主表。"""
    execute(f"DELETE FROM {TBL_ORDER_GOODS} WHERE order_id = %s", [order_id])
    execute(f"DELETE FROM {TBL_ORDER} WHERE order_id = %s", [order_id])


def get_order_status(order_id: int) -> Optional[int]:
    """取订单当前状态（0=待付款 3=已取消 等）；订单不存在返回 None。"""
    v = scalar(f"SELECT order_status FROM {TBL_ORDER} WHERE order_id = %s", [order_id])
    return int(v) if v is not None else None
