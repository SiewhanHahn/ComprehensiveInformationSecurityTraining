# 两周连续冲刺终期交付实施计划（2026-12-09 ~ 2026-12-22）

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan milestone-by-milestone. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 在两周（14 天）内通过连续门禁推进（能推进就一直推进，达标即解锁下一阶段），完成暴雨多算法消融实验升级、“4 重点 + 4 基本”八类灾害真实落地与 VM 离线验收，并严格套用教师模板完成《课程报告（≥50页）》《软件使用说明》《终期答辩 PPT》及演练。

**Architecture:** 采用“方法实验补强 → 统一多灾种引擎与闭环扩展 → 前端一体化升级 → VM 集成与截图冻结 → 高分值 Office 文档与答辩收口”的单线主干与并行验收门禁（`M1`–`M6`）。8 类灾害复用同一套 `warnings` 状态机、RBAC 权限、通知、响应任务与审计框架，避免 7 份重复代码；前端遵循既定 Apple HIG 亮/暗/移动端样式规范。

**Tech Stack:** Python 3.12 / FastAPI / SQLAlchemy / Alembic / MySQL 8 / Redis / NumPy + Matplotlib（仅离线出图或使用已有 venv 库）/ Vue 3 + Vite / Docker Compose / Ubuntu VM (`192.168.30.128`) / `python-docx` & `python-pptx` 辅助生成后人工精调排版。

**Spec & Baseline:** [docs_from_teacher/records.txt](../../../docs_from_teacher/records.txt)、[docs/data-and-method.md](../../data-and-method.md)、[docs/README.md](../../README.md)

---

## Global Constraints

- **成绩权重锚定**：`总成绩 = 课程报告(≥50页)×60% + 完整PPT×10% + 软件使用说明×10% + 软件部署×10% + 课程汇报答辩×10%`。所有实验与开发步骤必须同步产出可直接引用进报告和 PPT 的图表、表格、数值与高分截图。
- **首推硬纠偏（8 类灾种对齐教师原话）**：[backend/app/hazards.py](../../../backend/app/hazards.py) 当前登记的 `大雾 (FOG)`、`山洪 (FLASH_FLOOD)`、`城市内涝 (URBAN_WATERLOGGING)` **与教师点名名单不一致**，必须在 M2 第一步替换为**`雪灾 (SNOWSTORM)`、`低温 (COLD_WAVE)`、`风雹 (HAIL_WIND)`**，严格形成：
  - **4 个重点灾种 (`tier="KEY"`)**：`RAINSTORM`（暴雨）、`TYPHOON`（台风）、`SNOWSTORM`（雪灾）、`THUNDERSTORM`（雷电）
  - **4 个基本预测灾种 (`tier="BASIC"`)**：`DROUGHT`（干旱）、`HEATWAVE`（高温）、`COLD_WAVE`（低温）、`HAIL_WIND`（风雹）
- **无泄漏与冻结算例红线**：保持暴雨主实验 `2024 训练 / 2025 验证 / 2026 测试` 时间切分与固定 `24h` 提前量，测试年只评分一次；**严禁篡改**已冻结的 `data/results/pooled.json` 与 `data/sample/replay_sample.json`。
- **代理标签与科普边界**：明确标注 ERA5 再分析是代理标签（非气象站实测地面真值），教学风险等级不替代国家气象台官方预警信号；严禁伪造任何气象预报/观测数据，3 个新增重点灾种须基于可溯源 Open-Meteo `previous-runs` / ERA5 历史实况病例固化为离线样本。
- **工程与运维边界**：保持 `.env`、`node_modules/`、`frontend/dist/`、`data/cache/` 不入 Git；**严禁在 Ubuntu VM 执行 `docker compose down -v`**（会清空 MySQL 卷）；在 M4 统一同步文档前，不改动当前 `docs/` 下已清理的 10 份工程文档。

## Review Focus

