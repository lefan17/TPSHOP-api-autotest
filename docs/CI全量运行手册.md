# CI 全量运行手册（self-hosted Windows Runner）

> 应用场景：托管 Runner 的 collect 只能证明“依赖/收集正常”，真实接口全量必须在能访问被测系统的自托管 Runner 上跑。本手册把“Runner 未注册/离线 → 注册并上线 → 拿到全量 success”的全过程写成可执行步骤。
> 当前状态（2026-12-31 更新）：自托管 Runner `tpshop-local` 在线（labels `self-hosted, Windows, X64`）；仓库 Secrets 已齐 `TPSHOP_USERNAME` / `TPSHOP_PASSWORD` / `TPSHOP_DB_PASSWORD` / `TPSHOP_USER_ID=4575` 与 `TPSHOP_RUNNER_READ_TOKEN`（仅本仓库 `Administration:read` 的 fine-grained PAT）。**最新最终基线（111 条）已在远端 GitHub Actions 通过**：手动 full run `52919068164` 与合并 PR #1 后 `main` push 自动全量 run `52920830108` 均 `completed/success`（`api-tests-hermetic` Docker 未启用、skipped）；`main` 已启用分支保护（required PR + status check `依赖安装 + 用例可收集性检查`，strict，禁止直接 push/强推/删除）。2026-12-29 run `52475507179`（旧仓库迁移前、110 条、21.878s）与 2026-12-30 run `52773052451`（旧版工作流、110 条、24.47s）均为历史基线。以下第二节保留重新注册 Runner 的标准步骤，仅在其离线/被移除时执行。**最终验收口径见第七节。**

---

## 一、前置条件与核查命令

| 条件 | 核查命令 | 通过标准 |
|---|---|---|
| Runner 在线（首次需重新注册） | `gh api repos/lefan17/TPSHOP-api-autotest/actions/runners --jq '{total_count: .total_count, runners: [.runners[] \| {name,status}]}'` | `total_count >= 1` 且至少一个 runner 的 `status` 为 `online` |
| Runner 标签 | 同上，查看 `labels` | 含 `self-hosted`、`Windows`、`X64` |
| Secrets | `gh secret list` | 含 `TPSHOP_USERNAME`、`TPSHOP_PASSWORD`、`TPSHOP_DB_PASSWORD`、`TPSHOP_USER_ID`（与种子库账号 user_id 一致，本机为 4575） |
| 本机资产 | `test -d _app && test -d _runtime && test -d _libs` | 三者都存在（Runner 上路径为 `%TPSHOP_ASSETS%`，默认 `D:\Data\Projects\tpshop-api-test`；若 GitHub 仓库 Variables 设置过 `TPSHOP_ASSETS`，需同步改为新路径） |
| 种子数据 | `SELECT COUNT(*) FROM tp_users WHERE user_id=4575` / `FROM tp_goods WHERE goods_id=13` | 均为 1；`tp_spec_goods_price` 中 goods_id=13 有 24 行 |
| 端口 | `python start_server.py --status` | 未启动时能正常启动；不被其他进程占用 8080 |
| Allure CLI | `allure --version` | 有版本号；缺失只会影响报告生成（WARN），不阻塞用例 |

---

## 二、注册并启动 Runner（人工，唯一必需步骤）

截至 2026-12-29 本轮核验，远端 Runner 列表已由 `tpshop-local` online；如后续再次出现 `total_count=0` 或离线，先到安装目录 `D:\DSH\DSH_tools\actions-runner` 检查 `.runner`、进程与日志，必要时按下述步骤重新注册。

```cmd
:: 1) 先尝试旧配置（旧注册可能已失效）
.\run.cmd

:: 或安装为 Windows 服务（需管理员；更稳，重启后自动拉起）
.\svc.cmd install
.\svc.cmd start
.\svc.cmd status
```

若 `run.cmd` 报注册/会话失效，或 `gh api ... runners` 仍为空，则必须重新注册（不是只重启进程）：

1. 打开仓库 Settings → Actions → Runners → New self-hosted runner，选择 Windows、x64，复制带新 registration token 的 `config.cmd` 命令（token 不入库、不写进文档）。
2. 在 `D:\DSH\DSH_tools\actions-runner` 执行该 `config.cmd ... --name tpshop-local --work _work`；Windows x64 默认标签即含 `self-hosted`、`Windows`、`X64`（若使用自定义标签，必须确保三者都在）。旧目录已有 `.runner`/`.credentials*` 时，按 GitHub 提示清理旧配置或改用新目录。
3. 启动 `.\run.cmd`，或用管理员执行 `.\svc.cmd install` + `.\svc.cmd start`；`.\svc.cmd status` 应为 running。
4. 重新执行第一节的 `gh api ... runners`，确认 `total_count=1`、`status=online` 后才触发工作流。

