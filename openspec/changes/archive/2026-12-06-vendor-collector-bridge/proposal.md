# Proposal

## Why

`selfhosted-data-foundation` 变更建立了自建数据基础（collectors / 快照 / 授权 / 聚合 / 评分骨架），但第 6 节明确「不改动线上接线」——线上产品仍直接走 xmedi/qovia，vendor 的输出结构仍是事实上的产品数据模型。这带来 vendor 锁定：产品字段、查询、去重都耦合在 vendor 响应上，换 vendor 或停用 vendor 会牵连核心模型。

本变更把 xmedi/qovia **降级为“可插拔采集通道”**：它们实现统一的 `DataProvider` 接口，其输出经入库管线写入自建模型（来源映射 / 原始记录 / 指标快照 + 状态）。**自有模型成为权威**，vendor 只是 acquisition channel——为后续停用/替换 vendor、接入合规公开采集或运营者授权铺路，且不改变核心数据模型。

## What Changes

- 新增 `collectors/vendor_sources`：`VendorCollectorAdapter` 把既有 `WeChatProvider`（xmedi/qovia）包装成统一 `DataProvider`，输出统一内部结构（`source/source_account_id/source_article_id/...`）。
- `collectors/registry` 支持解析 `xmedi`/`qovia` 为 vendor 采集通道（懒加载，需 provider 已配置）。
- 新增 `services/vendor_bridge`：把 vendor 采集结果写入自建模型——账号按 `(source_type, source_account_id)` 复用、文章按规范化 URL 去重、指标经 `add_metric_snapshot` 写快照 + 各指标状态（缺失≠0、不覆盖历史）、原始记录脱敏留存。
- 新增管理端点 `POST /admin/collect/vendor`：通过 vendor 采集通道采集一个账号（资料 + 文章 + 指标）并写入自建模型。

**不在本变更范围**：不改动前端；不删除既有 provider 的查询接线（vendor 仍可被现有搜索使用）；不实现公开网页采集器；不实现评分/排行榜（后续变更）。

## Capabilities

### New Capabilities

<!-- 无新增能力；vendor 通道并入既有 collectors 能力。 -->

### Modified Capabilities

- `collectors`: 新增「第三方供应商作为可插拔采集通道」要求——vendor 实现统一 `DataProvider`，其输出写入自建模型，业务/产品不直接依赖 vendor 字段。
- `data-providers`: 新增「第三方供应商仅作采集通道、自有模型为权威」要求——vendor 输出必须经统一结构与入库管线落库，产品读取自建模型。

## Impact

- **后端**：新增 `collectors/vendor_sources/`、`services/vendor_bridge.py`；`collectors/registry.py` 支持 vendor 解析；`api/v1/admin_selfhosted.py` 新增 `/admin/collect/vendor`。
- **数据模型**：无新表；写入既有自建模型（`wechat_accounts` / `wechat_articles` / `article_metrics` / `metric_observations` / `account_source_mappings` / `raw_source_records` / `data_providers`）。
- **兼容性**：既有 provider 查询接线不变；新增路径为增量，可独立测试（不触网）。
