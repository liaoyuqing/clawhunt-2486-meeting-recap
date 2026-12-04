# 验收证据（S5-OPS-035）

所有命令在仓库根目录执行；Python 3.11.9，依赖见 requirements.txt。
耗时数字是当次实测、随机器变化，不作为可复现证据；固定证据是用例数与 RESULT 行。

| AC | 命令 | 固定断言 | 日志 |
| --- | --- | --- | --- |
| 1 请求体不含 confidential 分段原文 | python -m pytest -q tests/test_ac1_confidential_filter.py | 4 passed | docs/checks/ac1.txt |
| 2 闭门会 409 CLOSED_DOOR_NO_RECAP | python -m pytest -q tests/test_ac2_closed_door.py | 4 passed（1 条第三方弃用告警） | docs/checks/ac2.txt |
| 3 不可署名写作「一位嘉宾」 | python -m pytest -q tests/test_ac3_quote_attribution.py | 3 passed | docs/checks/ac3.txt |
| 4 请求体不含商机与待办字段 | python -m pytest -q tests/test_ac4_internal_fields.py | 4 passed | docs/checks/ac4.txt |
| 全量回归 | python -m pytest -q | 30 passed, 1 warning | docs/checks/pytest.txt |
| 两组样例端到端 | python scripts/run_samples.py | RESULT=PASS samples=2 failures=0 | docs/checks/samples.txt |
| 模板与 Schema 契约 | python scripts/check_contract.py | RESULT=PASS checks=3 failures=0 | docs/checks/contract.txt |

样例产物：

- docs/checks/samples/2026-11-members-open-day.gateway-request.json：发往 mock 网关的完整请求体；不含闭门分段、it-04 与 it-05、商机与待办。
- docs/checks/samples/2026-11-members-open-day.recap.json：L2 草稿，level=L2、status=pending_review、send_state=not_sent；3 条引述中 1 条为「一位嘉宾」。
- 过滤统计：removed_segments=1、removed_items=4、kept_segments=4、kept_items=4、dropped_resource_leads=2、dropped_action_items=2。

两级防线与负向证据：

- 一级：发送前结构性剔除。只要 source_segment_ids 含任一闭门分段，整条删除；payload 字段固定为白名单。
- 二级：输出侧 12 字片段扫描，命中抛 502 RECAP_OUTPUT_LEAK 且不写队列；它不承诺覆盖改写与同义复述。
- 负向用例：tests/test_repair_and_validation.py:121-136，mock 模型复现闭门句子，断言抛异常且复核队列为空。

反向对照：tests/test_ac1_confidential_filter.py:13-19 先断言源样例确实存在闭门正文与闭门条目，避免「什么都没过滤」也能通过。