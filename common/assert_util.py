# -*- coding: utf-8 -*-
"""
断言工具
========
把「接口测试怎么判断成功」这件事故意写得很直白：
- check_status    ：HTTP 状态码对不对
- check_biz       ：业务码对不对（TPSHOP 用 JSON 里的 status 字段表达业务结果）
- check_msg       ：提示语对不对（允许包含匹配，避免被标点/措辞微调打挂）
- check_field     ：响应里某个字段值对不对（支持 a.b.c 这种层级）
- check_keys      ：响应里必须有哪些字段
- check_schema    ：响应结构是否符合 JSON Schema
- check_elapsed   ：响应时间是否在阈值内

所有失败信息都会带上「请求方法 + 地址 + 实际响应」，初学者一眼能看懂错在哪。
"""
from __future__ import annotations

from typing import Any, Dict, Iterable, Optional

from common.http_client import ApiResponse


def _fail(resp: ApiResponse, reason: str) -> None:
    raise AssertionError(f"{reason}\n实际响应：{resp.brief()}")


def check_status(resp: ApiResponse, expected: int = 200) -> None:
    """HTTP 状态码必须是 expected（默认 200）。"""
    if resp.status_code != expected:
        _fail(resp, f"HTTP 状态码不符：期望 {expected}，实际 {resp.status_code}")


def check_biz(resp: ApiResponse, status: int = 1, msg: Optional[str] = None) -> Dict[str, Any]:
    """校验业务码（响应 JSON 的 status 字段），可选校验提示语包含 msg。

    返回响应体 dict，方便后续继续取值。
    """
    body = resp.body
    if not body:
        _fail(resp, "响应不是 JSON 对象，无法校验业务码")
    actual = body.get("status")
    if actual != status:
        _fail(resp, f"业务码不符：期望 status={status}，实际 status={actual}，msg={body.get('msg')!r}")
    if msg is not None and msg not in str(body.get("msg", "")):
        _fail(resp, f"提示语不符：期望包含 {msg!r}，实际 msg={body.get('msg')!r}")
    return body


def check_field(resp: ApiResponse, path: str, expected: Any) -> None:
    """校验响应字段值是否等于期望值，path 支持 a.b.c 层级。"""
    actual = get_path(resp.body, path)
    if actual != expected:
        _fail(resp, f"字段 {path} 不符：期望 {expected!r}，实际 {actual!r}")


def check_keys(resp: ApiResponse, keys: Iterable[str]) -> None:
    """校验响应里必须包含这些 key。"""
    body = resp.body
    missing = [k for k in keys if k not in body]
    if missing:
        _fail(resp, f"响应缺少必需字段：{missing}")


def check_schema(resp: ApiResponse, schema: Dict[str, Any]) -> None:
    """用 JSON Schema 校验响应结构（适合契约测试）。"""
    try:
        import jsonschema
    except ImportError:  # pragma: no cover - 依赖缺失时给出明确提示
        raise RuntimeError("缺少 jsonschema 依赖，请先执行 pip install -r requirements.txt")

    body = resp.json()
    try:
        jsonschema.validate(instance=body, schema=schema)
    except jsonschema.ValidationError as exc:
        _fail(resp, f"响应结构不符合 Schema：{exc.message}")


def check_elapsed(resp: ApiResponse, max_ms: float) -> None:
    """响应时间不得超过 max_ms 毫秒（性能冒烟）。"""
    if resp.elapsed_ms > max_ms:
        _fail(resp, f"响应过慢：{resp.elapsed_ms:.0f}ms > 阈值 {max_ms:.0f}ms")


def check_contains(resp: ApiResponse, text: str) -> None:
    """响应文本里必须包含某段内容（用于 HTML 页面接口，如商品详情）。"""
    if text not in resp.text:
        _fail(resp, f"响应内容不包含 {text!r}")


def get_path(data: Any, path: str, default: Any = None) -> Any:
    """按 a.b.c 取嵌套值，取不到返回 default。

    也支持列表下标，例如 data.0.id。
    """
    current = data
    for part in path.split("."):
        if isinstance(current, dict):
            if part not in current:
                return default
            current = current[part]
        elif isinstance(current, list):
            try:
                current = current[int(part)]
            except (ValueError, IndexError):
                return default
        else:
            return default
    return current


def check_error(resp: ApiResponse, biz_status: int, msg: str) -> Dict[str, Any]:
    """异常场景的常用组合：HTTP 200 + 业务码失败 + 提示语包含预期内容。"""
    check_status(resp, 200)
    return check_biz(resp, biz_status, msg)
