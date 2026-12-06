# Design

把 xmedi/qovia 从「事实上的产品数据模型」改为「可插拔采集通道」，自有模型为权威。

## 1. 分层与数据流

```text
vendor (xmedi/qovia, WeChatProvider)
        │  (search_accounts / get_account / get_articles / get_article_metrics)
        ▼
VendorCollectorAdapter(DataProvider)   # collectors/vendor_sources
        │  统一内部结构（ProviderAccount / ProviderArticle / AuthorizedMetrics）
        ▼
services.vendor_bridge.persist_vendor_collection
        │  get_or_create_source / upsert_source_mapping / store_raw_record
        │  upsert account/article（规范化 URL 去重） / add_metric_snapshot(+状态)
        ▼
自建模型（wechat_accounts / wechat_articles / article_metrics /
        metric_observations / account_source_mappings / raw_source_records）
```

关键：产品读取的是自建模型；vendor 字段只用于**采集**，通过统一结构隔离，换 vendor 不改核心模型。

## 2. 适配器（collectors/vendor_sources）

- `VendorCollectorAdapter(vendor, provider)` 实现 `DataProvider`：
  - `discover_accounts(keyword, page, page_size)` → `provider.search_accounts` → 映射；
  - `get_account_profile(account_key)` → `provider.get_account` → 映射；
  - `discover_articles(account_key, cursor, page_size, account_name)` → `provider.get_articles` → 映射；
  - `get_authorized_metrics(account_key, article_key)` → `provider.get_article_metrics(article_url)` → 映射为 `AuthorizedMetrics`。
- 字段映射：`provider/provider_account_id/provider_article_id/url/read_count/like_count/wow_count/...` → `source/source_account_id/source_article_id/article_url/reads/likes/watching/...`。
- `build_vendor_adapter(vendor)` 延迟导入 `providers.registry.get_provider(vendor)`，避免循环依赖。

## 3. 入库管线（services/vendor_bridge）

- 账号：按 `(source_type=vendor, source_account_id)` 查 `account_source_mappings` 复用；否则创建 `WechatAccount`（`monitoring_tier=L2`、`primary_provider=vendor`）并写映射；非空字段增量更新。
- 文章：按 `normalize_url(article_url)` 去重；无 URL 时回退 `content_hash`/`source_article_id`。
- 指标：`repo.add_metric_snapshot(...)` 写 `article_metrics` 快照并逐指标写 `metric_observations`（`exact/censored/missing/unsupported/...`），缺失为 `NULL` 不写 0，历史不覆盖。
- 原始记录：`repo.store_raw_record(...)` 脱敏（过滤凭据/令牌）并设保留期限。
- 幂等：账号/文章复用；`collect_vendor_account` 二次执行 `account_created=0`、`articles_created=0`。

## 4. 注册表与端点

- `collectors.registry.resolve("xmedi"|"qovia")` 懒加载 `build_vendor_adapter`；`registered_sources()` 包含 vendor。
- `POST /admin/collect/vendor {vendor, account_key, page_size, fetch_metrics}`：采集一个账号并落库，返回 `{account_created, articles_created, snapshots}`；vendor 未配置/失败返回 502。

## 5. 兼容与范围

- 不改既有 provider 查询接线；本变更为增量能力。
- 不新增表；复用 `selfhosted-data-foundation` 建立的自建模型。
- 评分/排行榜、前端、公开采集器留待后续变更。
