# 接口设计说明书 V1

## 1. 范围与约定

本文定义当前系统（4 类重点灾种端到端闭环 + 4 类基本灾种在线预测 + 15 子集四模式消融实验）的 HTTP 接口。接口契约以当前代码和运行中的 OpenAPI 文档为准；实现状态与运行验证状态分开记录，未运行验证的行为不表述为实测通过。

- Base URL：除健康检查外，其余路径均以 `/api/v1` 为前缀；健康检查为 `/health`、`/health/db`、`/health/redis`。
- 数据格式：`application/json`；业务时间按 UTC 存储，前端按北京时间展示。
- 认证：服务端 Session。登录成功后返回 `HttpOnly`、`SameSite` Cookie 与可读的 `ww_csrf` Cookie；浏览器不读取或保存密码。
- 授权：服务端按角色检查，前端隐藏按钮不作为权限控制。
- 分页：用户管理与审计接口支持 `page`（从 1 开始）、`page_size`（默认 20，最大 100），用户接口返回 `items`、`total`、`page`、`page_size`；审计接口返回当前页数组（当前未做总数统计）。
- 错误格式：

```json
{
  "error": {
    "code": "FORBIDDEN",
    "message": "当前角色无权执行该操作",
    "request_id": "optional-request-id"
  }
}
```

- 通用错误码：`400 INVALID_PARAMETER`、`401 UNAUTHENTICATED`、`403 FORBIDDEN`、`404 NOT_FOUND`、`409 INVALID_STATE`、`409 SUBSCRIPTION_EXISTS`、`409 HAZARD_MISMATCH`、`409 HAZARD_NOT_KEY`、`413 TRIAL_TOO_LARGE`、`422 VALIDATION_ERROR`、`422 TRIAL_INVALID_JSON`、`429 LOGIN_RATE_LIMITED`、`500 INTERNAL_ERROR`、`503 DEPENDENCY_UNAVAILABLE`。
- 所有业务接口（含未匹配路由的 404、请求体校验失败的 422，以及**未捕获异常**的 500）由 `backend/app/main.py` 全局异常处理统一输出上述结构；`request_id` 与响应头 `X-Request-ID` 一致。422 不返回字段级明细，只返回 `VALIDATION_ERROR`；500 只返回 `INTERNAL_ERROR`，异常栈写到服务端日志，不返回给客户端。`/health/db`、`/health/redis` 失败时同样走该结构（`503 DEPENDENCY_UNAVAILABLE`）。
- 所有状态变更接口校验 CSRF Token（开发环境可关闭，生产式演示必须开启）。

## 2. 认证

| 方法 | 路径 | 权限 | 说明 |
| --- | --- | --- | --- |
| POST | `/auth/login` | 公开 | 用户名/密码登录，设置 Session Cookie |
| POST | `/auth/logout` | 已登录 | 删除服务端 Session 并清除 Cookie |
| GET | `/auth/me` | 已登录 | 返回当前用户、角色和会话状态 |

登录请求：

```json
{"username": "analyst_demo", "password": "由本地配置提供"}
```

登录成功：

```json
{"user": {"id": "public-id", "username": "analyst_demo", "roles": ["ANALYST"]}}
```

登录失败统一返回 `401 INVALID_CREDENTIALS`，不区分用户名不存在、密码错误或账号已锁定（锁定期间即使密码正确也返回该码，不泄露锁定状态）。仅当密码正确时才区分账号状态：停用返回 `401 ACCOUNT_DISABLED`。同一来源 IP 连续失败达到阈值（`IP_LOGIN_ATTEMPTS`，默认 20 次 / 60 秒）后返回 `429 LOGIN_RATE_LIMITED`；单账号连续失败达到 `MAX_LOGIN_ATTEMPTS`（默认 5 次）则临时锁定 `LOCKOUT_SECONDS`（默认 300 秒）。Session 同时受空闲 TTL（`SESSION_TTL_SECONDS`）与绝对 TTL（`SESSION_ABSOLUTE_TTL_SECONDS`）约束，超过绝对时长即使持续活跃也需重新登录。

## 2.1 用户管理（FR-02）

以下接口挂载在 `/api/v1` 下，仅 `ADMIN` 可调用；服务端再次检查当前账号启用状态和实时角色，前端隐藏按钮不构成授权。写操作必须带 `X-CSRF-Token`，其值与登录响应 `csrf_token`/非 HttpOnly `ww_csrf` Cookie 一致；缺失或不匹配返回 `403 CSRF`。没有会话 Cookie 或 Redis 会话已过期时返回 `401 UNAUTHENTICATED`，不要当作 CSRF 错误处理。

