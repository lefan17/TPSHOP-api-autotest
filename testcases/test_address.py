# -*- coding: utf-8 -*-
"""
收货地址模块用例
================
被测接口（application/mobile/controller/User.php）：
    GET  /Mobile/User/ajaxAddressList  地址列表（JSON 数组）
    POST /Mobile/User/addressSave      新增/编辑地址
    POST /Mobile/User/set_default      设为默认地址
    POST /Mobile/User/del_address      删除地址

稳定性设计：
- 每条用例的地址数据都是随机生成的，不会和别的用例撞车；
- address_api 夹具会在用例结束后删掉本次新增的地址，库不会越跑越脏。
"""
import allure
import pytest

from api.address_api import AddressApi
from common import db_client
from common.assert_util import check_biz, check_status
from common.data_factory import address_payload, random_mobile
from config.settings import cfg


@allure.feature("收货地址模块")
@allure.story("地址增删改查")
class TestAddress:
    @allure.title("地址列表返回 JSON 数组")
    @pytest.mark.address
    def test_address_list(self, address_api: AddressApi):
        resp = address_api.address_list()

        check_status(resp, 200)
        assert isinstance(resp.json(), list), f"地址列表应返回数组：{resp.brief()}"

    @allure.title("新增合法地址成功，并且数据库里能查到")
    @pytest.mark.smoke
    @pytest.mark.address
    def test_add_address_success(self, address_api: AddressApi):
        payload = address_payload()
        resp = address_api.save(**payload)

        check_status(resp, 200)
        body = check_biz(resp, 1, "操作成功")
        address_id = int(body["result"]["address_id"])
        address_api.created_ids.append(address_id)

        # 数据库校验
        row = db_client.query_one("SELECT * FROM tp_user_address WHERE address_id = %s", [address_id])
        assert row is not None, f"数据库里没有新增的地址 {address_id}"
        assert row["consignee"] == payload["consignee"]
        assert row["user_id"] == int(cfg.account["user_id"])

    @allure.title("收货人为空时校验失败")
    @pytest.mark.address
    @pytest.mark.negative
    def test_add_address_missing_consignee(self, address_api: AddressApi):
        payload = address_payload()
        payload["consignee"] = ""
        resp = address_api.save(**payload)

        check_status(resp, 200)
        body = check_biz(resp, 0)
        assert "收货人" in str(body.get("result")), f"应提示收货人不能为空：{resp.brief()}"

    @allure.title("手机号格式错误时校验失败")
    @pytest.mark.address
    @pytest.mark.negative
    def test_add_address_invalid_mobile(self, address_api: AddressApi):
        payload = address_payload()
        payload["mobile"] = "12345"
        resp = address_api.save(**payload)

        check_status(resp, 200)
        body = check_biz(resp, 0)
        assert "手机" in str(body.get("result")), f"应提示手机号格式错误：{resp.brief()}"

    @allure.title("省份为 0 时校验失败")
    @pytest.mark.address
    @pytest.mark.negative
    def test_add_address_missing_province(self, address_api: AddressApi):
        payload = address_payload()
        payload["province"] = "0"
        resp = address_api.save(**payload)

        check_status(resp, 200)
        body = check_biz(resp, 0)
        assert "省" in str(body.get("result")), f"应提示选择省份：{resp.brief()}"

    @allure.title("可以把地址设为默认地址")
    @pytest.mark.address
    def test_set_default_address(self, address_api: AddressApi):
        resp = address_api.save(**address_payload())
        check_biz(resp, 1)
        address_id = int(resp.body["result"]["address_id"])
        address_api.created_ids.append(address_id)

        resp = address_api.set_default(address_id)
        # 该接口成功后 302 跳地址列表
        assert resp.status_code in (200, 302), f"设为默认失败：{resp.brief()}"

        row = db_client.query_one(
            "SELECT is_default FROM tp_user_address WHERE address_id = %s", [address_id]
        )
        assert int(row["is_default"]) == 1, "数据库里该地址没有被标记为默认"

    @allure.title("删除地址成功，数据库中记录被移除")
    @pytest.mark.address
    def test_delete_address(self, address_api: AddressApi):
        resp = address_api.save(**address_payload())
        check_biz(resp, 1)
        address_id = int(resp.body["result"]["address_id"])

        resp = address_api.delete(address_id)
        # 删除接口成功时 302 跳地址列表；失败时 200 + 错误页
        assert resp.status_code in (200, 302), f"删除地址请求异常：{resp.brief()}"

        row = db_client.query_one("SELECT * FROM tp_user_address WHERE address_id = %s", [address_id])
        assert row is None, "数据库里地址仍然存在"

    @allure.title("收货人超过 60 字符时校验失败")
    @pytest.mark.address
    @pytest.mark.negative
    def test_add_address_consignee_too_long(self, address_api: AddressApi):
        payload = address_payload()
        payload["consignee"] = "测" * 61
        resp = address_api.save(**payload)

        check_status(resp, 200)
        body = check_biz(resp, 0)
        assert "60" in str(body.get("result")), f"应提示长度不得超过 60：{resp.brief()}"

    @allure.title("邮编不是 6 位时校验失败")
    @pytest.mark.address
    @pytest.mark.negative
    def test_add_address_invalid_zipcode(self, address_api: AddressApi):
        payload = address_payload()
        payload["zipcode"] = "1234567"
        resp = address_api.save(**payload)

        check_status(resp, 200)
        body = check_biz(resp, 0)
        assert "邮编" in str(body.get("result")), f"应提示邮编长度：{resp.brief()}"

    @allure.title("详细地址超过 255 字符时校验失败")
    @pytest.mark.address
    @pytest.mark.negative
    def test_add_address_too_long(self, address_api: AddressApi):
        payload = address_payload()
        payload["address"] = "测" * 256
        resp = address_api.save(**payload)

        check_status(resp, 200)
        body = check_biz(resp, 0)
        assert "255" in str(body.get("result")), f"应提示地址长度：{resp.brief()}"

    @allure.title("编辑地址后数据库内容同步更新")
    @pytest.mark.address
    def test_update_address(self, address_api: AddressApi):
        resp = address_api.save(**address_payload())
        check_biz(resp, 1)
        address_id = int(resp.body["result"]["address_id"])
        address_api.created_ids.append(address_id)

        new_payload = address_payload()
        new_payload["consignee"] = "编辑后的名字"
        resp = address_api.update(address_id, **new_payload)

        check_status(resp, 200)
        check_biz(resp, 1)
        row = db_client.query_one("SELECT consignee FROM tp_user_address WHERE address_id = %s", [address_id])
        assert row["consignee"] == "编辑后的名字", "数据库里的收货人没有更新"

    @allure.title("删除默认地址后，系统会自动补一个默认地址")
    @pytest.mark.address
    def test_delete_default_keeps_one_default(self, address_api: AddressApi):
        user_id = int(cfg.account["user_id"])
        id1 = int(address_api.save(**address_payload()).body["result"]["address_id"])
        id2 = int(address_api.save(**address_payload()).body["result"]["address_id"])
        address_api.created_ids.extend([id1, id2])

        address_api.set_default(id1)
        address_api.delete(id1)

        rows = db_client.query(
            "SELECT address_id, is_default FROM tp_user_address WHERE user_id = %s", [user_id]
        )
        defaults = [r for r in rows if int(r["is_default"]) == 1]
        assert len(defaults) == 1, f"删除默认地址后应仍有一个默认地址，实际 {len(defaults)} 个"

    @allure.title("省份为非法值时应被拒绝（已知缺陷，预期失败）")
    @pytest.mark.address
    @pytest.mark.negative
    @pytest.mark.xfail(reason="已知缺陷：省份只校验 >0，不校验地区是否存在", strict=True)
    def test_add_address_invalid_province(self, address_api: AddressApi):
        payload = address_payload()
        payload["province"] = "99"
        resp = address_api.save(**payload)

        body = resp.body
        if body.get("status") == 1:
            address_api.created_ids.append(int(body["result"]["address_id"]))
        assert body.get("status") != 1, f"不存在的省份不应新增成功：{resp.brief()}"
