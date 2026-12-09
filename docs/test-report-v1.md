# 测试报告 V1

## 1. 状态与范围

- **文档状态**：M4 终期全量部署与验收完成（Ubuntu 26.04 LTS VM Docker Compose 环境）。
- **测试范围**：
  - 暴雨端到端核心实验（四模式数据导入与监测、历史回放、南京 7 日外部试算、9 城 15 子集多模式消融对比与显著性检验）；
  - 4 类重点灾种（暴雨、台风、雪灾、雷电）历史案例研判、外部 JSON 试算与正式预警审批/发布/撤回/通知/响应任务/审计闭环；
  - 4 类基本预测灾种（干旱、高温、低温、风雹）情景预设、严格参数校验与在线教学等级预测；
  - 安全边界控制、容器编排、离线 `compose.defense.yaml` 隔离模式、前端回归测试与浏览器 UI 实测。
- **范围边界**：仅暴雨（`RAINSTORM`）完成 9 城 2024–2026 多模式量化对比与消融实验；台风、雪灾、雷电复用真实历史极端个例与外部 JSON 试算转入预警闭环；干旱、高温、低温、风雹提供教学级参数预测而不直接写入正式预警表。所有 ERA5 指标为再分析代理标签，风险等级不代表官方预警信号。

---

## 2. 测试环境记录

| 项目 | 实测值 | 采集命令 / 来源 |
| --- | --- | --- |
| 操作系统 | Ubuntu 26.04 LTS x86_64 | `/etc/os-release` |
| Docker Engine | 29.7.2 | `docker version` |
| Docker Compose | 插件 v5.5.0 | `docker compose version` |
| Python | 3.14.4 | 容器内 `python3 --version` |
| MySQL | 8.4.11（`utf8mb4`） | `SELECT VERSION(), @@character_set_server` |
| Redis | 8.10.2 | `redis-cli INFO server` |
| 数据库迁移版本 | `0007_multi_hazard_support`（head） | `alembic current` |
| 冻结指标与消融快照 | `data/results/pooled.json`、`data/results/ablation_summary.json` | `GET /api/v1/metrics/experiments/10mm`、`/metrics/ablation` |
| 离线回放与重点灾种样本 | `data/sample/replay_sample.json`、`data/sample/hazards_key_cases.json` | `seed` 初始化导入、`/api/v1/hazards/{code}/cases` |

常驻服务共 5 个（`mysql`、`redis`、`api`、`scheduler`、`frontend`），一次性初始化服务 2 个（`migrate`、`seed`）；仅 `frontend` 绑定宿主机回环 `127.0.0.1:8080`。

---

## 3. 功能验收（AT-01~AT-06）

