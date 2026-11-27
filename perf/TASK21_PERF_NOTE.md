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

- **吞吐不随并发涨**：单 worker php 一次只处理一个请求，两个 pytest 进程同跑只是**互相排队**，合并墙钟≈串行累加，不会有并行加速。
- **竞争风险（正确性，不是性能）**：现状 cart_api/address_api 固定用 `user_id=4575` 并全局 `clear_cart(4575)`，两进程并发会**互删对方购物车**→假红（已复现），这是 B 要解决的问题；隔离后每个用例独立 uid，互删消除。
- **双实例注意**：两端口各起 php 实例可避免 worker 争抢，但共享同一 MySQL，仍受 DB 行锁影响；并发跑会拉长单进程耗时，属预期。

## 5. 抖动/波动原因（对照 perf/README.md 第6节）
1) 单 worker 串行（主因）；2) 共享账号互删导致偶发假红；3) DB 锁与缓冲池冷热；4) opcache 关闭模板重编译；5) 同机其它 php/python 进程抢占（务必只保留 1 个 php 实例）。

## 6. 回归对比（可复用）
```bash
python perf/load_baseline.py                          # 采基线 perf/results/baseline_<ts>.json
python perf/compare_baseline.py 基线.json 对比.json    # ΔP95>10% / ΔTPS<-10% / err>0 => REGRESSION
```
判回归请用**并发 5/10 档 3 轮中位数**（并发1档 A/A 噪声可达 ±28%/P95+91%，不可作判定）。

## 7. 未覆盖 / 未执行（如实标注）
- **未跑全量套件耗时**：当前其它成员正并发重构 test_cart/test_address/conftest，此刻跑全量会与其编辑冲突、数据假红，故未执行；请实现者改完后按第 3 节命令实跑填数。
- **未做双进程/双实例并发实测**：会干扰共享服务与 DB，交验收/自动化成员在改后执行（第 4 节给出预期）。
- **写接口（下单/支付）压力测试禁止**：http_client 对 POST 也重试(2 次)会重复下单；压测只可压只读 GET。