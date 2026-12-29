# TPSHOP 接口自动化测试 · 体检报告

> 本节应用场景：测试/研发负责人在决定"这套接口自动化能不能作为上线质量门"之前，需要一份把「覆盖了什么、漏了什么、框架稳不稳、实际跑不跑得通」四件事放在一起看的综合结论，并据此排下一轮整改优先级。
> 本报告由 t4 汇总 t1《覆盖率矩阵》、t2《框架风险》、t3《执行结果》三份盘点产出，**所有数字均可追溯到 t1~t3 的产物**（见第七节「数字溯源表」），不新增任何未经盘点的结论。
> 被测系统：TPSHOP 5.0（ThinkPHP 5.0 + PHP 7.4 内置服务器 + MySQL 8.4），地址 http://127.0.0.1:8080
> 测试框架：pytest 9.1.1 + requests + allure-pytest（Python 3.12.10）
> 报告生成：2026-11-20 ｜ 任务：t4（整合）
> **口径提示（2026-12-10 补注）**：本报告是 2026-11-20 的**历史快照**，文中「61 条 / 58 通过 / 3 xfail」是当时的真实执行结果，保留原样不改写。项目当前基线为 **108 条 / 106 通过 / 2 xfail**（2026-12-29 实测），最新数据见 [验收报告](./验收报告.md)。

---

## 一、总览结论（TL;DR）

**整体判定：基线「全绿」但覆盖与质量有结构性问题——可用、可信但不完整；综合风险等级：中。**

| 维度 | 结论 | 风险 |
|---|---|---|
| 执行结果（t3） | 61 条用例 58 通过 / 0 失败 / 0 报错 / 3 预期失败，退出码 0，连跑两次一致 | 低 |
| 覆盖完整性（t1） | 24 个接口方法中 3 个零用例；越权(IDOR)、幂等两维度整体缺失；订单详情为「假覆盖」 | 中 |
| 框架规范性（t2） | 骨架良好、无阻断性缺陷；16 项问题（1 高 / 8 中 / 6 低 / 1 提示），最高优先为 POST 重试 | 中 |
| 被测系统质量（t3 xfail） | 3 条真实缺陷：登录泄露 password（高）、负数加购（中）、省份不校验（中） | 中–高 |

- **一句话**：主链路（登录、加购、地址）覆盖可信、框架可用；但**资金/隐私相关的越权、订单核对，以及框架的写操作重试**是最该先补的短板。
- **必须强调**：执行「全绿」不等于覆盖充分——3 条 xfail 是被测系统**真实缺陷**，只是被标记为预期失败而已。

---

## 二、项目现状概览

| 项目 | 现状 |
|---|---|
| 接口对象层规模 | **24 个接口方法 / 20 个唯一 endpoint**，分属 Login / Goods / Cart / Order / Address 5 个类 |
| 用例规模 | **61 条**（含 3 条 xfail），分布于 8 个用例文件 |
| 已封装模块 | User / Goods / Cart / Order 四个（部分动作） |
| 未纳入框架模块 | 系统 `application/mobile/controller/` 下共 17 个控制器，仅封装 4 个；Activity / Bargain / Channel / Payment / Supplier / Team / Topic / Virtual / News / Index 等**零封装零用例** |
| 框架分层 | api → common → config 单向依赖，清晰；断言分级完善；数据工厂+夹具具备清理意识 |

---

## 三、执行结果与缺陷归因（来源：t3 / docs/盘点-执行结果.md）

### 3.1 全量执行统计

| 指标 | 数量 | 说明 |
|---|---:|---|
| 收集用例 (collected) | 61 | 8 个用例文件 |
| 通过 (PASSED) | 58 | |
| 失败 (FAILED) | **0** | 无断言失败 |
| 报错 (ERROR) | **0** | 无夹具/环境异常 |
| 预期失败 (XFAIL) | 3 | 已知缺陷，主动标 xfail |
| 跳过 (SKIPPED) | 0 | |
| 退出码 | **0** | 全绿 |

- pytest 原文：`58 passed, 3 xfailed in 16.09s`（首跑）/ `58 passed, 3 xfailed in 10.24s`（复跑），**两次结果完全一致**，可重复性 OK，购物车/地址数据均被夹具正确清理，未见脏数据导致的偶发失败。

### 3.2 分模块明细

| 用例文件 | 模块 | 用例数 | 通过 | xfail | 失败/报错 |
|---|---|---:|---:|---:|---:|
| testcases/test_address.py | 收货地址 | 13 | 12 | 1 | 0 |
| testcases/test_api_basics.py | 接口规范/契约 | 2 | 1 | 1 | 0 |
| testcases/test_cart.py | 购物车 | 13 | 12 | 1 | 0 |
| testcases/test_common.py | 通用健壮性/性能 | 5 | 5 | 0 | 0 |
| testcases/test_goods.py | 商品 | 8 | 8 | 0 | 0 |
| testcases/test_login.py | 登录 | 9 | 9 | 0 | 0 |
| testcases/test_login_data_driven.py | 登录（数据驱动） | 6 | 6 | 0 | 0 |
| testcases/test_order.py | 订单 | 5 | 5 | 0 | 0 |
| **合计** | | **61** | **58** | **3** | **0** |

