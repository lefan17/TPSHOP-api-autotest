# -*- coding: utf-8 -*-
"""性能容量门禁 perf_gate.py（P5：相对基线回归判据）
==================================================
在既有压测资产（perf/load_baseline.py + perf/results/baseline_*.json）基础上，
把"性能基线"升级为"可断言的容量门禁"：真实跑一轮压测，把实测结果与**最近一次基线**
做相对对比——P95 涨幅 / TPS 跌幅超过阈值就判 FAIL、退出码 1；否则 PASS、退出码 0。

为什么改成"相对基线"而不是"绝对毫秒阈值"：
- 绝对阈值（如 P95≤2500ms、TPS≥3）是拍脑袋的固定数，换台机器/换个负载就失真，
  既可能放过明显劣化，也可能把正常抖动误判为故障；
- 相对基线（本次 vs 最近一次基线，P95 涨 X% / TPS 跌 Y% 告警）能自动跟随环境变化，
  判据有据可查、可审计，也不会因为机器快慢而无意义地红/绿。

判定规则（默认值，可命令行覆盖）：
- 错误率 ≤ error_rate_max（默认 0：基线所有测量点 err 均为 0，故容忍 0）
- 每个接口 P95 相对基线涨幅 ≤ regress_p95_pct（默认 +50%）
- 每个接口 TPS 相对基线跌幅 ≤ regress_tps_pct（默认 -50%）
基线参照取"最高并发档的 P95 均值 / tps_mean"（gate 用并发 8，处于基线 conc5~10 之间，
对最坏档做相对比较最保守）。

用法：
  python perf/perf_gate.py                       # 默认相对阈值，断言通过→退出 0
  python perf/perf_gate.py --baseline perf/results/baseline_xxx.json
  python perf/perf_gate.py --regress-p95-pct -0.99 --regress-tps-pct 0.99   # 负控：阈值不可达→退出 1
可覆盖参数：--concurrency --n --error-rate-max --regress-p95-pct --regress-tps-pct --baseline
"""
from __future__ import annotations

import argparse
import json
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

# 复用既有压测脚本（同目录），不重复实现发压逻辑
sys.path.insert(0, str(Path(__file__).resolve().parent))
import load_baseline as lb  # noqa: E402

OUT_DIR = Path(__file__).resolve().parent / "results"
BASELINE_DIR = OUT_DIR

# ---- 默认参数（判定阈值是"相对基线"的百分比，不再是绝对毫秒）----
DEFAULT_CONCURRENCY = 8
DEFAULT_N_PER_ENDPOINT = 200
DEFAULT_ERROR_RATE_MAX = 0.0
DEFAULT_REGRESS_P95_PCT = 0.50   # P95 相对基线最多 +50%
DEFAULT_REGRESS_TPS_PCT = 0.50   # TPS 相对基线最多 -50%

# 连接级异常（如单进程 PHP 内置服务器偶发 reset）最多重试次数；
# 只对“异常型”失败重试，HTTP 4xx/5xx 属真实错误、不重试，避免掩盖真实错误。
MAX_RETRY_ON_CONN = 2
RETRY_SLEEP_S = 0.3


def _one(url):
    """单请求；仅连接级异常（code 以 ERR: 开头）做有限重试。"""
    attempt = 0
    while True:
        ok, dt, code, size = lb.one_request(url)
        if ok or not str(code).startswith("ERR:") or attempt >= MAX_RETRY_ON_CONN:
            return ok, dt, code, size
        attempt += 1
        time.sleep(RETRY_SLEEP_S)


def _run_level(url, conc, n):
    """用 conc 个线程共发 n 个请求（带连接级重试），返回 TPS 与延迟分位。"""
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
            ok, dt, code, _size = _one(url)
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
        "n": n, "ok": ok_n, "err": state["err"],
        "codes": {str(k): v for k, v in codes.items()},
        "wall_s": round(wall, 3),
        "tps": round(ok_n / wall, 2) if wall > 0 else 0.0,
        "p50": round(lb.pct(lat, 50), 1),
        "p95": round(lb.pct(lat, 95), 1),
        "p99": round(lb.pct(lat, 99), 1),
        "min": round(lat[0], 1) if lat else 0.0,
        "max": round(lat[-1], 1) if lat else 0.0,
    }


def find_latest_baseline(explicit: str | None = None) -> Path:
    """返回基线文件路径：优先用显式传入的，否则取 perf/results 下最新的 baseline_*.json。"""
    if explicit:
        p = Path(explicit)
        if not p.exists():
            raise FileNotFoundError(f"指定的基线文件不存在：{p}")
        return p
    files = sorted(BASELINE_DIR.glob("baseline_*.json"))
    if not files:
        raise FileNotFoundError(f"未找到基线文件：{BASELINE_DIR}/baseline_*.json（请先跑 perf/load_baseline.py）")
    return files[-1]


def load_reference(base_path: Path) -> dict:
    """从基线 JSON 提取每个接口的参照值：最高并发档的 P95 均值 与 tps_mean。"""
    data = json.loads(Path(base_path).read_text(encoding="utf-8"))
    ref = {}
    for name, ep in data["endpoints"].items():
        levels = ep["levels"]
        conc = max(levels.keys(), key=lambda c: int(c))
        L = levels[conc]
        rounds = L.get("rounds", [])
        p95 = (sum(r["p95"] for r in rounds) / len(rounds)) if rounds else 0.0
        ref[name] = {"p95": p95, "tps": L.get("tps_mean", 0.0), "conc": int(conc)}
    return ref


