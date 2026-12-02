meta = {
    "name": "go-hive-parity-audit",
    "description": "Converge analysis_units: every Go package audited against its Python counterpart with file:line evidence",
    "concurrency": 6,
}

RECEIPT = {
    "type": "object",
    "required": ["unit", "verdict", "confidence"],
    "properties": {
        "unit": {"type": "string"},
        "verdict": {"enum": ["equivalent", "partial", "divergent", "reimplemented", "go_only", "missing"]},
        "confidence": {"enum": ["high", "medium", "low"]},
    },
}


async def run(args):
    phase("audit")

    def pending():
        rows = tracker_query(
            "SELECT unit, title, py_path, go_path, py_loc, go_loc, focus "
            "FROM analysis_units WHERE done_at IS NULL ORDER BY unit"
        )
        return rows

    def dispatch(row, i):
        return worker(
            task=(
                "Follow the <go-hive-parity-audit> skill protocol exactly.\n\n"
                f"YOUR UNIT: {row['unit']}\n"
                f"SCOPE: {row['title']}\n"
                f"PYTHON SIDE: {row['py_path']}  ({row['py_loc']} LOC)\n"
                f"GO SIDE: {row['go_path']}  ({row['go_loc']} LOC)\n\n"
                f"FOCUS (what matters most for this unit):\n{row['focus']}\n\n"
                "Work only inside those two paths. Read-only. When you have enough "
                "evidence, upsert the analysis_units row for unit "
                f"'{row['unit']}' with verdict/confidence/summary/gaps/done_at. "
                "The gaps column is a JSON STRING of objects with "
                "severity/what/python/go/impact. Do not skip the upsert."
            ),
            goal=f"Auditing {row['title']} for Go/Python parity",
            skill="go-hive-parity-audit",
            schema=RECEIPT,
            timeout=1500,
            max_iterations=40,
            tool_call_lifetime_budget=120,
        )

    await converge(pending=pending, dispatch=dispatch, max_rounds=3)

    remaining = tracker_count("SELECT 1 FROM analysis_units WHERE done_at IS NULL")
    done = tracker_count("SELECT 1 FROM analysis_units WHERE done_at IS NOT NULL")
    log(f"converged: {done} done, {remaining} remaining")
    return {"done": done, "unresolved": remaining, "deadletter": deadletter.list()}
