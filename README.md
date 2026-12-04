# 会员空间平台 · 会后对外回顾稿生成（S5-OPS-035）

把已生效的内部会议总结改写成对外回顾稿：系统在调用模型之前剔除闭门分段、引用闭门分段的条目（含同时引用公开分段的混合条目），以及全部商机线索与内部待办；模型只拿到过滤后的公开素材，输出经 Schema 校验与确定性修补后进入 L2 复核队列，不直接对外发送。仓库内所有会议、企业、人名与数字均为虚构测试数据。

## 目录

| 路径 | 内容 |
| --- | --- |
| app/main.py | FastAPI 应用与 4 个接口 |
| app/service.py | 编排：门禁、脱敏、组装提示词、调用网关、修补、入队 |
| app/redaction.py | 发往模型前的结构性过滤 |
| app/prompting.py | 模板装载、别名表、两个 JSON 输入槽的渲染 |
| app/linter.py | 长度修补、署名裁决、金额清除、Schema 校验、输出泄漏兜底 |
| app/gateway.py | 网关协议、确定性 mock、OpenAI 兼容 HTTP 客户端 |
| prompts/ops/meeting_recap/v1.md | 提示词模板（feature_code=ops.meeting.recap） |
| schemas/ops/meeting_recap.v1.json | 输出 Schema（JSON Schema 2020-12） |
| samples/ | 2 组虚构样例（公开开放日 / 闭门圆桌）及期望结果 |
| tests/ | 30 个用例，覆盖 4 条验收标准与反向对照 |
| scripts/run_samples.py | 两组样例端到端跑一遍并写出请求/输出产物 |
| scripts/check_contract.py | 模板元信息、Schema 方言、常量同步检查 |
| docs/design.md | 设计说明、错误码、边界 |
| docs/checks/ | 真实运行日志与样例产物 |

## 运行环境

Python 3.11 及以上，依赖见 requirements.txt（fastapi 0.115.6、pydantic 2.10.4、jsonschema 4.26.0、httpx 0.27.2、uvicorn 0.34.0、pytest 8.4.2）。

安装与自检：

    python -m pip install -r requirements.txt
    python -m pytest -q
    python scripts/check_contract.py
    python scripts/run_samples.py

启动接口服务（监听本机 8000 端口，端口用文字说明）：

    python -m uvicorn app.main:app --port 8000

服务默认使用进程内确定性 mock 网关，便于本地演示；接入 S5-GW 时设置 MODEL_GATEWAY_BASE_URL 与 MODEL_GATEWAY_TOKEN，代码改用 app/gateway.py 的 HttpGateway 发 POST /v1/chat/completions。网关访问令牌只从环境变量读取，不落盘。

## 接口

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| POST | /api/ops/meeting-summaries/{draft_id}/recap | 生成对外回顾稿 L2 草稿 |
| GET | /api/ops/recap-drafts/{recap_id} | 读取草稿记录 |
| GET | /api/ops/review-queue?level=L2 | 读取复核队列 |
| GET | /healthz | 健康检查 |

POST 的判定顺序与返回：

| 条件 | 状态码 | code |
| --- | --- | --- |
| 草稿不存在或已软删除 | 404 | DRAFT_NOT_FOUND |
| 草稿状态不是 effective | 409 | DRAFT_NOT_EFFECTIVE |
| 会议类型为 closed_door | 409 | CLOSED_DOOR_NO_RECAP |
| 网关不可用 | 502 | GATEWAY_UNAVAILABLE |
| 模型输出无法修补为合法契约 | 502 | GATEWAY_OUTPUT_INVALID |
| 输出复现了未外发的材料 | 502 | RECAP_OUTPUT_LEAK |
| 正常 | 201 | level=L2、status=pending_review、send_state=not_sent |

201 的响应体就是 L2 草稿记录：id、source_draft_id、level、status、send_state、output、lint_issues、redaction 统计、gateway 追踪信息。闭门会与未生效草稿在调用模型之前就返回，gateway.requests 保持为空。

## 过滤与生成流程

