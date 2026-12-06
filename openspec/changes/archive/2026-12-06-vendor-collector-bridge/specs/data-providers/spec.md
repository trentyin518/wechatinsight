# Spec Delta

## ADDED Requirements

### Requirement: 第三方供应商仅作采集通道、自有模型为权威

系统 MUST 将第三方供应商（如 xmedi / qovia）视为 acquisition channel 而非产品数据模型：供应商输出 MUST 经统一 `DataProvider` 结构与入库管线写入自建模型（来源映射、原始记录、指标快照 + 状态）；产品查询 MUST 读取自建模型。供应商字段与自建模型之间 MUST 通过映射隔离，MUST NOT 让核心模型依赖某一供应商的具体字段。

#### Scenario: 产品读取自建模型
- **WHEN** 产品需要某账号的文章与指标
- **THEN** 读取的是自建模型（`wechat_accounts` / `wechat_articles` / `article_metrics` 等），而非实时供应商响应

#### Scenario: vendor 仅提供采集数据
- **WHEN** 通过 vendor 采集到账号与文章
- **THEN** 数据先落到自建模型并记录来源（`data_providers` / `account_source_mappings` / `raw_source_records`），产品不直接依赖 vendor 结构