| 编号 | 测试项 | 实际结果 | 核验证据 |
| --- | --- | --- | --- |
| AT-01-1 | 四模式数据导入与监测 | **通过**：`seed` 幂等导入 59 条预报、15 条 ERA5 代理标签；数据监测页展示最近对齐版本、缺失告警与模型齐全度 | `docker compose run --rm seed`、`/api/v1/monitor/status` |
| AT-01-2 | 内置历史回放 | **通过**：长沙 `2024-03-27` 四模式 `32.7 / 30.7 / 19.6 / 35.5`，融合 `29.625 mm`，ERA5 参考 `29.6 mm` | `/api/v1/replay` |
| AT-01-3 | 缺测样本保护 | **通过**：长沙 `2024-02-06` 缺 GEM 时返回 `PARTIAL`，`fused_mm=null`、`risk_level=null` | `/api/v1/replay`、`tests/test_integration.py` |
| AT-01-4 | 外部城市降水试算 | **通过**：南京 7 日样例成功计算（`2026-10-03` 四路 `2.1/5.2/3.3/13.0`，融合 `5.9 mm`，ERA5 `5.4 mm`）；缺列/坏文件精确定位行号与字段且不残留旧结果；空对齐后 `null` 校验与三位小数容差正确 | `POST /api/v1/replay/trial`、`tests/test_replay_trial.py` |
| AT-02-1 | 冻结指标与 15 子集消融对比 | **通过**：`n=2403`，10 mm 正类 406，基线 ECMWF vs 融合 F1 `0.7462 → 0.7900`（`+4.38` 点），误报率 `6.51% → 5.21%`，AUC `0.9586 → 0.9720`；15 子集汇总与 3 条负结果通过 `/metrics/ablation` 完整呈现 | `/api/v1/metrics/experiments/10mm`、`/api/v1/metrics/ablation`、`data/results/ablation_summary.json` |
| AT-02-2 | 4 重点灾种与 4 基本灾种工作台 | **通过**：台风/雪灾/雷电可溯源案例研判、外部 JSON 试算、评估入库及台风预警实测发布闭环（海口 `29.73 m/s`）；干旱/高温/低温/风雹预设加载、参数越界拦截（422）与高风险在线预测（重庆 `41.2°C -> RED`）正常 | `tests/test_hazards_integration.py`、`tests/test_units.py`、`/api/v1/hazards/*` |
| AT-03-1 | 预警生命周期与闭环 | **通过**：`DRAFT → PENDING_REVIEW → APPROVED → PUBLISHED → WITHDRAWN` 及驳回后修改重提；已发布/撤回后可追加反馈，不篡改历史记录 | `tests/test_state_machine.py` |
| AT-03-2 | 订阅、站内通知与任务 | **通过**：订阅按「灾种 × 城市」投递发布/撤回通知；`scheduler` 补投幂等（`dedupe_key`）；发布自动派发响应任务并支持接单、完成、逾期升级及撤回自动关单 | `tests/test_notifications.py`、`tests/test_scheduler.py`、`tests/test_tasks.py` |
| AT-03-3 | 管理员用户管理 | **通过**：创建账号、分页查询、角色修改、启停账号、重置密码及最后管理员保护/自我保护校验完整 | `tests/test_user_management.py` |
| AT-04-1 | 权限隔离与审计追溯 | **通过**：未认证返回 `401`，越权返回 `403`，禁止自审（`SELF_REVIEW_FORBIDDEN`）；业务操作与权限拒绝均同事务写入不可删改的审计日志 | `tests/test_rbac_matrix.py`、`/api/v1/audit-logs` |
| AT-05-1 | 断外网运行与可复现 | **通过**：回放、试算与指标完全使用本地导入数据与离线模板，Docker 内网无外部气象请求；重复回放结果一致 | `compose.defense.yaml`、`tests/test_fusion.py` |
| AT-06-1 | 交付与卫生规范 | **通过**：源码、文档、离线样本齐备；排除 `.env`、`.venv`、`node_modules/`、`data/cache/` 与数据卷 | 目录与文档核验 |

---

## 4. 安全测试（SEC-T01~SEC-T07）

| 编号 | 安全控制项 | 实测结果 | 验证方式 |
| --- | --- | --- | --- |
| SEC-T01 | 密码存储与登录防护 | **通过**：Argon2id 哈希；未知用户等耗时防枚举；错误统一返回，按 IP 限流（`429`）与账号失败锁定 | `tests/test_login.py`、`tests/test_units.py` |
| SEC-T02 | 服务端 Session 与 Cookie | **通过**：Redis 存储会话并支持滑动过期；Cookie 设置 `HttpOnly`、`SameSite=Lax`；登出/重登使旧会话失效 | `tests/test_login.py` |
| SEC-T03 | CSRF 防护 | **通过**：写操作强校验 `X-CSRF-Token` 与 `ww_csrf` Cookie 一致性，缺失或伪造返回 `403` | `tests/test_integration.py` |
| SEC-T04 | 权限边界与并发锁序 | **通过**：服务端强制 RBAC 校验与自审禁止；用户角色/登录变更按统一锁序处理，防范并发撤权残留与锁冲突 | `tests/test_rbac_matrix.py`、`tests/test_user_management.py` |
| SEC-T05 | 注入与错误泄露防护 | **通过**：SQLAlchemy 参数化查询；统一错误信封 `{"error": {"code", "message", "request_id"}}`，不返回异常堆栈或数据库口令 | `backend/app/main.py`、`backend/app/errors.py` |
| SEC-T06 | 审计完整性 | **通过**：业务接口不提供任何修改或删除审计日志入口；审计写入与业务事务原子提交/回滚 | `backend/app/services/audit.py`、`tests/test_user_management.py` |
| SEC-T07 | 凭据与端口隔离 | **通过**：敏感配置由 `.env` 注入不入库；MySQL 与 Redis 不暴露宿主机端口，仅 `frontend` 监听 `127.0.0.1:8080` | `compose.yaml`、`docker compose ps` |

