# CI 全量运行手册（self-hosted Windows Runner）

> 应用场景：托管 Runner 的 collect 只能证明“依赖/收集正常”，真实接口全量必须在能访问被测系统的自托管 Runner 上跑。本手册把“Runner 未注册/离线 → 注册并上线 → 拿到全量 success”的全过程写成可执行步骤。
> 当前状态（2026-12-29复核）：GitHub 远端当前**没有任何已注册 Runner**（`gh api repos/lefan17/TPSHOP-api-autotest/actions/runners` 返回 `total_count=0`；账号为 User，无组织级 Runner 兜底）。本机旧目录 `D:\DSH\DSH_tools\actions-runner\.runner` 仍保留 2026-11-27 配置（agentId=2、agentName=tpshop-local），但没有 Runner 进程/服务，最后监听日志停在 2026-12-05。已配置 3 个 Secrets（`TPSHOP_USERNAME` / `TPSHOP_PASSWORD` / `TPSHOP_DB_PASSWORD`），**缺 `TPSHOP_USER_ID` 与 `TPSHOP_BASE_URL`**：`TPSHOP_USER_ID` 是全量必需（模板默认 1，种子账号实际 `user_id=4575`；不补会导致登录、购物车、地址等按 user_id 校验的用例失败）；`TPSHOP_BASE_URL` 影响手动触发时 smoke 是否真连环境（smoke job 仅在 `workflow_dispatch` 运行，push 会自动 skip）。`_app/_runtime/_libs` 在 `D:\Data\Projects\tpshop-api-test`；MySQL 种子数据已核（user_id=4575、goods_id=13、规格 24 行）。当前阻塞：远端无已注册 Runner（需重新注册并上线）+ `TPSHOP_USER_ID` Secret 未配置。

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

截至 2026-12-29 复核，GitHub 远端 Runner 列表为空（`total_count=0`）。不能只假设“进程没启动”：先到安装目录 `D:\DSH\DSH_tools\actions-runner` 检查 `.runner`、服务状态与日志。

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
# 1. 取消旧的排队 run（避免 30 分钟前的 run 抢占）
gh run cancel 48537830128

# 2. 触发全量（仅 workflow_dispatch）
gh workflow run tests.yml --ref main

# 3. 等待并取退出码（Runner 接单后开始）
gh run watch <run-id> --exit-status

# 4. 查看日志与产物
gh run view <run-id> --log-failed
gh run download <run-id> -n tpshop-test-reports
```

**验收标准**：
1. run 状态 `completed` / `success`；
2. 日志出现 `106 passed, 2 xfailed`、`执行结束，退出码 0`（2026-12-29 本机全量实测口径；CI 本轮未复跑）；
3. artifact `tpshop-test-reports` 内含 `reports/junit.xml`、`allure-results`、`allure-report`、`logs/`。

---

## 四、常见失败与处理

| 现象 | 原因 | 处理 |
|---|---|---|
| run 一直 `queued` / 无 runner 接单 | 远端无已注册 Runner，或 Runner 离线/标签不匹配 | 按第二节重新注册或启动 Runner；核对列表至少 1 个 `online` 且标签含 `self-hosted, Windows, X64` |
| checkout 失败 | 机器 git 无代理/证书 | 在 Runner 机器上配置 git 代理或证书 |
| junction 失败 | `%TPSHOP_ASSETS%` 路径不对 | 仓库 Variables 设 `TPSHOP_ASSETS`，或改默认路径 |
| pip install 失败 | 本机 pip 受限 | 已 `|| echo WARN` 回退到 `_libs`（`run.py` 自动加载） |
| 启动超时 | 8080 被占 / PHP 运行时报错 | 释放端口；看 `_runtime/php-server.log` |
| 大面积登录失败 | Secrets 缺失/口令错/user_id 不一致 | 核对 4 个 Secrets（含 `TPSHOP_USER_ID=4575`）与 `config.example.yaml` 的账号 |
| 登录成功但加购/地址失败 | 种子数据缺失 | 核对 4575、商品 13、规格 9_11_15 |
| 报告没生成 | 未装 allure CLI | 安装 allure 或忽略（用例结果仍在 `allure-results`） |

---

## 五、为什么不在托管 Runner 跑全量

- 被测系统是本地 TPSHOP（PHP 7.4 + MySQL），托管 Runner 无法访问；
- 托管 Runner 上跑只会得到“连接失败”，没有测试价值；
- 因此托管侧只保留 `collect` 门禁（push/PR 必绿），全量走自托管 `workflow_dispatch`。

## 六、当前结论

- **collect：已在托管 Runner 验证通过**（2026-12-29 push run 52462570790，head `274eca6`，success；2026-12-10 run 48540971440、48543014465 亦 success）；本次 smoke job 因事件为 push 被 job 级 `workflow_dispatch` 条件自动跳过。
- **全量：未执行**；当前远端 Runner `total_count=0`（无已注册 Runner），且缺 `TPSHOP_USER_ID` Secret。按第二节重新注册/启动 Runner、补齐 Secrets 后，手动触发 `gh workflow run tests.yml --ref main`；跑通后把 run id 与输出回填 `docs/验收报告.md` 8.4。
