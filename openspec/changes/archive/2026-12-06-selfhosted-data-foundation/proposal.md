# Proposal

## Why

V1.0 架构将 Qovia / 极媒等第三方数据 API 作为基础数据源，导致搜索/详情请求与第三方调用耦合，供应商故障或限流会使接口长时间无响应，且产品核心资产（历史数据、行业排名、数据可信度）不受自控。

V1.1 设计文档要求：**默认不将 Qovia 或其他第三方数据 API 作为基础依赖**，改为「公开信息自建监测 + 公众号运营者直接授权」的自主数据建设模式；第三方 API 未来如确有需要，应保持可插拔，不改变核心数据模型。

## What Changes

本变更实现 V1.1 第一阶段（Sprint 1：数据基础设施）：

1. 统一自建数据源适配器（`collectors/`）：`DataProvider` 抽象接口 + 统一内部结构；缺失用 `null`，不以 `0` 替代未知值，带时区时间戳。
2. 非第三方 API 的接入边界：`public_sources`（合规公开采集）、`official_authorized`（官方授权占位）、`operator_import`（运营者 CSV 导入 + 校验）、`partner_import`（合作机构占位）；第三方供应商适配器保留但**不作为默认依赖**。
3. 新数据模型（增量 Alembic 迁移，不动既有表）：来源映射、授权、原始记录、指标状态、每日聚合、分类、基准、评分骨架、采集任务。
4. 指标状态与快照语义：`exact/censored/missing/unsupported/unauthorized/stale/invalid`；缺失不当 0；历史快照不覆盖。
5. 采集任务管线：账号/文章/指标采集任务支持暂停、恢复、重试，失败不重复入库，单来源异常不影响其他来源。
6. 数据质量与追溯：来源许可审核、授权记录、原始记录留痕（过滤凭据/令牌、保留期限）、数据质量报告。
7. 脱敏与合规：过滤凭据/令牌；不绕过登录/验证码/访问控制；不购买来源不明数据包。

**不在本变更范围**：不实现排行榜、百分位评分算法、用户系统、竞品监控、前端 MVP；不删除或替换既有 `accounts`/`articles` 表结构；不实现具体公开页面抓取器。

## Capabilities

### New Capabilities

- `collectors`：自建可插拔数据源适配器框架。

### Modified Capabilities

- `data-providers`：从“统一第三方数据源接入”升级为“统一自建数据源接入框架”，第三方供应商适配器不再是默认依赖；新增指标状态、来源追溯、原始记录留存、缺失≠0 要求。
- `data-ingestion`：从“第三方同步采集”升级为“自主数据建设的采集引擎”（任务管线、质量校验、历史快照、每日聚合、熔断与限流、授权边界）。

## Impact

- 后端：新增 `backend/app/collectors/`；`app/db/models_selfhosted.py` + 迁移 `0009`；`app/services/{import_pipeline,collection_pipeline,data_sources,authorization,data_quality,quality_report,vendor_bridge}.py`；`app/repositories/selfhosted.py`。
- 数据库：仅增量表，不改既有 `wechat_accounts`/`wechat_articles` 主键语义。
- 合规：来源许可审核、授权撤销处置、原始记录保留期限。
- 无前端变更、无第三方 API 默认调用。
