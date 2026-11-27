# -*- coding: utf-8 -*-
"""性能基线 / 回归压测脚本（只读 GET 接口，无副作用）

用途：在标准条件下测量被测系统当前性能，作为后续优化/回归的对照。
指标：TPS、错误率、P50/P95/P99 延迟。
只测只读 GET 接口，不测下单/支付（写操作有副作用，另用功能用例覆盖）。

运行：python perf/load_baseline.py   （仅用标准库，无需额外依赖）
结果：perf/results/baseline_<时间戳>.json，并在终端打印对照表。

注意：被测系统是 PHP 内置服务器（php -S），默认单进程单线程，
      并发升高时 TPS 不会上涨、只会拉长排队延迟——这是环境特性，不是被测代码缺陷。
"""
import json
import threading
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

BASE = "http://127.0.0.1:8080"
ENTRY = "/index.php?s="
# 只读接口（返回页面/JSON，不写库）
ENDPOINTS = [
    ("ajax_category", "/Mobile/Goods/ajax_category"),      # JSON，轻量
    ("goodsList", "/Mobile/Goods/goodsList&p=1"),           # HTML，中量
    ("goodsInfo", "/Mobile/Goods/goodsInfo&id=1"),          # HTML，重（约 89KB）
]
CONCURRENCY = [1, 5, 10]
REQUESTS_PER_LEVEL = 30   # 每个并发档、每轮请求数
ROUNDS = 3                # 每个档跑几轮（取均值，看波动）
WARMUP = 5                # 预热请求（丢弃，不计入）
TIMEOUT = 20
OUT_DIR = Path(__file__).resolve().parent / "results"


def url_of(path):
    return BASE + ENTRY + path


def pct(sorted_ms, p):
    """线性插值百分位。"""
    if not sorted_ms:
        return 0.0
    if len(sorted_ms) == 1:
        return sorted_ms[0]
    k = (len(sorted_ms) - 1) * (p / 100.0)
    f = int(k)
    c = min(f + 1, len(sorted_ms) - 1)
    if f == c:
        return sorted_ms[f]
    return sorted_ms[f] + (sorted_ms[c] - sorted_ms[f]) * (k - f)


def one_request(url):
    t0 = time.perf_counter()
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "perf-baseline"})
        with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
            code = resp.getcode()
            body = resp.read()
        dt = (time.perf_counter() - t0) * 1000
        ok = 200 <= code < 400
        return ok, dt, code, len(body)
    except Exception as exc:  # 网络/超时都算失败
        dt = (time.perf_counter() - t0) * 1000
        return False, dt, "ERR:" + type(exc).__name__, 0


def run_level(url, conc, n):
    """用 conc 个线程共发 n 个请求，返回 TPS 与延迟分位。"""
    lat = []
    codes = {}
    state = {"i": 0, "err": 0}
    lock = threading.Lock()

    def worker():
        while True:
            with lock:
                if state["i"] >= n:
                    return
                state["i"] += 1
            ok, dt, code, _size = one_request(url)
            with lock:
                lat.append(dt)
                codes[code] = codes.get(code, 0) + 1
                if not ok:
                    state["err"] += 1

    t0 = time.perf_counter()
    with ThreadPoolExecutor(max_workers=conc) as ex:
        list(ex.map(lambda _: worker(), range(conc)))
    wall = time.perf_counter() - t0
    lat.sort()
    ok_n = n - state["err"]
    return {
        "n": n,
        "ok": ok_n,
        "err": state["err"],
        "codes": {str(k): v for k, v in codes.items()},
        "wall_s": round(wall, 3),
        "tps": round(ok_n / wall, 2) if wall > 0 else 0.0,
        "p50": round(pct(lat, 50), 1),
        "p95": round(pct(lat, 95), 1),
        "p99": round(pct(lat, 99), 1),
        "min": round(lat[0], 1) if lat else 0.0,
        "max": round(lat[-1], 1) if lat else 0.0,
    }


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    result = {
        "ts": datetime.now().isoformat(timespec="seconds"),
        "base": BASE,
        "requests_per_level": REQUESTS_PER_LEVEL,
        "rounds": ROUNDS,
        "concurrency": CONCURRENCY,
        "endpoints": {},
    }
    for name, path in ENDPOINTS:
        url = url_of(path)
        for _ in range(WARMUP):
            one_request(url)
        result["endpoints"][name] = {"url": url, "levels": {}}
        for conc in CONCURRENCY:
            rounds = [run_level(url, conc, REQUESTS_PER_LEVEL) for _ in range(ROUNDS)]
            tps_list = [r["tps"] for r in rounds]
            result["endpoints"][name]["levels"][str(conc)] = {
                "rounds": rounds,
                "tps_mean": round(sum(tps_list) / len(tps_list), 2),
                "tps_min": round(min(tps_list), 2),
                "tps_max": round(max(tps_list), 2),
                "err_total": sum(r["err"] for r in rounds),
            }
    fp = OUT_DIR / ("baseline_" + datetime.now().strftime("%Y%m%d_%H%M%S") + ".json")
    fp.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print("endpoint,concurrency,tps_mean,tps_max,p50_ms,p95_ms,p99_ms,err")
    for name in result["endpoints"]:
        for conc in CONCURRENCY:
            L = result["endpoints"][name]["levels"][str(conc)]
            p50 = round(sum(r["p50"] for r in L["rounds"]) / ROUNDS, 1)
            p95 = round(sum(r["p95"] for r in L["rounds"]) / ROUNDS, 1)
            p99 = round(sum(r["p99"] for r in L["rounds"]) / ROUNDS, 1)
            print("%s,%s,%s,%s,%s,%s,%s,%s" % (name, conc, L["tps_mean"], L["tps_max"], p50, p95, p99, L["err_total"]))
    print("SAVED", fp)
    return result


if __name__ == "__main__":
    main()