### 3.3 三条 xfail 归因（全部为被测系统真bug）

| # | 用例 | 归因 | 缺陷描述 | 实测证据 | 严重度 |
|---|---|---|---|---|---|
| 1 | testcases/test_cart.py::test_add_cart_negative_num | **真bug** | 购物车 add 未拦截负数数量，`goods_num=-2` 仍返回"加入购物车成功"，落库数量变 0 | POST /Mobile/Cart/add goods_num=-2 → `{"status":1,"msg":"加入购物车成功"}` | 中 |
| 2 | testcases/test_address.py::test_add_address_invalid_province | **真bug** | 地址省份只校验 `>0`，不校验地区是否存在，`province=99` 仍新增成功 | POST /Mobile/User/addressSave province=99 → `{"status":1,...,"address_id":"236"}` | 中 |
| 3 | testcases/test_api_basics.py::test_login_response_should_not_leak_password | **真bug** | 登录成功响应把 password 哈希及 paypwd 返回给客户端，属敏感信息泄露 | POST /Mobile/User/do_login → result.password 有值（非空） | 高 |

- **归因合计：真bug 3 条、用例问题 0 条、环境问题 0 条。**
- **信号丢失风险**：以上 3 条均用 `@pytest.mark.xfail(strict=False)` 标记；缺陷修复后会变 XPASS 但**不会让套件变红**，修复可能被静默忽略——建议改 `strict=True` 或修复后移除 xfail 标记。
- **遗留脏数据**：地址列表存在一条 `address_id=134`（周丽）历史残留，不影响本轮但说明测试账号地址库未隔离，建议每次执行前按 user_id 清理。

---

## 四、覆盖缺口（来源：t1 / docs/盘点-覆盖率矩阵.md）

### 4.1 24 个接口方法覆盖等级分布

| 覆盖等级 | 数量 | 接口方法 |
|---|---:|---|
| 充分（正向+反向+边界/契约） | 3 | Login.do_login、Cart.add、Address.save |
| 中（正反向都有，边界/越权缺） | 7 | Goods.goods_info、Goods.search、Goods.goods_list、Cart.index、Order.order_list、Address.update、Login.ajax_address_list/Address.address_list |
| 薄（仅正向或 1~2 条） | 11 | Login.logout、Goods.ajax_category、Cart.change_num、Cart.delete、Cart.async_update、Order.order_detail、Address.set_default、Address.delete 等 |
| **未覆盖（零用例）** | **3** | **Login.user_info、Goods.ajax_goods_list、Order.cancel** |

> 3 个未覆盖接口经全量 grep 交叉验证：`user_info`、`ajax_goods_list`、`cancel(` 在全部 testcases 中引用次数为 0。

### 4.2 必须补的 3 个未覆盖接口

| 接口 | 风险 | 建议最小用例集 |
|---|---|---|
| Login.user_info | 中（用户信息、隐私） | 正向取信息并校验 user_id 与登录一致；未登录访问应被拒/跳转；响应不含 password/paypwd |
| Goods.ajax_goods_list | 低（只读列表） | 分类 id 正常、cat_id=0 默认、不存在分类 |
| Order.cancel | 高（涉订单状态与资金） | 正向取消待付款订单 + DB 状态核对；重复取消幂等；已支付/已发货不可取消；越权取消他人订单 |

### 4.3 最反常的「假覆盖」

**Order.order_detail**：只有「不存在订单」「未登录」两条负向，**从来没有一条「用真实订单号查详情」的正向用例**，属于典型的假覆盖，应最先补。

### 4.4 场景维度缺口（两处整体失守）

| 场景维度 | 现状 | 主要缺口 |
|---|---|---|
| 正向 | 较好：主链路有快乐路径 | order_detail 正向缺失；cancel / user_info / ajax_goods_list 完全无正向 |
| 反向 | 中等 | 商品分类、购物车 change_num·delete、订单 cancel 基本无反向 |
| 边界 | 部分覆盖 | 缺 id 边界（0/负数/非数字）、分页越界、超长/特殊字符、change_num 负数、手机号位数边界 |
| **越权（IDOR）** | **严重缺失**：仅 2 条「未登录重定向」 | **无任何水平越权用例**：用户 A 改/删/看 B 的购物车、地址、订单、取消 B 的订单全部未测 |
| **幂等** | **几乎空白**：仅「同商品重复加购累加」1 条（且属累加非幂等） | 重复删除、重复取消、重复改数量、重复设默认等重复操作一致性均未断言 |