| 方法 | 路径 | 输入边界与说明 |
| --- | --- | --- |
| GET | `/users?page=1&page_size=20` | `page >= 1`，`1 <= page_size <= 100`；返回分页用户、启用状态和按代码排序的角色 |
| POST | `/users` | `username`：3–64 位，仅 ASCII 字母、数字、`_`、`.`、`-`；`display_name`：去首尾空白后 1–100 字符；`password`：8–128 字符且不能全为空白；`roles`：1–4 个不重复的 `ADMIN/ANALYST/REVIEWER/VIEWER`；重名返回 `409 USERNAME_EXISTS` |
| PATCH | `/users/{user_id}/status` | `is_active` 必须为严格布尔值；不能停用当前登录账号；停用活动中的最后一个管理员返回 `409 LAST_ADMIN_REQUIRED` |
| PUT | `/users/{user_id}/roles` | `roles` 至少一个、最多四个且去重；不能移除当前登录账号的 `ADMIN`；不能移除活动中的最后一个管理员 |
| POST | `/users/{user_id}/reset-password` | `password`：8–128 字符且不能全为空白；重置密码不注销已有 Session |

用户响应仅包含 `id`、`username`、`display_name`、`is_active`、`roles`，不包含密码或密码哈希。创建返回 `201`，启停/角色更新返回 `200`，密码重置返回空响应 `204`。角色输入去重并按代码排序。

用户不存在返回 `404 NOT_FOUND`，非管理员返回 `403 FORBIDDEN`。创建或更新角色时，若请求的任一角色在 `roles` 参考表中缺失（seed 不完整），返回 `503 DEPENDENCY_UNAVAILABLE` 并整体回滚，不会创建缺少角色的账号，也不会只授予部分角色。停用只改变 `User.is_active`：已有 Session 不被删除，但下次鉴权被拒绝；重新启用后，仍未过期的原 Session 可继续使用。Session 存储在 Redis，TTL 到期后需重新登录；API 重启不会主动删除 Redis 中仍未过期的 Session（是否能恢复取决于 Redis 持久性/可用性）。

## 3. 城市与历史回放

| 方法 | 路径 | 权限 | 说明 |
| --- | --- | --- | --- |
| GET | `/cities` | 已登录 | 返回九城代码与名称 |
| GET | `/replay` | 已登录 | 按城市、日期、阈值查询回放 |

`GET /replay?city_code=WUHAN&date=2026-06-18&threshold_code=HEAVY` 响应示例：

```json
{
  "replay_id": "public-id",
  "city": {"code": "WUHAN", "name": "武汉"},
  "valid_date": "2026-06-18",
  "threshold": {"code": "HEAVY", "threshold_mm": 25, "level": "YELLOW"},
  "models": [
    {"model": "ECMWF", "precipitation_mm": 28.4},
    {"model": "GFS", "precipitation_mm": 26.1},
    {"model": "ICON", "precipitation_mm": 30.2},
    {"model": "GEM", "precipitation_mm": 27.8}
  ],
  "fused_mm": 28.125,
  "baseline_mm": 28.4,
  "proxy_label_mm": 31.0,
  "risk_level": "YELLOW",
  "data_status": "COMPLETE",
  "source": {"dataset_version": "2026-09-30", "cached_at": "2026-10-01T00:00:00Z"}
}
```

缺少必需模式时返回 `data_status: "PARTIAL"`，不得伪造完整融合值或正式预警。

> `replay_id` 由每次计算生成，不持久化，因此不提供按 id 再查的接口；需要复现时以「城市 + 日期 + 阈值」为输入重新计算。

## 4. 实验指标

| 方法 | 路径 | 权限 | 说明 |
| --- | --- | --- | --- |
| GET | `/metrics/experiments` | VIEWER 及以上 | 列出冻结的实验版本 |
| GET | `/metrics/experiments/{version}` | VIEWER 及以上 | 返回基线/融合指标、样本量和限制说明 |
| GET | `/metrics/ablation` | VIEWER 及以上 | 返回 2024 训练/2025 验证/2026 测试划分下 4 单模式 + 5 融合策略与 15 子集消融对比及负结果记录 |