1. 门禁：草稿存在且未软删除 → status 必须为 effective → meeting_type 不得为 closed_door。
2. 发送前结构性剔除（app/redaction.py，deny-by-default）：剔除 confidential=true 的全部分段；只要条目的 source_segment_ids 含任一闭门分段，整条删除（宁可少留，也不让闭门上下文进入模型）；整体剔除 resource_leads 与 action_items，以及 kind 为 resource_lead/action_item 的条目。payload 是固定字段白名单，不是草稿拷贝。
3. 别名：public_quote_allowed=false 的发言人，在 payload、别名表和最终输出中一律写作「一位嘉宾」；其真名不会出现在提示词里。
4. 渲染：模板装载后填入公开素材 JSON、可见引述候选、发言人称谓对照三个槽；渲染后若仍有未填槽位直接报错。
5. 调用：请求体带 feature_code=ops.meeting.recap、template_id=ops/meeting_recap/v1、schema_id=ops/meeting_recap.v1、visibility=external、amount_policy=no_calculation。
6. 修补与校验（app/linter.py）：标题 64 字、摘要 120 字、章节 4 节固定顺序、引述最多 3 条且每条 60 字、图片建议 1 到 6 条；署名由系统按发言人策略裁决，不采信模型自称；金额字样替换为「（金额略）」并记录 lint。
7. 输出侧事后兜底（不是主要保障）：用未外发材料的 12 字片段扫描输出，命中即 502 失败关闭，不产生草稿；它不承诺覆盖改写与同义复述，真正的保障是第 2 步的发送前剔除。
8. 入队：写入 L2 复核队列，send_state=not_sent；不存在任何直接对外发送的路径。

## 提示词与 Schema

模板 prompts/ops/meeting_recap/v1.md 的 front matter 声明 feature_code、template_id、version=1 与 schema 路径；正文写明素材边界、金额禁令、闭门禁令、四节结构与长度上限。Schema 用 JSON Schema 2020-12：sections 固定四个 key/heading 组合，quote_cards 的 attributed=false 时 speaker_label 必须是「一位嘉宾」，attributed=true 时不得是「一位嘉宾」。契约常量的唯一来源是 app/contracts.py，tests/test_contract_sync.py 与 scripts/check_contract.py 双向核对常量与 Schema。

## 样例

| 样例 | 输入 | 期望 |
| --- | --- | --- |
| samples/2026-11-members-open-day | 公开开放日，5 段（1 段闭门）、3 位发言人（1 位不可署名）、2 条商机、2 条待办 | 201；L2 草稿；3 条引述，其中 1 条为「一位嘉宾」 |
| samples/2026-12-closed-door-roundtable | 闭门圆桌，状态 effective | 409 CLOSED_DOOR_NO_RECAP，网关 0 次调用 |

python scripts/run_samples.py 会把请求体与草稿写到 docs/checks/samples/，供逐字段复核。

## 验收对照

| 验收标准 | 用例 | 一键命令 |
| --- | --- | --- |
| 1 请求体不含 confidential 分段文本 | tests/test_ac1_confidential_filter.py（4 个用例） | python -m pytest -q tests/test_ac1_confidential_filter.py |
| 2 闭门会返回 409 CLOSED_DOOR_NO_RECAP | tests/test_ac2_closed_door.py（4 个用例） | python -m pytest -q tests/test_ac2_closed_door.py |
| 3 不可署名发言人写作「一位嘉宾」 | tests/test_ac3_quote_attribution.py（3 个用例） | python -m pytest -q tests/test_ac3_quote_attribution.py |
| 4 请求体不含 resource_leads 与 action_items | tests/test_ac4_internal_fields.py（4 个用例） | python -m pytest -q tests/test_ac4_internal_fields.py |

真实运行输出与末行见 docs/checks/ 与交付正文。

## 环境变量

| 变量 | 用途 |
| --- | --- |
| MODEL_GATEWAY_BASE_URL | S5-GW 基址；设置后使用 HTTP 网关 |
| MODEL_GATEWAY_TOKEN | 网关访问令牌，只在内存使用 |
| MODEL_GATEWAY_MODEL | 网关模型名 |
| MODEL_GATEWAY_CHAT_PATH | 聊天补全路径，默认 /v1/chat/completions |
| MODEL_GATEWAY_TIMEOUT_SECONDS | 网关超时秒数，默认 30 |
| RECAP_GATEWAY_MODE | 未设置且无基址时使用 mock；设为非 mock 且无基址会直接报错 |
| RECAP_TEMPLATE_PATH / RECAP_SCHEMA_PATH | 覆盖模板或 Schema 路径，默认取仓库内文件 |

## 已知边界

- 存储是进程内仓库，重启后 L2 草稿丢失；接数据库时替换 app/repository.py 的两个类，接口不变。
- 默认 mock 网关只用于本地与测试；生产必须显式配置 MODEL_GATEWAY_BASE_URL。
- 金额识别是中文与货币符号的正则，覆盖常见写法；不是完整的财务语义解析。
- 泄漏兜底基于 12 字片段匹配，宁可失败关闭也不放行疑似复现；被拒后需人工复核素材与模型输出。
- 会议类型目前只区分 open 与 closed_door；其他类型接入时在 app/contracts.py 与门禁处扩展。
