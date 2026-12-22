# 气象灾害预测与预警系统

> **Copyright (c) 2026 谢文瀚(Wenhan Xie)、周嘉诣(Yijia Chou). All Rights Reserved.**  
> 版权所有，保留所有权利。本项目原创代码仅授权用于「信息安全综合实训」课程作业提交、答辩演示与成绩评阅；未经全体作者书面许可，禁止用于其他科研、教学或商业用途。详见 [LICENSE](LICENSE) / Restricted to course evaluation only; see [LICENSE](LICENSE) for full terms.

基于多源数据融合的气象灾害预测与预警教学演示系统（B/S 架构）。以**暴雨（强降水）**完成九城四模式融合与 15 子集消融实验验证，台风/雪灾/雷电等 **4 类重点灾种**均已实现历史个例研判、外部 JSON 试算与完整预警发布闭环；干旱/高温/低温/风雹 **4 类基本预测灾种**提供典型情景预设与在线参数分级预测。

- 后端：FastAPI + SQLAlchemy + PyMySQL + Redis（服务端 Session）+ MySQL 8.4（迁移 `0007`，20 张表）
- 实时多模式预报闭环：Open-Meteo 四模式实时拉取（全局 `httpx.Client` Keep-Alive 长连接池 + `ThreadPoolExecutor` 并发拉取预报与实况基线）、`prediction_runs` 持久化台账与实况回验
- 前端：Vue 3 + Vite（Apple HIG 响应式双主题界面），Nginx 反代 `/api` 到后端；总览支持中国/无国界全球地图切换（`world-land.json`，Natural Earth Public Domain，无国界线）、最高 50× 缩放、点击城市自适应聚焦与实时预测城市同步，审计日志支持总页数、首末页与页码跳转
- 编排：Docker Compose，一条命令启动 frontend / api / scheduler / mysql / redis

**当前交付范围与演示入口：** 本系统以**暴雨（`RAINSTORM`）**完成九城 2024/2025/2026 无泄漏多模式融合消融实验并支持南京等外部城市 JSON 独立试算，同时在「多灾种工作台」实现 **4 类重点灾种闭环（暴雨/台风/雪灾/雷电）+ 4 类基本灾种在线预测（干旱/高温/低温/风雹）**。完整演示步骤（15 子集消融对比、长沙手算、南京试算、8 灾种工作台、审批发布、通知与响应任务）见 [演示步骤及离线启动](docs/user-guide-v1.md#defense)，全套文档导航见 [docs/README.md](docs/README.md)。

## 一键启动

```bash
cp .env.example .env
# 编辑 .env：把各占位符换成本机随机值（可用 `openssl rand -hex 32` 生成）
docker compose up --build -d
docker compose ps
```

访问 `http://127.0.0.1:8080`。

- `/health`、`/health/db`、`/health/redis` 用于健康检查。
- 前端服务绑定 `127.0.0.1:8080`；MySQL 与 Redis 不暴露宿主机端口。

## 演示账号

演示账号由 `seed` 服务按 `.env` 中的 `DEMO_*_PASSWORD` 创建，密码不写死在代码或文档中。角色：

- `admin_demo`（管理员，用户与角色管理、审计查询）
- `analyst_demo`（分析员，创建/提交草稿）
- `reviewer_demo`（审核员，审批/发布/撤回）
- `viewer_demo`（普通查看，只读已发布内容）

## 文档导航

建议首先查阅 [文档导航与报告取材指南](docs/README.md)，按需取用下列核心文档：

- [用户操作与答辩演示说明](docs/user-guide-v1.md)：启停、账号说明、答辩演示步骤与常见故障
- [需求规格说明书 V1](docs/requirements-v1.md) / [系统架构设计说明书 V1](docs/architecture-v1.md) / [数据库设计说明书 V1](docs/database-design-v1.md) / [接口设计说明书 V1](docs/interface-design-v1.md)
- [数据与实验方法](docs/data-and-method.md)：九城实验协议、负结果、主结果与南京独立试算说明
- [需求—实现—测试追溯矩阵 V1](docs/traceability-v1.md) / [测试报告 V1](docs/test-report-v1.md)：验证基线、安全测试与实测结果
- [Ubuntu Docker Compose 部署与运维指南](docs/docker-deployment-plan.md)：服务拓扑、安全边界与备份打包规范

## 量化结果（冻结指标）

九城合并 · 测试年 2026 · n=2403 · 10mm/24h：

| 指标 | 基线 ECMWF | 四模式融合 |
| --- | --- | --- |
| F1 | 0.7462 | **0.7900（+4.38 点）** |
| 误报率 | 6.51% | 5.21% |
| AUC | 0.9586 | 0.9720 |

自举 95% 区间 `[+1.57, +7.29]`，P(提升)=0.998。标签为 ERA5 再分析代理标签（非站点实测）；教学风险等级不代表国家气象台官方预警信号。

## 停止

```bash
docker compose down
```

不要使用 `docker compose down -v`（会删除 MySQL 数据卷）。备份恢复见 `docs/docker-deployment-plan.md`。

## 目录

- `backend/` FastAPI 应用与研究脚本
- `frontend/` Vue 3 前端
- `data/sample/replay_sample.json`、`hazards_key_cases.json` 离线回放与重点灾种样本
- `data/results/pooled.json`、`ablation_summary.json` 冻结主实验与 15 子集消融指标
- `docs/` 需求、架构、数据库、接口、测试、演示文档与图表截图（`docs/figures/`）

详细说明见 `docs/user-guide-v1.md` 与 `docs/architecture-v1.md`。

## 版权与使用声明 / Copyright & License

- **原创代码与文档**：`Copyright (c) 2026 谢文瀚(Wenhan Xie)、周嘉诣(Yijia Chou). All Rights Reserved.` 仅限「信息安全综合实训」课程作业提交、答辩演示与成绩评阅，未经全体著作权人书面许可禁止任何形式的再分发、修改、公开部署或其他科研、教学及商业用途。完整中英文条款见 [LICENSE](LICENSE)。
- **第三方依赖与数据**：后端与前端开源依赖（Python / Vue / ECharts 等）仍遵循其各自原始许可协议（MIT / BSD / Apache-2.0 等）；实时预报数据来自 Open-Meteo（CC BY 4.0，免费层限非商业用途），再分析代理标签来自 Copernicus / ECMWF ERA5，地图边界资产 [frontend/src/assets/china.json](frontend/src/assets/china.json) 归属其原始数据来源并遵循对应协议，全球无国界陆地轮廓 [frontend/src/assets/world-land.json](frontend/src/assets/world-land.json) 基于 Natural Earth（Public Domain，仅含陆地多边形、不含国界线）。