响应必须包含：测试年份、样本量、正类数、阈值、标签来源（ERA5 代理标签）、基线/融合的精确率、召回率、误报率、F1、AUC、PR-AUC、自举区间。主结果固定为 10mm/24h 九城合并 F1 `0.7462 → 0.7900`。

## 5. 预警流转

| 方法 | 路径 | 权限 | 说明 |
| --- | --- | --- | --- |
| POST | `/warnings` | ANALYST/ADMIN | 基于暴雨回放结果或重点灾种研判评估单（`hazard_assessment_id`）创建草稿 |
| GET | `/warnings` | 已登录 | 列表；支持 `?status=` 与 `?hazard_type=` 筛选；普通用户只返回已发布内容 |
| GET | `/warnings/{public_id}` | 已登录 | 详情（含融合追溯或重点灾种评估快照）与可执行动作 |
| PATCH | `/warnings/{public_id}` | ANALYST/ADMIN（本人草稿） | 修改未提交草稿 |
| POST | `/warnings/{public_id}/submit` | ANALYST/ADMIN（本人） | 提交审核，状态 `PENDING_REVIEW` |
| POST | `/warnings/{public_id}/review` | REVIEWER/ADMIN | 批准/驳回，必须填写意见；不能审批自己创建的预警 |
| POST | `/warnings/{public_id}/publish` | REVIEWER/ADMIN | 只有 `APPROVED` 可发布 |
| POST | `/warnings/{public_id}/withdraw` | REVIEWER/ADMIN | `PUBLISHED` 可撤回 |
| POST | `/warnings/{public_id}/feedback` | ANALYST/ADMIN | 追加响应/反馈，不修改已发布内容 |
| GET | `/warnings/{public_id}/feedback` | 已登录 | 查询反馈与响应记录 |

`status` 允许值：`DRAFT`、`PENDING_REVIEW`、`APPROVED`、`PUBLISHED`、`WITHDRAWN`、`REJECTED`；非法值返回 `400 INVALID_PARAMETER`。

状态转换固定为：

```text
DRAFT -> PENDING_REVIEW -> APPROVED -> PUBLISHED -> WITHDRAWN
                        -> REJECTED -> PENDING_REVIEW（重新提交）
```

非法状态跳转返回 `409 INVALID_STATE`；越权返回 `403 FORBIDDEN`；自审返回 `403 SELF_REVIEW_FORBIDDEN`。

草稿请求示例：

```json
{
  "city_code": "WUHAN",
  "valid_date": "2026-06-18",
  "threshold_code": "HEAVY",
  "title": "武汉 24 小时强降水风险提示",
  "area_text": "武汉市",
  "impact_text": "低洼路段可能积水",
  "reasoning_text": "四模式融合 28.1mm，达到 25mm/24h 教学阈值"
}
```

创建时：`RAINSTORM` 未提供 `hazard_assessment_id` 时，后端会重新执行同一回放计算并落库，`PARTIAL` 数据返回 `409 PARTIAL_DATA`，COMPLETE 但融合值未达到所选阈值返回 `409 THRESHOLD_NOT_REACHED`；若提供 `hazard_assessment_id`（用于 `TYPHOON`/`SNOWSTORM`/`THUNDERSTORM` 等重点灾种），后端校验该评估单归属重点灾种且与 `hazard_type` 一致（否则返回 `409 HAZARD_NOT_KEY` / `409 HAZARD_MISMATCH`）及风险等级非空后落库。

`WarningOut` 在保留暴雨兼容字段（`fused_mm` 等）的同时包含多灾种展示字段（`hazard_type`、`hazard_assessment_id`、`city_name`、`indicator_name`、`indicator_unit`、`indicator_value`）。`GET /warnings/{public_id}` 返回 `WarningDetailOut`（`WarningOut` 子类，对外 API 只增不改），在融合追溯字段之外追加 `assessment`（重点灾种研判快照，含 `source_mode`、`payload_json` 与溯源说明）：

```json
{
  "...": "与列表字段一致（public_id/status/title/fused_mm/risk_level 等）",
  "baseline_mm": 32.7,
  "proxy_label_mm": 29.6,
  "dataset_version": "2026-09-30.2",
  "models": [
    {"model": "ECMWF", "precipitation_mm": 32.7},
    {"model": "GFS", "precipitation_mm": 30.7},
    {"model": "ICON", "precipitation_mm": 19.6},
    {"model": "GEM", "precipitation_mm": 35.5}
  ]
}
```