1. **暴雨核心链路向后兼容**：新增 Alembic 迁移 `0007` 与多灾种字段后，原有 `RAINSTORM` 历史回放（`GET /replay`）、南京外部试算（`POST /replay/trial`）及预警全生命周期（`POST /warnings` → 审批 → 发布 → 反馈 → 审计）不得出现任何行为或字段破坏。
2. **外部试算与基本预测接口严格校验及只读隔离**：`POST /hazards/{code}/trial` 与 `POST /hazards/{code}/predict` 面对缺测/空值、`NaN`/`Inf`、越界数值、恰在阈值边界值、超大负载及未知字段时必须返回清晰 `422` 错误、不污染数据库业务表，且每次有效调用均写入 `audit_logs`。
3. **跨 8 类灾种的 RBAC 与隐私隔离**：`VIEWER` 禁止创建预警或调用受限试算/预测写操作；`ANALYST` 禁止审批/发布/撤回；`REVIEWER` 禁止自审自己创建的草稿；所有 4 个重点灾种未发布预警对 `VIEWER` 一律返回 `404`（不可见）。
4. **消融脚本严格防泄漏**：`backend/ablation.py` 中的技能权重、Logistic/Stacking 融合参数及阈值/方案选择**只能**在 `2024`（训练）和 `2025`（验证）拟合或选定，`2026` 测试集仅作一次性最终评分。
5. **离线答辩模式可复现性**：在 `compose.defense.yaml` 完全断网条件下，全部 8 类灾种案例/试算/预测、消融实验展示、9 城市回放与发布审计演示必须零报错流畅运行。

---

## 14 天连续冲刺总览表（达标即推进，不空等周界）

| 里程碑 | 目标周期（上限） | 核心交付 | 推进门禁（Gate） |
| :--- | :--- | :--- | :--- |
| **M1** | Day 1–2 | 暴雨多算法消融对比 + 论文级图集 + 指标页升级 | `ablation_summary.json` 离线复现、图表数值一致、`test_units.py` 全过、`pooled.json` 未被改动 |
| **M2** | Day 3–5 | 8 灾种纠偏 + 迁移 `0007` + 3 新增重点灾种数据与闭环引擎 | 迁移 `0007` 平滑升级、4 重点灾种全闭环与 RBAC 集成测试全过、暴雨零回归 |
| **M3** | Day 6–7 | 4 基本灾种在线预测 + 前端多灾种工作台 + 本地全量回归 | `.venv` pytest 全过、`test_frontend_review.mjs` 全过、`npm run build` 成功、三视图无视觉问题 |
| **M4** | Day 8 | Ubuntu VM 全量部署、集成测试、`defense` 离线验收、截图与文档冻结 | VM 5 容器健康、`RUN_INTEGRATION=1` 全绿（0 失败/0 跳过）、图库与工程文档对齐 |
| **M5** | Day 9–12 | 《课程报告（≥50页）》60% + 《软件使用说明》10% | 严格套教师模板、实测页数 ≥50 页、图表/目录/参考文献无断链无错位 |
| **M6** | Day 13–14 | 《终期答辩汇报 PPT》10% + 现场演示与 Q&A 彩排 10% | 脱网演示路径 3–4 分钟零卡顿、PPT 覆盖全部 7 项要求且总时长 ≥10 分钟 |

---

## Milestones & Tasks

### Milestone M1: 暴雨多算法消融对比与论文级图集（Target Day 1–2）

**Files:**
- Create: `backend/ablation.py`
- Create: `backend/plot_figures.py`
- Create: `data/results/ablation_summary.json`
- Create: `docs/figures/` (`roc_comparison.png`, `pr_comparison.png`, `confusion_matrices.png`, `bootstrap_delta_f1.png`, `per_site_f1.png`, `ablation_heatmap.png`)
- Modify: `backend/app/services/metrics.py`, `backend/app/routers/metrics.py`, `backend/app/schemas.py`, `frontend/src/views/Metrics.vue`, `tests/test_units.py`

