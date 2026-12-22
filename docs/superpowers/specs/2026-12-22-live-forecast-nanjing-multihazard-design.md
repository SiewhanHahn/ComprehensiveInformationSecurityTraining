# 实时预报闭环 × 南京重点展示 × 多灾种实时预测 设计文档

## 1. 意图与目标
围绕终期答辩老师的 3 项核心要求，在合入周同学 2026-12-22 交付版（模式级消融 `model_ablation` + 近期观察窗 `latest_predictions`）的基础上，一次性补齐：
1. **动态实时预测与预警闭环**：不再停留在历史静态回放，实时拉取未来 24h～5 天四模式预报并与近 2 天实况对比，达标后一键进入「预警创建 → 复核 → 发布 → 通知 → 响应任务 → 审计」闭环。
2. **南京属地化突出展示**：将南京（`NANJING`）加入系统城市体系并在实时预报中心与总览首页默认置顶。
3. **多灾种实时预测**：用同一套 Open-Meteo 实时气象预报流同步驱动 4 重点灾种（暴雨/台风/雪灾/雷电）与 4 基本灾种（高温/低温/风雹/干旱）的逐日风险判定。
4. **公网部署上线**：部署至华为云上海节点 `113.44.84.109`，保障明后天现场稳定演示。

## 2. 非目标与硬约束
- **不重跑** 2024–2026 年 9 城冻结历史实验（保持既有 F1/AUC 基准与 122 个既有 pytest 测试及 12 个前端测试稳定）。
- **不破坏现有数据库迁移与 API 契约**（复用已有 `HazardAssessment → Warning` 表结构与状态机，对外 API 只增不改）。
- **安全与卫生**：`.env`、`ssh/`、`聊天记录/`、交付目录及试算临时 JSON 一律不入 Git；不打印、不落盘服务器密码与私钥；不弱化登录限速/CSRF/RBAC 安全防线。

## 3. 方案选型（Approaches）
- **方案 A（已选）**：合入周同学改动 + 新增 Open-Meteo 实时预报引擎（带缓存与离线兜底快照）+ 南京置顶 + 全 8 灾种实时研判 + 复用 `HazardAssessment` 预警闭环 + 华为云公网部署。兼顾演示冲击力与今晚交付确定性。
- **方案 B（放弃）**：重跑 10 城 2024–2026 历史全量实验并同步改写全部冻结指标与 PPT，耗时与限流风险过高。

## 4. 核心模块设计
1. **合入周同学 12-22 交付版**：
   - 新增 `backend/model_ablation.py`、`backend/latest_predictions.py`、`data/results/model_ablation_summary.json`、`data/results/latest_predictions.json`。
   - 合并 `backend/app/routers/metrics.py`、`backend/app/services/metrics.py`、`backend/app/schemas.py`、`frontend/src/views/Metrics.vue`、`frontend/src/charts/options.js`、`docs/data-and-method.md` 及对应测试改动。
2. **南京置顶（10 城）**：
   - `backend/app/cities.py` 与 `frontend/src/data/cityCoords.js` 新增 `NANJING`（南京，`32.0603, 118.7969`）并设为实时预报默认首城。
3. **后端实时预报与多灾种引擎**：
   - `backend/app/services/live_forecast.py` 与 `backend/app/routers/forecast.py`（挂载在 `/api/v1`）：
     - `GET /api/v1/forecast/live?city=NANJING&days=5&refresh=false`
     - `GET /api/v1/forecast/live/overview?refresh=false`
   - 实时调用 Open-Meteo 四模式（`ecmwf_ifs025`/`gfs_global`/`icon_global`/`gem_global`）过去 2 天 + 未来 5 天逐小时多要素（`precipitation`、`wind_speed_10m`、`wind_gusts_10m`、`snowfall`、`cape`、`temperature_2m`），风速单位 `ms`，时区 `Asia/Shanghai`。
   - 复用 2024 训练年冻结技能权重（ECMWF 0.2630 / GFS 0.2347 / ICON 0.2590 / GEM 0.2433）计算降水等权与技能加权融合，对比近 2 日实况计算 MAE 与命中率。
   - 同步计算全 8 灾种逐日峰值与风险等级；支持 Redis/内存 15 分钟缓存与 `data/sample/live_forecast_fallback.json` 离线兜底快照。
4. **前端界面**：
   - 新增 `/live` 页面（`LiveForecast.vue`）及侧边栏入口「实时预报」，默认展示南京未来 5 天四模式融合曲线、近 2 天实况对比表、全 8 灾种风险卡片（重点灾种达标一键生成研判与预警，未达标提供演练闭环跳转）、十城未来 24h 总表。
   - `Dashboard.vue` 增加南京实时预报亮点卡片；`Hazards.vue` 支持 `query.hazard` 预选灾种并增加跳转实时预报入口。
5. **部署与验证**：
   - 新增 `compose.cloud.yaml` 公网端口覆盖，部署到华为云上海 `113.44.84.109` 并完成端到端实测验证。
