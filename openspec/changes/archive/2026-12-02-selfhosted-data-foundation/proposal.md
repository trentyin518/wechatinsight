# Proposal

## Why

V1.0 架构将 Qovia / 极媒等第三方数据 API 作为基础数据源。现有的运行线索证实这带来两个问题：搜索/详情请求与第三方调用耦合，供应商故障或限流会导致后端连接池被占用、接口长时间无响应（HTTP 000 / 500）；且产品核心资产不受自己掌控——历史数据、行业排名与数据可信度都依赖第三方，不可迁移、不可稳定长期使用。

V1.1 设计文档要求：**默认不将 Qovia 或其他第三方数据 API 作为基础依赖**，改为「公开信息自建监测 + 公众号运营者直接授权」的自主数据建设模式。产品核心资产应当是自主积累的历史数据、可信的数据治理体系和同行业百分位评价算法；第三方 API 未来如确有需要，应保持可插拔，不改变核心数据模型。

## What Changes

本变更实现 V1.1 第一阶段（Sprint 1：数据基础设施），建立「不依赖第三方 API」的自主数据基础：

1. **统一自建数据源适配器（`collectors/`）**：定义 `DataProvider` 抽象接口（发现账号、获取账号资料、发现文章、获取授权指标）；适配器输出统一内部结构，字段缺失用 `null`，不以 `0` 替代未知值，带时区时间戳。
2. **三类非第三方 API 的数据接入边界**：
   - `public_sources`：合规公开信息采集适配器边界（先完成来源与许可审查，不绑定具体平台接口）；
   - `official_authorized`：官方授权数据适配器（占位，不默认启用）；
   - `operator_import`：运营者/机构 CSV/文件导入及校验；
   - `partner_import`：合作机构授权导入占位。
   第三方供应商适配器保留但**不作为默认依赖**（可插拔，需单独启用）。
3. **新数据模型（增量 Alembic 迁移，不动既有表）**：`data_sources`、`raw_source_records`、`data_authorizations`、`categories`、`account_categories`、`account_daily_metrics`、`category_benchmarks`、`account_scores`、`collection_tasks`、`collection_logs`，并为 `accounts`/`articles` 增加来源映射、指标状态、监测分层（L1/L2/L3）字段。
4. **指标状态与快照语义**：`reads/likes/watching/comments/shares/article_count` 分别记录 `exact/censored/missing/unsupported/unauthorized/stale/invalid` 状态；缺失不当作 0；历史快照不覆盖。
5. **采集任务管线**：账号/文章/指标采集任务（基于现有 FastAPI 后端 + 工作进程，V1.1 提供的 Celery/Redis 路线视部署条件是否切换）；任务支持暂停、恢复、重试，失败不产生重复记录；单来源异常不影响其他来源。
6. **数据质量与追溯**：来源许可审核、授权记录（授权主体、范围、有效期、撤销状态）、原始记录留痕（过滤凭据/令牌、设置保留期限）、数据可信度评分（覆盖率/来源可靠性/新鲜度/样本数）。
7. **脱敏与合规**：原始记录过滤凭据、Cookie、令牌；不绕过登录/验证码/访问控制；不购买来源不明的数据包。

**不在本变更范围**：不实现排行榜、百分位评分算法、用户系统、竞品监控列表、前端 MVP；不删除或替换既有 `accounts`/`articles` 表结构；不实现具体公开页面抓取器（合规审查后进入后续变更）。**本变更不修改线上第三方 provider（xmedi/qovia）的注册与接线**；自建数据基础与第三方 provider 完全解耦，不依赖其即可运行。V1.1 后续阶段（评分、排行榜、前端、竞品监控）将以独立变更继续。

## Capabilities

### New Capabilities

- `collectors`：自建可插拔数据源适配器框架（`DataProvider` 接口 + public_sources / official_authorized / operator_import / partner_import 四类适配器）。

### Modified Capabilities

- `data-providers`：将“统一第三方数据源接入”升级为“统一自建数据源接入框架”，第三方供应商适配器不再是默认依赖；新增指标状态、来源追溯、原始记录留存、缺失≠0 的要求。
- `data-ingestion`：从“第三方同步采集”升级为“自主数据建设的采集引擎”（任务管线、质量校验、历史快照、授权边界、每日聚合、熔断与限流）。

## Impact

- **后端**：新增 `backend/app/collectors/`；`app/db/models.py` 新增/增量表（Alembic）；`app/repositories/` 新增来源映射、授权、快照、状态、任务仓库；`worker/` 增加采集任务与质量报告；第三方 provider 不再由 `get_db`/业务默认调用。
- **数据库**：仅增量表，不改既有 `wechat_accounts`/`wechat_articles` 主键语义，避免破坏已有数据。
- **合规**：数据来源许可审核记录；授权撤销后暂停相关数据采集并执行处置；原始记录有保留期限。
- **无前端变更、无第三方 API 调用**。
