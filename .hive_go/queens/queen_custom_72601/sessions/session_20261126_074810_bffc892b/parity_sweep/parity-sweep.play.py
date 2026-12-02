meta = {
    "name": "parity-sweep-106",
    "description": "逐包对照 Python hive 与 Go go_hive，把 analysis_units 每个单元收敛到五档判定 + file:line 证据",
    "concurrency": 8,
}

RECEIPT = {
    "type": "object",
    "required": ["processed", "summary"],
    "properties": {
        "processed": {
            "type": "array",
            "items": {
                "type": "object",
                "required": ["unit_id", "verdict", "confidence"],
                "properties": {
                    "unit_id": {"type": "string"},
                    "verdict": {"type": "string"},
                    "confidence": {"type": "string"},
                    "evidence": {"type": "string"},
                },
            },
        },
        "summary": {"type": "string"},
    },
}

BIG = 15000
CAP_LINES = 14000
CAP_UNITS = 5


def _pending():
    rows = tracker_query(
        "SELECT unit_id, side, pkg, rel, files, lines FROM analysis_units "
        "WHERE status='pending' ORDER BY lines DESC"
    )
    chunks = []
    cur = []
    cur_lines = 0
    for r in rows:
        if r["lines"] and r["lines"] > BIG:
            chunks.append([r])
            continue
        if cur and (cur_lines + (r["lines"] or 0) > CAP_LINES or len(cur) >= CAP_UNITS):
            chunks.append(cur)
            cur = []
            cur_lines = 0
        cur.append(r)
        cur_lines += r["lines"] or 0
    if cur:
        chunks.append(cur)
    out = []
    for c in chunks:
        lines = sum(x["lines"] or 0 for x in c)
        out.append({
            "units": c,
            "lines": lines,
            "timeout": max(900, int(lines / 12) + 600),
        })
    return out


def _task(chunk):
    body = "\n".join(
        "- unit_id=%s | side=%s | pkg=%s | rel=%s | files=%s | lines=%s"
        % (u["unit_id"], u["side"], u["pkg"], u["rel"], u["files"], u["lines"])
        for u in chunk["units"]
    )
    return (
        "Follow the `go-py-package-parity` skill protocol to audit each of these source packages "
        "for functional AND semantic parity between Python hive and Go go_hive. This is READ-ONLY: "
        "do not modify any source file, do not write files into either repo.\n\n"
        "Packages assigned to you (process them in this order, one after another, each as "
        "consecutive tool calls — do NOT spend a turn per package):\n%s\n\n"
        "For EACH unit: run steps A-D of the skill (resolve counterpart, functional coverage, "
        "semantic comparison of 3-8 core functions, verdict). Then IMMEDIATELY call "
        "tracker_upsert(table='analysis_units', row={...status:'done'...}) for that unit_id "
        "before starting the next package, so a partial slice re-queues cleanly.\n\n"
        "The big packages (server, cli, agentloop, tools) cannot be read end to end — use the "
        "parity ledger plus `rg -n 'Parity: '` anchors plus targeted symbol diffs instead of full reads.\n\n"
        "Verdict must be exactly one of: 功能一致 / 部分一致 / 可接受差异 / 可疑 / 应删. "
        "Every verdict of 可疑 or 应删 must pass the five anti-false-positive checks in the skill, "
        "and every evidence string must carry real path:line on both sides.\n\n"
        "When all your units are written, call report_to_parent with status='success', "
        "a summary line '<n> 单元完成，功能一致 x / 部分一致 y / 可接受差异 z / 可疑 a / 应删 b', "
        "and data={unit_id: verdict} for every unit you handled."
    )


async def run(args):
    await converge(
        pending=_pending,
        dispatch=lambda chunk, i: worker(
            task=_task(chunk),
            goal="对照 %d 个源码包的功能与语义一致性（%d 行）"
                 % (len(chunk["units"]), chunk["lines"]),
            skill="go-py-package-parity",
            schema=RECEIPT,
            timeout=chunk["timeout"],
        ),
        max_rounds=4,
    )
    return {
        "pending": tracker_count("SELECT 1 FROM analysis_units WHERE status='pending'"),
        "done": tracker_count("SELECT 1 FROM analysis_units WHERE status='done'"),
        "total": tracker_count("SELECT 1 FROM analysis_units"),
    }
