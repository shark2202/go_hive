meta = {
    "name": "parity-sweep-v5",
    "description": "Converge analysis_units against briefs stored inside the colony sandbox (workers cannot read /tmp)",
    "concurrency": 8,
}

BRIEFS = "/Users/mac/hive/go_hive/.hive_go/colonies/go_hive_parity_sweep/sweep/briefs"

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
    L.append("严格按 go-py-package-parity 技能执行。只读，禁止改动两侧仓库。")
    L.append("")
    L.append("【第 1 轮】读简报（一次调用）：")
    L.append("  cat %s/%s" % (BRIEFS, f))
    L.append("简报已算好 parity 注解链接、无链接的缺口候选符号(带行号)、Go importer 数。不要扫目录，不要读 bundle。")
    L.append("")
    L.append("【第 2 轮】从「无 parity 链接的缺口候选」里挑 3~5 个最像真缺口的，用一次 rg 批量核实：")
    L.append("  cd /Users/mac/hive/go_hive/go-hive && rg -n 'Sym1|Sym2|Sym3' --glob '*.go' -g '!*_test.go' internal/")
    L.append("判据：只有全仓零命中才算缺失。必须排除五类假阳性：改名、职责搬到别的包、类层次压成 Code* 常量、符号只在注释里出现、纯测试门禁包。")
    L.append("")
    if side == "py":
        L.append("【第 3 轮】定五档：%s" % FIVE)
        L.append("缺口全是语义级(参数/错误契约/默认值/边界/并发)判 部分一致；确实丢功能才判更低。")
    else:
        L.append("【第 3 轮】先看简报里「本包内 // Parity: 注解指向的 Python 包」。")
        L.append("  非空 -> 有 Python 对应，用五档：%s" % FIVE)
        L.append("  为空 -> Go 独有，用：%s" % GOONLY)
    L.append("")
    L.append("【第 4 轮】tracker_upsert 写回 analysis_units，然后 report_to_parent。")
    L.append("可写列：status, verdict, confidence, evidence_strength, counterpart, functional, semantic, evidence, notes, updated_at。")
    L.append("status 必须写 'done'。evidence_strength：A=跑过命令验证 / B=两侧实现都读过 / C=只读简报。")
    L.append("functional/semantic 每条带 file:line；evidence 用 'py: ... | go: ...'；notes 写检查项与 未复核 项。")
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
