# -*- coding: utf-8 -*-
"""测试数据统一出处（P1）
=========================
以前 goods_id / item_id / spec_key / 预置账号邮箱等散落在各个用例里写死，改一处要全仓搜。
现在把这些「固定测试数据」收敛到本文件这唯一一处，用例通过函数拿值：

- spec_goods()      : 运行时从数据库校验并返回可售规格商品信息（goods_id/item_id/spec_key/price，价格以库为准）
- predefined_user() : 返回预置测试账号（config.account.user_id）在库里的整行（mobile/email 等）

注意：本文件不引入任何装饰器/pytest 用例，import 时也不连数据库（函数调用时才查），
因此不影响 pytest --collect-only 的用例计数。
"""
from __future__ import annotations

from decimal import Decimal
from typing import Dict

from common import db_client
from config.settings import cfg

# ---- 固定测试数据（唯一出处，用例不得再写死这些数字）----
# 一个有规格、可售、库存充足的商品，用于购物车/下单链路。运行时会在 DB 中校验其存在。
SPEC_GOODS_ID = 13          # 测试商品：华为畅享8 Plus
SPEC_ITEM_ID = 1            # 规格 item_id（对应 spec_key=9_11_15）
SPEC_KEY = "9_11_15"        # 规格键，下单明细校验用

_cache: Dict[str, dict] = {}


def spec_goods() -> dict:
    """运行时从 DB 取一份可售规格商品信息；价格以数据库 tp_spec_goods_price.price 为准。

    返回 dict: goods_id, item_id, spec_key, price(Decimal)
    """
    if "spec" in _cache:
        return _cache["spec"]
    row = db_client.query_one(
        "SELECT goods_id, item_id, `key` AS spec_key, price "
        f"FROM {db_client.TBL_SPEC} WHERE goods_id=%s AND item_id=%s",
        [SPEC_GOODS_ID, SPEC_ITEM_ID],
    )
    if not row:
        raise AssertionError(
            f"测试商品规格不存在：goods_id={SPEC_GOODS_ID}, item_id={SPEC_ITEM_ID}"
            f"（请在 data/testdata.py 中改成一份真实存在的可售规格）"
        )
    info = {
        "goods_id": int(row["goods_id"]),
        "item_id": int(row["item_id"]),
        "spec_key": row["spec_key"],
        "price": Decimal(str(row["price"])),
    }
    _cache["spec"] = info
    return info


def predefined_user() -> dict:
    """返回预置测试账号（config.account.user_id）在库里的整行，供动态取邮箱/手机号。"""
    if "user" in _cache:
        return _cache["user"]
    uid = int(cfg.account["user_id"])
    row = db_client.get_user_by_id(uid)
    if not row:
        raise AssertionError(
            f"预置测试账号 user_id={uid} 不存在（config.account.user_id 指向的账号需已存在）"
        )
    _cache["user"] = row
    return row
