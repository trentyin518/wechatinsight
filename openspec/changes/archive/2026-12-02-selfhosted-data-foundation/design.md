# Design

基于 `WeChat_Insight_V1.1.md` / `WeChat_Insight_技术架构与实施方案_V1.1.md`，将项目实现方案从「第三方数据 API 为主」改为「自建数据建设优先」。本设计以 V1.1 Sprint 1（数据基础设施）为本变更可落地范围，并将后续阶段作为路线图预留（另起变更）。

## 1. 核心决策（写入技术规范的五项）

1. **采集服务与业务 API 分离**：用户查询（搜索、详情、榜单）不得依赖同步采集任务；查询只读已入库数据。
2. **所有指标保留来源与观察时间**：不覆盖历史快照，不把未知值转换为 0；缺失用 `NULL`，精确值/区间值分别标记。
3. **竞争力使用同行业 Percentile**（留至后续变更实现算法；本变更仅建立 `account_scores` / `category_benchmarks` 表的骨架）。
4. **公开数据与授权数据分层管理**：记录使用权、范围、有效期、撤销和数据处置规则；`data_authorizations` 撤销后暂停相关采集。
5. **先做好 1,000 个重点账号，再扩展 10 万账号**：本变更先建立 100 个测试账号的合规试采集/授权导入能力与数据质量报告。

## 2. 数据源分层与适配器（替代第三方 API）

V1.1 要求「不将 Qovia 或其他第三方数据 API 作为基础依赖」，并保留「可插拔」后门。按优先级实现：

| 分层 | 来源 | 本变更做法 | 状态 |
|---|---|---|---|
| L1 公开信息基础库 | 合规公开页面信息（名称、头像、简介、文章索引、公开互动） | `collectors/public_sources`：定义适配器边界与映射，完成来源/许可审查后接入 | 接入边界，不绑定具体平台接口 |
| L2 重点监测库 | 试点账号（1,000）的文章发现与公开指标 | `collectors/public_sources` + 每 3 天文章发现、每 7 天账号基础信息调度（频率仅建议，受平台规则限制） | 任务管线骨架 |
| L3 运营者直接授权 | 运营者/MCN/媒体机构授权后台指标、CSV 导出 | `collectors/operator_import`（CSV/文件导入与校验）；`collectors/official_authorized`（占位） | 接入 + 校验 |
| 合作机构授权 | 明确协议的 MCN/服务商数据 | `collectors/partner_import`（合同验证占位） | 占位 |
| 第三方供应商 | Qovia / 极媒等 | 保留现有适配器，但**不作为默认依赖**，需单独启用并单独评估合法性/授权/成本/退出 | 保留、不默认启用 |

统一内部输出结构（内部规范，不代表任何平台响应）：
```json
{
  "source": "public_sources|operator_import|official_authorized|partner_import",
  "source_account_id": "...",
  "article_id": "...",
  "observed_at": "2026-...Z",
  "metrics": { "reads": 12000, "likes": 320, "watching": 180, "comments": null, "shares": null },
  "data_quality": { "reads_status": "exact", "comments_status": "unsupported", "shares_status": "unsupported" },
  "authorization_id": null
}
```

## 3. 数据模型（增量 Alembic 迁移，不动既有 `accounts`/`articles` 主表结构）

### 新增表（本变更落地）
- `data_sources`：来源类型、来源名称、许可依据、可用字段、使用限制、保留期限、状态。不得无证据标记「已授权」。
- `account_source_mappings`：`(account_id, source_type, source_account_id, source_url, verified_at)`，唯一 `UNIQUE(source_type, source_account_id)`。
- `data_authorizations`：`account_id, grantor, source_type, authorization_type, granted_scopes, granted_at, expires_at, revoked_at, evidence_reference, status`；支持过期、撤销、用途限制、数据处置。
- `raw_source_records`：`source_id, request_id, payload, fetched_at, payload_hash, retention_until`；过滤凭据/令牌/个人信息，不得无限期保存。
- `article_metric_snapshots`（若不存在则补充）：快照保留历史，不覆盖；`source_id`, `authorization_id`, `observed_at`, `reads/likes/watching/comments/shares`, `raw_payload_id`。
- `metric_observations`：`snapshot_id, metric_name, value_numeric, value_status (exact|censored|missing|unsupported|unauthorized|stale|invalid), lower_bound, upper_bound, source_observed_at`。
- `account_daily_metrics`：`account_id, metric_date, article_count, total_reads, avg_reads, avg_likes, avg_watching, total_comments, total_shares, data_coverage`；缺失不当作 0。
- `categories` / `account_categories`：一个账号多个分类，含 `confidence`, `source`, `is_primary`, `verified_at`。
- `category_benchmarks`：`category_id, period_type, period_start, metric_name, sample_size, p25/p50/p75/p90/p95/p99, algorithm_version, calculated_at`。
- `account_scores`：评分历史，含 `overall_percentile`, `reach_percentile`, `engagement_percentile`, `activity_percentile`, `stability_percentile`, `trend_percentile`, `coverage_score`, `confidence_level`, `sample_size`, `algorithm_version, calculated_at`。
- `collection_tasks` / `collection_logs`：任务类型、目标对象、调度/开始/结束时间、状态、重试、错误码、耗时、成本；支持唯一任务键、暂停、恢复、重跑。

