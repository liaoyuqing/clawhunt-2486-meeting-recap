# 设计说明（S5-OPS-035）

## 目标

把内部已生效的会议总结改写成对外回顾稿，同时保证闭门内容与商业敏感字段在进入模型之前就被系统移除，而不是依赖模型自觉。输出是 L2 草稿，进入复核队列，永不直接发送。

## 门禁顺序

1. 草稿不存在或 deleted_at 非空 → 404 DRAFT_NOT_FOUND。
2. status != effective → 409 DRAFT_NOT_EFFECTIVE。
3. meeting_type == closed_door → 409 CLOSED_DOOR_NO_RECAP。

先判生效再判闭门：未生效草稿即使会议类型是闭门，也按未生效处理；这样调用方拿到的是"草稿还没生效"这一更前置的事实。闭门判定在脱敏与调用之前，gateway.requests 保持为空。

## 脱敏不变量

- 闭门分段（confidential=true）不进入 payload 的 segments。
- 只要条目的 source_segment_ids 含任一闭门分段，整条删除；同时引用公开与闭门分段的条目也不再保留，策略是宁可少留也不泄漏上下文。
- 因此模型可见的 payload 是字段白名单（draft_id、org_id、site_id、meeting_type、title、held_at、visibility、segments、items、speakers），items 只含公开来源条目。
- resource_leads、action_items 两个顶层字段整体不进入 payload；kind 为 resource_lead/action_item 的条目同样删除。
- 发言人只以别名出现：public_quote_allowed=false 的发言人在 payload、提示词别名表、最终输出里都是「一位嘉宾」，真名不出现。
- payload 只包含 draft_id、org_id、site_id、meeting_type、title、held_at、visibility、segments、items、speakers 这些键；字段集合固定，新增字段必须显式加入并有测试。

## 两级防线

一级是发送前结构性剔除：闭门分段与任何引用闭门分段的条目在组装请求体之前就被删除，payload 字段固定为白名单，闭门文本没有进入模型上下文的通道。二级是输出侧 12 字片段扫描，只在生成后失败关闭地兜底（502 RECAP_OUTPUT_LEAK，不产生草稿）；它不承诺覆盖改写或同义复述，安全性由一级保证。

## 署名裁决

模型返回的 quote_cards 只是候选。系统按 speaker_id 查发言人策略：

- public_quote_allowed=true：speaker_label 强制为真名，attributed=true，与模型自称不一致时记 SPEAKER_LABEL_NORMALIZED。
- 其他情况：speaker_label 强制为「一位嘉宾」，attributed=false，记 SPEAKER_ANONYMIZED。
- 发言人无法解析（speaker_id 不符合 spk- 格式）或引述来源分段不可见的，直接丢弃该卡片并记录原因。

因此即使模型输出了真名或错误的 attributed，最终契约与对外文本仍由系统决定。

## 金额政策

Schema 不包含任何金额字段；模板第 2 条硬性规则禁止金额数字与金额计算；linter 用货币符号与常见金额单位正则把残留金额替换为「（金额略）」并记录 AMOUNT_TEXT_REMOVED。系统不读取、不换算、不汇总任何金额，也不提供金额计算能力。

## 修补与失败关闭

可确定性修补的问题就地修补并记录 lint：标题/摘要/章节/引述超长、章节缺失或标题不符、引述重复或超过 3 条、图片建议为空或超量、非公开发言人被署名、金额字样。修补后仍不满足 Schema，或模型输出不是 JSON 对象，返回 502 GATEWAY_OUTPUT_INVALID，不产生草稿。

输出泄漏兜底（事后兜底，非主要保障）：把闭门分段正文与标题、闭门条目文字、商机与待办文字切成 12 字片段，扫描最终输出的规范化文本；任一片段命中即 502 RECAP_OUTPUT_LEAK，不写入队列。它不覆盖改写与同义复述，真正的保障是发送前剔除。

## 契约与常量

app/contracts.py 是常量唯一来源（64/120/240/3/60/80）。Schema 的 maxLength、maxItems 与常量由 tests/test_contract_sync.py 和 scripts/check_contract.py 双向核对；模板 front matter 的 feature_code、schema 路径、四个章节标题与三个输入槽同样有断言。

## L2 复核队列

生成结果写入 RecapDraftRepository，字段固定 level=L2、status=pending_review、send_state=not_sent，并附带 redaction 统计（删了几段、几条、几条商机、几条待办）与 gateway 追踪。仓库内用进程内字典模拟，生产替换为数据库表即可，记录形状不变。

## 错误码

| code | HTTP | 含义 |
| --- | --- | --- |
| DRAFT_NOT_FOUND | 404 | 草稿不存在、已软删除，或回顾草稿 id 不存在 |
| DRAFT_NOT_EFFECTIVE | 409 | 源草稿不是 effective |
| CLOSED_DOOR_NO_RECAP | 409 | 会议类型为闭门，禁止生成对外回顾 |
| GATEWAY_UNAVAILABLE | 502 | 网关调用失败或响应不可解析 |
| GATEWAY_OUTPUT_INVALID | 502 | 模型输出无法修补为合法契约 |
| RECAP_OUTPUT_LEAK | 502 | 输出复现了未外发材料，失败关闭 |

## 测试策略

30 个用例分五组：AC1 保密过滤（含"源样例确实含闭门文本"的反向对照）、AC2 接口门禁、AC3 署名、AC4 内部字段、契约与修补。另有两个脚本做端到端样例与静态契约检查。所有断言都直接检查请求体、响应体或落盘 JSON，不依赖截图。

## 已知边界

- 进程内存储不持久化。
- 默认 mock 网关只覆盖演示与测试；真实网关需要配置环境变量。
- 金额正则是启发式，覆盖常见中文与符号写法。
- 泄漏兜底是片段级，可能误杀；误杀时人工复核后重跑。
- 会议类型枚举目前只有 open 与 closed_door。