`models` 为创建预警时写入 `fusion_inputs` 的四模式输入；早期未记录输入明细的预警 `models` 为空数组，其余追溯字段可能为 `null`。`baseline_mm` 为 ECMWF 基线，`proxy_label_mm` 为 ERA5 代理标签（仅评估用，不参与预警判定）。`POST /warnings` 与 `GET /warnings` 仍返回不含追溯字段的 `WarningOut`。

阈值口径固定为：`MODERATE=10mm/BLUE`、`HEAVY=25mm/YELLOW`、`STORM=50mm/ORANGE`，与 `backend/app/seed.py` 一致。

## 5.1 通知与订阅（FR-13 / FR-14）

所有端点只对当前登录用户生效（查看者同样可用），数据按会话用户收敛：列表只返回自己的记录，操作他人记录一律表现为 `404 NOT_FOUND`。

| 方法 | 路径 | 权限 | 说明 |
| --- | --- | --- | --- |
| GET | `/notifications?unread_only=&page=&page_size=` | 已登录 | 当前用户通知，按时间倒序；返回 `{items,total,page,page_size}`；`page >= 1`，`1 <= page_size <= 100` |
| GET | `/notifications/unread-count` | 已登录 | 返回 `{"count": n}`；前端只在挂载、切页、标签页回到前台时刷新，**不做定时轮询**（该接口会刷新会话空闲 TTL） |
| POST | `/notifications/{notification_id}/read` | 已登录（本人） | 标记已读，返回 `{"read": true}`；重复标记幂等 |
| POST | `/notifications/read-all` | 已登录 | 全部标为已读，返回 `{"updated": n}` |
| GET | `/subscriptions` | 已登录 | 当前用户订阅列表 |
| POST | `/subscriptions` | 已登录 | 新建订阅，返回 `SubscriptionOut`；重复返回 `409 SUBSCRIPTION_EXISTS` |
| DELETE | `/subscriptions/{subscription_id}` | 已登录（本人） | 取消订阅，返回 `204` 无响应体 |

订阅请求体：

```json
{ "hazard_type": "RAINSTORM", "city_code": "" }
```

`hazard_type` 取 `backend/app/hazards.py` 的八个灾种代码，或 `"*"` 表示全部；`city_code` 取 `backend/app/cities.py` 的九城代码，或 `""` 表示全部。越界取值返回 `422 VALIDATION_ERROR`（用于表达「全部」的哨兵值不是 NULL，原因见 `docs/database-design-v1.md` §3.17）。

通知请求体字段：`id`、`kind`、`title`、`body`、`resource_type`、`resource_id`、`read_at`、`created_at`。`kind` 当前为 `WARNING_PUBLISHED` / `WARNING_WITHDRAWN`；`resource_type='warning'` 时 `resource_id` 是预警的 `public_id`，前端据此跳转详情。已撤回的预警对「仅查看者」不可见（`GET /warnings/{public_id}` 对其返回 404），因此前端只对 `WARNING_PUBLISHED`、或对分析/审核/管理角色才渲染详情链接，避免给出必然打不开的入口。

发布/撤回在业务事务内投递通知。`scheduler` 服务按 `published_at`（发布事件）在最近 `NOTIFICATION_BACKFILL_HOURS` 小时窗口内补投，重复执行不产生重复记录；窗口内被撤回的预警会按「发布 → 撤回」两条顺序补齐，避免订阅者收到一条自己从没见过的撤回通知。

订阅变更写 `SUBSCRIPTION_CREATE` / `SUBSCRIPTION_DELETE` 审计（资源类型 `subscription`）；扫描补投写 `NOTIFICATION_BACKFILL`（`actor_role = SYSTEM`，无用户 ID，只在真的补投了内容时才写）。通知的已读状态属于个人阅读状态，不写审计。

## 5.2 响应任务（FR-15 / FR-16）

任务只对业务角色开放（`ANALYST` / `REVIEWER` / `ADMIN`），查看者访问整个路由返回 `403 FORBIDDEN`。

