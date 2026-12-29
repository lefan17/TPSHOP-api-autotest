# TPSHOP 商城接口自动化测试项目

[![API Tests](https://github.com/lefan17/TPSHOP-api-autotest/actions/workflows/api-test.yml/badge.svg)](https://github.com/lefan17/TPSHOP-api-autotest/actions/workflows/api-test.yml)

基于 **pytest + requests + Allure** 的接口自动化测试框架，被测对象是本地部署的 **TPSHOP 5.0** 商城（ThinkPHP 5.0，PHP + MySQL）。

> **位置与可移植性（2026-12-28）**：项目现位于 `D:\Data\Projects\tpshop-api-test`（Git 仓库原位迁移，历史与未提交改动均保留）。`start_server.py` 会按自身位置动态定位 `_runtime`，并在启动时注入 `extension_dir`、`error_log`、`session.save_path`，不再依赖 php.ini 里的绝对路径。CI 的 `TPSHOP_ASSETS` 默认值已更新为新位置；若 GitHub 仓库 Variables 曾显式设置该变量，需同步更新。`docs/盘点-执行结果.md`、`docs/交付前检查清单.md` 等早期快照保留旧路径作为历史证据，不代表当前运行位置。
>
> **缺陷与回归状态（2026-12-29 最新）**：D4（`ajaxGoodsList` 空片段）与 D5（`Cart::changeNum` 越权）已修复，原两条 strict xfail 已移除；本地全量 **110 passed / 0 xfailed / 0 failed，退出码 0，24.37s**（含新增的登录态越权、游客改自己车两条回归）。详见 [开发修复单](docs/开发修复单.md)、[缺陷清单](docs/缺陷清单.md)。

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
python run.py -n 2                         # 并行执行（账号池数据隔离，非并发正确性验证）
python start_server.py --status            # 查看被测服务状态
python start_server.py --stop              # 停止被测服务
```

## 文档

| 文档 | 讲什么 | 适合谁 |
| --- | --- | --- |
| [接口自动化测试项目说明书](docs/接口自动化测试项目说明书.md) | 逐文件、逐调用链讲这个项目怎么跑（14 章） | 第一次接触本项目的人 |
| [企业级接口自动化测试额外技术](docs/企业级接口自动化测试额外技术.md) | 本项目缺的企业级技术、体系与落地路线（15 章） | 想把项目做到企业水准的人 |
| [质量检测报告（2026-12-10）](docs/质量检测报告-2026-12-10.md) | 项目水平六维度评分、问题/缺陷清单、风险与作用 | 测试/研发负责人 |
| [补测方案-六维度（2026-12-10）](docs/补测方案-六维度-2026-12-10.md) | 正向/逆向/边界/异常流/并发时序/权限的补测用例清单 | 用例设计与执行人员 |

> 知识点基线：项目按《软件测试与自动化测试知识点总汇总_彻底改版.md》（25 章）组织，
> 其中**第 14 章「接口测试与接口自动化」**是本项目的主线，对照表见说明书第 11 章。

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
├── testcases/              # 用例层（16 个文件、110 条用例，含 2 条 D4/D5 回归补强）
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
| 持续集成 | GitHub Actions：托管 Runner 的 collect 门禁（push/PR）；全量工作流为自托管 Runner、仅手动触发 |

## 详细文档

初学者请从这里开始：[docs/接口自动化测试项目说明书.md](docs/接口自动化测试项目说明书.md)

## 持续集成（CI）

仓库内置两个 GitHub Actions 工作流：

- `.github/workflows/api-test.yml`（托管 Runner）：**collect（push / PR 自动跑）** 安装依赖并执行 `pytest --collect-only`，验证依赖、import 与 pytest 配置完好（不依赖被测服务，稳定必绿）；**smoke（手动触发）** 需配置 `TPSHOP_BASE_URL` / `TPSHOP_USERNAME` / `TPSHOP_PASSWORD` / `TPSHOP_USER_ID` 四个 Secrets（种子账号 `user_id=4575`，缺 `TPSHOP_USER_ID` 会落回模板默认 1 导致登录/DB 校验失败）。
- `.github/workflows/tests.yml`（self-hosted Windows Runner）：**仅 `workflow_dispatch` 手动触发**，依赖 Runner 在线与本机 `_app/_runtime/_libs`，执行真实全量。**托管 Runner 只跑 collect，不代表“CI 全量绿”。**
- `_app/` 被 `.gitignore` 忽略、不随仓库分发；其 D4/D5 修复以受控补丁留档在 [`patches/README.md`](patches/README.md)，可用 `scripts/apply_tpshop_app_patch.ps1` 按哈希校验应用或回滚（详见补丁说明）。

> Docker：`Dockerfile` 可构建测试镜像；`docker-compose.yml` 编排 mysql/tpshop/api-tests；`deploy/init/01_tpshop.sql` 种子库未随仓库提供（2026-12-29 已从旧仓迁入本地活跃仓，但被 `.gitignore` 忽略、不入库），**新克隆仓库的 compose 全栈仍不可直接复跑**。`scripts/run_stack.sh` 会把 `config/config.yaml` 的测试账号（含 `user_id`）导出为 `TPSHOP_USERNAME/PASSWORD/USER_ID`，供 compose 注入容器；若账号数字 ID 不是示例默认的 1，必须让 `TPSHOP_USER_ID` 与种子库一致。

徽章已指向 `lefan17/TPSHOP-api-autotest`；fork 或改名后同步替换 badge 里的 `OWNER/REPO`。

本地等价命令：

```bash
pip install -r requirements.txt
python -m pytest --collect-only -q    # 等价 CI 的 collect 检查
```

## 环境说明

- Python 3.12，依赖已随项目放在 `_libs/`（本机 pip 受限，`run.py` 会自动加载）
- 被测系统副本在 `_app/www`，PHP 7.4 在 `_runtime/php74`
- 数据库：MySQL 8.4，库 `tpshop5.0`，连接口令写在本地 `config/config.yaml`（已被 .gitignore 忽略，不入库）
