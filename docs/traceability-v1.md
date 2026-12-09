# 需求—实现—测试追溯矩阵 V1

> 用途：答辩时逐条说明「要求 → 落在哪个接口/文件 → 用什么证据证明」。
> 关联：`requirements-v1.md`、`architecture-v1.md`、`interface-design-v1.md`、`test-report-v1.md`。

## 1. 功能需求

| 编号 | 需求摘要 | 实现落点 | 测试/证据 | 状态 |
| --- | --- | --- | --- | --- |
| FR-01 | 登录、密码哈希、会话失效 | `routers/auth.py`、`deps.py`、`session.py`、`security.py` | `tests/test_login.py`：统一失败提示、按 IP 限速、锁定语义、登出失效；`test-report-v1.md` §6 | 已实现，已实测 |
| FR-02 | 管理员创建/停用/重置用户与角色 | `routers/users.py`、`schemas.py`、`models.py`（User/UserRole/is_active）、`frontend/src/views/Users.vue`、`frontend/src/router.js` | `tests/test_user_management.py`、`test-report-v1.md` §6（含并发撤权/停用、审计事务回滚、最后管理员保护、统一错误结构） | 已实现，已实测 |
| FR-03 | 数据源、数据集、元数据与导入校验 | `models.py`（DataSource/Dataset/DatasetIssue）、`services/ingest.py`、`seed.py`、`/monitor/status`、迁移 `0004` | `tests/test_ingest.py`：问题记入 `dataset_issues`、数据集标 `PARTIAL`、导入幂等 | 已实现，已实测 |
| FR-04 | 四模式等权融合、消融实验与可追溯 | `services/replay.py`、`services/warnings.py`、`services/metrics.py`、`schemas.WarningDetailOut`、`backend/fusion.py`、`pooled.py`、`ablation.py` | `tests/test_fusion.py`、`data/results/ablation_summary.json`、`docs/figures/*.png`、`GET /api/v1/metrics/ablation` | 已实现，已实测 |
| FR-05 | 10/25/50mm 阈值与教学风险等级 | `seed.py`（WarningThreshold）、`services/replay.py` | `/replay` 三阈值实测 | 已实现 |
| FR-06 | 历史回放与外部城市试算（城市/日期/阈值） | `routers/replay.py`、`services/replay.py`、`services/trial.py`、`views/Replay.vue` | `tests/test_integration.py`、`tests/test_replay_trial.py`、AT-01 | 已实现，已实测 |
| FR-07 | 草稿、修改、提交审核 | `POST/PATCH /warnings`、`/submit`、`views/Warnings.vue` | `test_state_machine.py` | 已实现 |
| FR-08 | 批准/驳回/发布/撤回 | `/review`、`/publish`、`/withdraw`、`views/Review.vue` | `test_state_machine.py`、`manual_round2.sh` | 已实现 |
| FR-09 | 响应与反馈（追加式） | `/feedback`、`WarningFeedback`、`views/WarningDetail.vue` | `test_state_machine.py`、AT-03 | 已实现 |
| FR-10 | 冻结指标与 15 子集消融对比展示 | `services/metrics.py`、`routers/metrics.py`、`backend/ablation.py`、`views/Metrics.vue` | `pooled.json`、`ablation_summary.json`、`tests/test_units.py`、`test_frontend_review.mjs` | 已实现，已实测 |
| FR-11 | 审计日志（追加、不可改删） | `services/audit.py`、`routers/audit.py`、`views/Audit.vue` | `tests/test_hazards_integration.py`、`test_user_management.py`、`docs/figures/ui/10_audit_rbac_admin_light.png` | 已实现，已实测 |
| FR-12 | 4 重点灾种闭环 + 4 基本灾种预测 | `app/hazards.py`、`services/hazard_engine.py`、`routers/hazards.py`、`collect_key_hazards.py`、迁移 `0007`、`views/Hazards.vue`、`Warnings.vue`、`WarningDetail.vue` | `tests/test_rbac_matrix.py`、`tests/test_hazards_integration.py`、`tests/test_frontend_review.mjs`、台风线上发布实测 | 已实现，已实测 |
| FR-13 | 订阅与站内通知 | `services/subscriptions.py`、`services/notifications.py`、`routers/notifications.py`、`models.py`（WarningSubscription/Notification）、`views/Notifications.vue` | `tests/test_notifications.py`：发布/撤回投递、范围不匹配不投、重复订阅 409、通知按用户隔离、已读与未读数 | 已实现，已实测 |
| FR-14 | 定时扫描与投递补偿 | `app/scheduler.py`、`compose.yaml`（`scheduler` 服务）、迁移 `0005`（`notifications.dedupe_key`） | `tests/test_scheduler.py`：补投一条、重跑不重复、SYSTEM 审计；容器内 12 秒实跑验证启动与 SIGTERM 退出 | 已实现，已实测 |
| FR-15 | 响应任务与处置时限 | `services/tasks.py`、`routers/tasks.py`、`services/warnings.py`（发布钩子）、`views/Tasks.vue`、`views/WarningDetail.vue` | `tests/test_tasks.py`：发布自动派发、时限口径、指派通知、权限（审核员可读不可操作、查看者 403）、状态机、完成落库、创建者停用改派发布人 | 已实现，已实测 |
| FR-16 | 超时升级 | `services/tasks.py::escalate_overdue`、`app/scheduler.py`（第二轮扫描） | `tests/test_tasks.py`：逾期升级一次、重复扫描幂等、未到期不升级、已完成任务不被升级 | 已实现，已实测 |

