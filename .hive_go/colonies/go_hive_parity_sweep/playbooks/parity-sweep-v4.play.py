meta = {
    "name": "parity-sweep-v4",
    "description": "Converge analysis_units using compact pre-digested briefs (avg 1.8KB) so workers spend their budget on rg verification, not reading",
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
    f = uid.replace(":", "__") + ".md"
    side = u["side"]
    L = []
    L.append("审计单元 unit_id=%s  side=%s  pkg=%s" % (uid, side, u["pkg"]))
    L.append("")
    L.append("严格按 go-py-package-parity 技能执行。只读，禁止改动两侧仓库；临时文件只写 /tmp/parity_scratch/。")
    L.append("")
    L.append("第 1 步（一次调用，文件很小）：")
    L.append("  cat /tmp/parity_scratch/briefs/%s" % f)
    L.append("这份简报已经算好了：parity 注解链接、无链接的缺口候选符号(带行号)、Go importer 数。不要再扫目录、不要读原始 bundle。")
    L.append("")
    L.append("第 2 步：从「无 parity 链接的缺口候选」里挑 3~5 个最像真缺口的，逐个用 rg 在 Go 侧实取证据。")
    L.append("  cd /Users/mac/hive/go_hive/go-hive && rg -n '<符号名>' --glob '*.go' -g '!*_test.go' internal/")
    L.append("要求：区分「改名/搬家后存在」和「真的没有」。只有 rg 全仓零命中(且不是注释命中)才算缺失。")
    L.append("另外必须排除五类假阳性：改名、职责搬到别的包、类层次压成 Code* 常量、符号只出现在注释里、纯测试门禁包。")
    L.append("")
    if side == "py":
        L.append("第 3 步：给这个 Python 包定五档之一：%s" % FIVE)
        L.append("如果缺口全是语义级的(参数/错误契约/默认值/边界/并发)，判 部分一致；只有确实丢了功能才判更低。")
    else:
        L.append("第 3 步：先看简报里「本包内 // Parity: 注解指向的 Python 包」。")
        L.append("  非空 -> 它有 Python 对应，用五档：%s" % FIVE)
        L.append("  为空 -> Go 独有，用：%s（判 合理新增 需指出它服务的 Go 侧独有职责；importer=0 且非测试支撑才可判 可疑/应删）" % GOONLY)
    L.append("")
    L.append("第 4 步：tracker_upsert 写回 analysis_units。")
    L.append("可写列：status, verdict, confidence, evidence_strength, counterpart, functional, semantic, evidence, notes, updated_at。")
    L.append("status 必须写 'done'（不许 partial/blocked/unverified，那会让这行掉出队列）。")
    L.append("evidence_strength：A=跑过命令拿到输出验证；B=两侧实现都读过；C=只读简报。尽量做到 B 以上。")
    L.append("functional/semantic 每条带 file:line；evidence 用 'py: ... | go: ...'；notes 写做过的检查和 未复核 项。")
    L.append("")
    L.append("最后 report_to_parent 回报 unit_id、verdict、confidence、top_gap。")
    return "\n".join(L)


async def run(args):
    def pending():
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