### 对既有表的增量（不破坏既有主键）
- `accounts`：增加 `monitoring_tier` (L1/L2/L3)、`account_uid` (UUID)、`first_seen_at`、`last_seen_at`；来源映射通过 `account_source_mappings` 关联。
- `articles`：增加 `article_uid` (UUID)、`content_hash`；去重基于稳定文章 ID 或规范化 URL，不只凭标题。

### 指标状态（六项核心指标）
`reads / likes / watching / comments / shares / article_count`，状态区分 `exact / censored / missing / unsupported / unauthorized / stale / invalid`；`0` 代表确实为零，`NULL` 代表没有可用值，二者不得混用；`10 万+` 记为区间/右删失数据，不伪造精确值。

## 4. 采集任务管线与调度（V1.1 3.3/3.4/3.5）

```text
账号库 -> 任务调度器 -> 数据来源适配器 -> 公开账号信息 / 公开文章索引 / 运营者授权数据
        -> 原始记录留存 -> 字段映射与清洗 -> 质量校验 -> 历史快照 -> 日级聚合 -> 行业基准与评分 -> API/前端
```

原则：每种来源独立适配；任务可独立运行、暂停、恢复；失败可重试且不重复入库；原始数据与计算结果分开；一个来源异常不影响其他来源；采集前检查来源许可、平台规则和适用法律。

建议调度频率（仅内部建议，服从平台规则/授权/配额）：
- 账号基础信息：L1 每 30 天；L2 每 7 天；L3 按授权能力。
- 新文章发现：L1 每 3 天；L2 每 6 小时；L3 按授权能力。
- 公开文章指标：L1 允许样本低频采样；L2 每日或分阶段。
- 评分更新：L1 每周；L2 每日。

重点账号动态调度优先级（内部资源分配，不突破授权/平台限制）：
`Priority = 0.4P + 0.3T + 0.2U + 0.1R`（P 影响力、T 热度、U 用户关注、R 更新需求，归一化 0–100）。

## 5. 技术路线与部署（沿用现有环境）

- 后端：FastAPI + Python Worker（已有）；V1.1 建议 Celery/Redis 路线，视部署条件是否在后续变更切换，本变更先复用现有工作进程。
- 数据库：Neon PostgreSQL（已有）；增量 Alembic 迁移。
- 前端：无变更（留至后续）。
- 部署：现有阿里云 ECS；API `wechat-api.service`、Worker `wechat-worker.service`；目录沿用 `/opt/wechat-insight/backend`，新增 `collectors/`、`scoring/`（骨架）。

### 目录增量
```text
backend/
  app/
    collectors/
      base.py            # DataProvider 抽象接口
      public_sources/
        adapter.py
        mapper.py
      official_authorized/
        client.py (占位)
        adapter.py (占位)
        mapper.py
      operator_import/
        csv_importer.py
        validation.py
        mapper.py
      partner_import/
        contract_validation.py (占位)
        adapter.py (占位)
      registry.py
    scoring/             # 骨架（Percentile 算法留至后续变更）
```

## 6. 数据质量、合规与监控（本变更落地）

校验：账号重复（同一来源账号 ID 唯一）、文章重复（稳定 ID/规范化 URL）、阅读量下降不覆盖历史、点赞大于阅读标记异常、发布时间异常检查、数据过期标记 stale、数据缺失保留 NULL + 原因、来源冲突保留多来源原始记录、授权过期暂停采集。

熔断：连续失败的来源暂停任务，避免反复请求。

原始记录合规：过滤凭据/令牌；设置保留期限；限制访问权限；不得购买来源不明数据包；不绕过登录/验证码/访问控制；不把公开可访问误认为可无限制抓取与商业销售。

监控指标：每日成功采集账号数、发现文章数、指标采集成功率、来源响应时间、任务队列积压、数据更新时间、单账号采集成本、数据异常比例。

## 7. 评分与排行榜（留至后续变更）

V1.1 定义的百分位算法、五维竞争力、可信度评分、行业基准、排行榜 API（`/rankings`、`/accounts/{id}/scores`）属于 Sprint 2–5，不在本变更落地。本变更仅建立 `account_scores` / `category_benchmarks` 表骨架与字段语义，为后续变更预留。

## 8. 阶段划分（本变更 = 阶段一 Sprint 1）

| 阶段 | 内容 | 本变更 |
|---|---|---|
| 阶段一 数据基础设施 | 核心表、DataProvider 接口、采集边界、任务管线、数据质量报告（100 测试账号） | ✅ 落地 |
| 阶段二 自建数据接入与采集引擎 | 正式适配器、文章增量发现、指标快照、原始保存、重试质量检测 | 部分落地（骨架） |
| 阶段三 行业分类与评分引擎 | 分类、30/90/180 天指标、Percentile、可信度、算法版本 | ⏭️ 后续变更 |
| 阶段四 核心前端 | 首页、搜索、排行榜、详情、行业分析 | ⏭️ 后续变更 |
| 阶段五 竞品监控与用户系统 | 注册、关注、竞品组、指标变化提醒 | ⏭️ 后续变更 |
| 阶段六 规模化与上线 | 扩展至 10 万账号、授权合作、压力测试、合规审查 | ⏭️ 后续变更 |
