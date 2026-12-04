# 验收证据（S5-OPS-035）

所有命令在仓库根目录执行，Python 3.11.9，依赖见 requirements.txt。日志由命令原样重定向生成，时间数字是当次实测值。

| AC | 命令 | 末行 | 日志 |
| --- | --- | --- | --- |
| 1 请求体不含 confidential 分段文本 | python -m pytest -q tests/test_ac1_confidential_filter.py | 4 passed in 1.10s | docs/checks/ac1.txt |
| 2 闭门会 409 CLOSED_DOOR_NO_RECAP | python -m pytest -q tests/test_ac2_closed_door.py | 4 passed, 1 warning in 2.93s | docs/checks/ac2.txt |
| 3 不可署名写作「一位嘉宾」 | python -m pytest -q tests/test_ac3_quote_attribution.py | 3 passed in 1.54s | docs/checks/ac3.txt |
| 4 请求体不含商机与待办字段 | python -m pytest -q tests/test_ac4_internal_fields.py | 4 passed in 0.40s | docs/checks/ac4.txt |
| 全量回归 | python -m pytest -q | 30 passed, 1 warning in 3.33s | docs/checks/pytest.txt |
| 两组样例端到端 | python scripts/run_samples.py | RESULT=PASS samples=2 failures=0 | docs/checks/samples.txt |
| 模板与 Schema 契约 | python scripts/check_contract.py | RESULT=PASS checks=3 failures=0 | docs/checks/contract.txt |

样例产物：

- docs/checks/samples/2026-11-members-open-day.gateway-request.json：发往 mock 网关的完整请求体，含 payload、messages、response_format；不含闭门分段、商机与待办。
- docs/checks/samples/2026-11-members-open-day.recap.json：生成的 L2 草稿，level=L2、status=pending_review、send_state=not_sent，3 条引述中 1 条为「一位嘉宾」。

反向对照：tests/test_ac1_confidential_filter.py 的第一个用例先断言源样例里确实存在闭门正文与闭门条目，再断言请求体里没有它们，避免"过滤了什么都没删"也能通过。
