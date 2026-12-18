# 汇报与交付留档索引

每 2 小时（slot 交付 + 汇报）与每 6 小时（治理汇报）由 `scripts/release_slot.sh` 与
`scripts/governance_recheck.py` 调用 `scripts/gen_report.py` 自动生成并追加到本列表。

2026-12-18 清理：2026-11-22 至 2026-12-05 期间自动生成的 137 份 `slot-*.md` 与 57 份
`governance-*.md` 快照已删除（每份仅时间戳与提交数不同，属遥测而非文档）。同一时期的
台账数据仍完整保存在 `GOVERNANCE_LEDGER.csv`、`TIME_EVENTS.csv` 与 `ledger.csv`；
slot 交付件本身的兼容结论在 `dist/slots/<slot>/compat.json`。生成器再次运行时会从下方
重新追加条目。
