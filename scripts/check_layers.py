# -*- coding: utf-8 -*-
"""分层依赖守卫（只读 AST 静态检查）。"""
from __future__ import annotations

import ast
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# 各层允许直接 import 的内部层（第一方包名）
ALLOWED_INTERNAL = {
    "config": set(),
    "data": set(),
    "common": {"config", "data", "common"},
    "api": {"api", "common"},
    "testcases": {"api", "common", "config", "data"},
}

# 禁止直连的第三方依赖：api / testcases 必须走 common 封装
FORBIDDEN_THIRD_PARTY = {
    "api": {"requests", "pymysql"},
    "testcases": {"requests", "pymysql"},
}


def _iter_imports(tree: ast.AST):
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                yield node.lineno, alias.name
        elif isinstance(node, ast.ImportFrom):
            if node.module:
                yield node.lineno, node.module


def scan() -> list[str]:
    violations: list[str] = []
    for layer in ALLOWED_INTERNAL:
        layer_dir = ROOT / layer
        if not layer_dir.is_dir():
            continue
        allowed = ALLOWED_INTERNAL[layer]
        forbidden = FORBIDDEN_THIRD_PARTY.get(layer, set())
        for path in sorted(layer_dir.rglob("*.py")):
            rel = path.relative_to(ROOT).as_posix()
            try:
                tree = ast.parse(path.read_text(encoding="utf-8"), filename=rel)
            except SyntaxError as exc:
                violations.append(f"{rel}:{exc.lineno}: 语法错误，无法解析")
                continue
            for lineno, mod in _iter_imports(tree):
                top = mod.split(".")[0]
                if top in ALLOWED_INTERNAL:
                    if top != layer and top not in allowed:
                        violations.append(
                            f"{rel}:{lineno}: 越层依赖 {layer} -> {top}（{mod}），"
                            f"允许：{sorted(allowed or [layer])}"
                        )
                elif top in forbidden:
                    violations.append(
                        f"{rel}:{lineno}: {layer} 层禁止直连第三方库 {mod}，请走 common 封装"
                    )
    return violations


def main() -> int:
    violations = scan()
    if violations:
        print(f"[check_layers] 发现 {len(violations)} 处违规：")
        for item in violations:
            print(f"  - {item}")
        return 1
    print("[check_layers] OK：0 违规（分层依赖符合 docs/分层与接口契约.md）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