## 2. 安全需求

| 编号 | 需求摘要 | 实现落点 | 测试/证据 | 状态 |
| --- | --- | --- | --- | --- |
| SEC-01 | 认证、Argon2、登录限速/锁定 | `security.py`、`auth.py`、`session.py` | `test_units.py`、`tests/test_login.py`（按 IP 限速 429、锁定统一提示）、`manual_round2.sh` | 已实现，已实测 |
| SEC-02 | 服务端 RBAC、自审禁止、查看者只读 | `deps.py`、`warnings.py`、`router.js` | `test_rbac_matrix.py`、`test_state_machine.py` | 已实现 |
| SEC-03 | 数据完整性与审计可追溯 | `add_audit` 与业务写同事务、迁移 `0003`/`0004`、`dataset_issues` | `manual_round4.sh`、AT-04、`tests/test_ingest.py` | 已实现，已实测 |
| SEC-04 | 输入校验、参数化查询、错误不外泄 | Pydantic 模型、SQLAlchemy、异常处理器 | `test_rbac_matrix.py`（非法状态 400） | 已实现 |
| SEC-05 | 密钥与隐私 | `.env`、`config.py`、日志抽查 | `test-report-v1.md` SEC-T06 | 已实现 |

## 3. 验收项

| 编号 | 验收项 | 证据位置 | 状态 |
| --- | --- | --- | --- |
| AT-01 | 四模式输入、融合值、PARTIAL 处理 | `test-report-v1.md` §3、`test_integration.py` | 已实测 |
| AT-02 | 基线 vs 融合指标及 15 子集消融（F1 0.7462→0.7900） | `pooled.json`、`ablation_summary.json`、`/metrics` 页面 | 已实测 |
| AT-03 | 草稿→提交→批准→发布→反馈→撤回 | `test_state_machine.py`、`manual_round2.sh` | 已实测 |
| AT-04 | 未登录/越权/自审/审计 | `test_rbac_matrix.py`、`test_state_machine.py` | 已实测 |
| AT-05 | 断外网回放、重复一致、故障可见 | `manual_round2.sh`、`/health/*` | 已实测（离线样本） |
| AT-06 | 交付证据与压缩包 | `test-report-v1.md` §3/§6、`docs/figures/`、交付包卫生检查 | 已完成 |

## 4. 已知缺口（答辩时主动说明）

1. **用户管理验证范围**：FR-02 已实现，专项 pytest（`tests/test_user_management.py`）、权限隔离、CSRF、审计追溯、并发撤权与事务回滚均已验证（见 `test-report-v1.md` §6）；重置密码不注销已有会话，重新启用后未过期会话可恢复。
2. **灾种深度区分与口径红线**：4 个重点灾种（`RAINSTORM` / `TYPHOON` / `SNOWSTORM` / `THUNDERSTORM`）均已接入历史案例并走通研判评估与审批发布闭环，但仅 `RAINSTORM` 完成九城三年 2,403 样本多模式融合与统计显著性消融实验；其余 3 个重点灾种采用真实历史个例与外部 JSON 试算驱动；4 个基本预测灾种（`DROUGHT` / `HEATWAVE` / `COLD_WAVE` / `HAIL_WIND`）定位为参数输入检验与分级预测，不写入正式预警表。
3. **监测实时性**：`/monitor/status` 展示的是已导入历史快照，不是外部气象 API 实时拉取；`scheduler` 容器仅负责站内通知补投与响应任务超时升级。
4. **发布渠道**：发布仅改变系统内状态并供查看，不调用短信/邮件/政务平台。
5. **响应闭环**：已补齐。发布自动派发响应任务、处置时限、超时升级与任务看板均已实现（FR-15/FR-16）；反馈仍是追加记录，不回流训练。
6. **备份恢复**：MySQL 逻辑备份/恢复尚未实测。
7. **浏览器 UI 验收**：已通过浏览器完成 12 个核心视图与交互（含台风发布闭环、高温在线预测、亮/暗色与 390×844 移动端）实测截图并冻结于 `docs/figures/ui/`。

## 5. 已交付范围与后续扩展方向

| 类别 | 说明 | 对应模块 / 文档 |
| --- | --- | --- |
| 重点灾种全闭环（4 类） | 暴雨（9 城四模式融合 + 15 子集消融 + 外部试算）与台风、雪灾、雷电历史案例研判、外部只读试算、评估入库、审批发布/撤回、订阅通知、响应任务与审计 | `architecture-v1.md`、`interface-design-v1.md`、`test-report-v1.md` |
| 基本预测灾种（4 类） | 干旱、高温、低温、风雹典型情景预设、输入范围严格校验、Decimal 阈值分级与教学处置建议 | `hazards.py`、`services/hazard_engine.py`、`views/Hazards.vue` |
| 后续扩展方向 | 台风/雪灾/雷电多年多站点融合消融实验、外部实时气象馈源接入、MySQL 备份恢复实操演练、外部消息通道对接 | `requirements-v1.md`、`docker-deployment-plan.md` |
