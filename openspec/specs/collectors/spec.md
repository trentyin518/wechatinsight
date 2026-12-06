# collectors Specification

## Purpose

定义与第三方供应商解耦、可插拔的自建数据源适配器框架：业务层只依赖统一 `DataProvider` 接口，数据来自公开合规采集、运营者/机构授权导入、官方授权与合作机构；适配器输出统一内部结构，缺失用 `null`、指标带数据质量状态，并保留来源、观察时间与授权引用以便追溯。

## Requirements

### Requirement: 自建数据源适配器接口

系统 MUST 定义一个可插拔的 `DataProvider` 抽象接口，至少包含发现账号、获取账号资料、发现文章、获取授权指标四类操作；业务层与 API 层 MUST 只依赖该接口，MUST NOT 直接调用任何第三方 HTTP 接口或 SDK 作为默认数据获取方式。

#### Scenario: 业务层通过自建适配器获取数据
- **WHEN** 系统需要某账号的文章索引
- **THEN** 通过已注册的 `DataProvider` 适配器（公开采集 / 运营者导入 / 官方授权 / 合作机构）获取，而不是直接请求第三方供应商

#### Scenario: 更换或新增来源无需改业务代码
- **WHEN** 新增一种合规数据来源适配器
- **THEN** 业务层与 API 层无需修改，仅在 `collectors/registry.py` 注册新适配器

### Requirement: 统一内部结构与缺失语义

所有适配器 MUST 输出统一内部结构（来源、来源账号 ID、文章 ID、观察时间、指标、数据质量、授权引用）；缺失字段 MUST 用 `null` 表示，MUST NOT 用 `0` 或空字符串替代未知值；时间 MUST 为带时区时间戳；每个指标 MUST 携带状态（`exact`/`censored`/`missing`/`unsupported`/`unauthorized`/`stale`/`invalid`）。

#### Scenario: 来源未提供在看数
- **WHEN** 某来源响应中缺少在看数
- **THEN** 统一结构中的 `watching` 为 `null`，状态为 `unsupported` 或 `missing`，而不是 `0`

#### Scenario: 区间展示值
- **WHEN** 公开页面显示阅读「10 万+」
- **THEN** 系统记录为 `censored` 状态并保存上下界，不伪造精确数值

### Requirement: 来源映射与去重

系统 MUST 用平台内部 ID 作为主键，并通过 `account_source_mappings` 记录 `(source_type, source_account_id)` 到内部账号的映射，唯一约束 `UNIQUE(source_type, source_account_id)`；文章去重 MUST 基于稳定文章 ID 或规范化 URL，MUST NOT 仅凭标题判断重复。

#### Scenario: 同一来源账号重复命中
- **WHEN** 同一来源账号被多次发现
- **THEN** 复用已有内部账号并更新映射，不新建账号

#### Scenario: 相同文章多种 URL
- **WHEN** 两个来源返回指向同一文章的规范化 URL
- **THEN** 识别为同一文章，不重复入库

### Requirement: 原始记录留存与合规

系统 MUST 将经审核且允许保留的原始响应记录到 `raw_source_records`，MUST 过滤凭据、Cookie、令牌与不必要的个人信息，并 MUST 设置保留期限（`retention_until`），MUST NOT 无限期保存原始响应。

#### Scenario: 保存原始响应
- **WHEN** 适配器获得一次来源响应
- **THEN** 写入的原始记录不含凭据/令牌，且带保留到期时间

### Requirement: 来源授权边界

系统 MUST 以来源为单位记录许可/授权（`data_sources` / `data_authorizations`），未核实依据 MUST NOT 标记「已授权」；授权过期或撤销后 MUST 暂停对应来源的数据采集并执行数据处置。

#### Scenario: 授权被撤销
- **WHEN** 某账号的授权被撤销
- **THEN** 依赖该授权的采集任务被暂停，且不再写入授权数据

### Requirement: 运营者/机构导入校验

系统 MUST 支持运营者/机构通过 CSV/文件导入，并 MUST 校验必填字段、时间时区、指标状态与授权引用；非法行 MUST 被跳过并记录错误，MUST NOT 导致整批失败。

#### Scenario: 导入含非法行
- **WHEN** 导入 CSV 中部分行缺少授权引用或字段非法
- **THEN** 跳过非法行并记录错误，合法行正常入库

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
