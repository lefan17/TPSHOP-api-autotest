# -*- coding: utf-8 -*-
"""
HTTP 请求客户端
================
这是整个框架的「地基」：所有接口调用最终都走这里。

它做了 5 件事（也是初学者最该理解的部分）：
1. 统一拼 URL：业务代码只写 /Mobile/User/do_login，不用关心 base_url 和入口文件；
2. 统一超时与重试：网络抖动时自动重试（仅幂等方法 GET/HEAD 或连接类错误；POST 等写操作读超时不重试），避免"偶发失败"污染结果；
3. 统一日志：每次请求的地址、参数（密码脱敏）、状态码、耗时都记下来；
4. 不主动抛异常：返回 ApiResponse 包装对象，让用例自己断言，失败信息更清楚；
5. 会话保持：底层用 requests.Session，登录后的 cookie 自动带到后续请求。
"""
from __future__ import annotations

import copy
import json as jsonlib
import time
from dataclasses import dataclass, field
from typing import Any, Dict, Optional

import requests

from common.logger import get_logger
from config.settings import cfg

log = get_logger("http")

# 日志里需要打码的字段名（避免密码明文进日志）
_SENSITIVE_KEYS = {"password", "pwd", "passwd", "paypwd", "token", "secret"}


def mask(data: Any) -> Any:
    """把字典里的密码类字段替换成 ******，只用于日志展示。"""
    if not isinstance(data, dict):
        return data
    masked = copy.deepcopy(data)
    for key in list(masked.keys()):
        if str(key).lower() in _SENSITIVE_KEYS:
            masked[key] = "******"
    return masked


@dataclass
class ApiResponse:
    """对 requests.Response 的轻量包装，用例里统一用它做断言。"""

    status_code: int
    text: str
    elapsed_ms: float
    url: str
    method: str
    headers: Dict[str, str] = field(default_factory=dict)
    request_data: Any = None
    _json: Any = None
    _json_parsed: bool = False

    def json(self) -> Any:
        """尝试解析 JSON；不是 JSON 时返回 None，避免用例里到处 try/except。"""
        if not self._json_parsed:
            try:
                self._json = jsonlib.loads(self.text)
            except (ValueError, TypeError):
                self._json = None
            self._json_parsed = True
        return self._json

    @property
    def body(self) -> Dict[str, Any]:
        """确保拿到 dict 形式的响应体；非 JSON 时返回空 dict。"""
        data = self.json()
        return data if isinstance(data, dict) else {}

    def brief(self, limit: int = 300) -> str:
        """一行摘要，用于断言失败时的报错信息。"""
        text = self.text if len(self.text) <= limit else self.text[:limit] + "..."
        return f"{self.method} {self.url} -> {self.status_code} ({self.elapsed_ms:.0f}ms) {text!r}"


