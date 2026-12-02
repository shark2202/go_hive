meta = {
    "name": "parity-sweep-v3",
    "description": "Converge analysis_units one unit per worker against pre-built bundles; robust to non-done statuses",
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

FIVE = "功能一致 / 部分一致 / 可接受差异 / 可疑 / 应删"
GOONLY = "合理新增 / 可疑 / 应删"


def task_for(u):
    uid = u["unit_id"]
    f = uid.replace(":", "__") + ".json"
    side = u["side"]
    scale = FIVE if side == "py" else "%s（但先用第 1 步确认它到底有没有 Python 对应，有对应就改用五档：%s）" % (GOONLY, FIVE)
    L = []
    L.append("审计单元 unit_id=%s  side=%s  pkg=%s  (%s 文件 / %s 行)" % (uid, side, u["pkg"], u["files"], u["lines"]))
    L.append("")
    L.append("严格按 go-py-package-parity 技能执行。只读，禁止改动两侧仓库任何文件；临时文件只写 /tmp/parity_scratch/。")
    L.append("")
    L.append("第 1 步（只读一次，别重扫目录）：")
    L.append("  cat /tmp/parity_scratch/bundles/%s" % f)
    L.append("包里有两侧文件清单与每个符号的行号、// Parity: 注解链接、生产 importer 列表。")
    L.append("")
    L.append("第 2 步：按技能第 1 步判定该用哪套口径。本单元初判为：%s" % scale)
    L.append("")
    L.append("第 3 步：挑 3~5 条最可能出错的结论，用 rg -n 在两侧源码上实取行号（不许估算）。")
    L.append("判 可疑/应删/部分一致 之前，五条反假阳性检查（改名、职责搬到别的包、类层次压成 Code* 常量、注释里出现符号名、纯测试门禁包）必须逐条过。")
    L.append("")
    L.append("第 4 步：tracker_upsert 写回 analysis_units。")
    L.append("可写列只有：status, verdict, confidence, evidence_strength, counterpart, functional, semantic, evidence, notes, updated_at。")
    L.append("status 必须写字符串 'done'。绝对不要写 partial/blocked/unverified，那样这一行会静默掉出队列、永远补不上。真做不完就什么都不写，在 report_to_parent 里说明。")
    L.append("functional/semantic 每条结论带 file:line；evidence 用 'py: ... | go: ...' 两段式；notes 里列出做过的反假阳性检查和未复核项。")
    L.append("")
    L.append("最后 report_to_parent 回报 unit_id、verdict、confidence、top_gap。")
    return "\n".join(L)


async def run(args):
    def pending():
        # status != 'done' so a worker that writes a junk status gets retried instead of silently dropped
        return tracker_query(
            "SELECT unit_id, side, pkg, files, lines FROM analysis_units "
            "WHERE COALESCE(status,'pending') != 'done' ORDER BY lines DESC"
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
        max_rounds=2,
    )

    left = tracker_query("SELECT count(*) AS n FROM analysis_units WHERE COALESCE(status,'pending') != 'done'")
    return {"remaining": left[0]["n"] if left else -1}