如果你不记得安装目录，可在该机器上搜索 `Runner.Listener.exe` / `run.cmd`，或查看 Runner 的 `.runner` 配置文件（含仓库 URL 与标签）。

> 注意：`tests.yml` 的 `runs-on` 标签为 `[ self-hosted, Windows, X64 ]`；`tpshop-local` 是 runner 名称，不是标签。

---

## 三、触发与监控

```bash
# 1. 如有旧的排队 run，可先取消（避免旧 run 抢占）；ID 以 gh run list 为准

# 2. 触发全量；冒烟则增加 -f suite=smoke
gh workflow run tests.yml --ref main

# 3. 等待并取退出码（Runner 接单后开始）
gh run watch <run-id> --exit-status

# 4. 查看日志与产物
gh run view <run-id> --log-failed
gh run download <run-id> -n tpshop-test-reports
```

**验收标准**：
1. run 状态 `completed` / `success`；
2. 日志出现 `N passed, 0 xfailed / 0 failed`、`执行结束，退出码 0`，且 N 与**第七节最终验收口径（111 条）**一致；历史口径为 `110 passed`（2026-12-29 run 52475507179 success，CI 产物 JUnit 110 tests/0 failures/0 errors/0 skipped），仅作历史对照；
3. artifact `tpshop-test-reports` 内含 `reports/junit.xml`、`allure-results`、`allure-report`、`logs/`。

---

## 四、常见失败与处理

| 现象 | 原因 | 处理 |
|---|---|---|
| run 一直 `queued` / 无 runner 接单 | 远端无已注册 Runner，或 Runner 离线/标签不匹配 | 按第二节重新注册或启动 Runner；核对列表至少 1 个 `online` 且标签含 `self-hosted, Windows, X64` |
| checkout 失败 | 机器 git 无代理/证书 | 在 Runner 机器上配置 git 代理或证书 |
| junction 失败 | `%TPSHOP_ASSETS%` 路径不对 | 仓库 Variables 设 `TPSHOP_ASSETS`，或改默认路径 |
| pip install 失败 | 默认严格模式会让 run 失败 | 修复网络/依赖；本机 pip 受限时显式设置 Variable `TPSHOP_USE_BUNDLED_LIBS=true` |
| `_app` 预检失败 | 被测文件缺失、仍是 BASE 或哈希漂移 | 先恢复受控基线并按补丁说明应用 D4/D5；不要在漂移资产上跑门禁 |
| 启动超时 | 8080 被占 / PHP 运行时报错 | 释放端口；看 `_runtime/php-server.log` |
| 大面积登录失败 | Secrets 缺失/口令错/user_id 不一致 | 核对 4 个 Secrets（含 `TPSHOP_USER_ID=4575`）与 `config.example.yaml` 的账号 |
| 登录成功但加购/地址失败 | 种子数据缺失 | 核对 4575、商品 13、规格 9_11_15 |
| 报告没生成 | 未装 allure CLI | 安装 allure 或忽略（用例结果仍在 `allure-results`） |

---

## 五、为什么不在托管 Runner 跑全量

- 被测系统是本地 TPSHOP（PHP 7.4 + MySQL），托管 Runner 无法访问；
- 托管 Runner 上跑只会得到“连接失败”，没有测试价值；
- 因此托管侧只保留 `collect + 框架单元` 门禁（push/PR 必绿），full/smoke 走自托管测试工作流：main push 自动 full，`workflow_dispatch` 可选 full/smoke。

## 六、当前结论

