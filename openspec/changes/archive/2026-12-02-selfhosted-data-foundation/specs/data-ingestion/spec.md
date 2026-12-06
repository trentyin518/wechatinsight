# Spec Delta

## MODIFIED Requirements

### Requirement: 三类同步任务

系统 MUST 提供三类采集任务：账号资料更新、历史文章同步、文章指标更新；每个任务 MUST 记录类型、目标（账号或文章）、数据来源、创建/开始/结束时间、状态、重试次数、错误代码与（如适用）成本。采集 MUST 按来源独立运行，某一来源异常 MUST NOT 阻断其他来源的任务。

#### Scenario: 同步历史文章
- **WHEN** 调度触发某账号的历史文章同步
- **THEN** 系统按分页游标拉取文章并幂等写入，记录任务与来源

#### Scenario: 更新文章指标
- **WHEN** 调度触发文章指标更新
- **THEN** 系统为该文章追加新的指标快照

#### Scenario: 单来源异常隔离
- **WHEN** 某一数据来源连续失败
- **THEN** 仅暂停该来源的任务（熔断），其余来源采集照常进行

## ADDED Requirements

### Requirement: 历史快照不覆盖

系统 MUST 保留指标历史快照，MUST NOT 用最新值覆盖旧快照；同一文章在不同观察时间的读数 MUST 作为多条快照保存；未知指标 MUST 保留 `NULL` 及缺失原因，MUST NOT 当作 `0` 参与后续聚合。

#### Scenario: 同一文章多次观察
- **WHEN** 同一文章在 10:00 读数 12000、18:00 读数 18000
- **THEN** 保存两条快照，而不是覆盖为 18000

#### Scenario: 缺失指标聚合
- **WHEN** 某日部分文章缺失在看数
- **THEN** 聚合时不把缺失当作 0，并在 `data_coverage` 中记录覆盖度

### Requirement: 原始记录留存

系统 MUST 为采集结果保留经审核且允许保留的原始记录（`raw_source_records`），MUST 过滤凭据、Cookie、令牌与不必要的个人信息，MUST 设置保留期限并支持到期清理；原始数据与计算结果 MUST 分开保存。

#### Scenario: 原始记录超期
- **WHEN** 原始记录达到保留到期时间
- **THEN** 系统可清理该记录而不影响已计算/已入库的指标

### Requirement: 每日聚合与数据覆盖

系统 MUST 依据快照计算账号每日聚合（`account_daily_metrics`），并 MUST 记录 `data_coverage`；无法确认完整性的总量 MUST 标记为不完整或不计算，MUST NOT 伪造完整总量。

#### Scenario: 计算每日聚合
- **WHEN** 某账号当日有文章与指标快照
- **THEN** 系统写入当日 `article_count`、`avg_reads` 等聚合值并记录覆盖度

### Requirement: 数据质量校验与熔断

系统 MUST 在入库前执行质量校验：来源内账号 ID 唯一、文章按稳定 ID/规范化 URL 去重、阅读量下降不覆盖历史、点赞数大于阅读数标记异常、发布时间异常检查时区与来源、数据过期标记 `stale`、来源冲突保留多来源原始记录。来源连续失败 MUST 触发熔断以避免反复请求。

#### Scenario: 点赞大于阅读
- **WHEN** 某快照点赞数大于阅读数
- **THEN** 系统标记该记录为异常并结合来源定义复核，而不是静默入库

#### Scenario: 来源熔断
- **WHEN** 同一来源连续多次失败
- **THEN** 系统暂停该来源任务并记录熔断状态
