# -*- coding: utf-8 -*-
"""
测试数据工厂
============
为什么需要它？
- 用例里写死手机号 / 收货人，第二次跑就会因为"数据已存在"而失败；
- 随机数据能让每条用例自己造数据、自己清理，互不干扰。

这里生成的数据都满足 TPSHOP 的校验规则（见 application/common/validate/UserAddress.php）。
"""
from __future__ import annotations

import random
import string
import time
from typing import Dict

from data.testdata import REGION_CITY, REGION_DISTRICT, REGION_PROVINCE, ZIPCODE

# 常用号段，避免生成 199 等被特殊规则拦掉的号码
_MOBILE_PREFIX = ("130", "131", "132", "135", "136", "137", "138", "139", "150", "151", "158", "159", "186", "187", "188")
_SURNAMES = ("张", "李", "王", "刘", "陈", "杨", "赵", "黄", "周", "吴")
_GIVEN = ("伟", "芳", "娜", "秀英", "敏", "静", "丽", "强", "磊", "洋", "艳", "勇", "军", "杰", "娟", "涛")


def now_ms() -> int:
    return int(time.time() * 1000)


def unique_suffix(length: int = 6) -> str:
    """生成短随机串，用来拼唯一名称，例如 autotest_8f3k2a。"""
    return "".join(random.choices(string.ascii_lowercase + string.digits, k=length))


def random_mobile() -> str:
    """生成 11 位手机号，格式 1[3-9]xxxxxxxxx。"""
    return random.choice(_MOBILE_PREFIX) + "".join(random.choices(string.digits, k=8))


def random_consignee() -> str:
    return random.choice(_SURNAMES) + random.choice(_GIVEN)


def random_address() -> str:
    return f"自动化测试路 {random.randint(1, 999)} 号 {random.randint(1, 30)} 栋 {random.randint(101, 2500)} 室"


def address_payload(user_mobile: str | None = None) -> Dict[str, str]:
    """构造一个合法的收货地址请求体（字段与 UserAddress 验证器一一对应）。

    省市区用 TPSHOP 自带的地区表固定值：
        北京市(1) -> 市辖区(2) -> 东城区(3)
    """
    return {
        "consignee": random_consignee(),
        "mobile": user_mobile or random_mobile(),
        "province": str(REGION_PROVINCE),
        "city": str(REGION_CITY),
        "district": str(REGION_DISTRICT),
        "address": random_address(),
        "zipcode": ZIPCODE,
        "email": f"autotest_{unique_suffix()}@example.com",
    }
