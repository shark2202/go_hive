meta = {
    "name": "go-hive-parity-audit-v2",
    "description": "Converge analysis_units: every Go package audited against its Python counterpart with file:line evidence",
    "concurrency": 4,
}

RECEIPT = {
    "type": "object",
    "required": ["unit", "verdict", "confidence"],
    "properties": {
        "unit": {"type": "string"},
        "verdict": {"enum": ["equivalent", "partial", "divergent", "reimplemented", "go_only", "missing"]},
        "confidence": {"enum": ["high", "medium", "low"]},
        "summary": {"type": "string"},
        "gaps": {"type": "array"},
    },
}


async def run(args):
    phase("audit")

    def pending():
        return tracker_query(
            "SELECT unit, title, py_path, go_path, py_loc, go_loc, focus "
            "FROM analysis_units WHERE done_at IS NULL ORDER BY unit"
        )

    def dispatch(row, i):
        return worker(
            task=(
                "Follow the 'go-hive-parity-audit' skill protocol exactly. Read it first.\n\n"
                f"YOUR UNIT: {row['unit']}\n"
                f"SCOPE: {row['title']}\n"
                f"PYTHON SIDE: {row['py_path']}  ({row['py_loc']} LOC)\n"
                f"GO SIDE: {row['go_path']}  ({row['go_loc']} LOC)\n\n"
                f"FOCUS (what matters most for this unit):\n{row['focus']}\n\n"
                "BUDGET DISCIPLINE: you have roughly 50 tool calls total. Skim the "
                "public surface with grep first, then read only the files where you "
                "suspect a divergence. Do not read whole packages end to end.\n\n"
                "WHEN DONE, do BOTH of these:\n"
                "1. tracker_upsert into table 'analysis_units' with row keys "
                f"unit='{row['unit']}', verdict, confidence, summary, gaps, done_at "
                "(ISO timestamp). 'gaps' must be a JSON STRING of objects with keys "
                "severity/what/python/go/impact.\n"
                "2. report_to_parent with data containing unit, verdict, confidence, "
                "summary, and gaps (same content), so the result survives even if the "
                "tracker write fails.\n"
                "Every claim needs file:line on both sides. If you cannot verify "
                "something, say 'unverified' in gaps instead of guessing."
            ),
            goal=f"Auditing {row['title']} for Go/Python parity",
            skill="go-hive-parity-audit",
            schema=RECEIPT,
            timeout=700,
        )

    out = await converge(pending=pending, dispatch=dispatch, max_rounds=2)

    remaining = tracker_count("SELECT 1 FROM analysis_units WHERE done_at IS NULL")
    done = tracker_count("SELECT 1 FROM analysis_units WHERE done_at IS NOT NULL")
    log(f"converged: {done} done, {remaining} remaining")
    return {"done": done, "unresolved": remaining, "deadletter": deadletter.list()}