---

## 5. 容器与部署测试（DEP-01~DEP-06）

| 编号 | 验证项 | 实测结果 | 说明 |
| --- | --- | --- | --- |
| DEP-01 | 编排校验与一键启动 | **通过**：`docker compose up --build -d` 正常启动；`migrate` 与 `seed` 均以退出码 `0` 完成并退出 | `compose.yaml` |
| DEP-02 | 服务健康检查 | **通过**：`/health` 返回 `{"status":"ok"}`、`/health/db` 返回 `{"status":"ok","database":"mysql"}`、`/health/redis` 返回 `{"status":"ok","redis":"up"}`，首页 `HTTP/1.1 200 OK` | HTTP 实测 |
| DEP-03 | 容器日志与错误排查 | **通过**：`api`、`scheduler`、`frontend` 运行日志干净，无未捕获异常或凭据打印 | `docker compose logs` |
| DEP-04 | 数据持久化 | **通过**：重启 `api`/`mysql` 后业务数据保留；不使用 `down -v` 时卷数据不丢失 | 容器生命周期设计 |
| DEP-05 | 缓存失效与故障可见 | **通过**：Redis 清空后旧会话立即 `401` 且 MySQL 业务数据无损；数据库不可用时 `/health/db` 返回 `503`，恢复后自动回到 `200` | `tests/manual_round2.sh` |
| DEP-06 | 离线答辩隔离模式 | **通过**：以独立项目 `raintrial-demo` 加载 `compose.defense.yaml` 启动，`raintrial-demo_default` 网络 `Internal=true`，`/health*` 均返回 `ok`；在完全隔离下 `/metrics/ablation`、`/hazards`、`/hazards/TYPHOON/cases`、`/hazards/HEATWAVE/predict`（`41.2 -> RED`）、`/replay`（`29.625 -> YELLOW`）均返回 `200 OK` | `compose.defense.yaml`、`docker network inspect` |

---

## 6. 自动化测试与前端验证

### 6.1 后端全量测试（Ubuntu VM `api` 容器）

在同步最新代码并重建启动容器后，加载 `.env` 环境变量于 `api` 容器内执行全量 pytest 套件：

```bash
set -a; . ./.env; set +a
docker compose exec -T -e RUN_INTEGRATION=1 \
  -e DEMO_ADMIN_PASSWORD -e DEMO_ANALYST_PASSWORD \
  -e DEMO_REVIEWER_PASSWORD -e DEMO_VIEWER_PASSWORD \
  api python -m pytest -q -p no:cacheprovider /app/tests
```

- **执行结果**：**`177 passed, 3 warnings in 47.97s`**（0 failed，0 skipped）。
- **本地单元测试补充**：在本地 `.venv` 执行全量无外部数据库测试 `pytest -q -p no:cacheprovider tests` 为 `75 passed, 102 skipped`（仅需在线 MySQL/Redis 的 `@pytest.mark.integration` 用例跳过）；单独执行 `tests/test_units.py tests/test_replay_trial.py` 为 **`65 passed, 1 skipped`**。
- **覆盖的 13 个测试模块**：

