# TPSHOP 商城接口自动化测试项目

[![API Tests](https://github.com/lefan17/TPSHOP-api-autotest/actions/workflows/api-test.yml/badge.svg)](https://github.com/lefan17/TPSHOP-api-autotest/actions/workflows/api-test.yml)

基于 **pytest + requests + Allure** 的接口自动化测试框架，被测对象是本地部署的 **TPSHOP 5.0** 商城（ThinkPHP 5.0，PHP + MySQL）。

> **位置与可移植性**：`start_server.py` 会按自身位置动态定位 `_runtime`，并在启动时注入 `extension_dir`、`error_log`、`session.save_path`，不依赖 php.ini 里的绝对路径。CI 的 `TPSHOP_ASSETS` 指向 runner 上的项目资产目录，可按运行环境覆盖。
>
> **缺陷与回归状态（2026-12-29 历史基线，非最终验收口径）**：D4（`ajaxGoodsList` 空片段）与 D5（`Cart::changeNum` 越权）已修复，原两条 strict xfail 已移除；该时点本地全量 **110 passed / 0 xfailed / 0 failed，退出码 0，24.37s**（含新增的登录态越权、游客改自己车两条回归）。用例集合此后已扩充到 **111 条**，**最新最终验收口径以紧接着的「最终验收（2026-12-31 最新实测）」小节为准**。详见 [开发修复单](docs/开发修复单.md)、[缺陷清单](docs/缺陷清单.md)。

## 最终验收（2026-12-31 最新实测）

> 本节是本项目**唯一的最终验收口径**。文档其余位置出现的带日期数字（110 条 / 24.37s / 21.84s / 19.01s / 1.40x 等）均为对应时点的**历史基线**，保留作演进留痕，不作为验收依据。

| 项 | 实测结果 | 证据 |
| --- | --- | --- |
| 框架 unittest | **14 项 OK** | `python -m unittest discover -s scripts/tests` → `Ran 14 tests in 0.020s / OK` |
| 业务用例（串行） | `tests=111 failures=0 errors=0 skipped=0`，`time=23.471` | `reports/junit-final-serial.xml` |
| 业务用例（并行） | `tests=111 failures=0 errors=0 skipped=0`，`time=17.876` | `reports/junit-final-parallel.xml` |
| 串行 / 并行墙钟比 | 23.471 / 17.876 = 1.3126 ≈ **1.313x**，墙钟下降 **23.8%** | 同一台机器、同一次验收的两份 JUnit |
| 真并发订单取消 | 串行、并行**两种模式均通过** | `testcases/test_concurrency.py` |
| 远端 GitHub Actions 全量 | `completed/success`：preflight 3s，`api-tests` 1m36s；远端 JUnit 111/0/0/0、`testsuite time=26.642s`，Allure `total=111/passed=111` | [run 52919068164](https://github.com/lefan17/TPSHOP-api-autotest/actions/runs/52919068164)（`optimize/test-isolation-ci` / `bf32ede`，手动 full） |
| `main` push 自动全量 | `completed/success`：preflight 3s，`api-tests` 1m42s；远端 JUnit 111/0/0/0、`testsuite time=24.726s`，Allure `total=111/passed=111` | [run 52920830108](https://github.com/lefan17/TPSHOP-api-autotest/actions/runs/52920830108)（`main` / merge commit `0b773d8`） |

口径与边界（不要越界引用）：

- 性能**只主张同机墙钟**对比（串行 vs `-n` 并行），**不主张服务端吞吐提升**；并行时用例耗时总和反而增加。
- 自动 main 全量门禁需要 Secret `TPSHOP_RUNNER_READ_TOKEN`（fine-grained PAT，仅本仓库 `Administration:read`）。
- **GitHub Actions 已对最终基线执行并通过**：2026-12-31 手动 full run `52919068164` 与合并 PR #1 后 `main` push 自动全量 run `52920830108` 均 111 条全绿；`api-tests-hermetic`（Docker 全栈）未启用、为 skipped。`main` 已启用分支保护：需经 PR、必需检查 `依赖安装 + 用例可收集性检查` 且分支保持最新、禁止直接 push/强推/删除（管理员同样受约束）。此前 2026-12-30 run `52773052451`（旧版工作流、110 条、24.47s）仅作历史对照，详见 [CI 全量运行手册](docs/CI全量运行手册.md) 第七节。

## 快速开始（3 步）

```bash
# 0. 准备本地配置（真实口令不入库，从模板复制一份）
cp config/config.example.yaml config/config.yaml   # 按本机环境改 base_url / 数据库 / 账号

# 1. 启动被测系统（后台运行，不弹窗口）
python start_server.py

# 2. 跑全部用例（自动生成 allure 报告）
python run.py

# 3. 打开报告（起本地服务，避免 file:// 白屏）
python open_report.py
```

常用命令：

```bash
python run.py -m smoke                     # 只跑冒烟用例
python run.py -k cart                      # 只跑名字带 cart 的用例
python run.py testcases/test_login.py      # 只跑登录模块
python run.py --no-report                  # 不生成报告
python run.py -n 2                         # 并行执行（必须配置账号池；非并发正确性验证）
python start_server.py --status            # 查看被测服务状态
python start_server.py --stop              # 停止被测服务
```

若 8080 被其他项目占用，可用 `TPSHOP_PORT=8081` 与 `TPSHOP_BASE_URL=http://127.0.0.1:8081` 启动并测试；健康检查会请求真实 TPSHOP JSON 接口，不再把 Vite 等其他 HTTP 服务误判为启动成功。

## 文档

| 文档 | 讲什么 | 适合谁 |
| --- | --- | --- |
| [接口自动化测试项目说明书](docs/接口自动化测试项目说明书.md) | 逐文件、逐调用链讲这个项目怎么跑（14 章） | 第一次接触本项目的人 |
| [质量检测报告（2026-12-10）](docs/质量检测报告-2026-12-10.md) | 项目水平六维度评分、问题/缺陷清单、风险与作用 | 测试/研发负责人 |
| [补测方案-六维度（2026-12-10）](docs/补测方案-六维度-2026-12-10.md) | 正向/逆向/边界/异常流/并发时序/权限的补测用例清单 | 用例设计与执行人员 |


## 项目结构

```
tpshop-api-test/
├── run.py                  # 一键运行入口（健康检查 + pytest + 报告）
├── start_server.py         # 启动/停止被测系统（PHP 内置服务器）
├── pytest.ini              # pytest 配置（用例目录、标记、allure 输出）
├── requirements.txt        # 依赖清单
├── config/                 # 配置层
│   ├── config.yaml         # 环境、账号、数据库、超时等配置
│   └── settings.py         # 读取配置，支持环境变量覆盖
├── api/                    # 接口层（一个模块一个类）
│   ├── base_api.py         # 公共请求方法
│   ├── login_api.py        # 登录
│   ├── goods_api.py        # 商品
│   ├── cart_api.py         # 购物车
│   ├── address_api.py      # 收货地址
│   └── order_api.py        # 订单
├── common/                 # 公共能力
│   ├── http_client.py      # HTTP 客户端（重试、日志、耗时、JSON 解析）
│   ├── assert_util.py      # 断言工具（状态码/业务码/字段/结构/耗时）
│   ├── db_client.py        # 数据库工具（查询校验）
│   ├── data_factory.py     # 测试数据工厂（随机手机号、地址）
│   └── logger.py           # 日志
├── testcases/              # 用例层（17 个文件、111 条用例，含 D4/D5 与真并发回归）
│   ├── conftest.py         # 全局夹具（登录态、账号池、数据清理、健康检查）
│   ├── test_login.py       # 登录
│   ├── test_login_data_driven.py  # 数据驱动登录（YAML）
│   ├── test_goods.py       # 商品
│   ├── test_cart.py        # 购物车
│   ├── test_address.py     # 收货地址
│   ├── test_order.py       # 订单
│   ├── test_common.py      # 通用健壮性
│   ├── test_api_basics.py  # 接口规范（契约 + 敏感信息）
│   ├── test_contract.py    # 契约测试（5 个核心 JSON 接口 Schema）
│   ├── test_security.py    # 安全：水平越权 IDOR
│   ├── test_security_matrix.py  # 安全：未授权访问矩阵 + 注入探测
│   ├── test_idempotency.py # 幂等性
│   ├── test_concurrency.py # 真并发：两个独立会话同时取消同一订单
│   └── test_coverage_gaps.py    # 覆盖补齐
├── data/login_cases.yaml   # 数据驱动用例数据
├── docs/                   # 详细说明书
├── logs/                   # 运行日志
└── reports/                # allure 结果与 HTML 报告
```

## 设计要点

| 能力 | 做法 |
| --- | --- |
| 分层解耦 | 用例 → 接口对象 → HTTP 客户端 → 配置，改地址只改 `config.yaml` |
| 稳定 | 用例自带数据准备与清理；会话级登录复用；仅对幂等方法（GET/HEAD）与连接类错误重试 5xx，POST 读超时不重试 |
| 准确 | 接口返回 + 数据库双重校验；断言失败自动打印请求与响应摘要 |
| 可读 | Allure 的 feature/story/title 三级命名，中文用例标题 |
| 数据驱动 | `data/login_cases.yaml` 集中管理场景数据 |
| 契约测试 | 核心接口用 JSON Schema 校验响应结构，字段改名/类型变化/缺必填即报警 |
| 安全专项 | 水平越权（IDOR）+ 未授权访问矩阵 + 参数注入探测 |
| 并行执行 | pytest-xdist 多进程 + 账号池隔离；只证明数据不互相污染，不证明并发结果正确 |
| 持续集成 | GitHub Actions：托管 Runner 的 collect + 框架单元门禁（push/PR）；自托管 Runner 在 main push 自动执行全量、`workflow_dispatch` 手动 full/smoke，并校验资产补丁 |

## 详细文档

初学者请从这里开始：[docs/接口自动化测试项目说明书.md](docs/接口自动化测试项目说明书.md)

## 持续集成（CI）

仓库内置两个 GitHub Actions 工作流：

- `.github/workflows/api-test.yml`（托管 Runner）：**collect + 框架单元回归（push / PR 自动跑）**，验证依赖、import、pytest 配置和账号池选择逻辑，不依赖被测服务。
- `.github/workflows/tests.yml`：**main 推送自动全量，或 `workflow_dispatch` 手动选择 full/smoke**。需配置 Secret `TPSHOP_RUNNER_READ_TOKEN`（仅本仓库 `Administration:read` 的 fine-grained PAT，用于官方 Runner 列表 API）；托管预检确认 self-hosted Windows X64 Runner 在线，Secret 缺失或 Runner 离线立即报红，不再无限 queued。随后校验 `_app` 为 D4/D5 `FIXED`，再在本机资产与数据库上执行。
- 依赖默认由 pip 严格安装，失败直接报红；本机 pip 受限时，需显式设置仓库 Variable `TPSHOP_USE_BUNDLED_LIBS=true` 才使用捆绑 `_libs`，运行日志会打印实际依赖版本和来源。
- 自托管测试默认使用 `TPSHOP_PORT=8081`、`TPSHOP_BASE_URL=http://127.0.0.1:8081`，可用同名仓库 Variables 覆盖，避免与本机其他 8080 服务冲突。
- `_app/` 被 `.gitignore` 忽略、不随仓库分发；其 D4/D5 修复以受控补丁留档在 [`patches/README.md`](patches/README.md)，可用 `scripts/apply_tpshop_app_patch.ps1` 按哈希校验应用或回滚（详见补丁说明）。

> Docker：`Dockerfile` 可构建测试镜像；`docker-compose.yml` 编排 mysql/tpshop/api-tests；`deploy/init/01_tpshop.sql` 种子库未随仓库提供（2026-12-29 已从旧仓迁入本地活跃仓，但被 `.gitignore` 忽略、不入库），**新克隆仓库的 compose 全栈仍不可直接复跑**。`scripts/run_stack.sh` 会把 `config/config.yaml` 的测试账号（含 `user_id`）导出为 `TPSHOP_USERNAME/PASSWORD/USER_ID`，供 compose 注入容器；若账号数字 ID 不是示例默认的 1，必须让 `TPSHOP_USER_ID` 与种子库一致。

徽章已指向 `lefan17/TPSHOP-api-autotest`；fork 或改名后同步替换 badge 里的 `OWNER/REPO`。

本地等价命令：

```bash
pip install -r requirements.txt
python -m pytest --collect-only -q    # 等价 CI 的 collect 检查
python -m unittest discover -s scripts/tests -v
```

> 真并发回归 `test_concurrency.py` 使用两个独立登录会话同时取消同一订单，固定期望为仅一个业务成功且最终订单状态为已取消；它与 xdist 的账号/数据隔离验证是两种不同口径。

## 环境说明

- Python 3.12；`run.py` 默认优先使用正常安装的环境依赖，`_libs/` 仅作末位回退，显式设置 `TPSHOP_USE_BUNDLED_LIBS=true` 时才强制优先
- 被测系统副本在 `_app/www`，PHP 7.4 在 `_runtime/php74`
- 数据库：MySQL 8.4，库 `tpshop5.0`，连接口令写在本地 `config/config.yaml`（已被 .gitignore 忽略，不入库）
