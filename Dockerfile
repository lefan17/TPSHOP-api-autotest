# syntax=docker/dockerfile:1
# =====================================================================
# TPSHOP 接口自动化测试 —— 容器化「测试镜像」
# ---------------------------------------------------------------------
# 本镜像只打包「pytest 测试工程」，**不包含**被测 TPSHOP(PHP 7.4 + MySQL)。
# 被测系统由外部提供，地址通过环境变量 TPSHOP_BASE_URL 注入：
#   - 默认（docker-compose）：指向宿主机的 http://host.docker.internal:8080
#     （宿主机先 `python start_server.py` 起好被测系统即可）
#   - 也可以指向 docker-compose 里另外编排的 web 服务域名。
# 目的：让「跑接口测试」这件事与宿主机 Python 环境解耦，一条命令即可复跑。
# =====================================================================
FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    TZ=Asia/Shanghai

WORKDIR /app

# 1) 先只拷依赖清单并安装，利用 Docker 层缓存（改代码不用重装依赖）
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

# 2) 再拷工程代码；大目录（_app/_runtime/_libs/reports/logs 等）由 .dockerignore 排除
COPY . .

# 3) 生成运行时配置：config.yaml 不入库，这里从示例生成；真实账号/口令由环境变量注入
#    （config/settings.py 会优先读 TPSHOP_* 环境变量，见 README）
RUN cp -f config/config.example.yaml config/config.yaml

# 4) 默认入口：跑全量接口用例，产出 JUnit（Allure 结果由 pytest.ini --alluredir 自动产出）
#    想跑子集可覆盖：docker run --rm tpshop-api-tests:local -m smoke
ENTRYPOINT ["python", "run.py"]
CMD ["--no-report", "--junitxml=reports/junit.xml"]
