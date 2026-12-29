#!/usr/bin/env bash
# =====================================================================
# 一条命令起全栈（MySQL + TPSHOP + 测试）并跑全量接口用例
# ---------------------------------------------------------------------
# 用法：
#   bash scripts/run_stack.sh            # 干净起栈：先 down -v 清数据卷再 up
#   KEEP_DB=1 bash scripts/run_stack.sh  # 保留已有数据卷（跳过种子重新导入）
#
# 测试账号/口令不落盘到本脚本或 compose：运行时从 config/config.yaml 读取并
# 导出为环境变量（config/config.yaml 本地且被 .gitignore/.dockerignore 排除），
# 再供 docker compose 的 ${TPSHOP_*} 插值使用。
# =====================================================================
set -euo pipefail
cd "$(dirname "$0")/.."

# 从 config/config.yaml 读取测试账号，导出环境变量（不落盘、不回显）
if [[ -f config/config.yaml ]]; then
  eval "$(python - <<'PY'
import json, yaml
c = yaml.safe_load(open('config/config.yaml', encoding='utf-8'))['account']
print(f"export TPSHOP_USERNAME={json.dumps(str(c['username']))}")
print(f"export TPSHOP_PASSWORD={json.dumps(str(c['password']))}")
print(f"export TPSHOP_USER_ID={json.dumps(str(c.get('user_id', '')))}")
PY
)"
fi
export TPSHOP_DB_PASSWORD="${TPSHOP_DB_PASSWORD:-123456}"

if [[ "${KEEP_DB:-0}" != "1" ]]; then
  echo "[run_stack] 清理旧容器与数据卷（保证种子重新导入）..."
  docker compose down -v --remove-orphans 2>/dev/null || true
fi

echo "[run_stack] 构建并启动全栈，跑全量用例..."
set +e
docker compose up --build --abort-on-container-exit --exit-code-from api-tests
code=$?
set -e
echo "[run_stack] api-tests 退出码=$code"
exit $code