| 测试模块 | 覆盖重点 |
| --- | --- |
| `tests/test_units.py` | 密码哈希、公开 ID、冻结指标与消融校验、基本灾种边界与校验、时间/精度边界、监控状态对齐、通知补投、登录 IP 并发槽位与静态评估算法 |
| `tests/test_integration.py` | 健康检查、登录/CSRF Cookie、历史回放 `COMPLETE`/`PARTIAL` 与端到端容器联调 |
| `tests/test_login.py` | 统一错误响应、按 IP 限速、失败锁定、并发锁序、会话 TTL 滑动续期与重登撤销旧会话 |
| `tests/test_user_management.py` | 管理员创建、角色更新、启停、密码重置、并发撤权/防停用最后管理员及审计异常回滚 |
| `tests/test_ingest.py` | 数据源/数据集导入校验、`dataset_issues` 记录、`FAILED`/`PARTIAL` 状态及版本保护 |
| `tests/test_fusion.py` | 四模式等权融合计算、`fusion_inputs` 溯源与数据集版本对齐 |
| `tests/test_replay_trial.py` | 外部城市 JSON 试算、行级格式报错、小数/空值边界、256 KiB 体积限制与跨角色隔离 |
| `tests/test_hazards_integration.py` | 4 重点灾种案例/试算/评估入库转预警发布闭环、4 基本灾种预设与预测、`VIEWER` 只读权限隔离、审计与错误码映射 |
| `tests/test_rbac_matrix.py` | `ADMIN` / `ANALYST` / `REVIEWER` / `VIEWER` 全接口权限矩阵与八灾种目录一致性 |
| `tests/test_state_machine.py` | 预警草稿、提交、批准/驳回、重新提交、发布、反馈、撤回状态机及自审拦截 |
| `tests/test_notifications.py` | 订阅增删查重、发布/撤回通知投递、未读计数与按用户数据隔离 |
| `tests/test_scheduler.py` | 定时任务补投逻辑、幂等去重与 `SYSTEM` 审计记录 |
| `tests/test_tasks.py` | 发布自动派发响应任务、接单/完成状态流转、超时单次升级与撤回自动关单 |

### 6.2 前端回归与界面验证

- **回归检查**：在项目根目录执行 `node --test tests/test_frontend_review.mjs`，**21/21 项检查全部通过**（含 15 子集消融表格、8 灾种工作台与只读边界、多灾种筛选及动态单位详情回归）。
- **生产构建**：`cd frontend && npm run build` 成功转换 620 个模块，生成 Nginx 托管静态资源。
- **浏览器实测与截图冻结**：通过真实浏览器对 VM 在线实例执行 12 项核心界面检查并保存于 `docs/figures/ui/`（桌面 `1440×900` 亮色主图 + 暗色仪表盘 + `390×844` 移动端适配），全程 0 条 HTTP 5xx 错误、0 条 JS 控制台异常、移动端零横向溢出。

### 6.3 静态语法与错误码检查

- 对 `backend/` 下全部 **61 个 `.py` 文件**执行 AST 语法解析，全部通过；核对路由器抛出的全部业务错误码均已在 `backend/app/errors.py` 中注册。

---

## 7. 已知限制与未覆盖项

1. **量化实验覆盖范围**：仅暴雨（`RAINSTORM`）完成九城三年 2,403 样本的多模式融合及 15 子集消融实验；其余 3 个重点灾种使用历史极端个例与外部试算闭环，4 个基本灾种仅提供在线参数分级预测而不写入正式预警表。
2. **数据与标签口径**：九城指标使用 ERA5 再分析代理标签而非地面气象站实测；25 mm 阈值自举区间跨 0 且召回下降，属于探索性对照结果；外部试算文件结果不计入九城指标。
3. **运维与外发限制**：MySQL 逻辑备份与异库恢复演练尚未实测；发布与升级当前仅体现在系统状态与站内通知中，未对接短信、邮件或第三方应急平台；响应任务暂不支持人工二次改派。
4. **列表分页规模**：`GET /api/v1/warnings` 当前面向课程演示数据规模返回列表，如后续数据量大幅增长需补充分页参数。
