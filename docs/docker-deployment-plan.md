# Ubuntu Docker Compose 部署与运维指南

本文档说明「气象灾害预测与预警系统」在 Ubuntu 26.04 LTS 虚拟机环境下的容器化部署拓扑、配置安全边界、启动命令、备份恢复规范以及交付压缩包检查要求。

---

## 1. 目标环境与镜像栈

- **宿主机**：Ubuntu 26.04 LTS（x86_64），推荐通过 SSH 管理，项目目录为 `~/Projects/ComprehensiveInformationSecurityTraining`。
- **容器运行时**：Docker CE（实测 29.7.2）与 Docker Compose 插件（实测 v5.5.0），统一使用 `docker compose` 命令。
- **后端基础环境**：根目录 [Dockerfile](../Dockerfile) 基于 `ubuntu:26.04` 安装 Python 3.14.4 与锁定依赖，非 root 用户运行 FastAPI/Uvicorn 服务。
- **前端运行环境**：[frontend/Dockerfile](../frontend/Dockerfile) 构建 Vue 3 + Vite 生产静态资源，由轻量 Nginx 容器托管并反向代理 `/api`。
- **数据库与缓存**：官方 `mysql:8.4.11`（InnoDB、utf8mb4、UTC）与 `redis:8.10.2`；通过独立一次性 `migrate`（Alembic 迁移）和 `seed`（幂等初始化）容器完成库表和演示数据准备。

---

## 2. 服务拓扑与仓库编排文件

根目录与部署相关文件均已就绪：

- [compose.yaml](../compose.yaml)：主服务编排（网络、健康检查、命名卷、环境变量注入与端口绑定）。
- [compose.defense.yaml](../compose.defense.yaml)：离线答辩隔离覆盖配置，将 `default` 设为 `internal: true` 切断后端/调度器/存储外网路由，仅 `frontend` 挂载 `entrance` 网络并监听 `127.0.0.1:18080`。
- [Dockerfile](../Dockerfile) 与 [frontend/Dockerfile](../frontend/Dockerfile)：后端、调度器与前端镜像构建定义。
- [.dockerignore](../.dockerignore) 与 [.env.example](../.env.example)：排除敏感文件与构建缓存；提供环境变量模板。

`compose.yaml` 包含以下 7 个服务：

| 服务 | 生命周期 | 职责 | 依赖条件 |
| --- | --- | --- | --- |
| `mysql` | 常驻 | MySQL 8.4 业务数据持久化（挂载命名卷 `mysql_data`） | 初始化密码齐全且健康检查通过 |
| `redis` | 常驻 | 服务端 Session 存储与登录限流计数 | `redis-cli ping` 健康检查通过 |
| `migrate` | 一次性 | 执行 `alembic upgrade head` 迁移数据库结构 | `mysql` healthy |
| `seed` | 一次性 | 幂等创建角色、数据源、教学阈值、演示账号与离线回放样本 | `migrate` 退出码 `0` |
| `api` | 常驻 | FastAPI HTTP API（只读挂载 `./data/results:/app/data/results:ro`） | `mysql` healthy、`redis` healthy、`seed` 完成 |
| `scheduler` | 常驻 | 复用 API 镜像执行定时扫描：站内通知补投、响应任务超时标记与升级 | `mysql` healthy、`migrate` 完成 |
| `frontend` | 常驻 | Nginx 提供前端静态页面并代理 `/api`、`/health*` 到 `api` | `api` healthy |

---

## 3. Docker CE 安装与常用运维命令

### 3.1 宿主机准备（首次安装参考）

若新虚拟机尚未安装 Docker CE，建议使用官方软件源或阿里云 Docker CE 镜像源安装 `docker-ce`、`docker-ce-cli`、`containerd.io`、`docker-buildx-plugin`、`docker-compose-plugin`，启用 `docker` 服务后按需将日常运维账号 `<user>` 加入 `docker` 组（注意：`docker` 组权限等价于主机 root，仅限本地演示/开发环境使用，生产环境慎用）。

### 3.2 一键启动、检查与停止

