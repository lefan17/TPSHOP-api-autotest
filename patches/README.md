# TPSHOP `_app` D4/D5 受控补丁

> 本节应用场景：从 Git 重新 clone 仓库、换机部署或排查线上问题时，`_app/` 已被 `.gitignore` 忽略、不会随仓库分发；本补丁把 2026-12-29 在本机 `_app` 上验证过的 D4（商品列表模板变量）与 D5（购物车改数量 IDOR）修复固定下来，可按哈希校验后正向应用或反向回滚。
> 来源：`D:\DSH\DSH_project\DH-2杂用\_disk_audit\layout_config_20261228\remaining_plan_20261229\exec_tpshop_20261229\exec_fix_20261229\D盘TPSHOP遗留修复与CI闭环报告-20261229.md`（SHA256 `43BEF24D32A2C7CA018AFA6B0FCCE3FD7DAA545AF4246B4E690DCB209CDBB99A`）。

## 补丁文件

- `patches/tpshop-app-d4-d5.patch`：仅包含 4 个 PHP 文件的 unified diff。
- `scripts/apply_tpshop_app_patch.ps1`：纯 ASCII PowerShell 7 脚本，支持 `Status` / `Check` / `Apply` / `Revert`，写文件前自动在同目录留备份，并在应用/回滚后复核 SHA-256。

不会纳入本补丁的内容：`_app` 其它文件、模板、测试用例、数据库种子、`config/config.yaml`、`.env`、日志与运行产物。

## 改动范围与哈希

补丁基线是本机 2026-12-29 的 4 个 `.bak-20261229T153700` 备份；目标状态是同日通过本地、Docker、自托管 CI 验证的 FIXED 文件。4 个文件均为 CRLF 行尾，补丁文件为 LF；应用时须强制 `core.autocrlf=true`（脚本已内置），否则 CRLF 基线会被拒。

| 文件 | 改动 | BASE SHA-256 | FIXED SHA-256 |
|---|---|---|---:|
| `_app/www/application/mobile/controller/Goods.php` | D4：`assign('lists', ...)` → `assign('goods_list', ...)`，修复 `ajaxGoodsList` 模板取不到列表；同时补齐原文件缺少的 EOF 换行 | `3626000D7BE91C56984E1C45C0B44C48108821C2044C6961D97E0E87AB93A3D9` | `9B5C502088EB52985935B2B76EF9C6D1C61A066351743A5BDB9DC21FE27FF66E` |
| `_app/www/application/mobile/controller/Cart.php` | D5：`changeNum` 前补 `setUserId($this->user_id)` | `724A30AE3A325FEAA698B706A7824131426212244D3F3E03EED86FA6F17FA88A` | `617810A885BB3E2052D0BE344F2F5E8C8E45D0C8BAF181A3D02665930CC0419C` |
| `_app/www/application/home/controller/Cart.php` | D5：`changeNum` 前补 `setUserId($this->user_id)`（PC 端同源入口） | `69BBBF105F119EEC87474A416496629BF0BDF310B25E6ACFE0F563B736CAFBC0` | `D1BDBE315A4A7D06DF276524A4DDD576D4D567128D5BBAB95F42B5A8B612117E` |
| `_app/www/application/common/logic/CartLogic.php` | D5：按 `id + 登录用户 id`（游客为 `user_id=0 + session_id`）取购物车行；不存在返回 `status=0`；组合购子项加入归属约束；同时补齐 EOF 换行 | `665CA7E4F31B358ECDF271C1D5D1DCF60EEBE6C4D5B3721778C33F91469323CB` | `163612ED396A9F11989D250FF7DA3069986F6723B6C337043DDAE0154C7245F6` |

> 说明：`Goods.php` 与 `CartLogic.php` 的基线备份末尾没有换行，FIXED 文件末尾有换行；补丁包含这两个 EOF 行尾规范化 hunk，所以应用后哈希与已验证的 FIXED 哈希完全一致，不留“应用成功但哈希不同”的漂移。两处均无函数逻辑变化。

## 使用方法

以下命令都在仓库根目录 `D:\Data\Projects\tpshop-api-test` 执行，使用 PowerShell 7（`pwsh`）：

```powershell
pwsh -File .\scripts\apply_tpshop_app_patch.ps1 -Action Status   # 只读：列哈希与 BASE/FIXED/DRIFT
pwsh -File .\scripts\apply_tpshop_app_patch.ps1 -Action Check    # 只读：验证补丁当前可正向或反向应用
pwsh -File .\scripts\apply_tpshop_app_patch.ps1 -Action Apply    # 基线→修复版；先备份再应用，成功后才返回 0
pwsh -File .\scripts\apply_tpshop_app_patch.ps1 -Action Revert   # 修复版→基线；先备份再反向应用
```

脚本行为：

- 4 个文件全部匹配 BASE 才允许 `Apply`；全部匹配 FIXED 才允许 `Revert`；出现任一文件缺失、哈希未知或混合状态时直接拒绝（退出码 2），不会改动任何文件。
- `Check` 在 BASE 状态执行 `git -c core.autocrlf=true apply --check`，在 FIXED 状态执行反向检查；补丁不适用时返回 2。
- `Apply` / `Revert` 先做 `--check`，通过后在**每个被改文件同目录**生成 `*.bak-patch-<时间戳>` 或 `*.bak-patch-revert-<时间戳>`（已被 `.gitignore` 的 `*.bak*` 忽略），再应用并复核哈希；应用/回滚失败或复核不符会从备份恢复并返回 2。
- `Status` 只读，不改任何文件。

手工等价命令（务必带 `-c core.autocrlf=true`）：

```powershell
git -c core.autocrlf=true apply --check patches/tpshop-app-d4-d5.patch
git -c core.autocrlf=true apply patches/tpshop-app-d4-d5.patch
git -c core.autocrlf=true apply --reverse --check patches/tpshop-app-d4-d5.patch
git -c core.autocrlf=true apply --reverse patches/tpshop-app-d4-d5.patch
```

## 可控边界与验收记录

- 本补丁只改变 `_app/` 下 4 个忽略文件。`_app/` 在 `.gitignore` 中，因此提交 `patches/` 或 `scripts/` 后，Git 工作区不会因此重新外发被测系统源码；新机器要先准备同基线版本的 `_app`，再用 `Status`/`Check` 判断能否应用。
- 当前 `_app` 已经是 FIXED，直接 `Apply` 会返回 `ALREADY_APPLIED`；要验证基线应用，须在隔离副本里放入 4 个 BASE 备份（本机正是这样验证的）。如果目标机器的 `_app` 与基线哈希不一致，脚本会拒绝，需人工合并，不要 `--force`。
- 本补丁在应用/回滚后不自动启动服务或跑测试；应用后应按仓库文档启动被测系统并回归测试。本机 2026-12-29 已验证：本地全量 `110 passed / 0 xfailed`；Docker 全栈 `110 passed`；GitHub 自托管完整 CI run `52475935546` success（JUnit 110 tests / 0 failures / 0 errors / 0 skipped，22.113 s）。
- 补丁文件 SHA-256：`B7101C8363869EF333273C8BED5AEF30D7B4EB4D9E8A79AECCF9D43B7125B08D`。该值对应 Git 保存的 LF 字节；脚本会先把 Windows 工作区的 CRLF 归一化再计算，避免同一补丁因换行符误报漂移。