def parse_args(argv):
    p = argparse.ArgumentParser(description="TPSHOP 性能容量门禁（相对基线回归）")
    p.add_argument("--concurrency", type=int, default=DEFAULT_CONCURRENCY, help="并发线程数（默认 8）")
    p.add_argument("--n", type=int, default=DEFAULT_N_PER_ENDPOINT, help="每接口请求数（默认 200）")
    p.add_argument("--error-rate-max", type=float, default=DEFAULT_ERROR_RATE_MAX, help="错误率上限（默认 0）")
    p.add_argument("--regress-p95-pct", type=float, default=DEFAULT_REGRESS_P95_PCT,
                   help="P95 相对基线允许的最大涨幅（小数，默认 0.5=+50%%）")
    p.add_argument("--regress-tps-pct", type=float, default=DEFAULT_REGRESS_TPS_PCT,
                   help="TPS 相对基线允许的最大跌幅（小数，默认 0.5=-50%%）")
    p.add_argument("--baseline", type=str, default=None, help="基线 JSON 路径（默认取 perf/results 最新一份）")
    return p.parse_args(argv)


def run_gate(args) -> int:
    conc, n = args.concurrency, args.n
    try:
        base_path = find_latest_baseline(args.baseline)
        ref = load_reference(base_path)
    except FileNotFoundError as exc:
        print("GATE ERROR:", exc)
        print("执行结束，退出码 2")
        return 2

    results = []
    total_req = 0
    total_err = 0

    print("=" * 84)
    print(f"性能容量门禁：并发={conc}  每接口请求={n}  接口数={len(lb.ENDPOINTS)}")
    print(f"基线文件：{base_path}")
    print(f"相对阈值：错误率<={args.error_rate_max}  P95涨幅<={args.regress_p95_pct:.0%}  TPS跌幅<={args.regress_tps_pct:.0%}")
    print("=" * 84)

    for name, path in lb.ENDPOINTS:
        url = lb.url_of(path)
        for _ in range(lb.WARMUP):          # 预热丢弃
            _one(url)
        r = _run_level(url, conc, n)
        results.append((name, r))
        total_req += r["n"]
        total_err += r["err"]

    err_rate = (total_err / total_req) if total_req else 0.0

    # ---- 逐接口相对判定 ----
    failures = []
    print(f"{'endpoint':14s} {'tps':>7s} {'tps_base':>9s} {'p95_ms':>8s} {'p95_base':>9s} {'dP95%':>7s}  verdict")
    for name, r in results:
        reasons = []
        rf = ref.get(name)
        if rf is None:
            reasons.append(f"基线无该接口 {name}")
            print(f"{name:14s} {r['tps']:>7} {'-':>9} {r['p95']:>8} {'-':>9} {'-':>7}  FAIL(无基线)")
        else:
            tps_min = rf["tps"] * (1.0 - args.regress_tps_pct)
            p95_allow = rf["p95"] * (1.0 + args.regress_p95_pct)
            dp95 = (r["p95"] - rf["p95"]) / rf["p95"] * 100 if rf["p95"] else 0.0
            if r["p95"] > p95_allow:
                reasons.append(f"P95 {r['p95']}ms > 基线{rf['p95']:.0f}×{1+args.regress_p95_pct:.2f}={p95_allow:.0f}ms (Δ+{dp95:.1f}%)")
            if r["tps"] < tps_min:
                reasons.append(f"TPS {r['tps']} < 基线{rf['tps']:.2f}×{1-args.regress_tps_pct:.2f}={tps_min:.2f}")
            verdict = "OK" if not reasons else "FAIL(" + "; ".join(reasons) + ")"
            if reasons:
                failures.append(f"{name}: " + "; ".join(reasons))
            print(f"{name:14s} {r['tps']:>7} {rf['tps']:>9.2f} {r['p95']:>8} {rf['p95']:>9.0f} {dp95:>+7.1f}  {verdict}")

    # ---- 全局错误率判定 ----
    err_ok = err_rate <= args.error_rate_max
    print("-" * 84)
    print(f"总请求={total_req}  总错误={total_err}  错误率={err_rate:.4%}  "
          f"{'OK' if err_ok else 'FAIL(>' + str(args.error_rate_max) + ')'}")
    if not err_ok:
        failures.append(f"错误率 {err_rate:.4%} > 上限 {args.error_rate_max}")

    # ---- 落盘留痕（perf/ 内）----
    record = {
        "ts": datetime.now().isoformat(timespec="seconds"),
        "concurrency": conc,
        "n_per_endpoint": n,
        "baseline_file": str(base_path),
        "thresholds": {
            "error_rate_max": args.error_rate_max,
            "regress_p95_pct": args.regress_p95_pct,
            "regress_tps_pct": args.regress_tps_pct,
        },
        "reference": ref,
        "overall": {"total_requests": total_req, "total_errors": total_err, "error_rate": round(err_rate, 6)},
        "endpoints": {name: r for name, r in results},
        "failures": failures,
        "verdict": "PASS" if not failures else "FAIL",
    }
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    fp = OUT_DIR / ("perf_gate_" + datetime.now().strftime("%Y%m%d_%H%M%S") + ".json")
    fp.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")

    print("-" * 84)
    if failures:
        print("GATE FAILED（相对基线出现性能回归）：")
        for f in failures:
            print("  - " + f)
        print("SAVED", fp)
        print("执行结束，退出码 1")
        return 1
    print("GATE PASSED（相对基线无性能回归）")
    print("SAVED", fp)
    print("执行结束，退出码 0")
    return 0


def main(argv=None) -> int:
    args = parse_args(argv if argv is not None else sys.argv[1:])
    return run_gate(args)


if __name__ == "__main__":
    raise SystemExit(main())