**Interfaces:**
- Consumes: `backend/fusion.py` (`build_fusion_table`, `bootstrap_delta_f1`, `_f1`), `backend/pooled.py` (`SITES`, `BASE_MODEL`), `backend/evaluate.py` (`metrics`, `auc_score`, `pr_auc`, `confusion`)。
- Produces:
  - `backend/ablation.py`：`run_ablation(thresholds: list[float], train_years: list[str], val_years: list[str], test_years: list[str]) -> dict`（在 `2024` 拟合基学习器/权重、`2025` 验证调参/选模型、`2026` 仅评分一次；覆盖 `single:{ecmwf,gfs,icon,gem}` 与 `fusion:{mean,median,trimmed_mean,skill_weighted,logistic_stacking}`）。
  - `GET /metrics/ablation`：返回 `AblationSummaryOut`（供前端指标页与 PPT/报告引用，完全只读、无外网请求）。

- [ ] **Step 1: 编写消融防泄漏与逻辑单元测试**
  在 `tests/test_units.py` 增加测试 `test_ablation_no_test_year_leakage` 与 `test_ablation_methods_deterministic`，断言训练集/验证集参数不会读取 `2026` 标签，构造合成样本验证 Logistic/Stacking 与技能加权输出概率区间合法（`[0, 1]`）且阈值单调一致。
- [ ] **Step 2: 运行新增单元测试确认初始失败**
  Run: `.\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider tests/test_units.py -k ablation`
  Expected: FAIL（`ModuleNotFoundError: No module named 'ablation'` 或函数未定义）。
- [ ] **Step 3: 实现 `backend/ablation.py` 与生成 `data/results/ablation_summary.json`**
  纯标准库 + `numpy` 实现（不增加外部包）：统一比较 4 单模式基线与 5 种融合策略在 `10/25/50mm` 阈值下的 `Precision / Recall / FPR / F1 / ROC-AUC / PR-AUC`、`bootstrap_delta_f1` 95% 置信区间、9 城市分站表、季节分布，以及系统化归档已确认的 3 个负结果对照数据。跑通并写入 `data/results/ablation_summary.json`（确认 `git diff data/results/pooled.json` 为空）。
- [ ] **Step 4: 实现 `backend/plot_figures.py` 并生成高清实验图集**
  输出统一白底、清晰中文标注、300 DPI 图片到 `docs/figures/`，核对每张图数字与 `ablation_summary.json` 一致。
- [ ] **Step 5: 扩展指标接口与前端 `Metrics.vue`**
  在 `backend/app/schemas.py`、`services/metrics.py`、`routers/metrics.py` 新增只读端点 `GET /metrics/ablation`；在 `frontend/src/views/Metrics.vue` 增设“多算法消融对比与负结果对照”卡片区域，保持 Apple HIG 风格。
- [ ] **Step 6: Gate M1 验收**
  Run: `.\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider tests/test_units.py`
  Expected: 全部通过，且 `pooled.json`、`replay_sample.json` 未被修改。达标立即进入 **M2**。

---

### Milestone M2: 8 灾种纠偏、迁移 `0007` 与 4 重点灾种全闭环（Target Day 3–5）

**Files:**
- Modify: `backend/app/hazards.py`
- Modify: `backend/app/models.py`, `backend/app/schemas.py`, `backend/app/services/warnings.py`, `backend/app/routers/warnings.py`, `backend/app/routers/hazards.py`
- Create: `backend/migrations/versions/0007_multi_hazard_support.py`
- Create: `backend/collect_key_hazards.py`
- Create: `data/sample/hazards_key_cases.json`
- Create: `backend/app/services/hazard_engine.py`
- Test: `tests/test_units.py`, `tests/test_hazards_integration.py`

