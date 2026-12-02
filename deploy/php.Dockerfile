# syntax=docker/dockerfile:1
# =====================================================================
# TPSHOP 被测系统 —— PHP 7.4 运行镜像（供 docker-compose 作「被测系统」服务）
# ---------------------------------------------------------------------
# 构建上下文：./_app/www（ThinkPHP5 源码根目录，router.php 即入口重写脚本）
# 运行方式：php 内置服务器 + router.php（等价 Apache .htaccess rewrite）
# 数据库连接在构建期被改写为「读环境变量」，运行期由 compose 注入：
#   DB_HOST / DB_USER / DB_PASS / DB_NAME（缺省 hostname=mysql、user=root、db=tpshop5.0）
# 因此镜像内不含任何明文口令，换机时只改 compose/.env 即可。
# =====================================================================
FROM php:7.4-cli

# ThinkPHP5 访问 MySQL 所需的扩展（pdo_mysql 为核心；mysqli/mbstring/bcmath 兜底）
# mbstring 依赖 oniguruma，需先装 libonig-dev
RUN apt-get update \
 && apt-get install -y --no-install-recommends libonig-dev \
 && rm -rf /var/lib/apt/lists/* \
 && docker-php-ext-install pdo_mysql mysqli mbstring bcmath

WORKDIR /var/www/html

# 拷入 TPSHOP 源码（含 router.php、index.php、application/、thinkphp/ 等）
COPY . /var/www/html

# 把 application/database.php 的硬编码连接改为「环境变量优先」，避免明文口令入镜像。
# 用正则匹配整行值，不写入任何具体口令字面量。
RUN sed -i -E "s/'hostname'([[:space:]]*)=>[[:space:]]*'[^']*'/'hostname'\1=> (getenv('DB_HOST') ?: 'mysql')/" application/database.php \
 && sed -i -E "s/'username'([[:space:]]*)=>[[:space:]]*'[^']*'/'username'\1=> (getenv('DB_USER') ?: 'root')/" application/database.php \
 && sed -i -E "s/'password'([[:space:]]*)=>[[:space:]]*'[^']*'/'password'\1=> (getenv('DB_PASS') ?: '')/" application/database.php \
 && sed -i -E "s/'database'([[:space:]]*)=>[[:space:]]*'[^']*'/'database'\1=> (getenv('DB_NAME') ?: 'tpshop5.0')/" application/database.php \
 && grep -nE "'(hostname|username|password|database)'" application/database.php

EXPOSE 80

# php 内置服务器（单进程串行；接口测试为串行执行，符合该约束）
CMD ["php", "-S", "0.0.0.0:80", "router.php"]
