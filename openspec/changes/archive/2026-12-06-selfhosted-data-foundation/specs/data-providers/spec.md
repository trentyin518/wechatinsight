# Spec Delta

## MODIFIED Requirements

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