**Interfaces:**
- Produces:
  - `backend/app/hazards.py`：`HAZARDS` 严格包含 4 个 `KEY`（`RAINSTORM`, `TYPHOON`, `SNOWSTORM`, `THUNDERSTORM`）与 4 个 `BASIC`（`DROUGHT`, `HEATWAVE`, `COLD_WAVE`, `HAIL_WIND`），移除 `FOG` / `FLASH_FLOOD` / `URBAN_WATERLOGGING`；新增 `KEY_HAZARD_CODES`, `BASIC_HAZARD_CODES`, `get_hazard_spec(code: str) -> dict | None`。
  - `backend/app/models.py`：`HazardAssessment` 模型（字段含 `id`, `hazard_type`, `city_name`, `valid_date`, `indicator_name`, `indicator_unit`, `indicator_value`, `risk_level`, `threshold_code`, `source_mode`, `payload_json`, `created_by`, `created_at`）；`Warning` 支持可选关联 `hazard_assessment_id`（与原 `warning_result_id` 兼容共存，不破坏原 `RAINSTORM` 外键与响应）。
  - `backend/app/services/hazard_engine.py`：
    - `list_key_cases(hazard_code: str) -> list[dict]`
    - `evaluate_key_trial(hazard_code: str, dataset: dict, threshold_code: str) -> dict`（复用严格字段/类型/范围校验 + 只读隔离）
    - `create_assessment_record(db: Session, hazard_code: str, payload: dict, current: CurrentUser) -> HazardAssessment`

- [ ] **Step 1: 编写 8 灾种规格、权限与回放兼容性失败测试**
  在 `tests/test_units.py` 增加 `test_hazard_registry_matches_teacher_mandate`（校验正好 4 `KEY` + 4 `BASIC` 及精确中文名称）、`test_key_hazard_trial_validation_and_bounds`、`test_rainstorm_warning_backward_compatible`；在 `tests/test_hazards_integration.py` 增加 4 重点灾种从研判→建草稿→提交→审批→发布→通知→响应任务→反馈→审计的端到端状态机与 RBAC 测试。
- [ ] **Step 2: 运行测试验证当前失败**
  Run: `.\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider tests/test_units.py -k "hazard or backward"`
  Expected: FAIL（当前 `hazards.py` 仍为旧 8 灾种，缺少 `hazard_engine` 与新接口）。
- [ ] **Step 3: 修正 `backend/app/hazards.py` 与采集 3 个新增重点灾种真实历史样本**
  编写并运行 `backend/collect_key_hazards.py`，从 Open-Meteo `previous-runs` / ERA5 采集可溯源历史极端个例（`TYPHOON` 华南/东南沿海典型台风日最大风速/阵风/气压/降水；`SNOWSTORM` 北方/江淮暴雪日降雪量/气温；`THUNDERSTORM` 强对流高 CAPE/短时强降水/阵风日），写入固化离线包 `data/sample/hazards_key_cases.json` 并附带来源说明、时间与经纬度。
- [ ] **Step 4: 编写 ORM 变更、Alembic 迁移 `0007` 与 `hazard_engine.py`**
  - 在 `0007_multi_hazard_support.py` 中新建 `hazard_assessments` 表、向 `warnings` 增加可空 `hazard_assessment_id`、把 `warning_result_id` 改为可空（或保留约束校验二者至少其一），并向 `warning_thresholds` 幂等插入全部 8 类灾种分级阈值种子。
  - 实现 `hazard_engine.py` 对 `TYPHOON / SNOWSTORM / THUNDERSTORM` 的案例读取、外部 JSON 上传试算与评估快照写入。
- [ ] **Step 5: 扩展 `warnings` 与 `hazards` 路由**
  - `GET /hazards/{code}/cases`（已登录可读）
  - `POST /hazards/{code}/trial`（仅 `ANALYST` / `ADMIN`，写审计，不落业务预警）
  - `POST /hazards/{code}/assessments` 与 `POST /warnings`（`ANALYST` / `ADMIN` 从重点灾种研判结果生成草稿，自动校验 `hazard_type` 与阈值的匹配性，其余审批/发布/通知/任务/反馈/审计无缝走现有 `services/warnings.py` 逻辑）。
