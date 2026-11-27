# -*- coding: utf-8 -*-
"""回归对比：比较两份 perf/results/*.json。
用法: python perf/compare_baseline.py <基线.json> <对比.json>
判定：任一接口任一并发档 ΔP95 > +10% 或 ΔTPS < -10% 或错误率由0变大 => REPORT REGRESSION。
"""
import json
import sys


def load(p):
    with open(p, "r", encoding="utf-8") as f:
        return json.load(f)


def avg(rounds, key):
    return sum(r[key] for r in rounds) / len(rounds)


def main(base_p, cand_p):
    A, B = load(base_p), load(cand_p)
    print("endpoint,conc,tps_base,tps_cand,dTPS%,p95_base,p95_cand,dP95%,err_base,err_cand,verdict")
    any_reg = False
    for ep in A["endpoints"]:
        for c in A["endpoints"][ep]["levels"]:
            a = A["endpoints"][ep]["levels"][c]
            b = B["endpoints"][ep]["levels"][c]
            dtps = (b["tps_mean"] - a["tps_mean"]) / a["tps_mean"] * 100
            p95a, p95b = avg(a["rounds"], "p95"), avg(b["rounds"], "p95")
            dp95 = (p95b - p95a) / p95a * 100
            reg = dp95 > 10 or dtps < -10 or b["err_total"] > 0
            any_reg = any_reg or reg
            print("%s,%s,%.2f,%.2f,%+.1f,%.1f,%.1f,%+.1f,%d,%d,%s" % (
                ep, c, a["tps_mean"], b["tps_mean"], dtps, p95a, p95b, dp95,
                a["err_total"], b["err_total"], "REGRESSION" if reg else "ok"))
    print("RESULT:", "REGRESSION" if any_reg else "PASS")
    return 1 if any_reg else 0


if __name__ == "__main__":
    if len(sys.argv) != 3:
        print("用法: python perf/compare_baseline.py <基线.json> <对比.json>")
        raise SystemExit(2)
    raise SystemExit(main(sys.argv[1], sys.argv[2]))