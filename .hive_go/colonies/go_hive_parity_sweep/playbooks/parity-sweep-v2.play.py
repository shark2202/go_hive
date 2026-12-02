meta = {
    "name": "parity-sweep-v2",
    "description": "Converge analysis_units one unit per worker using pre-built evidence bundles in /tmp/parity_scratch/bundles",
    "concurrency": 8,
}

RECEIPT = {
    "type": "object",
    "required": ["unit_id", "verdict"],
    "properties": {
        "unit_id": {"type": "string"},
        "verdict": {"type": "string"},
        "confidence": {"type": "string"},
        "top_gap": {"type": "string"},
    },
}

PY_VERDICTS = "功能一致 / 部分一致 / 可接受差异 / 可疑 / 应删"
GO_VERDICTS = "合理新增 / 可疑 / 应删"


def task_for(u):
    uid = u["unit_id"]
    f = uid.replace(":", "__") + ".json"
    side = u["side"]
    verdicts = PY_VERDICTS if side == "py" else GO_VERDICTS
    lines = []
    lines.append("审计单元 unit_id=%s (side=%s, pkg=%s)。" % (uid, side, u["pkg"]))
    lines.append("")
    lines.append("第 1 步（唯一一次读包）：cat /tmp/parity_scratch/bundles/%s" % f)
    lines.append("里面已备好两侧文件清单、符号与行号、// Parity: 注解链接、生产 importer 列表。不要重新扫目录。")
    lines.append("")
    lines.append("第 2 步：从这个包里挑 3~5 条最可能出错的结论，用 rg 在两侧源码上核实行号（行号必须实取，不许估算）。")
    lines.append("判 可疑 / 应删 / 部分一致 之前，必须过 go-py-package-parity 技能里的五条反假阳性检查：改名、职责搬到别的包、类层次压成 Code* 常量、符号只出现在注释里、纯测试门禁包。")
    if side == "py":
        lines.append("")
        lines.append("第 3 步：给这个 Python 包定五档之一（%s）。" % verdicts)
    else:
        lines.append("")
        lines.append("第 3 步：这个包在 Python 侧没有对应，按「%s」判定。" % verdicts)
        lines.append("判 合理新增 必须能指出它服务的是哪条 Go 侧独有职责（附 importer 证据）；importer_count=0 且非测试支撑的，判 可疑 或 应删。")
    lines.append("")
    lines.append("第 4 步：tracker_upsert 写回 analysis_units，row 必须含 side,pkg,rel,files,lines,status='done',verdict,confidence(high/medium/low),evidence_strength(A/B/C),counterpart,functional,semantic,evidence,notes,updated_at(ISO8601)。")
    lines.append("functional/semantic 每条结论带 file:line，用 ';' 分隔。evidence 用 'py: ... | go: ...' 两段式。")
    lines.append("然后 report_to_parent 回报 unit_id 与 verdict。")
    return "\n".join(lines)


async def run(args):
    def pending():
        return tracker_query(
            "SELECT unit_id, side, pkg, rel, files, lines FROM analysis_units "
            "WHERE status='pending' ORDER BY lines DESC"
        )

    await converge(
        pending=pending,
        dispatch=lambda u, i: worker(
            task=task_for(u),
            goal="审计 %s 与 Python 原版的一致性" % u["pkg"],
            skill="go-py-package-parity",
            schema=RECEIPT,
            timeout=900,
        ),
        max_rounds=3,
    )

    left = tracker_query("SELECT count(*) AS n FROM analysis_units WHERE status='pending'")
    return {"remaining": left[0]["n"] if left else -1}
