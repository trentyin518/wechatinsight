# data-providers Specification

## Purpose

统一第三方微信公众号数据源接入方式，使业务逻辑只依赖标准化接口与数据契约，从而在供应商之间可替换、可比较、可限流，并保证数据来源与可信度可追溯。

## Requirements

### Requirement: 统一数据源接口

系统 MUST 定义一个统一的、可插拔的数据源接口（`DataProvider` / `WeChatProvider`），至少包含公众号搜索、账号资料获取、历史文章获取、文章互动指标获取四类操作；业务层与 API 层 MUST 只依赖该接口，MUST NOT 直接调用任何供应商的 HTTP 接口或 SDK。默认数据来源 MUST 为自建适配器（公开采集 / 运营者授权导入 / 官方授权 / 合作机构），MUST NOT 将 Qovia 或其他第三方数据 API 作为基础依赖；第三方供应商适配器 MUST 保留为可插拔且默认不启用，仅在显式启用并单独评估合法性、授权、成本与退出方案后使用。

#### Scenario: 业务层通过接口获取数据
- **WHEN** API 需要一个公众号的历史文章
- **THEN** 系统通过当前配置的 `DataProvider` 实现获取数据，而不是直接请求供应商地址

#### Scenario: 默认不依赖第三方 API
- **WHEN** 系统未显式启用任何第三方供应商且未配置其密钥
- **THEN** 搜索/详情等查询只读本地已入库数据，系统正常运行，不因缺少第三方密钥而失败

#### Scenario: 更换供应商无需改动业务代码
- **WHEN** 平台把首选供应商替换为另一家已实现的适配器
- **THEN** 业务层、API 层与前端代码不需要修改

#### Scenario: 更换或新增来源无需改动业务代码
- **WHEN** 平台新增一种自建来源适配器或替换实现
- **THEN** 业务层、API 层与前端代码不需要修改

### Requirement: 标准化数据契约

每个适配器 MUST 将原始响应转换为统一的账号、文章、指标结构，并保留 `source`/`provider` 标识；缺失字段 MUST 用 `null` 表示，禁止用 `0` 或空字符串替代未知值；所有时间 MUST 以带时区时间戳表示；每个指标 MUST 携带数据质量状态（`exact`/`censored`/`missing`/`unsupported`/`unauthorized`/`stale`/`invalid`），区间/右删失值 MUST 保存上下界而非伪造精确值。

#### Scenario: 供应商未提供某指标
- **WHEN** 来源响应中缺少在看数
- **THEN** 标准化指标里的 `watching` 为 `null`，状态为 `unsupported`/`missing`，而不是 `0`

#### Scenario: 时间字段带时区
- **WHEN** 适配器解析文章发布时间
- **THEN** 输出的 `published_at` 为带时区的时间戳

#### Scenario: 区间展示值
- **WHEN** 来源显示「10 万+」
- **THEN** 指标记录为 `censored` 并保存上下界，不转换为精确整数

### Requirement: 账号与文章去重与供应商映射

系统 MUST 使用平台内部 ID 作为主键，并通过供应商映射表记录 `(provider, provider_account_id)` 到内部账号的对应关系；文章去重 MUST 基于规范化 URL 与供应商可靠标识，MUST NOT 仅凭标题判断重复。

#### Scenario: 同一供应商账号多次搜索命中
- **WHEN** 同一公众号通过同一供应商被重复搜索到
- **THEN** 系统复用已有内部账号 ID，并更新映射而不是新建账号

#### Scenario: 同一文章 URL 形式不同
- **WHEN** 两个来源返回指向同一文章的规范化 URL
- **THEN** 系统识别为同一文章，不重复入库

### Requirement: 调用约束与错误隔离

供应商适配器 MUST 执行超时控制、重试与限流，并 MUST NOT 将第三方原始错误、密钥或内部信息透传给调用方；调用失败 MUST 返回可识别的数据源不可用状态。

#### Scenario: 供应商超时
- **WHEN** 第三方 API 在超时时间内未返回
- **THEN** 适配器按配置重试，最终向上返回数据源不可用，而不是原始异常

#### Scenario: 供应商额度耗尽
- **WHEN** 第三方 API 返回额度耗尽
- **THEN** 系统记录该调用为失败并计入用量，且向前端返回明确的降级状态

### Requirement: 第三方供应商仅作采集通道、自有模型为权威

系统 MUST 将第三方供应商（如 xmedi / qovia）视为 acquisition channel 而非产品数据模型：供应商输出 MUST 经统一 `DataProvider` 结构与入库管线写入自建模型（来源映射、原始记录、指标快照 + 状态）；产品查询 MUST 读取自建模型。供应商字段与自建模型之间 MUST 通过映射隔离，MUST NOT 让核心模型依赖某一供应商的具体字段。

#### Scenario: 产品读取自建模型
- **WHEN** 产品需要某账号的文章与指标
- **THEN** 读取的是自建模型（`wechat_accounts` / `wechat_articles` / `article_metrics` 等），而非实时供应商响应

#### Scenario: vendor 仅提供采集数据
- **WHEN** 通过 vendor 采集到账号与文章
- **THEN** 数据先落到自建模型并记录来源（`data_providers` / `account_source_mappings` / `raw_source_records`），产品不直接依赖 vendor 结构
