# TPSHOP 接口自动化测试项目

基于 **pytest + requests + Allure** 的接口自动化测试框架，被测对象是本地部署的 **TPSHOP 5.0** 商城（ThinkPHP 5.0，PHP + MySQL）。

**图示**（按 1280–1700px 宽设计，GitHub 正文栏会把图等比缩小到约 830px，字会发糊，建议点开看原图）：

- [四层分层架构图](docs/视觉资产/01_分层架构图.svg)：用例层 → 接口层 → HTTP 客户端 → 配置，单向依赖
- [请求全链路图](docs/视觉资产/02_请求全链路图.svg)：一次请求从用例到数据库校验的全过程
- [面试演示提纲](docs/视觉资产/03_面试演示一页纸.html)：一页纸讲完项目（浏览器打开）

## 快速开始（3 步）

```bash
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
python start_server.py --status            # 查看被测服务状态
python start_server.py --stop              # 停止被测服务
```

> **先读「环境说明」再动手**：被测系统与 PHP 运行时不在本仓库内，clone 后需要自己准备，否则第 1 步会报找不到 `_app/www`。

## 环境说明

| 项 | 说明 |
| --- | --- |
| Python | 3.12，依赖用 `pip install -r requirements.txt` 装（`_libs/` 是本机离线备份，不入库） |
| 被测系统 | **不随仓库分发**，需自备 TPSHOP 5.0 源码放到 `_app/www`（约 1.0 G） |
| PHP | 7.4，需自备放到 `_runtime/php74`；启动脚本 `start_server.py` 从这里找 `php.exe` |
| 数据库 | MySQL 8.4，库 `tpshop5.0`，账号 `root/123456`；种子数据 `deploy/init/*.sql` 含真实用户数据，不入库 |
| 配置文件 | `config/config.yaml` 含口令，不入库；首次运行会从 `config/config.example.yaml` 自动复制一份**空模板**，需自己填账号口令 |
| 报告 | `reports/` 与 `logs/` 不入库（`.gitignore` 已排除），需本地跑一遍才有 |

> 为什么这些不入库：被测系统源码 1.0 G、PHP 运行时 290 M、种子 SQL 含真实用户数据，都不适合提交到 git。
> 本仓库交付的是**测试框架本身**，「一条命令起全栈」只在同时拿到交付包里的 `_app/_runtime/deploy/init` 时成立。

## 文档

| 文档 | 讲什么 | 适合谁 |
| --- | --- | --- |
| [接口自动化测试项目说明书](docs/接口自动化测试项目说明书.md) | 逐文件、逐调用链讲这个项目怎么跑（14 章） | 第一次接触本项目的人 |
| [企业级接口自动化测试额外技术](docs/企业级接口自动化测试额外技术.md) | 本项目缺的企业级技术、体系与落地路线（15 章） | 想把项目做到企业水准的人 |
| [学习资料](docs/学习资料) | 从零搭环境 → 写第一个用例 → 精读一条链路的 9 篇带读 | 初学者 |
| [面试问答](docs/面试问答.md) | A–F 六类 30 道高频问题与基于本项目的参考回答 | 准备面试 |
| [交付前检查清单](docs/交付前检查清单.md) | 已知问题、修法与验收判据，分「必须改/建议改/可留档」三档 | 维护者 |

> 知识点基线：项目按《软件测试与自动化测试知识点总汇总_彻底改版.md》（25 章）组织，
> 其中**第 14 章「接口测试与接口自动化」**是本项目的主线，对照表见说明书第 11 章。

## 项目结构

```
TPSHOP接口自动化测试项目/
├── run.py                  # 一键运行入口（健康检查 + pytest + 报告）
├── start_server.py         # 启动/停止被测系统（PHP 内置服务器）
├── pytest.ini              # pytest 配置（用例目录、标记、allure 输出）
├── requirements.txt        # 依赖清单
├── config/                 # 配置层
│   ├── config.yaml         # 环境、账号、数据库、超时等配置（不入库）
│   └── settings.py         # 读取配置，支持环境变量覆盖
├── api/                    # 接口层（一个模块一个类）
│   ├── base_api.py         # 公共请求方法
│   ├── login_api.py        # 登录
│   ├── goods_api.py        # 商品
│   ├── cart_api.py         # 购物车
│   ├── address_api.py      # 收货地址
│   ├── auth_api.py         # 鉴权（Token 获取/刷新、带 token 访问）
│   └── order_api.py        # 订单
├── common/                 # 公共能力
│   ├── http_client.py      # HTTP 客户端（重试、日志、耗时、JSON 解析）
│   ├── assert_util.py      # 断言工具（状态码/业务码/字段/结构/耗时）
│   ├── db_client.py        # 数据库工具（查询校验）
│   ├── data_factory.py     # 测试数据工厂（随机手机号、地址）
│   └── logger.py           # 日志
├── testcases/              # 用例层（合计 71 条，全部通过）
│   ├── conftest.py         # 全局夹具（登录态、数据清理、健康检查）
│   ├── test_login.py       # 登录（9 条）
│   ├── test_login_data_driven.py  # 数据驱动登录（6 条）
│   ├── test_goods.py       # 商品（8 条）
│   ├── test_cart.py        # 购物车（13 条）
│   ├── test_address.py     # 收货地址（13 条）
│   ├── test_order.py       # 订单（5 条）
│   ├── test_order_flow.py  # 订单全链路：下单→DB断言→取消（3 条）
│   ├── test_api_basics.py  # 接口基础/健壮性（2 条）
│   ├── test_common.py      # 通用健壮性（5 条）
│   ├── test_auth_token.py  # 复杂鉴权 Token 流程（5 条）
│   └── test_contract.py    # JSON Schema 契约测试（2 条）
├── data/login_cases.yaml   # 数据驱动用例数据
├── schemas/                # JSON Schema 契约（login_success / cart_calc_success 等 4 份）
├── docs/                   # 说明书、学习资料、面试材料
│   └── 视觉资产/           # 架构图、请求链路图、演示提纲、命令速查（01–08）
├── logs/                   # 运行日志（不入库）
└── reports/                # allure 结果与 HTML 报告（不入库）
```

## 设计要点

| 能力 | 做法 |
| --- | --- |
| 分层解耦 | 用例 → 接口对象 → HTTP 客户端 → 配置，改地址只改 `config.yaml` |
| 稳定 | 用例自带数据准备与清理；会话级登录复用；HTTP 层对 502/503/504、连接异常自动重试 2 次（不是用例级重跑） |
| 准确 | 接口返回 + 数据库双重校验；断言失败自动打印请求与响应摘要 |
| 可读 | Allure 的 feature/story/title 三级命名，中文用例标题 |
| 数据驱动 | `data/login_cases.yaml` 集中管理场景数据 |
| 契约 | `schemas/` 4 份 JSON Schema 校验响应结构，字段改名/类型变化会先红 |

## 详细文档

初学者请从这里开始：[docs/接口自动化测试项目说明书.md](docs/接口自动化测试项目说明书.md)

想按步骤带读的走：[docs/学习资料](docs/学习资料)
