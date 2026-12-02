meta = {
    "name": "parity-sweep-v1",
    "description": "Converge analysis_units: every py/go package audited against its counterpart with file:line evidence on both sides",
    "concurrency": 6,
}

RECEIPT = {
    "type": "object",
    "required": ["units"],
    "properties": {
        "units": {
            "type": "array",
            "items": {
                "type": "object",
                "required": ["unit_id", "verdict", "confidence", "evidence_strength"],
                "properties": {
                    "unit_id": {"type": "string"},
                    "verdict": {"type": "string"},
                    "confidence": {"type": "string"},
                    "evidence_strength": {"type": "string"},
                    "counterpart": {"type": "string"},
                    "functional": {"type": "string"},
                    "semantic": {"type": "string"},
                    "evidence": {"type": "string"},
                    "notes": {"type": "string"},
                },
            },
        }
    },
}

MAX_LINES = 22000
MAX_UNITS = 4


async def run(args):
    def pending():
        rows = tracker_query(
            "SELECT unit_id, side, pkg, rel, files, lines FROM analysis_units "
            "WHERE status='pending' ORDER BY side DESC, lines DESC"
        )
        chunks, cur, cur_lines = [], [], 0
        for r in rows:
            n = r["lines"] or 0
            if n > MAX_LINES:
                if cur:
                    chunks.append(cur); cur, cur_lines = [], 0
                chunks.append([r])
                continue
            if cur and (cur_lines + n > MAX_LINES or len(cur) >= MAX_UNITS):
                chunks.append(cur); cur, cur_lines = [], 0
            cur.append(r); cur_lines += n
        if cur:
            chunks.append(cur)
        return chunks

    def task_for(chunk):
        out = []
        out.append("对下列审计单元逐个做 Python hive ↔ Go go_hive 的 parity 对照。严格按 go-py-package-parity 技能协议执行：只读，禁止修改两侧任何源码，临时脚本只写 /tmp/parity_scratch/。")
        out.append("")
        out.append("每个单元走完整四步：")
        out.append("A 定对应关系（用 `// Parity:` 注解反查 + `go list -deps` 反查 importers，别靠名字猜）；")
        out.append("B 功能维度（两侧公开符号抽样比对，覆盖率只是线索不是结论）；")
        out.append("C 语义维度（抽 3~8 个核心函数逐对比较：参数与返回形状、错误契约、默认值、边界条件、并发语义）；")
        out.append("D 五档判定 + file:line 双证据（行号必须用 rg -n 实取，不许估算）。")
        out.append("")
        out.append("五档只用这五个词：功能一致 / 部分一致 / 可接受差异 / 可疑 / 应删。")
        out.append("判 可疑 或 应删 之前必须过一遍技能里的五条反假阳性检查（改名、职责搬到别的包、类层次压成常量、注释里出现符号名、纯测试门禁包），没复核过的不许下这两档。")
        out.append("")
        out.append("本批单元：")
        for r in chunk:
            if r["side"] == "py":
                out.append("- unit_id=%s  side=py  pkg=%s  python 根 = %s  (%s 文件 / %s 行)" % (r["unit_id"], r["pkg"], r["rel"], r["files"], r["lines"]))
            else:
                out.append("- unit_id=%s  side=go  pkg=%s  go 根 = go-hive/%s  (%s 文件 / %s 行)" % (r["unit_id"], r["pkg"], r["rel"], r["files"], r["lines"]))
        out.append("")
        out.append("每做完一个单元立刻调用 tracker_upsert，table='analysis_units'，row 必须含：")
        out.append("unit_id, status='done', verdict, confidence(high/medium/low), evidence_strength(A/B/C), counterpart(py:xxx 或 none(理由)), functional, semantic, evidence, notes, updated_at(ISO8601 字符串)")
        out.append("functional / semantic 每条结论用 ';' 分隔且带 file:line。confidence=low 或 verdict 属于 可疑/应删 的，notes 里必须写清「未复核项」。")
        out.append("全部单元写完后 report_to_parent，data 里按 RECEIPT 结构回传 units 数组。")
        return "\n".join(out)

    await converge(
        pending=pending,
        dispatch=lambda chunk, i: worker(
            task=task_for(chunk),
            goal="审计 %d 个源码包与 Python 原版的功能/语义一致性" % len(chunk),
            skill="go-py-package-parity",
            schema=RECEIPT,
            timeout=600 + 500 * len(chunk),
        ),
        max_rounds=3,
    )

    return {"remaining": tracker_count("SELECT 1 FROM analysis_units WHERE status='pending'")}
