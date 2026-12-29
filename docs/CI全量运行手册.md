# CI 全量运行手册（self-hosted Windows Runner）

> 应用场景：托管 Runner 的 collect 只能证明“依赖/收集正常”，真实接口全量必须在能访问被测系统的自托管 Runner 上跑。本手册把“从 Runner 离线到拿到一次 success”的全过程写成可执行步骤。
> 当前状态（2026-12-29复核）：Runner `tpshop-local` 已注册、标签 `self-hosted/Windows/X64`，但 **offline**；已配置 3 个 Secrets（`TPSHOP_USERNAME` / `TPSHOP_PASSWORD` / `TPSHOP_DB_PASSWORD`），**缺 `TPSHOP_USER_ID`**（模板默认 1，种子账号实际 `user_id=4575`；不补会导致登录、购物车、地址等按 user_id 校验的用例失败）；`_app/_runtime/_libs` 在 `D:\Data\Projects\tpshop-api-test`；MySQL 种子数据已核（user_id=4575、goods_id=13、规格 24 行）。当前阻塞：Runner 离线 + `TPSHOP_USER_ID` Secret 未配置。

---

## 一、前置条件与核查命令

| 条件 | 核查命令 | 通过标准 |
|---|---|---|
| Runner 在线 | `gh api repos/lefan17/TPSHOP-api-autotest/actions/runners --jq '.runners[] \| {name,status}'` | `status` 为 `online` |
| Runner 标签 | 同上，查看 `labels` | 含 `self-hosted`、`Windows`、`X64` |
| Secrets | `gh secret list` | 含 `TPSHOP_USERNAME`、`TPSHOP_PASSWORD`、`TPSHOP_DB_PASSWORD`、`TPSHOP_USER_ID`（与种子库账号 user_id 一致，本机为 4575） |
| 本机资产 | `test -d _app && test -d _runtime && test -d _libs` | 三者都存在（Runner 上路径为 `%TPSHOP_ASSETS%`，默认 `D:\Data\Projects\tpshop-api-test`；若 GitHub 仓库 Variables 设置过 `TPSHOP_ASSETS`，需同步改为新路径） |
| 种子数据 | `SELECT COUNT(*) FROM tp_users WHERE user_id=4575` / `FROM tp_goods WHERE goods_id=13` | 均为 1；`tp_spec_goods_price` 中 goods_id=13 有 24 行 |
| 端口 | `python start_server.py --status` | 未启动时能正常启动；不被其他进程占用 8080 |
| Allure CLI | `allure --version` | 有版本号；缺失只会影响报告生成（WARN），不阻塞用例 |

---

## 二、启动 Runner（人工，唯一必需步骤）

Runner 已注册但离线，说明 Runner 进程没在运行。到 Runner 安装目录执行以下之一：

```cmd
:: 交互式（前台，日志直接可见，适合演示/排障）
.\run.cmd

:: 安装为 Windows 服务（需管理员；更稳，重启后自动拉起）
.\svc.cmd install
.\svc.cmd start
.\svc.cmd status
```

如果你不记得安装目录，可在该机器上搜索 `Runner.Listener.exe` / `run.cmd`，或查看 Runner 的 `.runner` 配置文件（含仓库 URL 与标签）。

启动后再次执行第一节的 `gh api ... runners`，状态应变为 `online`。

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
| run 一直 `queued` | Runner 离线/标签不匹配 | 启动 Runner；核对标签是否含 `self-hosted, Windows, X64` |
| checkout 失败 | 机器 git 无代理/证书 | 在 Runner 机器上配置 git 代理或证书 |
| junction 失败 | `%TPSHOP_ASSETS%` 路径不对 | 仓库 Variables 设 `TPSHOP_ASSETS`，或改默认路径 |
| pip install 失败 | 本机 pip 受限 | 已 `|| echo WARN` 回退到 `_libs`（`run.py` 自动加载） |
| 启动超时 | 8080 被占 / PHP 运行时报错 | 释放端口；看 `_runtime/php-server.log` |
| 大面积登录失败 | Secrets 缺失/口令错 | 核对 3 个 Secrets 与 `config.example.yaml` 的账号 |
| 登录成功但加购/地址失败 | 种子数据缺失 | 核对 4575、商品 13、规格 9_11_15 |
| 报告没生成 | 未装 allure CLI | 安装 allure 或忽略（用例结果仍在 `allure-results`） |

---

## 五、为什么不在托管 Runner 跑全量

- 被测系统是本地 TPSHOP（PHP 7.4 + MySQL），托管 Runner 无法访问；
- 托管 Runner 上跑只会得到“连接失败”，没有测试价值；
- 因此托管侧只保留 `collect` 门禁（push/PR 必绿），全量走自托管 `workflow_dispatch`。

## 六、当前结论

- **collect：已在托管 Runner 验证通过**（2026-12-10 run 48540971440、48543014465 均 success）。
- **全量：差最后一步“启动 Runner”**；本手册第一~三节即完整路径，跑通后把 run id 与输出回填 `docs/验收报告.md` 8.4。
