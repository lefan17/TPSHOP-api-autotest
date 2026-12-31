# task-21 性能基线 / 隔离开销 / 耗时口径说明（性能基准师）

生成：2026-11-27 | 现场：8080 单实例 php 在跑（root=200，php 进程数=1）

## 0. 本分工范围
本次 task-21 的 A（文档合并）/ B（cart、address 每用例专属用户隔离）的**功能实现由 API/自动化/验收成员负责**；性能基准师（我）只交付：①可复用的性能基线；②B 方案数据隔离的**性能开销实测**；③「执行报告」的**耗时口径与测量命令**；④性能/竞争抖动原因与回归对比方法。

## 1. 读链路性能基线（复用 task-15 实测，环境未变）

环境：PHP 内置服务器单进程单 worker + 本机 MySQL8.4。基线文件在 perf/results/。

| 接口 | 并发1 TPS/P50/P95 | 并发5 P95 | 并发10 P95 | 错误率 |
|---|---|---|---|---|
| ajax_category | 8.26 / 118.7 / 150.1 | 769.1 | 1229.5 | 0 |
| goodsList | 8.37 / 120.1 / 143.8 | 646.9 | 1112.0 | 0 |
| goodsInfo | 6.31 / 154.1 / 212.3 | 742.0 | 1451.3 | 0 |

（单位 ms；TPS 6–11 与并发几乎无关——单 worker 串行特征；延迟随并发线性放大。详见 perf/REPORT.md）

**本次冒烟复核（现场）**：`ajax_category` 连发 5 次 time_total = 0.106–0.125s，与基线并发1档 P50≈118.7ms 一致 → 读链路性能未变化，基线仍可作回归对照。

## 2. B「每用例专属用户」隔离的性能开销（实测，独立 SQL 探针）

脚本：perf/isolation_overhead_probe.py（只造临时用户、即时清理、结束校验残留=0）。N=30 轮，结果 perf/results/isolation_overhead.json：

| 步骤 | P50(ms) | P95(ms) |
|---|---|---|
| 读源用户整行 SELECT | 0.62 | 1.03 |
| 复制插入 tp_users INSERT | 2.67 | 4.15 |
| 取 uid SELECT | 1.59 | 2.21 |
| 清理（删 cart/address/user 3条） | 3.18 | 4.44 |
| **建用户合计（读+插+取）** | **4.88** | ~7.4 |

残留用户校验：`nickname=perf_iso_probe` 行数 = **0**（干净）。

**结论**：数据层每用例「造用户+清理」合计约 **8ms（P50）/~11ms（P95）**；再加 1 次登录 HTTP 往返（单请求约 0.12s），**每用例额外开销约 0.13–0.15s**。cart/address 用例量有限，**对全量套件总耗时影响可忽略（约 +1~2s）**，隔离改造**不引入显著性能退化**。

> 注意：开销大头是「每用例一次登录」的 HTTP 往返，不是 DB。若后续想再省，可复用已登录客户端仅换 user 会话（但会牺牲隔离彻底性），属权衡项。

## 3. 「执行报告」耗时口径与测量命令（交给结果分析/验收填数）

- 全量 wall time：`python run.py --no-report`（读终端 `pytest` 汇总行的 `N passed ... in X.XXs`）。
- 单模块：`python run.py testcases/test_cart.py`、`python run.py testcases/test_address.py`。
- 最慢用例榜：`python run.py --no-report -- --durations=20`。
- 报告须同时写：**collected / passed / xfailed / failed + 退出码 + 总耗时 + 每模块耗时**；性能指标（读链路）引用第 1 节基线。

## 4. 并发 / 双进程验证的性能与竞争风险

- **先区分单/多 PHP worker**：单 worker php 一次只处理一个请求，两个 pytest 进程同跑只是互相排队；`PHP_CLI_SERVER_WORKERS>1` 后墙钟可下降。**历史对照（2026-12-31 早前一轮，110 条，已被第 7 节最终验收取代）**：同机实测从 23.016s（串行）降至 16.469s（`-n2`、PHP 4 worker），约 1.40x。**最终验收口径以第 7 节为准（111 条，23.471s → 17.876s，≈1.313x）**。两种口径下并行用例耗时总和都反而增加，因此都不解释为服务端吞吐提升。
- **竞争风险（正确性，不是性能）**：旧版共享固定账号并全局清车会互删假红；现按 xdist worker 绑定独立账号，游客车按 PHPSESSID 清理，worker 数超过账号池直接失败。xdist 结果只证明隔离，不证明业务并发正确；真并发另由 `test_concurrency.py` 验证。
- **双实例注意**：两端口各起 php 实例可避免 worker 争抢，但共享同一 MySQL，仍受 DB 行锁影响；并发跑会拉长单进程耗时，属预期。

