# Tasks

> 范围：把 xmedi/qovia 降级为可插拔采集通道，其输出写入自建模型（自有模型为权威）。不新增表、不改既有查询接线、不实现公开采集器/评分/前端。

## 1. vendor 采集通道适配器

- [x] 1.1 新增 `backend/app/collectors/vendor_sources/adapter.py`：`VendorCollectorAdapter(DataProvider)` 包装 `WeChatProvider`，实现 `discover_accounts/get_account_profile/discover_articles/get_authorized_metrics`，字段映射到统一内部结构
- [x] 1.2 新增 `build_vendor_adapter(vendor)`：延迟导入 `providers.registry.get_provider(vendor)`，避免循环依赖
- [x] 1.3 `backend/app/collectors/registry.py` 支持解析 `xmedi`/`qovia`（懒加载 vendor 适配器），`registered_sources()` 纳入 vendor；未知来源仍显式报错

## 2. 入库管线（vendor -> 自建模型）

- [x] 2.1 新增 `backend/app/services/vendor_bridge.py::persist_vendor_collection`：`get_or_create_source` + `store_raw_record`（脱敏/保留期限）
- [x] 2.2 账号按 `(source_type, source_account_id)` 复用、非空字段增量更新；创建时写 `monitoring_tier=L2`、`primary_provider=vendor` 与来源映射
- [x] 2.3 文章按 `normalize_url` 去重；指标经 `add_metric_snapshot` 写快照 + 各指标状态（缺失=NULL，不覆盖历史）
- [x] 2.4 新增 `collect_vendor_account`：采集资料+文章+指标并落库，返回 `{account_created, articles_created, snapshots}`

## 3. 管理端点

- [x] 3.1 `backend/app/api/v1/admin_selfhosted.py` 新增 `POST /admin/collect/vendor`（`vendor`/`account_key`/`page_size`/`fetch_metrics`），失败返回 502 并回滚

## 4. 测试与验收

- [x] 4.1 新增 `backend/tests/test_vendor_bridge.py`：用 FakeVendor（不触网）验证适配器映射、端到端落库、指标状态（缺失≠0）、幂等（重跑不重复账号/文章）
- [x] 4.2 全量测试：`cd backend && pytest -q` 全绿（179 passed）
- [x] 4.3 lint：新增/改动文件无 linter 错误

## Workflow follow-up

- 评审通过后归档本变更（`/opsx-archive`）。
- 归档后确认 `openspec/specs/collectors` 与 `openspec/specs/data-providers` 已合并本变更 ADDED 需求。