```bash
cd ~/Projects/ComprehensiveInformationSecurityTraining
cp .env.example .env
# 编辑 .env，替换 MYSQL_ROOT_PASSWORD、MYSQL_APP_PASSWORD、APP_SECRET_KEY 及 DEMO_*_PASSWORD
# 生成随机密钥示例：openssl rand -hex 32

docker compose config --quiet
docker compose up --build -d
docker compose ps
```

检查服务状态与健康端点：

```bash
docker compose logs --tail=100 api scheduler frontend migrate seed
curl -fsS http://127.0.0.1:8080/health
curl -fsS http://127.0.0.1:8080/health/db
curl -fsS http://127.0.0.1:8080/health/redis
```

日常停止服务：

```bash
docker compose down
```

> **注意**：严禁在日常停止或更新时使用 `docker compose down -v`，该命令会永久删除 `mysql_data` 数据卷。

### 3.3 离线答辩隔离模式

如需启用无外网内部网络与独立演示实例（端口 `127.0.0.1:18080`）：

```bash
docker compose -p raintrial-demo -f compose.yaml -f compose.defense.yaml up --build -d
```

---

## 4. 网络、配置与凭据安全边界

- **服务间寻址**：Compose 默认内部网络使用服务名解析，容器内后端连接 `mysql:3306` 与 `redis:6379`。
- **端口最小化暴露**：`mysql`、`redis`、`api`、`scheduler` 均不向宿主机映射端口；仅 `frontend` 默认绑定 `127.0.0.1:8080`（隔离模式绑定 `127.0.0.1:18080`）。若从宿主机访问虚拟机，请使用 SSH 端口转发（例如 `ssh -L 18080:127.0.0.1:8080 <user>@<vm-ip>`）。
- **凭据隔离**：真实密码与密钥仅写入部署机本地 `.env`（已被 `.gitignore` 与 `.dockerignore` 忽略），不进入 Git 仓库、镜像层、日志或文档；`APP_SECRET_KEY` 禁止在生产环境保留示例默认值。
- **库账号说明**：当前 `api`、`migrate`、`seed` 共用 `.env` 指定的 `weather_app` 库级账号，不向业务容器传递 MySQL `root` 凭据；若需进一步加固，可将迁移账号（DDL）与运行账号（DML）分离，并回收审计表 `UPDATE/DELETE` 权限。

---

## 5. 数据持久化、备份恢复与日志规范

- **持久化边界**：MySQL 数据持久化在命名卷 `mysql_data`；Redis 仅存放可过期的 Session 与限流/并发计数，丢失后用户需重新登录，不影响 MySQL 权威业务数据。
- **逻辑备份与恢复**：建议定期使用 `mysqldump` 将 `weather_warning` 逻辑备份到虚拟机受限目录（避免在命令行明文暴露密码，使用 `--single-transaction`）；恢复验证应在独立空库进行，避免直接覆盖演示库。
- **研究数据挂载**：冻结实验指标 `data/results/` 以只读方式挂载到 `api` 容器（`:ro`）；原始大体积科研缓存 `data/cache/` 不打入业务镜像。
- **日志合规**：容器日志严禁输出数据库 DSN、用户密码、Session ID、CSRF Token 或敏感请求体。

---

## 6. 交付与打包检查清单

向其他环境交付源码压缩包时，应确保接收方在装有 Docker 的 Ubuntu 环境按 [README.md](../README.md) 与 [用户操作说明](user-guide-v1.md) 即可构建启动，无需手工配置 Python 或本地 MySQL：

1. 运行 `docker compose config --quiet` 与 `docker compose up --build -d`，确认 `migrate`、`seed` 退出码为 `0`，5 个常驻服务运行且三项 `/health*` 检查返回 `200`。
2. 确认压缩包与 Git 历史中**不包含**：`.env`、真实密码、`.venv/`、`node_modules/`、`frontend/dist/`、`data/cache/` 大量原始缓存、容器卷数据及本机 SSH 密钥。
3. 确认演示流程按 [用户操作与答辩演示说明](user-guide-v1.md) 可完整复现。