## 5. 抖动/波动原因（对照 perf/README.md 第6节）
1) 单 worker 串行（主因）；2) 共享账号互删导致偶发假红；3) DB 锁与缓冲池冷热；4) opcache 关闭模板重编译；5) 同机其它 php/python 进程抢占（务必只保留 1 个 php 实例）。

## 6. 回归对比（可复用）
```bash
python perf/load_baseline.py                          # 采基线 perf/results/baseline_<ts>.json
python perf/compare_baseline.py 基线.json 对比.json    # ΔP95>10% / ΔTPS<-10% / err>0 => REGRESSION
```
判回归请用**并发 5/10 档 3 轮中位数**（并发1档 A/A 噪声可达 ±28%/P95+91%，不可作判定）。

## 7. 最终验收（2026-12-31 最新实测）

> 本节是**唯一的最终验收口径**；本文件其余位置出现的 110 条 / 23.016s / 16.469s / 1.40x 均为**历史基线**，保留作演进留痕，不作为验收依据。

| 项 | 实测结果 | 证据 |
| --- | --- | --- |
| 框架 unittest | **14 项 OK** | `python -m unittest discover -s scripts/tests` → `Ran 14 tests in 0.020s / OK` |
| 业务用例（串行） | `tests=111 failures=0 errors=0 skipped=0`，`time=23.471` | `reports/junit-final-serial.xml` |
| 业务用例（并行） | `tests=111 failures=0 errors=0 skipped=0`，`time=17.876` | `reports/junit-final-parallel.xml` |
| 串行 / 并行墙钟比 | 23.471 / 17.876 = 1.3126 ≈ **1.313x**，墙钟下降 **23.8%** | 同机同一次验收的两份 JUnit |
| 真并发订单取消 | 串行、并行**两种模式均通过** | `testcases/test_concurrency.py` |
| 远端 GitHub Actions 全量 | `completed/success`：preflight 3s，`api-tests` 1m36s；远端 JUnit 111/0/0/0、`testsuite time=26.642s`，Allure `total=111/passed=111` | [run 52919068164](https://github.com/lefan17/TPSHOP-api-autotest/actions/runs/52919068164)（`optimize/test-isolation-ci` / `bf32ede`，手动 full） |
| `main` push 自动全量 | `completed/success`：preflight 3s，`api-tests` 1m42s；远端 JUnit 111/0/0/0、`testsuite time=24.726s`，Allure `total=111/passed=111` | [run 52920830108](https://github.com/lefan17/TPSHOP-api-autotest/actions/runs/52920830108)（`main` / merge commit `0b773d8`） |

口径与边界（不要越界引用）：

- 性能**只主张同机墙钟**（同一台机器、同一份用例集合的串行 vs 并行总耗时），**不主张服务端吞吐提升**；并行时用例耗时总和反而增加。
- 第 1 节的读链路 TPS/P95 基线是**独立于本节**的历史测量（2026-11-27 现场），不与本节墙钟数字混算。
- 自动 main 全量门禁需要 Secret `TPSHOP_RUNNER_READ_TOKEN`（fine-grained PAT，仅本仓库 `Administration:read`）。
- **远端 GitHub Actions 已通过**：2026-12-31 手动 full run `52919068164`（`optimize/test-isolation-ci` / `bf32ede`，JUnit 111/0/0/0、`testsuite time=26.642s`、Allure 111/111）与合并 PR #1 后 `main` push 自动全量 run `52920830108`（merge commit `0b773d8`，JUnit 111/0/0/0、`testsuite time=24.726s`、Allure 111/111）均 success；`api-tests-hermetic`（Docker 全栈）未启用、为 skipped。`main` 已启用分支保护：需经 PR、必需检查 `依赖安装 + 用例可收集性检查` 且分支保持最新，禁止直接 push/强推/删除（管理员同样受约束）。此前 2026-12-30 run `52773052451`（旧版工作流、110 条、24.47s）仅作历史对照。详见 `docs/CI全量运行手册.md` 第七节。

## 8. 未覆盖 / 未执行（如实标注）
- ~~**未跑全量套件耗时**~~ **（历史，2026-11-27 当时状态，已被第 7 节取代）**：当时其它成员正并发重构 test_cart/test_address/conftest，跑全量会与其编辑冲突、数据假红，故未执行。**现已实跑**：111 条串行 23.471s / 并行 17.876s，见第 7 节。
- **未做双进程/双实例并发实测**：会干扰共享服务与 DB，交验收/自动化成员在改后执行（第 4 节给出预期）。本节第 7 节的并行数据为 pytest-xdist 单实例多 worker 口径，**不等于**双实例实测。
- **写接口（下单/支付）压力测试禁止**：当前 http_client 对 POST 读超时已不重试，但连接失败等场景仍可能重试，且压测会放大业务副作用；压测只可压只读 GET。
