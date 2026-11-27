# -*- coding: utf-8 -*-
"""B 方案(每用例专属用户)数据准备开销探针：只读/写临时用户，测后自清理。
测：复制源用户整行->插入->取uid->删cart/address/user 各步耗时(P50/P95)。
不修改任何业务代码；每轮用随机手机号并即时清理，结束校验残留=0。"""
import sys, time, json, random, statistics
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "_libs"))
sys.path.insert(0, str(ROOT))
try:
    import pymysql
    print("pymysql", getattr(pymysql, "__version__", "?"))
except Exception as e:
    print("NO pymysql:", e); raise SystemExit(3)

DB = dict(host="127.0.0.1", port=3306, user="root", password="123456", database="tpshop5.0", charset="utf8mb4")
SRC = 4575
MARK = "perf_iso_probe"
N = 30
conn = pymysql.connect(**DB); conn.autocommit(True)
cur = conn.cursor(pymysql.cursors.DictCursor)

def pct(a, p):
    a = sorted(a); k = (len(a)-1)*p/100; f = int(k); c = min(f+1, len(a)-1)
    return round(a[f] + (a[c]-a[f])*(k-f), 2)

d_read=[]; d_ins=[]; d_sel=[]; d_del=[]
ok=0
for i in range(N):
    t0=time.perf_counter(); cur.execute("SELECT * FROM tp_users WHERE user_id=%s",[SRC]); src=cur.fetchone(); d_read.append((time.perf_counter()-t0)*1000)
    if not src: print("源用户不存在"); break
    row=dict(src); row.pop("user_id", None)
    row["mobile"]="19"+str(random.randint(100000000,999999999))
    row["nickname"]=MARK
    row["email"]="perf_probe_%d@example.com"%i
    cols=list(row.keys())
    sql="INSERT INTO tp_users ("+",".join("`"+c+"`" for c in cols)+") VALUES ("+",".join(["%s"]*len(cols))+")"
    t0=time.perf_counter(); cur.execute(sql,[row[c] for c in cols]); d_ins.append((time.perf_counter()-t0)*1000)
    t0=time.perf_counter(); cur.execute("SELECT user_id FROM tp_users WHERE mobile=%s",[row["mobile"]]); uid=cur.fetchone()["user_id"]; d_sel.append((time.perf_counter()-t0)*1000)
    t0=time.perf_counter()
    cur.execute("DELETE FROM tp_cart WHERE user_id=%s",[uid])
    cur.execute("DELETE FROM tp_user_address WHERE user_id=%s",[uid])
    cur.execute("DELETE FROM tp_users WHERE user_id=%s",[uid])
    d_del.append((time.perf_counter()-t0)*1000)
    ok+=1

cur.execute("SELECT COUNT(*) AS c FROM tp_users WHERE nickname=%s",[MARK]); residue=cur.fetchone()["c"]
out={
  "n": ok, "residue_users": residue,
  "read_ms": {"p50":pct(d_read,50),"p95":pct(d_read,95)},
  "insert_ms": {"p50":pct(d_ins,50),"p95":pct(d_ins,95)},
  "select_uid_ms": {"p50":pct(d_sel,50),"p95":pct(d_sel,95)},
  "cleanup3del_ms": {"p50":pct(d_del,50),"p95":pct(d_del,95)},
  "provision_total_ms_p50": round(pct(d_read,50)+pct(d_ins,50)+pct(d_sel,50),2),
  "cleanup_total_ms_p50": pct(d_del,50),
}
print(json.dumps(out, ensure_ascii=False))
rp = ROOT/"perf"/"results"/"isolation_overhead.json"
rp.parent.mkdir(parents=True, exist_ok=True); rp.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
conn.close()