可见范围分两种。**看板列表**（不带 `warning`）：非管理员只看到指派给自己的任务。**按预警查看**（带 `warning`，详情页用）：能打开该预警的业务角色都能读到它的任务，用于展示负责人、时限与升级情况；但接单与完成始终只允许负责人或 `ADMIN`，别人的任务在动作接口上表现为 `404 NOT_FOUND`。

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/response-tasks?status=&warning=` | 当前可见任务，按 `due_at` 升序；`status` 取 `PENDING/ACKED/COMPLETED`（非法值 `400 INVALID_PARAMETER`），`warning` 传预警 `public_id` 过滤（不存在 `404`；带该过滤时返回该预警的全部任务） |
| POST | `/response-tasks/{id}/ack` | 接单，`PENDING → ACKED` |
| POST | `/response-tasks/{id}/complete` | 完成，`ACKED → COMPLETED`；未接单或已完成返回 `409 INVALID_STATE` |

完成任务请求体：`{"note": "处置说明"}`，`note` 可选，去首尾空白后 ≤1000 字符。

任务响应字段：`id`、`warning_public_id`、`warning_title`、`assignee`、`status`、`due_at`、`acked_at`、`completed_at`、`escalated_at`、`escalation_level`、`note`、`overdue`、`created_at`。

`overdue` 由服务端按「未完成且 `due_at` 已过」计算，前端不重复判断。「已逾期」不是任务状态：任务状态仍为 `PENDING`/`ACKED`，逾期只体现在 `escalated_at` 与 `overdue` 上。

预警详情页通过 `GET /response-tasks?warning=<public_id>` 取任务，因此 `WarningDetailOut` 不需要扩展。

写操作审计：`RESPONSE_TASK_CREATE`、`RESPONSE_TASK_ACK`、`RESPONSE_TASK_COMPLETE`、`RESPONSE_TASK_CLOSE`（预警撤回时系统自动关闭未完成任务，`actor_role = SYSTEM`）（资源类型 `response_task`），扫描升级写 `RESPONSE_TASK_ESCALATE`（`actor_role = SYSTEM`，只在真的升级了任务时写）。

## 6. 监测、多灾种工作台、审计与健康检查

| 方法 | 路径 | 权限 | 说明 |
| --- | --- | --- | --- |
| GET | `/monitor/status` | 已登录 | 数据源、数据集、记录量、覆盖完整性（历史快照） |
| GET | `/hazards` | 已登录 | 八类灾种目录（4 个 `KEY` + 4 个 `BASIC`）、阈值定义与能力汇总 |
| GET | `/hazards/{code}/cases` | 已登录 | 重点灾种（`RAINSTORM`/`TYPHOON`/`SNOWSTORM`/`THUNDERSTORM`）可溯源历史案例 |
| POST | `/hazards/{code}/trial?threshold_code=` | ANALYST/ADMIN | 重点灾种外部 JSON（≤256 KiB）只读试算；返回逐行判定并加 `Cache-Control: no-store`，写 `HAZARD_TRIAL` 审计 |
| POST | `/hazards/{code}/assessments` | ANALYST/ADMIN | 将重点灾种历史案例或达标试算行保存为持久化研判评估单，写 `HAZARD_ASSESSMENT_CREATE` 审计 |
| GET | `/hazards/assessments/{assessment_id}` | ANALYST/REVIEWER/ADMIN | 查询重点灾种评估单明细（`VIEWER` 返回 `403 FORBIDDEN`） |
| GET | `/hazards/{code}/presets` | 已登录 | 获取基本预测灾种（`DROUGHT`/`HEATWAVE`/`COLD_WAVE`/`HAIL_WIND`）输入字段元数据与 `NORMAL`/`BOUNDARY`/`HIGH_RISK` 情景预设 |
| POST | `/hazards/{code}/predict` | ANALYST/ADMIN | 基本预测灾种在线参数预测（strict JSON/Decimal HALF_UP，不写入正式预警表，`Cache-Control: no-store`），写 `HAZARD_PREDICT` 审计 |
| GET | `/audit-logs?page=&page_size=` | ADMIN | 按时间倒序分页；只读，不提供删除/修改 |
| GET | `/health` | 公开 | 进程存活 |
| GET | `/health/db` | 公开 | 数据库连通性；不可用时返回 503，不泄露 DSN |
| GET | `/health/redis` | 公开 | Redis 连通性；不可用时返回 503 |

审计记录覆盖登录成功/失败、登出、用户/角色变更、数据导入、融合运行、试算与多灾种研判/预测（`REPLAY_TRIAL`、`HAZARD_TRIAL`、`HAZARD_ASSESSMENT_CREATE`、`HAZARD_PREDICT`）、草稿创建/修改、提交、审批、发布、撤回、反馈、通知订阅/任务流转与权限拒绝。用户管理成功操作使用 `USER_CREATE`、`USER_STATUS_CHANGE`、`USER_ROLES_CHANGE`、`USER_PASSWORD_RESET`；资源类型包括 `user`、`warning`、`hazard`、`hazard_assessment`、`replay`、`subscription`、`response_task` 等，并记录操作者、原因、请求 ID 和客户端 IP。

## 7. 前端页面映射

| 页面 | 使用接口 |
| --- | --- |
| 登录页 | `/auth/login`、`/auth/me` |
| 总览页 | `/cities`、`/warnings`、`/metrics/experiments` |
| 数据监测页 | `/monitor/status` |
| 历史回放页 | `/cities`、`/replay`、`/replay/trial` |
| 指标对比页 | `/metrics/experiments`、`/metrics/experiments/{version}`、`/metrics/ablation` |
| 预警管理页 | `GET /warnings?status=&hazard_type=`、`POST /warnings`、`/submit`、`GET /hazards/assessments/{id}` |
| 预警详情页 | `GET /warnings/{public_id}`、`/feedback`、`/submit`、`/review`、`/publish`、`/withdraw`、`/response-tasks?warning=` |
| 审核工作台 | `GET /warnings?status=PENDING_REVIEW`、`?status=APPROVED`、`/review`、`/publish` |
| 多灾种工作台（`/hazards`） | `GET /hazards`、`GET /hazards/{code}/cases`、`POST /hazards/{code}/trial`、`POST /hazards/{code}/assessments`、`GET /hazards/{code}/presets`、`POST /hazards/{code}/predict` |
| 通知中心 | `/notifications` 路由；`GET /notifications`、`/notifications/unread-count`、`/notifications/{id}/read`、`/notifications/read-all`、`GET/POST /subscriptions`、`DELETE /subscriptions/{id}`；顶栏铃铛在挂载、切页、标签页回到前台时刷新未读数（不轮询） |
| 任务看板 | `/tasks` 路由（ANALYST/REVIEWER/ADMIN）；`GET /response-tasks`、`/response-tasks/{id}/ack`、`/response-tasks/{id}/complete` |
| 审计页 | `/audit-logs` |
| 用户管理页（ADMIN） | `/users` 路由；`GET/POST /users`、`PUT /users/{user_id}/roles`、`PATCH /users/{user_id}/status`、`POST /users/{user_id}/reset-password` |

上述预警路径中的 `{public_id}` 为不可猜测的公开标识，不接受数据库自增主键。浏览器通过同源反向代理或受控 API 地址访问；Cookie 请求仅允许可信来源。

## 8. 实现状态

8 类灾种接口、多算法消融汇总接口、用户管理、Pydantic 输入边界、服务端 RBAC、CSRF 中间件与前端全路由均已实现并在 Ubuntu VM Docker Compose 环境下完成集成实测与浏览器验收；详细证据见 `docs/test-report-v1.md`。
<a id="trial"></a>

## 外部城市试算（C，无迁移）

`POST /api/v1/replay/trial?threshold_code=HEAVY`。需要 ANALYST 或 ADMIN 的会话及 `X-CSRF-Token`；`threshold_code` 在查询串（MODERATE / HEAVY / STORM），请求体**直接为文件内容**，不包 `dataset`、不用 multipart。`Content-Type: application/json`。

```json
{"schema_version":1,"lead_hours":24,"rows":[{"city":"南京","valid_date":"2026-10-03","models":{"ecmwf_ifs025":2.1,"gfs_global":5.2,"icon_global":3.3,"gem_global":13.0},"reference_mm":5.4,"reference_type":"ERA5_PROXY"}]}
```

- UTF-8，≤256 KiB，1–200 条；城市名不受内置九城限制，UTC 日期必须为 `YYYY-MM-DD`；同城市同日期不重复，未知列整批拒绝。四路必须齐全，数值 0–2000 mm、最多三位小数，不接受数字字符串。可省略两列参考值，或同时给出数值和 `ERA5_PROXY` / `STATION_OBS`。
- 200 返回 `threshold_mm` 和原顺序的 `rows`：城市/日期、四路 `models`、ECMWF `baseline_mm`、`fused_mm` 及两者的 `*_hit`、可空的 `reference_mm/reference_type/reference_hit`。等权均值用 Decimal 半入到三位小数后按 `>=` 判定；参考值不参与计算。响应禁止缓存。
- 未登录 401；角色或 CSRF 不合规 403；阈值不存在 404；字节数超限 413；格式或行不合法 422（`error.message` 给出行和字段）。试算不写预报、观测、数据集、预警或实验结果；成功只记录 `REPLAY_TRIAL` 元数据审计。
