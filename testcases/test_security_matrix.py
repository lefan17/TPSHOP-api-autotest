# -*- coding: utf-8 -*-
"""
安全专项：未授权访问矩阵 + 参数注入探测
========================================
在 test_security.py（水平越权 IDOR）之外，补齐两类安全用例：

1. 未授权访问矩阵（纵向越权 / 访问控制）
   未登录（匿名）访问受保护接口，必须被重定向到登录页（301/302），
   不能直接返回 200 把数据或操作暴露给游客。
   注：Cart/index、Cart/add 是产品设计的「游客购物车」，游客可用属正常行为，
   矩阵里单独放一条对照，避免「一刀切都要求登录」的错误判断。

2. 参数注入探测（SQL 注入 / 特殊字符）
   对搜索、商品详情等入口注入 SQL/XSS 载荷，断言接口平稳返回（200），
   且响应里不出现数据库/框架报错特征（SQLSTATE / syntax error / ThinkPHP 异常页等）。
   这是「防御性探测」：不追求证明系统无漏洞，而是确保没有明显、低级的注入泄露。
"""
import allure
import pytest

# 未登录访问「受保护接口」的矩阵：(方法, 路径, 参数)
PROTECTED_CASES = [
    ("GET", "/Mobile/Order/order_list", None),
    ("GET", "/Mobile/Order/order_detail", {"id": 1}),
    ("GET", "/Mobile/User/userinfo", None),
    ("GET", "/Mobile/User/ajaxAddressList", None),
    ("POST", "/Mobile/User/addressSave", None),
    ("GET", "/Mobile/User/set_default", {"id": 1}),
    ("GET", "/Mobile/User/del_address", {"id": 1}),
]

# 数据库 / 框架报错特征：命中任意一条即视为「注入把底层错误打出来了」
SQL_ERROR_MARKERS = (
    "SQLSTATE",
    "error in your SQL",
    "You have an error",
    "1054",
    "1064",
    "ThinkPHP\\Exception",
    "系统发生错误",
)

# 注入载荷矩阵：(路径, 参数名, 载荷)
INJECTION_CASES = [
    ("/Mobile/Goods/search", "keyword", "' OR '1'='1"),
    ("/Mobile/Goods/search", "keyword", "1' UNION SELECT password FROM tp_users--"),
    ("/Mobile/Goods/search", "keyword", "<script>alert(1)</script>"),
    ("/Mobile/Goods/goodsInfo", "id", "1 OR 1=1"),
    ("/Mobile/Goods/goodsInfo", "id", "1'"),
    ("/Mobile/Goods/goodsInfo", "id", "1 UNION SELECT 1"),
]


@allure.feature("安全-访问控制")
@allure.story("未授权访问矩阵")
class TestAccessControlMatrix:
    @allure.title("匿名访问受保护接口必须被重定向到登录页")
    @pytest.mark.negative
    @pytest.mark.parametrize("method,path,params", PROTECTED_CASES)
    def test_protected_api_requires_login(self, anon_client, method, path, params):
        if method == "GET":
            resp = anon_client.get(path, params=params or {})
        else:
            resp = anon_client.post(path, data=params or {})

        assert resp.status_code in (301, 302), (
            f"未登录访问受保护接口 {method} {path} 应被重定向(301/302)，"
            f"实际 {resp.status_code}，疑似未授权访问：{resp.brief()}"
        )
        location = resp.headers.get("Location") or resp.headers.get("location") or ""
        assert "login" in location.lower(), (
            f"{method} {path} 未登录应跳到登录页，实际跳转：{location!r}"
        )

    @allure.title("游客购物车是产品允许的，对照验证游客可访问")
    @pytest.mark.cart
    def test_guest_cart_allowed(self, anon_client):
        resp = anon_client.get("/Mobile/Cart/index")
        assert resp.status_code == 200, f"游客购物车应允许访问，实际 {resp.brief()}"


@allure.feature("安全-注入探测")
@allure.story("SQL 注入与特殊字符")
class TestInjectionProbe:
    @allure.title("注入载荷不会触发数据库/框架报错（平稳返回）")
    @pytest.mark.negative
    @pytest.mark.goods
    @pytest.mark.parametrize("path,param,payload", INJECTION_CASES)
    def test_injection_no_sql_error(self, anon_client, path, param, payload):
        resp = anon_client.get(path, params={param: payload})

        assert resp.status_code == 200, (
            f"注入载荷不应导致服务端异常，{path} 实际状态码 {resp.status_code}：{resp.brief()}"
        )
        hit = [marker for marker in SQL_ERROR_MARKERS if marker in resp.text]
        assert not hit, (
            f"注入载荷 {payload!r} 命中了数据库/框架报错特征 {hit}，"
            f"疑似存在注入或错误信息泄露：{resp.brief()}"
        )
