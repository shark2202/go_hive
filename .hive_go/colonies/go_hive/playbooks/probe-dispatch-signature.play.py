meta = {
    "name": "probe-dispatch-signature",
    "description": "Probe: one trivial worker through converge, to confirm the corrected worker() signature returns a done receipt",
    "concurrency": 1,
}

async def run(args):
    phase("probe")
    calls = []

    def pending():
        if calls:
            return []
        calls.append(1)
        return [{"slug": "probe"}]

    def dispatch(row, i):
        return worker(
            task="Call report_to_parent exactly once with status='success', summary='probe ok', and data={'probe': true}. Do nothing else. Do not read any files.",
            goal="Probing the playbook dispatch path",
            schema={"type": "object", "required": ["probe"], "properties": {"probe": {"type": "boolean"}}},
            timeout=180,
        )

    out = await converge(pending=pending, dispatch=dispatch, max_rounds=1)
    log("converge=" + str(out))
    return out
