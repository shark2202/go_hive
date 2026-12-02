import ast, pathlib
ROOT = pathlib.Path("/Users/mac/hive/core/framework/sentinel")
WANT_FUNCS = {"send","_send_telegram","_send_slack","_send_hive","on_inbound","_resume",
              "_resolve_record","_classify_reply","start","stop","refresh_listeners",
              "_cold_restore","telegram_token","slack_bot_token","slack_app_token","_record"}
WANT_CLASSES = {"NotifierResult","NotificationsConfig","SentinelManager","EscalationRecord"}

def sig(fn):
    a = fn.args
    parts = []
    defaults = [None]*(len(a.args)-len(a.defaults)) + list(a.defaults)
    for arg, d in zip(a.args, defaults):
        ann = ast.unparse(arg.annotation) if arg.annotation else ""
        dv = ast.unparse(d) if d else ""
        parts.append(f"{arg.arg}:{ann}" + (f"={dv}" if dv else ""))
    if a.vararg: parts.append("*"+a.vararg.arg)
    for arg, d in zip(a.kwonlyargs, a.kw_defaults):
        ann = ast.unparse(arg.annotation) if arg.annotation else ""
        dv = ast.unparse(d) if d else ""
        parts.append(f"{arg.arg}:{ann}" + (f"={dv}" if dv else ""))
    if a.kwarg: parts.append("**"+a.kwarg.arg)
    ret = ast.unparse(fn.returns) if fn.returns else ""
    kind = "async def" if isinstance(fn, ast.AsyncFunctionDef) else "def"
    return f"{kind} {fn.name}({', '.join(parts)}) -> {ret}"

for f in sorted(ROOT.glob("*.py")):
    tree = ast.parse(f.read_text(encoding="utf-8"))
    hits = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name in WANT_FUNCS:
            hits.append((node.lineno, sig(node)))
        elif isinstance(node, ast.ClassDef) and node.name in WANT_CLASSES:
            fields = []
            for st in node.body:
                if isinstance(st, ast.AnnAssign) and isinstance(st.target, ast.Name):
                    ann = ast.unparse(st.annotation)
                    dv = f" = {ast.unparse(st.value)}" if st.value else ""
                    fields.append(f"    {st.target.id}: {ann}{dv}")
            hits.append((node.lineno, f"class {node.name}:\n" + ("\n".join(fields) or "    <no fields>")))
    if hits:
        print(f"\n### {f.name}")
        for ln, s in sorted(hits):
            print(f"--- L{ln}\n{s}")