- [ ] **Step 6: Gate M2 验收**
  Run: `.\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider tests/test_units.py tests/test_hazards_integration.py tests/test_state_machine.py tests/test_rbac_matrix.py`
  Expected: 全部通过，暴雨回归 0 失败。达标立即进入 **M3**。

---

### Milestone M3: 4 基本灾种预测台、前端升级与本地全量回归（Target Day 6–7）

**Files:**
- Modify: `backend/app/services/hazard_engine.py`, `backend/app/routers/hazards.py`, `backend/app/schemas.py`
- Modify: `frontend/src/views/Hazards.vue`, `frontend/src/views/Warnings.vue`, `frontend/src/views/WarningDetail.vue`, `frontend/src/views/Replay.vue`
- Modify: `tests/test_units.py`, `tests/test_hazards_integration.py`, `tests/test_frontend_review.mjs`

**Interfaces:**
- Produces:
  - `POST /hazards/{code}/predict`：支持 `DROUGHT`、`HEATWAVE`、`COLD_WAVE`、`HAIL_WIND`（正常输入、阈值边界输入、缺测/异常字段校验返回 `422`；返回风险等级、主指标结果、教学建议及边界说明；写审计动作 `HAZARD_PREDICT`）。
  - `GET /hazards/{code}/presets`：返回离线预设典型场景（含正常/高风险/临界三组），支持前端一键填入演示。

- [ ] **Step 1: 编写 4 基本灾种正常/边界/缺测异常测试**
  在 `tests/test_units.py` 与 `tests/test_hazards_integration.py` 增加覆盖 `DROUGHT / HEATWAVE / COLD_WAVE / HAIL_WIND` 的精确阈值边界（如高温刚好 `35.0°C` / `37.0°C` / `40.0°C`、冷潮降温 `8°C/10°C/12°C`）、缺测字段、`NaN`/负风速校验及 `VIEWER` 权限隔离测试。
- [ ] **Step 2: 运行新增测试确认失败**
  Run: `.\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider tests/test_units.py -k basic_predict`
  Expected: FAIL（`/hazards/{code}/predict` 尚未实现）。
- [ ] **Step 3: 实现 4 基本灾种规则/指标预测与预设接口**
  在 `hazard_engine.py` 中以配置驱动的统一校验+阈值分级器实现 4 类基本灾种预测，并在 `routers/hazards.py` 挂载 `/presets` 与 `/predict`。
- [ ] **Step 4: 升级前端多灾种视图与预警列表单位适配**
  - 更新 `Hazards.vue`：移除旧的“1 类实现 + 7 类扩展框架”过时口径，清晰划分为 **4 个重点灾种（案例研判 / 外部 JSON 试算 / 生成预警）** 与 **4 个基本预测灾种（参数表单 / 典型样本一键填充 / 实时预测输出）**；
  - 更新 `Warnings.vue` 与 `WarningDetail.vue`：支持按灾种筛选，依据 `hazard_type` 动态渲染对应指标与单位（`mm` / `m/s` / `J/kg` 等），不破坏原有暴雨细节展示。
- [ ] **Step 5: 更新 `tests/test_frontend_review.mjs` 并运行本地前后端全回归**
  Run: `.\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider tests/test_units.py tests/test_hazards_integration.py`
  Run (in `frontend/`): `npm run build`（如在 VM 或本机具备 Node 环境，同时跑 `node --test tests/test_frontend_review.mjs` 并用浏览器检查亮/暗/移动端）。
- [ ] **Step 6: Gate M3 验收**
  本地单元与契约测试全过，前端构建与结构回归全过，无任何 JS 控制台报错。达标立即进入 **M4**。

---

### Milestone M4: Ubuntu VM 全量部署、离线答辩验收与截图/文档冻结（Target Day 8）

