# -*- coding: utf-8 -*-
"""
通用健壮性用例
==============
这一组不针对某个业务，而是检查"系统作为一个整体是否稳"：
    - 首页会不会跳转、跳到哪里
    - 不存在的地址返回 404 而不是 500
    - 用错 HTTP 方法时接口能不能兜住
    - 关键接口的响应时间是否在可接受范围

性能判据（P5）：不再用"绝对毫秒阈值"（3 秒 / 2 秒这种会随机器和基线漂移），
改成"相对最近一次性能基线 P95"的对比——本次响应时间不得超过 基线P95 × factor，
这样阈值随基线自动调整，既能拦住明显劣化，又不会因换台机器就假红。
基线来自 perf/results/baseline_*.json（取最新一份、取最高并发档的 P95 均值）。
"""
from __future__ import annotations

import json
from pathlib import Path

import allure
import pytest

from api.goods_api import GoodsApi
from api.login_api import LoginApi
from common.assert_util import check_biz, check_status
from data.testdata import SPEC_GOODS_ID

_BASELINE_DIR = Path(__file__).resolve().parent.parent / "perf" / "results"
# 相对基线的容忍系数：默认允许本次响应时间是基线 P95 的 2 倍以内
DEFAULT_RELATIVE_FACTOR = 2.0


def _latest_baseline() -> dict:
    files = sorted(_BASELINE_DIR.glob("baseline_*.json"))
    if not files:
        raise AssertionError(f"未找到性能基线文件（{_BASELINE_DIR}/baseline_*.json），请先跑 perf/load_baseline.py")
    return json.loads(files[-1].read_text(encoding="utf-8"))


def _baseline_p95(endpoint: str) -> float:
    """取基线里该接口最高并发档的 P95 均值作为相对参照。"""
    base = _latest_baseline()
    ep = base["endpoints"][endpoint]
    conc = max(ep["levels"].keys(), key=lambda c: int(c))
    rounds = ep["levels"][conc]["rounds"]
    return sum(r["p95"] for r in rounds) / len(rounds)


def relative_limit_ms(endpoint: str, factor: float = DEFAULT_RELATIVE_FACTOR) -> float:
    """相对基线 P95 的允许上限（毫秒）。"""
    return _baseline_p95(endpoint) * factor


def assert_elapsed_vs_baseline(resp, endpoint: str, factor: float = DEFAULT_RELATIVE_FACTOR) -> None:
    """相对基线判据：本次响应时间不得超过 基线P95 × factor。"""
    limit = relative_limit_ms(endpoint, factor)
    if resp.elapsed_ms > limit:
        raise AssertionError(
            f"响应过慢（相对基线回归）：{resp.elapsed_ms:.0f}ms > 基线P95×{factor}={limit:.0f}ms\n"
            f"实际响应：{resp.brief()}"
        )


@allure.feature("通用健壮性")
@allure.story("页面与路由")
class TestCommon:
    @allure.title("访问根路径会跳转到移动端首页")
    @pytest.mark.smoke
    def test_homepage_redirect(self, anon_client):
        """TPSHOP 的根路径不直接返回页面，而是 302 跳到移动端首页。

        这里必须关掉自动跟随跳转（allow_redirects=False），否则看到的是
        跳转后的 200，就测不到"跳转"这个行为了。
        """
        resp = anon_client.get("/", allow_redirects=False)

        assert resp.status_code == 302, f"首页应返回 302 跳转，实际：{resp.brief()}"
        location = resp.headers.get("Location", "")
        assert "Mobile/Index" in location, f"跳转地址不符合预期：{location}"

    @allure.title("访问不存在的路由返回 404，而不是 500")
    @pytest.mark.negative
    def test_not_found_route(self, anon_client):
        resp = anon_client.get("/Mobile/NoSuch/action")

        assert resp.status_code == 404, f"不存在的路由应返回 404，实际：{resp.brief()}"

    @allure.title("用 GET 访问只接受 POST 的登录接口，接口能正常兜住")
    @pytest.mark.negative
    def test_wrong_http_method(self, anon_client):
        """真实用户/爬虫可能用错方法。接口不应该 500，而应返回业务提示。"""
        api = LoginApi(anon_client)
        resp = api.get("/do_login")

        check_status(resp, 200)
        check_biz(resp, 0, "请填写账号或密码")


@allure.feature("通用健壮性")
@allure.story("响应性能")
class TestPerformance:
    @allure.title("商品详情接口响应时间不超过基线的相对上限（基线P95×2）")
    def test_goods_info_elapsed(self, anon_client):
        api = GoodsApi(anon_client)
        resp = api.goods_info(SPEC_GOODS_ID)

        check_status(resp, 200)
        assert_elapsed_vs_baseline(resp, "goodsInfo")

    @allure.title("商品分类接口响应时间不超过基线的相对上限（基线P95×2）")
    def test_category_elapsed(self, anon_client):
        api = GoodsApi(anon_client)
        resp = api.ajax_category()

        check_status(resp, 200)
        assert_elapsed_vs_baseline(resp, "ajax_category")
