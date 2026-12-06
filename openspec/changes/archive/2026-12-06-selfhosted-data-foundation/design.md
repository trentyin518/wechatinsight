# Design

将项目实现方案从「第三方数据 API 为主」改为「自建数据建设优先」。本设计以 V1.1 Sprint 1（数据基础设施）为可落地范围，后续阶段作为路线图。

## 1. 核心决策

1. 采集服务与业务 API 分离：用户查询只读已入库数据，不依赖同步采集任务。
2. 所有指标保留来源与观察时间：不覆盖历史快照，不把未知值转换为 0；缺失用 `NULL`。
3. 竞争力使用同行业 Percentile（算法留至后续变更；本变更建 `account_scores`/`category_benchmarks` 骨架）。
4. 公开数据与授权数据分层管理：记录使用权、范围、有效期、撤销；撤销后暂停采集。
5. 先做 1,000 重点账号，再扩展 10 万账号。

## 2. 数据源分层与适配器

| 分层 | 来源 | 做法 |
|---|---|---|
| L1 公开信息基础库 | 合规公开页面信息 | `collectors/public_sources` 边界 + 映射（先做来源/许可审查） |
| L2 重点监测库 | 试点账号文章/公开指标 | `public_sources` + 调度频率建议 |
| L3 运营者直接授权 | 运营者/MCN/媒体授权、CSV 导出 | `collectors/operator_import`（CSV 导入与校验）+ `official_authorized`（占位） |
| 合作机构 | 明确协议的服务商 | `collectors/partner_import`（占位） |
| 第三方供应商 | Qovia/极媒等 | 保留 `collectors/vendor_sources`，**默认不启用**（`services/vendor_bridge.py` 开关） |

统一内部结构：`source / source_account_id / article_id / observed_at / metrics / data_quality / authorization_id`；缺失为 `null`，状态区分 `exact/censored/missing/unsupported/unauthorized/stale/invalid`。

## 3. 数据模型（增量迁移 `0009_selfhosted_data_foundation`，不动既有主表）

新增/补充表：`account_source_mappings`（`UNIQUE(source_type, source_account_id)`）、`data_authorizations`、`raw_source_records`（`retention_until`）、`metric_observations`（`value_status` + 上下界）、`account_daily_metrics`（`data_coverage`）、`categories`/`account_categories`、`category_benchmarks`、`account_scores`。来源登记复用 `data_providers`，采集任务复用 `sync_jobs`，指标快照复用 `article_metrics`。详见 `backend/app/db/models_selfhosted.py`。

## 4. 采集任务管线

```text
账号库 -> 调度 -> 来源适配器 -> 公开/授权数据 -> 原始留存 -> 映射清洗
       -> 质量校验 -> 历史快照 -> 日级聚合 -> (基准/评分) -> API/前端
```

原则：来源独立适配；可暂停/恢复/重试；失败不重复入库；原始与计算分开；单来源异常隔离；采集前检查许可/规则/法律。

## 5. 技术路线

FastAPI + Python Worker（复用现有）；PostgreSQL（Neon）增量迁移；V1.1 建议的 Celery/Redis 视部署条件后续切换。部署复用 ECS（`wechat-api.service` / `wechat-worker.service`）。

## 6. 质量、合规与监控

质量：来源内账号 ID 唯一、文章稳定 ID/规范化 URL 去重、阅读下降不覆盖、点赞>阅读标记异常、过期 `stale`、来源冲突保留多来源、授权过期暂停。熔断：连续失败暂停来源。原始记录：过滤凭据/令牌、保留期限、访问受限；不购买来源不明数据。监控：成功采集数、发现文章数、成功率、响应时间、队列积压、单账号成本、异常比例。

## 7. 阶段划分

| 阶段 | 内容 | 本变更 |
|---|---|---|
| 一 数据基础设施 | 核心表、DataProvider、采集边界、任务管线、质量报告 | ✅ |
| 二 采集引擎 | 正式适配器、增量发现、快照、原始保存、重试 | 已具备 |
| 三 评分引擎 | 分类、30/90/180 指标、Percentile、可信度 | ⏭️ 后续 |
| 四 前端 | 首页/搜索/排行榜/详情/行业 | ⏭️ 后续 |
| 五 竞品监控与用户 | 注册、关注、竞品组、提醒 | ⏭️ 后续 |
| 六 规模化 | 10 万账号、授权合作、压力测试、合规审查 | ⏭️ 后续 |