**Files / Target:**
- VM Host: `shawn@192.168.30.128:~/Projects/ComprehensiveInformationSecurityTraining`
- Create: `docs/figures/ui/*.png`
- Modify: `docs/README.md`, `docs/test-report-v1.md`, `docs/traceability-v1.md`, `docs/interface-design-v1.md`, `docs/database-design-v1.md`, `docs/user-guide-v1.md`, `README.md`

- [ ] **Step 1: 安全打包同步代码至 VM（保留 `.env` 与 MySQL 数据卷）**
  使用 Python `tarfile` 规范 POSIX 权限同步，不覆盖 VM `.env`，**严禁**执行 `docker compose down -v`。
- [ ] **Step 2: 在 VM 执行迁移 `0007` 与容器重建**
  Run on VM:
  `docker compose run --rm migrate`
  `docker compose up --build -d`
  `docker compose ps`
  Expected: `api`, `frontend`, `scheduler`, `mysql`, `redis` 全部 `healthy` / `running`。
- [ ] **Step 3: 运行 VM 全量集成测试与前端回归**
  Run on VM:
  `docker compose exec -T -e RUN_INTEGRATION=1 api python -m pytest -q -p no:cacheprovider /app/tests`
  Expected: **0 failed, 0 skipped**；同步验证 `compose.defense.yaml` 断网离线模式全核心链路可访问。
- [ ] **Step 4: 批量采集并冻结统一风格高清系统截图**
  通过浏览器子代理从已验证的 VM 实例按统一视口（桌面 1440×900 亮色主图 + 必要暗色/移动端附图）截取清晰界面，存入 `docs/figures/ui/`：登录/锁定、RBAC 角色权限差异、指标消融页、暴雨回放与南京外部试算、8 灾种工作台（台风/雪灾/雷电研判试算 + 4 基本灾种预测）、审批发布、响应任务与审计日志。
- [ ] **Step 5: 同步更新 `docs/` 工程文档与检查断链**
  更新 `interface-design-v1.md`（补充消融与新灾种接口）、`database-design-v1.md`（补充 `0007` 表结构）、`traceability-v1.md`（8 灾种全映射）、`test-report-v1.md`（填入 M4 实测结果）及 `user-guide-v1.md`；运行 Markdown 相对链接与锚点校验确保 `broken_links=0`。
- [ ] **Step 6: Gate M4 验收**
  VM 全量测试 0 失败，离线模式验收通过，实验图集与 UI 截图冻结就位。达标立即进入 **M5**。

---

### Milestone M5: 课程报告（≥50 页，占 60%）与软件使用说明（占 10%）（Target Day 9–12）

**Files:**
- Reference Templates:
  - [docs_from_teacher/2. 信息安全综合实训课程报告模版.docx](../../../docs_from_teacher/2.%20信息安全综合实训课程报告模版.docx)
  - [docs_from_teacher/3. 信息安全综合实训 软件使用说明.docx](../../../docs_from_teacher/3.%20信息安全综合实训%20软件使用说明.docx)
- Create (Deliverables root or `deliverables/`):
  - `deliverables/多元降水融合与多灾种预警系统-课程报告.docx`
  - `deliverables/多元降水融合与多灾种预警系统-软件使用说明.docx`

- [ ] **Step 1: 生成并校验课程报告第 1–3 章（绪论、相关技术、算法设计与消融实验，目标 ~30 页）**
  严格套用教师 Word 模板样式（标题级别、正文宋体小四 1.5 倍行距、图题表题编号、页眉页脚）：
  - 中英文摘要、目录（自动化域）；
  - 第 1 章 绪论（~6 页）：背景意义、国内外多模式融合与安全预警研究现状、现存问题、本文工作与创新点；
  - 第 2 章 相关技术（~8 页）：气象数值模式集成理论、FastAPI + Vue 3 + Docker 微服务、RBAC/JWT/并发锁/审计安全机制；
  - 第 3 章 多源融合预测算法设计与实验分析（~16 页）：无未来泄漏窗口设计、暴雨 4 单模式 vs 5 融合方法消融实验（嵌入 M1 图表与数据表）、分城市/Bootstrap/负结果深度讨论、台风/雪灾/雷电等 3 重点灾种及 4 基本灾种风险建模。
