# -*- coding: utf-8 -*-
"""测试基准数据（单一来源）。

说明：这里只放"必须固定"的基准常量，不 import 项目内模块、不连库，
避免 data 层反向依赖 common。
"""

# 种子/演示数据里保证存在的带规格商品
SPEC_GOODS_ID = 13
SPEC_ITEM_ID = 1
SPEC_KEY = "9_11_15"

# 明确不存在的 id，用于逆向/异常用例
MISSING_GOODS_ID = 99999999
MISSING_CART_ID = 99999999
MISSING_ORDER_ID = 99999999

# 地区与邮编（Q-02 未定义地区合法性规则前，保持与种子数据一致）
REGION_PROVINCE = 1
REGION_CITY = 2
REGION_DISTRICT = 3
ZIPCODE = "100010"