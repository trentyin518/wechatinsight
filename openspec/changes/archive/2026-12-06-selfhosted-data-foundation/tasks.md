# Tasks

> 范围：V1.1 阶段一（Sprint 1：数据基础设施）。目标是把数据获取方式从「第三方 API 为主」切换为「自建可插拔适配器 + 运营者授权导入」，并建立指标快照/状态、来源追溯、原始记录留存的基础。评分、排行榜、前端、竞品监控、用户系统属于后续变更，不在本任务清单内。

## 1. 自建数据源适配器框架（collectors）

- [x] 1.1 新增 `backend/app/collectors/base.py`：定义 `DataProvider` 抽象接口（`discover_accounts` / `get_account_profile` / `discover_articles` / `get_authorized_metrics`）与统一输出 dataclass（`source`、`source_account_id`、`article_id`、`observed_at`、`metrics`、`data_quality`、`authorization_id`）
- [x] 1.2 新增 `backend/app/collectors/registry.py`：按 `source_type` 注册/解析适配器，默认注册 `public_sources`、`official_authorized`、`operator_import`、`partner_import`；未知来源返回明确错误
- [x] 1.3 新增 `backend/app/collectors/public_sources/{adapter.py,mapper.py}`：合规公开采集适配器边界与字段映射（不绑定具体平台接口），缺失字段映射为 `null`（非 0）
- [x] 1.4 新增 `backend/app/collectors/official_authorized/*` 与 `partner_import/*` 占位实现，未配置时显式返回「未启用」

## 2. 运营者/机构导入（CSV）

- [x] 2.1 新增 `backend/app/collectors/operator_import/csv_importer.py`：解析运营者/机构提交的 CSV，生成统一内部结构
- [x] 2.2 新增 `backend/app/collectors/operator_import/validation.py`：校验必填字段、时间时区、指标状态、授权引用；非法行跳过并记录错误，不整体失败（单测 `test_operator_import_profile`、`test_admin_selfhosted` 覆盖）
- [x] 2.3 新增 `backend/app/collectors/operator_import/mapper.py`：合法行映射为统一结构并携带 `authorization_id`，缺失指标为 `null` + `unsupported/missing` 状态

## 3. 数据模型（增量 Alembic 迁移）

- [x] 3.1 迁移 `data_sources`（复用 `data_providers`）、`account_source_mappings`（`UNIQUE(source_type, source_account_id)`）、`data_authorizations`、`raw_source_records`（含 `retention_until`）
- [x] 3.2 迁移 `metric_observations`（`value_status` 枚举、`lower_bound`/`upper_bound`）与指标快照（复用 `article_metrics`，保留历史）
- [x] 3.3 迁移 `account_daily_metrics`、`categories`、`account_categories`、`category_benchmarks`、`account_scores`（采集任务复用 `sync_jobs` 作为 `collection_tasks`）；索引按设计建立
- [x] 3.4 对既有表增量：`wechat_accounts` 增加监测相关字段、`wechat_articles` 增加 `content_hash` 等；不改既有主键、历史数据不丢失
- [x] 3.5 `backend/app/db/models_selfhosted.py` ORM 模型 + `migrations/versions/0009_selfhosted_data_foundation.py`；迁移可重复升降级（`upgrade head` → `downgrade base` → `upgrade head` 验证通过）
- [x] 3.6（子项）存储转换：`mapping.py` / `status.py` 统一来源与指标状态

## 4. 采集任务管线

- [x] 4.1 仓库 `backend/app/repositories/selfhosted.py`：来源映射、授权、指标快照、每日聚合等读写（幂等 upsert、按唯一键去重）
- [x] 4.2 采集/导入管线 `backend/app/services/{import_pipeline,collection_pipeline}.py`：按来源独立运行、暂停/恢复/重试、不重复入库；单来源异常不阻断其他来源
- [x] 4.3 原始记录留存：`raw_source_records` 过滤凭据/令牌并设置保留期限，超期可清理
- [x] 4.4 每日聚合：`account_daily_metrics`（缺失不当 0，`data_coverage` 记录覆盖度）

## 5. 数据质量、合规与追溯

- [x] 5.1 数据来源登记与许可审核：`services/data_sources.py` + `data_providers` 记录许可依据/可用字段/限制/保留期限/状态；未核实不得标记「已授权」
- [x] 5.2 授权管理：`services/authorization.py` + `data_authorizations` 支持过期、撤销、用途限制；撤销/过期后暂停对应采集
- [x] 5.3 质量校验与熔断：`services/data_quality.py`（账号/文章去重、阅读下降不覆盖、点赞>阅读标记异常、过期 `stale`、来源熔断）
- [x] 5.4 数据质量报告：`services/quality_report.py` + `GET /api/v1/admin/quality-report`，输出成功率、完整率、授权状态等

## 6. 第三方供应商降级为非默认

- [x] 6.1 第三方 provider 非默认/默认关闭：`services/vendor_bridge.py` + 配置开关，业务查询不自动触发第三方调用（`test_vendor_default_off` 覆盖）
- [x] 6.2 第三方 provider 保留为可插拔适配器（`collectors/vendor_sources`），需显式启用，不改核心数据模型

## 7. 测试与验收

- [x] 7.1 后端 `pytest -q` 全绿（188 通过）；含 collectors/导入/迁移/采集/授权/质量单测
- [x] 7.2 迁移可重复升降级（临时库验证 `upgrade head`→`downgrade base`→`upgrade head` 通过）
- [x] 7.3 运营者授权 CSV 导入能力端到端验证（管理员登录 → 导入创建 account/article/snapshot → 重复导入幂等跳过快照 → 来源/时间/状态可追溯）；100 账号规模试采集为线上运维验收项
- [x] 7.4 数据质量报告产出（含来源许可审核状态与授权状态）

## Workflow follow-up

- 评审通过后归档本变更（`/opsx-archive`）。
- 归档后确认 `openspec/specs/data-providers` 与 `openspec/specs/data-ingestion` 已合并本变更 delta，并新增 `openspec/specs/collectors`。
- 后续阶段（评分/排行榜/前端/竞品监控/用户系统）各起独立变更。