---

## 五、框架规范性与稳定性风险（来源：t2 / docs/盘点-框架风险.md）

**结论：骨架良好、可用，无阻断性(blocker)缺陷；整体风险等级：中（可控）。** 分层清晰、断言分级完善、数据工厂与夹具具备清理意识。

**共 16 项问题（F1–F16）：1 项高（F10）/ 8 项中（F1、F3、F5、F6、F8、F9、F11、F12，其中 F9 属配置明文口令的「关联证据」）/ 6 项低（F2、F7、F13、F14、F15、F16）/ 1 项提示（F4）。**

### 5.1 核心风险项（高 + 中）

| 编号 | 级别 | 位置 | 问题 | 建议 |
|---|---|---|---|---|
| **F10** | **高** | common/http_client.py:155-205 | request() 对 ConnectionError/Timeout 及 502/503/504 统一重试（默认 retry=2），**不区分方法**；POST 非幂等写操作（加购/新增地址/取消订单）超时重试可能重复写入 | 写操作默认不重试；仅对幂等 GET 或安全请求重试；如必须重试需服务端幂等校验 |
| F1 | 中 | api/login_api.py:31-37 | login_ok() 在 API 层写业务断言，破坏「api 只发请求、不写业务断言」分层 | 校验下沉到用例/夹具 |
| F3 | 中 | api/login_api.py:35 | 直接 raise AssertionError，未统一走 assert_util | 改用 check_biz |
| F5 | 中 | testcases/conftest.py:106-120 | 地址清理依赖用例手工 append id，忘记登记或断言提前失败会残留脏数据 | 夹具自动记录 / 前后查库 diff 清理 |
| F6 | 中 | conftest.py:90-100; db_client.py:89-91 | 单一共享账号 + 整表清空，无法并行（xdist 或共用账号会互相清数据） | 禁用 xdist 或每 worker 独立账号/数据域 |
| F8 | 中 | common/data_factory.py:52-61 | 地区自增 ID 写死 province=1/city=2/district=3，换库/换环境地址用例整体失败 | 查 tp_region 实时查合法三级 ID 或配置化 |
| F9 | 中(关联) | config/config.yaml:24-37 | 账号/数据库口令 `123456` 明文提交入库 | 只留占位符，真实口令走 .env/CI 变量 |
| F11 | 中 | common/http_client.py:206-215 | 最终失败返回 status_code=0 伪响应而非抛异常，弱断言用例可能误判通过 | 强制所有用例 check_status，或提供 raise_on_error |
| F12 | 中 | common/http_client.py:169; config/config.yaml:44 | verify_ssl 默认 False，切 HTTPS 环境无法发现证书问题 | 仅 local 关，https 默认开启校验 |

> 低风险项（F2 健康检查重复、F7 物理删除无环境护栏、F13 轮询静默吞异常、F14 清理宽泛捕获、F15 事务提交冗余、F16 request_data 空字典误判）与提示项（F4 json() 解析失败静默返回 None）详见 t2 报告，不阻断当前串行本地执行。

### 5.2 t2 建议整改顺序

**F10 → F1/F3 → F5/F6 → F8/F9/F12 → 低级别项。** 全部为可控项，不阻断当前串行本地执行。

---

## 六、按优先级排序的改进建议（统一收口 t1/t2/t3）

> 说明：本节把覆盖缺口（t1 P0/P1/P2）、框架风险（t2 整改顺序）、被测系统缺陷（t3 真bug）合并成一张可执行的优先级清单。

### P0 — 立即（资金/隐私/正确性，先做）

| # | 事项 | 来源 | 具体动作 |
|---|---|---|---|
| P0-1 | 修复框架写操作重试 | t2 F10（高） | 改 common/http_client.py:155-205：POST/写方法默认不重试，仅幂等 GET 重试 |
| P0-2 | 立项修复 3 条真bug | t3 §5 | 登录响应移除 password/paypwd（高）；购物车拦截负数数量（中）；地址省份校验存在性（中）；修复后把对应 xfail 改 strict=True 或去掉 |
| P0-3 | 补 Order.cancel 全套 + Order.order_detail 正向 | t1 §5.1/§6 | 正向取消+DB核对、重复取消幂等、已支付/已发货不可取消、越权取消；order_detail 用真实订单号走正向 |
| P0-4 | 补水平越权(IDOR)专项 | t1 §5.3 | 用户 A 访问 B 的购物车/地址/订单（改数量、删、设默认、看订单、取消） |

### P1 — 近期（覆盖质量与框架规范）