class HttpClient:
    """带会话、重试、日志的 HTTP 客户端。

    参数：
        headers: 额外请求头（例如移动端 UA）
        timeout: 超时秒数，默认读配置
        retry:   重试次数，默认读配置
    """

    def __init__(
        self,
        headers: Optional[Dict[str, str]] = None,
        timeout: Optional[float] = None,
        retry: Optional[int] = None,
    ) -> None:
        self.session = requests.Session()
        self.timeout = timeout if timeout is not None else cfg.http["timeout"]
        self.retry = retry if retry is not None else cfg.http["retry"]
        self.retry_delay = cfg.http["retry_delay"]
        self.default_headers = {
            # 模拟手机浏览器，TPSHOP 的 mobile 模块会按 UA 判断
            "User-Agent": (
                "Mozilla/5.0 (iPhone; CPU iPhone OS 15_0 like Mac OS X) "
                "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/15.0 "
                "Mobile/15E148 Safari/604.1"
            ),
            "Accept": "application/json, text/plain, text/html, */*",
        }
        if headers:
            self.default_headers.update(headers)

    # ------------------------------------------------------------------
    # 会话辅助
    # ------------------------------------------------------------------
    def clone(self) -> "HttpClient":
        """复制一份独立会话（cookie 一起复制），用于构造"另一个用户"的场景。"""
        new = HttpClient(headers=self.default_headers, timeout=self.timeout, retry=self.retry)
        new.session.cookies.update(self.session.cookies)
        return new

    def clear_cookies(self) -> None:
        self.session.cookies.clear()

    def cookie(self, name: str) -> Optional[str]:
        return self.session.cookies.get(name)

    def set_header(self, key: str, value: str) -> None:
        self.default_headers[key] = value

    # ------------------------------------------------------------------
    # 核心请求
    # ------------------------------------------------------------------
    def request(
        self,
        method: str,
        path: str,
        params: Optional[Dict[str, Any]] = None,
        data: Optional[Dict[str, Any]] = None,
        json: Optional[Dict[str, Any]] = None,
        headers: Optional[Dict[str, str]] = None,
        allow_redirects: bool = False,
        timeout: Optional[float] = None,
    ) -> ApiResponse:
        method = method.upper()
        url = cfg.url(path)
        merged_headers = dict(self.default_headers)
        if headers:
            merged_headers.update(headers)

        # 日志：方法、地址、参数（脱敏）
        log.info(
            "→ %s %s params=%s data=%s json=%s",
            method, url, mask(params or {}), mask(data or {}), mask(json or {}),
        )

        last_error: Optional[Exception] = None
        attempts = self.retry + 1
        # 幂等方法（无副作用）可安全重试；非幂等写操作（POST/PUT/DELETE/PATCH）一旦请求
        # 可能已被服务端处理，重试将造成重复加购/建地址/下单，必须禁止自动重试（F10）。
        idempotent = method in ("GET", "HEAD", "OPTIONS", "TRACE")
        for attempt in range(1, attempts + 1):
            start = time.perf_counter()
            try:
                raw = self.session.request(
                    method=method,
                    url=url,
                    params=params,
                    data=data,
                    json=json,
                    headers=merged_headers,
                    timeout=timeout or self.timeout,
                    allow_redirects=allow_redirects,
                    verify=cfg.http.get("verify_ssl", False),
                )
                elapsed_ms = (time.perf_counter() - start) * 1000

                # requests 对没有 charset 的响应会按 ISO-8859-1 解码，中文会乱码；
                # TPSHOP 基本都是 UTF-8，这里统一兜底成 utf-8。
                if not raw.encoding or raw.encoding.lower() == "iso-8859-1":
                    raw.encoding = "utf-8"

                resp = ApiResponse(
                    status_code=raw.status_code,
                    text=raw.text,
                    elapsed_ms=elapsed_ms,
                    url=url,
                    method=method,
                    headers=dict(raw.headers),
                    request_data=data or json or params,
                )
                log.info(
                    "← %s %s %s (%.0fms) body=%s",
                    method, url, raw.status_code, elapsed_ms, resp.text[:200].replace("\n", " "),
                )

                # 5xx 属服务端临时错误：仅幂等方法重试；非幂等写操作重试可能重复提交，不重试。
                if raw.status_code in (502, 503, 504) and idempotent and attempt < attempts:
                    log.warning("服务端 %s，第 %s 次重试（幂等方法 %s）", raw.status_code, attempt, method)
                    time.sleep(self.retry_delay)
                    continue
                return resp

            except (requests.ConnectionError, requests.Timeout) as exc:
                last_error = exc
                # 区分两类异常：
                # - 连接类错误（ConnectTimeout / ConnectionError）：请求通常未送达服务端，任何方法都可安全重试；
                # - 读超时（Timeout）：请求可能已被服务端处理，非幂等写操作重试会重复提交，禁止重试。
                is_connect_error = isinstance(exc, requests.exceptions.ConnectTimeout) or (
                    isinstance(exc, requests.ConnectionError) and not isinstance(exc, requests.Timeout)
                )
                retry_allowed = idempotent or is_connect_error
                log.warning(
                    "请求异常（第 %s/%s 次，method=%s，idempotent=%s，connect_error=%s）：%s",
                    attempt, attempts, method, idempotent, is_connect_error, exc,
                )
                if retry_allowed and attempt < attempts:
                    time.sleep(self.retry_delay)
                    continue
                if not retry_allowed:
                    log.warning("非幂等写操作 %s 发生读超时，按策略不自动重试，避免重复提交", method)
                break

        # 全部重试失败：返回一个 0 状态码的响应，让用例断言时能看到明确原因
        log.error("请求最终失败：%s %s -> %s", method, url, last_error)
        return ApiResponse(
            status_code=0,
            text=f"REQUEST FAILED: {last_error}",
            elapsed_ms=0.0,
            url=url,
            method=method,
            request_data=data or json or params,
        )

    # ------------------------------------------------------------------
    # 便捷方法
    # ------------------------------------------------------------------
    def get(self, path: str, **kwargs: Any) -> ApiResponse:
        return self.request("GET", path, **kwargs)

    def post(self, path: str, **kwargs: Any) -> ApiResponse:
        return self.request("POST", path, **kwargs)
