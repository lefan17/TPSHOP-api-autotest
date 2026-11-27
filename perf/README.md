# 性能基线 / 回归压测说明（perf/）

本目录用于给 TPSHOP 接口自动化项目建立**可复现的性能基线**，并在每次发版/优化后用**相同条件**对比，判断是否回归。

## 1. 被测环境与关键限制（先看这里，否则结论会误读）

- 被测系统是 **PHP 内置服务器**：`php -S 127.0.0.1:8080 router.php`（见根目录 `start_server.py`）。
- PHP 内置服务器**默认单进程单线程**（`PHP_CLI_SERVER_WORKERS` 未设置时 worker=1）。这意味着：
  - 并发升高时 **TPS 基本不会上涨，只会把请求排队、拉长 P95/P99**；
  - 这是**测试环境特性**，不代表被测业务代码的性能上限；
  - 本文基线只用于**同一环境前后对比**，不能外推到生产 QPS。
- 数据库 MySQL 8.4（`127.0.0.1:3306/tpshop5.0`，root/123456），商品约 295 条。
- 只读 GET 接口测的是“读链路”：ThinkPHP 路由 + 模板/JSON 渲染 + 若干次 MySQL 读。

## 2. 环境修复记录（可跑通的前提，务必保留）

项目从旧路径 `D:\DSH\test-projects\FristProject` 迁移到当前中文路径后，`_runtime/php74/php.ini` 里的 `extension_dir` 仍指向旧路径，导致 `pdo_mysql/mbstring/openssl` 等扩展全部加载失败，所有路由返回 HTTP 500 `System Error`。

修复方式（已备份 `_runtime/php74/php.ini.bak-20261127173446`）：

- 把 `_runtime/php74/ext` 的 40 个 DLL **复制到纯 ASCII 目录** `D:/DSH/_tpshop_php_ext`；
- `php.ini` 改 `extension_dir = "D:/DSH/_tpshop_php_ext"`、`error_log = "D:/DSH/_tpshop_php_error.log"`。

> 为什么不能直接用中文路径：PHP 7.4 的扩展加载对含中文的 DLL 绝对路径会静默失败（`php -m` 里不出现 `pdo_mysql`）。把扩展放到 ASCII 路径即可。

验证：`_runtime/php74/php.exe -c _runtime/php74/php.ini -m | grep pdo_mysql` 有输出；`curl http://127.0.0.1:8080/` 返回 200。

## 3. 指标定义与口径（不只看平均值）

- **TPS**：成功请求数 / 压测墙钟秒数（`ok_n / wall_s`）。
- **错误率**：非 2xx/3xx 或异常请求数 / 总请求数；>0 即视为该档不通过。
- **P50/P95/P99**：延迟（ms）分位数，线性插值；**判定看 P95/P99，不看平均值**。
- **样本**：每个（接口×并发档）跑 `ROUNDS=3` 轮，每轮 `REQUESTS_PER_LEVEL=30` 个请求；结果取 3 轮均值，并报告 `tps_min/tps_max` 观察波动。
- **并发档**：`CONCURRENCY=[1,5,10]`；**预热** 5 个请求丢弃（排除首次类/模板加载的冷启动）。
- **判定双条件**：一档算通过 = `错误率=0` **且** `P95 <= 阈值` **且** `TPS >= 目标`。

## 4. 怎么跑

```bash
# 先确保被测服务已启动（根目录）
python start_server.py            # 或 python run.py 前会自动等待

# 采集基线（仅标准库，无需装依赖）
python perf/load_baseline.py
```

输出：终端对照表 + `perf/results/baseline_<时间戳>.json`。

## 5. 回归对比规则

1. 发版/优化前先跑一次，保存 JSON 作为**基线**；
2. 改动后、**同机同环境**再跑一次，保存为**对比**；
3. 对比同一接口同一并发档：
   - `ΔP95 = (对比P95 - 基线P95) / 基线P95`，**> +10% 判性能回归**；
   - `TPS` 下降 **> 10%** 判回归；
   - 错误率从 0 变为 >0 **直接阻断**；
4. 回归即回退或定位（先看是否单 worker 环境下被其他并发任务抢占 CPU、是否冷缓存）。

## 6. 波动原因清单（看到抖动用这张表排查）

1. **单 worker 串行**：并发升高只排队不提吞吐，P95 会被排队放大；
2. **opcache 关闭**（`php.ini` 里 `opcache.enable=0`）：每次请求重新编译模板，首轮偏慢；
3. **MySQL 缓存冷热**：首次查询走磁盘，后续走缓冲池；新会话/重启后第一轮偏高；
4. **首次请求冷启动**：类加载、模板编译——已用 5 个预热请求排除；
5. **同机其它任务抢 CPU**：并行跑 pytest/其它成员压测会显著拉低 TPS；
6. **日志 IO**：`common/http_client.py` 每次请求记日志，磁盘慢时拖尾；
7. **响应体大小差异**：`goodsInfo`（约 89KB）远大于 `ajax_category`（约 8.5KB），不可横向比延迟；
8. **本机后台进程**（php.exe 残留多实例会争端口/CPU，务必先 `taskkill /F /IM php.exe` 清干净再起单实例）。

## 7. 已知缺口（本基线未覆盖，勿当成“全测过”）

- 只测**只读 GET**；**登录/购物车/下单/支付**等写接口未测（有副作用，另用功能用例覆盖），且 `http_client` 对 POST 也重试，压测写接口会造成重复下单，**禁止**直接拿来压；
- 未做**长时间稳定性/耐久**（内存泄漏）测试；
- 未在 CI 里自动跑（单 worker 环境不适合当 CI 性能门，仅本地基线）；
- 结论仅对“本地 PHP 内置服务器 + 本机 MySQL”成立，**不能外推生产 QPS**。