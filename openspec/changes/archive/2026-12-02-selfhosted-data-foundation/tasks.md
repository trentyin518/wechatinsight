# Tasks

> 范围：V1.1 阶段一（Sprint 1：数据基础设施）。目标是把数据获取方式从「第三方 API 为主」切换为「自建可插拔适配器 + 运营者授权导入」，并建立指标快照/状态、来源追溯、原始记录留存的基础。评分、排行榜、前端、竞品监控、用户系统属于后续变更，不在本任务清单内。

## 1. 自建数据源适配器框架（collectors）

- [x] 1.1 新增 `backend/app/collectors/base.py`：定义 `DataProvider` 抽象接口（`discover_accounts` / `get_account_profile` / `discover_articles` / `get_authorized_metrics`）与统一输出 dataclass（`source`、`source_account_id`、`article_id`、`observed_at`、`metrics`、`data_quality`、`authorization_id`）；验证 `python -c "import app.collectors.base"` 通过
- [x] 1.2 新增 `backend/app/collectors/registry.py`：按 `source_type` 注册/解析适配器，默认注册 `public_sources`、`official_authorized`、`operator_import`、`partner_import`（后三者先占位）；验证未知来源返回明确错误
- [x] 1.3 新增 `backend/app/collectors/public_sources/{adapter.py,mapper.py}`：定义合规公开采集适配器边界与字段映射（不绑定具体平台接口，先完成来源/许可审查前只做结构），验证 mapper 将缺失字段映射为 `null`（非 0）
- [x] 1.4 新增 `backend/app/collectors/official_authorized/{client.py,adapter.py,mapper.py}` 与 `partner_import/{contract_validation.py,adapter.py}` 占位实现，验证类可实例化且在未配置时显式返回「未启用」

## 2. 运营者/机构导入（CSV）

- [x] 2.1 新增 `backend/app/collectors/operator_import/csv_importer.py`：解析运营者/机构提交的 CSV（账号、文章、指标、观察时间、授权引用），验证导入合法样本生成统一内部结构
- [x] 2.2 新增 `backend/app/collectors/operator_import/validation.py`：校验必填字段、时间时区、指标状态（exact/censored/... ）、`授权引用` 存在性；非法行跳过并记录错误，不整体失败；验证单测覆盖
- [x] 2.3 新增 `backend/app/collectors/operator_import/mapper.py`：将合法行映射为统一结构并携带 `authorization_id`；验证缺失指标为 `null` + `unsupported/missing` 状态

## 3. 数据模型（增量 Alembic 迁移）

- [x] 3.1 新增迁移 `data_sources`（复用既有 `data_providers`）、`account_source_mappings`（`UNIQUE(source_type, source_account_id)`）、`data_authorizations`、`raw_source_records`（含 `retention_until`）；验证迁移可重复升降级
- [x] 3.2 新增迁移 `article_metric_snapshots`（复用既有 `article_metrics` 并补充 `source_id`/`authorization_id`/`raw_payload_id`）与 `metric_observations`（`value_status` 枚举、`lower_bound`/`upper_bound`）；验证能在同一文章写入多条时间不同快照
- [x] 3.3 新增迁移 `account_daily_metrics`、`categories`、`account_categories`、`category_benchmarks`、`account_scores`（`collection_tasks`/`collection_logs` 复用既有 `sync_jobs` 与 `api_usage_logs`）；验证索引 `(account_id, published_at)`、`(article_id, observed_at)` 等按设计建立
- [x] 3.4 对既有表增量：`accounts` 增加 `account_uid`(UUID)、`monitoring_tier`(L1/L2/L3)、`first_seen_at`、`last_seen_at`；`articles` 增加 `article_uid`(UUID)、`content_hash`；验证不改既有主键、历史数据不丢失
- [x] 3.5 在 `backend/app/db/models.py` 增加对应 ORM 模型并在 `migrations/` 落地；验证 `cd backend && alembic upgrade head` 成功且 `pytest -q` 全绿

## 4. 采集任务管线

- [x] 4.1 新增仓库 `backend/app/repositories/selfhosted.py`：来源登记、来源映射、授权、原始记录、指标快照+状态的读写（幂等 upsert、按唯一键去重）；验证单测覆盖幂等
- [x] 4.2 采集任务：账号资料、文章发现、指标快照三类任务支持「按来源独立运行、暂停、恢复、重试、不重复入库」；单来源异常不阻断其他来源；验证故障注入测试
- [x] 4.3 原始记录留存：采集写入前经 `raw_source_records` 过滤凭据/Cookie/令牌并设置 `retention_until`；验证原始记录不含敏感字段、超期可清理
- [x] 4.4 每日聚合任务：由快照计算 `account_daily_metrics`（缺失不当 0，`data_coverage` 记录完整度）；验证以构造数据断言聚合结果与覆盖度

## 5. 数据质量、合规与追溯

- [x] 5.1 数据来源登记与许可审核记录：`data_sources` 记录许可依据、可用字段、使用限制、保留期限、状态；未核实不得标记「已授权」；验证单测
- [x] 5.2 授权管理：`data_authorizations` 支持过期、撤销、用途限制；授权撤销/过期后暂停对应采集并执行处置；验证撤销后任务不再写入授权数据
- [x] 5.3 质量校验与熔断：账号去重（来源内唯一）、文章去重（稳定 ID/规范化 URL）、阅读下降不覆盖历史、点赞>阅读标记异常、数据过期标记 `stale`；来源连续失败熔断；验证单测
- [x] 5.4 数据质量报告脚本：对试点样本输出成功率、失败数、完整率、更新及时率、授权状态；验证可用示例数据生成报告文件

## 6. 与线上第三方 provider 解耦（不改动线上接线）

> 按最新要求：本轮**不触碰线上 provider（xmedi/qovia）的注册与接线**，也不把第三方开关作为本变更交付物。自建数据基础（collectors / 快照 / 授权 / 聚合 / 评分骨架）被设计为**与第三方 provider 完全独立**，不依赖即可运行；线上 provider 的处置另行决策。

## 7. 测试与验收

- [x] 7.1 后端 `cd backend && pytest -q` 全绿；新增 collectors/导入/迁移/采集/授权/质量相关单测
- [x] 7.2 迁移可重复升降级：`alembic upgrade head` → `downgrade` → `upgrade head` 通过
- [x] 7.3 100 个来源明确、方式经审核的测试账号（或运营者授权 CSV）导入/试采集，采集来源、时间、状态可追溯，失败可重试且不重复入库
- [x] 7.4 数据质量报告产出，覆盖来源许可审核状态与授权状态

## Workflow follow-up

- 评审通过后归档本变更（`/opsx-archive`）。
- 归档后确认 `openspec/specs/data-providers` 与 `openspec/specs/data-ingestion` 已合并本变更 delta，并新增 `openspec/specs/collectors`。
- 后续阶段（评分/排行榜/前端/竞品监控/用户系统）各起独立变更。
