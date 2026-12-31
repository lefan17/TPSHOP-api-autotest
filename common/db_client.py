# -*- coding: utf-8 -*-
"""
数据库工具
==========
接口测试为什么需要数据库？
1. 校验数据真的落库了（接口返回成功 ≠ 数据库写成功）；
2. 准备/清理测试数据（比如购物车、收货地址）；
3. 定位问题（接口返回异常时，直接查库看数据是否正常）。

注意：这里只读为主；写操作请只在测试数据清理场景使用，并且必须带 where 条件。
"""
from __future__ import annotations

from contextlib import contextmanager
from typing import Any, Dict, Iterable, List, Optional

import pymysql

from common.logger import get_logger
from config.settings import cfg

log = get_logger("db")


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
# 项目常用的几个查询，写成函数，用例里读起来更像业务语言
# ----------------------------------------------------------------------
def get_user_by_mobile(mobile: str) -> Optional[Dict[str, Any]]:
    return query_one("SELECT * FROM tp_users WHERE mobile = %s", [mobile])


def get_cart_items(user_id: int) -> List[Dict[str, Any]]:
    return query(
        "SELECT * FROM tp_cart WHERE user_id = %s ORDER BY id DESC",
        [user_id],
    )


def clear_cart(user_id: int) -> int:
    """清空某个用户的购物车（测试数据清理用）。"""
    return execute("DELETE FROM tp_cart WHERE user_id = %s", [user_id])


def get_guest_cart_items(session_id: str, goods_id: Optional[int] = None) -> List[Dict[str, Any]]:
    """只查询当前 PHP 会话的游客车，避免选中其他并行会话的数据。"""
    if not session_id:
        return []
    sql = "SELECT * FROM tp_cart WHERE user_id = 0 AND session_id = %s"
    args: List[Any] = [session_id]
    if goods_id is not None:
        sql += " AND goods_id = %s"
        args.append(goods_id)
    return query(sql + " ORDER BY id DESC", args)


def clear_guest_cart(session_id: str) -> int:
    """仅清理当前 PHP 会话的游客车，禁止全局删除 user_id=0。"""
    if not session_id:
        return 0
    return execute(
        "DELETE FROM tp_cart WHERE user_id = 0 AND session_id = %s",
        [session_id],
    )


def get_addresses(user_id: int) -> List[Dict[str, Any]]:
    return query(
        "SELECT * FROM tp_user_address WHERE user_id = %s ORDER BY address_id DESC",
        [user_id],
    )


def delete_address(address_id: int) -> int:
    return execute("DELETE FROM tp_user_address WHERE address_id = %s", [address_id])


def get_goods(goods_id: int) -> Optional[Dict[str, Any]]:
    return query_one("SELECT * FROM tp_goods WHERE goods_id = %s", [goods_id])


def get_spec_item(goods_id: int) -> Optional[Dict[str, Any]]:
    """取一个可售规格（购物车接口要求传 item_id）。"""
    return query_one(
        "SELECT * FROM tp_spec_goods_price WHERE goods_id = %s LIMIT 1",
        [goods_id],
    )