- [ ] **Step 2: 撰写并汇编课程报告第 4–5 章与参考文献（目标总页数 54–58 页）**
  - 第 4 章 系统架构与安全功能实现（~18 页）：需求分析、总体架构、E-R 图与数据表（含 `0007`）、预警状态机、安全防护（PBKDF2/登录锁定/JWT/并发行锁/审计日志）、8 类灾种运行实现（嵌入 M4 高清截图）、全量测试结果分析；
  - 第 5 章 总结与展望 + 规范参考文献（≥18 篇，中英文期刊/标准对齐模板格式，~4 页）。
- [ ] **Step 3: 套用模板编写《软件使用说明》**
  严格按照 `3. 信息安全综合实训 软件使用说明.docx` 的 4 章骨架（引言、软件概述、Ubuntu Docker 运行环境与部署命令、分角色图文操作指南 + 故障排查），嵌入 M4 冻结截图，明确标注“外部试算模板说明”与“仅代表教学评估，不替代官方预警”。
- [ ] **Step 4: Gate M5 验收**
  用 Word / LibreOffice 实际渲染并导出 PDF 核验：**课程报告总页数严格 ≥50 页**（目标 54–58 页），目录页码更新无 `错误！未定义书签`，所有图表编号连续、无截断/空白跨页。达标立即进入 **M6**。

---

### Milestone M6: 终期答辩汇报 PPT（10%）与现场演示/Q&A 彩排（10%）（Target Day 13–14）

**Files:**
- Reference Template: [docs_from_teacher/1. 信息安全综合实训汇报ppt.pptx](../../../docs_from_teacher/1.%20信息安全综合实训汇报ppt.pptx)
- Create: `deliverables/多元降水融合与多灾种预警系统-终期答辩汇报.pptx`
- Create: `deliverables/答辩演示脚本与Q&A备忘.md`

- [ ] **Step 1: 严格基于教师 PPT 模板制作完整答辩汇报（建议 22–26 页，讲解 6–7 分钟 + 演示 3–4 分钟）**
  必须完整涵盖教师要求的 7 大板块：研究背景及意义、国内外研究现状、现有研究存在的问题、本文工作对比创新点、多源融合与安全预警方案详细过程、消融与 8 灾种实验结果分析（直接复用 M1 高清图）、总结与展望。
- [ ] **Step 2: 编写 3–4 分钟“高确定性”离线现场演示脚本与 Q&A 备答单**
  - **实操链路**：① 指标页展示暴雨消融对比与 3 负结果 → ② 暴雨回放 + 上传南京外部 JSON 实时试算 → ③ 展示 8 灾种工作台（选台风/雪灾/雷电之一从案例研判转正式预警，演练提交→审批→发布→通知/响应任务闭环；再现场点击 4 基本灾种一键填充与边界预测）→ ④ 切换 `VIEWER`/`ANALYST` 展示 RBAC 越权拦截与安全审计日志；
  - **Q&A 精准预案**：覆盖中期答辩教师 4 个原问（数据时效至 `2026-09`、单条样本字段与负结果机制、任一城市上传字段规范与只读隔离、`4 重点 + 4 基本` 各自验证边界与安全设计亮点）。
- [ ] **Step 3: 在 VM `compose.defense.yaml` 离线模式下完整计时彩排**
  至少完整演练 1 遍（PPT 讲稿 + VM 实操切换 + 回答预案），确认总时长 ≥10 分钟、系统全程流畅零弹窗报错。
- [ ] **Step 4: Gate M6 验收（最终交付打包）**
  核对全部 5 项评分要素就绪（课程报告 ≥50 页、PPT、软件使用说明、VM 稳定可演示环境、答辩脚本），两周冲刺任务圆满收官。
