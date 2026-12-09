# TPSHOP 接口自动化测试 · 项目约定（AI 编码工具自动读取）

## 项目定位
- 被测：TPSHOP 5.0 商城（ThinkPHP 5.0，PHP + MySQL），源码副本在 _app/www，PHP 运行时在 _runtime/
- 框架：pytest + requests + allure-pytest；Python 3.12
- 依赖：已随项目放在 _libs/（本机 pip 受限），run.py 会自动加载，一般无需 pip install

## 常用命令
- 启动被测系统：python start_server.py （--status 查状态 / --stop 停）
- 跑全部用例：python run.py
- 只跑冒烟：python run.py -m smoke
- 跑单模块：python run.py testcases/test_cart.py
- 按名字：python run.py -k login
- 不生成报告：python run.py --no-report
- 打开报告：python open_report.py

## 目录与职责（严格分层，不要打乱）
- api/        接口对象层：一个模块一个类，继承 base_api；只负责发请求、返回原始响应，不写业务断言
- common/     公共能力：http_client（重试/日志/耗时/JSON）、assert_util（断言）、db_client（DB校验）、data_factory（造数）、logger
- testcases/  用例层：调 api 对象、写业务断言；conftest 提供登录态/数据清理/健康检查夹具
- config/     config.yaml（环境/账号/库/超时）+ settings.py（读取，支持环境变量覆盖）
- data/       数据驱动 yaml；schemas/ jsonschema 结构校验
- docs/ 文档；logs/ 日志；reports/ allure 结果与报告

## 编码 / 测试约定
- 改地址只改 config/config.yaml，不在代码里硬编码 URL / 账号 / 密钥（敏感信息走环境变量）
- 断言统一用 common/assert_util（状态码/业务码/字段/结构/耗时分级），不只看 status=200
- 需要落库校验的走 common/db_client；造数用 common/data_factory（唯一值，用例结束清理）
- 用例必须打 marker：smoke / login / goods / cart / address / order / negative / slow（pytest.ini 严格标记）
- allure 用 feature/story/title 三级，中文标题
- 用例自带数据准备与清理，不依赖执行顺序

## AI 修改约定（重要）
- 先给方案再改；一次只改一个模块 / 一个关注点，diff 可控
- 只改相关文件，禁止顺手改无关文件 / 配置
- 新增依赖必须先说明理由并经批准（本机安装受限，优先用 _libs 已有的）
- 改完必须跑 run.py 自证，把执行输出原文贴回
- 禁止：放松断言造假通过、写死 id/手机号/数据、静默吞异常、重排框架目录、改 _libs/_runtime/_app

## 禁区
- _libs/、_runtime/、_app/ 只读，不要修改
