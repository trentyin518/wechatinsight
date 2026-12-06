# Spec Delta

## ADDED Requirements

### Requirement: 第三方供应商作为可插拔采集通道

系统 MUST 支持将第三方数据供应商（如 xmedi / qovia）作为**可插拔采集通道**接入：供应商 MUST 被适配为统一的 `DataProvider` 接口并输出统一内部结构；其输出 MUST 经入库管线写入自建模型，业务层与产品数据模型 MUST NOT 直接依赖供应商的原始字段。

#### Scenario: 通过 vendor 通道采集并落库
- **WHEN** 通过 vendor 采集通道采集某账号（资料 + 文章 + 指标）
- **THEN** 数据被写入自建模型（来源映射 / 原始记录 / 指标快照 + 状态），而不是直接暴露供应商响应

#### Scenario: 替换或停用 vendor 不影响核心模型
- **WHEN** 需要替换或停用某个 vendor
- **THEN** 仅需调整采集通道，产品读取的自建模型与字段不需要改变

#### Scenario: vendor 缺失指标
- **WHEN** vendor 未返回在看/留言等指标
- **THEN** 自建模型中的对应指标为 `NULL` 且状态标记为 `missing`/`unsupported`，不得写为 `0`