- **collect：历史基线在托管 Runner 验证通过**；最新为 2026-12-29 push run `52475485985`（head `46ae0e3`，success）；历史 `52462570790`（head `274eca6`）、`52463616393`（head `22361af`）亦 success。原托管 smoke 已移除，避免缺少 MySQL 时形成虚假备用门禁。
- **全量（2026-12-29 历史基线，110 条）：已通过**。重新注册自托管 Runner `tpshop-local`（online，标签 `self-hosted/Windows/X64`）、补齐 `TPSHOP_USER_ID=4575` 后，于 2026-12-29 对 head `46ae0e3` 触发 `tests.yml`：run `52475507179` 状态 `completed/success`；JUnit `110 tests / 0 failures / 0 errors / 0 skipped`，用时 21.878s；Allure summary `total=110, passed=110, flakyTests=[], retryTests=[]`；产物 `tpshop-test-reports` 1,800,790 B（含 `reports/junit.xml`、`allure-results`、`allure-report`、`logs/api_automation.log`）。**该 run 对应 110 条的旧用例集合；111 条最终基线的远端结果以第七节的 run `52919068164`（手动 full）与 `52920830108`（main push 自动 full）为准。**
- **修复后本机/Docker 对照（2026-12-29 历史基线）**：本地 110 passed / 0 xfailed（24.37s；最终重跑 21.84s）；Docker 全栈新项目+新卷 110 passed（19.01s）；D4/D5 原 strict xfail 已移除并真实 PASSED，新增登录态越权与游客自己车 2 条回归通过。`_app` 为本地运行时资产不入 Git，自托管 CI 通过本机 `_app` 运行被测系统；GitHub 仓库提交仅含测试与文档。
- 真连 smoke 不再依赖 `TPSHOP_BASE_URL` Secret，而是在自托管工作流中选择 `suite=smoke`，与全量共用本机服务、数据库和资产预检。
- 自托管工作流默认在 8081 启动 TPSHOP，并注入对应 `TPSHOP_BASE_URL`，避免本机 Vite 占用 8080 时被健康检查误判；如 Runner 环境变化，可配置同名仓库 Variables 覆盖端口和地址。
- main 推送会自动进入全量门禁；`runner-preflight` 先通过 GitHub API 检查在线 `self-hosted/Windows/X64` Runner，Secret 缺失或在线数为 0 时直接失败，避免旧版无限 queued。该 API 按[官方文档](https://docs.github.com/en/rest/actions/self-hosted-runners#list-self-hosted-runners-for-a-repository)要求 `Administration:read`，`GITHUB_TOKEN` 的 `actions:read` 不足；需配置 `TPSHOP_RUNNER_READ_TOKEN`（仅本仓库 Administration 只读的 fine-grained PAT），不要写入 YAML 或日志。手动仍可选择 full 或 smoke。**111 条最终基线已通过 2026-12-31 手动 `workflow_dispatch` full 验证（run `52919068164`）；PR #1 以 merge commit `0b773d8` 合并后，`main` push 自动全量 run `52920830108` 也已 success（preflight 3s、`api-tests` 1m42s，JUnit 111/0/0/0、`testsuite time=24.726s`，Allure 111/111）。`main` 已启用分支保护：PR 必需、strict 必需检查 `依赖安装 + 用例可收集性检查`、禁止直接 push/强推/删除，管理员同样受约束。**

---

## 七、最终验收（2026-12-31 最新实测）

> 本节是**唯一的最终验收口径**；上文第一、三、六节中带日期的 110 条 / 21.878s / 24.37s / 21.84s / 19.01s 均为对应时点的**历史基线**，保留作演进留痕，不作为验收依据。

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

- 性能**只主张同机墙钟**对比（串行 vs `-n` 并行），**不主张服务端吞吐提升**；并行时用例耗时总和反而增加。
- 自动 main 全量门禁需要 Secret `TPSHOP_RUNNER_READ_TOKEN`（fine-grained PAT，仅本仓库 `Administration:read`）；Secret 缺失时 `runner-preflight` 直接失败。
- **远端 GitHub Actions 已通过**：2026-12-31 手动 full run `52919068164`（`optimize/test-isolation-ci` / `bf32ede`，preflight 3s、`api-tests` 1m36s，JUnit 111/0/0/0、`testsuite time=26.642s`，Allure 111/111）与合并 PR #1 后 `main` push 自动全量 run `52920830108`（merge commit `0b773d8`，preflight 3s、`api-tests` 1m42s，JUnit 111/0/0/0、`testsuite time=24.726s`，Allure 111/111）均 success；`api-tests-hermetic`（Docker 全栈）未启用、为 skipped。`main` 已启用分支保护：需经 PR、必需检查 `依赖安装 + 用例可收集性检查` 且分支保持最新，禁止直接 push/强推/删除（管理员同样受约束）。此前 2026-12-30 run `52773052451`（旧版工作流、110 条、24.47s）与旧仓库 run `52475507179` 仅作历史对照；run `52917589178` 是配置 Secret 前 preflight 按预期失败的留痕。