| # | 事项 | 来源 |
|---|---|---|
| P1-1 | 修复 F1/F3：login_api 越界断言下沉 + 统一走 assert_util | t2 F1/F3 |
| P1-2 | 修复 F5/F6：地址清理自动登记 + 明确禁用 xdist/独立账号 | t2 F5/F6 |
| P1-3 | 补 Login.user_info、logout 会话真失效验证 | t1 §4.1/§6 |
| P1-4 | 补 Cart.change_num / delete 的反向+批量+越权 | t1 §4.3/§6 |

### P2 — 计划内（环境健壮性与覆盖全景）

| # | 事项 | 来源 |
|---|---|---|
| P2-1 | 修复 F8/F9/F12：地区ID不写死、口令占位符化、HTTPS 开证书校验 | t2 F8/F9/F12 |
| P2-2 | 补 Goods.ajax_goods_list、cat_id 过滤、边界用例（id=0/负数/分页越界/超长） | t1 §4.2/§6 |
| P2-3 | 补幂等专项（重复删/取消/设默认/改数量） | t1 §5.3 |
| P2-4 | 清理低级别项 F2/F7/F13/F14/F15/F16/F4 | t2 §8 |

### 可落地的下一步（建议分工与验收）

1. **分工**：designer 出 P0-3/P0-4/P1-3/P1-4/P2-2/P2-3 用例设计；scripter 改 F10/F1/F3/F5/F6/F8/F9/F12 框架代码；runner 每批改动后复跑回归并归因；reviewer 复核产物。
2. **每批必跑自证**：`python run.py --no-report`（全量）或 `python run.py -m smoke`（冒烟）；改动模块单跑如 `python run.py testcases/test_order.py`。
3. **验收口径**：修复后仍为 0 failed / 0 error；把 3 条已知缺陷由 xfail 转 pass（真bug修复）或维持 xfail 但改 strict=True；新增用例覆盖 P0 各项后复跑全绿。
4. **禁止**：放松断言造假通过、写死 id/手机号/数据、静默吞异常（遵循项目 AGENTS.md）。

---

## 七、数字溯源表（所有数字 → t1~t3 产物）

| 数字 / 结论 | 值 | 来源文件与位置 |
|---|---|---|
| 接口对象层方法数 | 24 | docs/盘点-覆盖率矩阵.md §3.1 |
| 唯一 endpoint 数 | 20 | docs/盘点-覆盖率矩阵.md §3.1 |
| 覆盖等级 充分/中/薄/未覆盖 | 3 / 7 / 11 / 3 | docs/盘点-覆盖率矩阵.md §3.3 |
| 未覆盖接口 | 3（Login.user_info、Goods.ajax_goods_list、Order.cancel） | docs/盘点-覆盖率矩阵.md §5.1 |
| 用例总数 | 61 | docs/盘点-覆盖率矩阵.md §3.2；docs/盘点-执行结果.md §3 |
| xfail 数 | 3 | 同上 |
| 通过 / 失败 / 报错 / 跳过 | 58 / 0 / 0 / 0 | docs/盘点-执行结果.md §3 |
| 退出码 | 0 | docs/盘点-执行结果.md §3 |
| 首跑 / 复跑耗时 | 16.09s / 10.24s | docs/盘点-执行结果.md §3 |
| 真bug / 用例问题 / 环境问题 | 3 / 0 / 0 | docs/盘点-执行结果.md §5 |
| 框架风险总项 | 16（F1–F16） | docs/盘点-框架风险.md §8 |
| 高 / 中 / 低 / 提示 | 1 / 8 / 6 / 1 | docs/盘点-框架风险.md §8 |
| 未封装控制器数 | 17 个控制器仅封装 4 个 | docs/盘点-覆盖率矩阵.md §5.4 |

> 上述数字已在本报告生成时用命令复核：`wc -l` 三份文档为 174 / 133 / 383 行（与 t1/t2/t3 交付一致）；`grep 'def test_'` 统计 8 个用例文件共 54 个函数，经参数化（login 空参×3、数据驱动×6）后 collected = 61 条，与执行日志 `58 passed, 3 xfailed` 吻合。

---

## 八、产物清单

| 产物 | 路径 | 说明 |
|---|---|---|
| 覆盖矩阵盘点 | docs/盘点-覆盖率矩阵.md | t1 交付，174 行 |
| 框架风险盘点 | docs/盘点-框架风险.md | t2 交付，133 行 |
| 执行结果盘点 | docs/盘点-执行结果.md | t3 交付，383 行（含执行日志全文附录） |
| 执行原始日志 | logs/execution_full.log / logs/execution_full_run2.log | t3 首跑 / 复跑原文 |
| 本报告 | docs/TPSHOP接口自动化体检报告.md | t4 汇总交付 |

> 本报告为**只读汇总**：仅新增本 Markdown，未修改 api/、testcases/、common/、config/、_app/ 任何文件。
