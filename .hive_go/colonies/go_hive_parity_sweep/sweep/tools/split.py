import os,subprocess,json,sqlite3
ROOT="/Users/mac/hive/go_hive/go-hive"
def lc(files):
    t=0
    for f in files:
        try: t+=sum(1 for _ in open(os.path.join(ROOT,f),encoding="utf-8",errors="ignore"))
        except: pass
    return t
def walk(pkg):
    d=os.path.join(ROOT,pkg); out=[]
    for dp,dn,fn in os.walk(d):
        if "testdata" in dp: continue
        for f in fn:
            if f.endswith(".go") and not f.endswith("_test.go"):
                out.append(os.path.relpath(os.path.join(dp,f),ROOT))
    return sorted(out)
LU={
"internal/server":[("srv_core",["app.go","config_slots.go","llm_config.go"]),
 ("srv_chat",["chat_runtime.go","chat_routes.go","chat_colony_bridge.go","chat_park.go","chat_reminders.go","prepare_chat_input.go"]),
 ("srv_trigger",["trigger_runtime.go"]),("srv_session_core",["session.go"]),
 ("srv_adapters",["adapters_qmail.go","adapters_channels.go"]),
 ("srv_queen_tools",["queen_lifecycle_tools.go"]),
 ("srv_r_skills",["routes_skills.go"]),("srv_r_colonies",["routes_colonies.go","routes_colonies_import.go","routes_colonies_profiles.go","routes_colony_tools.go","routes_colony_workers.go","routes_colony_workers_data.go","routes_colony_workers_global.go"]),
 ("srv_r_queens",["routes_queens.go","routes_queens_avatar.go","routes_queens_claude_code.go","routes_queens_mail.go","routes_queens_sessions.go","routes_queens_tools.go"]),
 ("srv_r_sessions",["routes_sessions.go","routes_session_attachment.go","routes_session_colony.go","routes_session_create.go","routes_session_create_queen.go","routes_session_detail.go","routes_session_fork.go","routes_session_history.go","routes_session_live.go","routes_session_live_tools.go","routes_session_report.go","routes_session_triggers.go"]),
 ("srv_r_credentials",["routes_credentials.go","routes_credentials_channels.go","routes_credentials_check.go","routes_credentials_form.go","routes_credentials_local.go","routes_credentials_soul.go","routes_credentials_specs.go"]),
 ("srv_r_events",["routes_events.go","routes_events_history.go"]),("srv_r_models",["routes_models.go"]),
 ("srv_r_mcp",["routes_mcp.go"]),("srv_r_execution",["routes_execution.go"]),
 ("srv_r_agents_tasks",["routes_agents.go","routes_tasks.go","routes_workers.go"]),
 ("srv_r_app_misc",["routes_app_extra.go","routes_config.go","routes_maintenance.go","routes_prompts_extra.go","routes_soul_probe.go","routes_browser_panel.go","routes_runtime_logs.go","routes_sentinel.go"]),
 ("srv_r_data_misc",["routes_reminders.go","routes_memories_extra.go","routes_messages_extra.go"])],
"internal/cli":[("cli_session_tools",["session_tools.go","session_tools_harness_groups.go","tool_surface_flat.go","tool_surface.go"]),
 ("cli_browser_gcu",["browser_cli_commands.go","browser_supervisor.go","browser_cli_client.go"]),
 ("cli_skill_loader",["skill.go","loader.go"]),("cli_colony_pivot",["colony_pivot_lean.go"]),
 ("cli_args",["args.go"])],
"internal/agentloop":[("loop_core",["loop.go","loop_config.go"]),("conversation",["conversation.go","cursor_resume.go"]),
 ("judge",["judge.go","llm_judge.go","goal_eval.go"]),("synthetic_tools",["synthetic_tools.go"]),
 ("streaming",["streaming_completer.go"]),("worker_stall",["worker_stall.go"])],
"internal/credentials":[("gen_specs",["specs_gen.go","tool_provider_map_gen.go"]),("storage",["storage.go","store.go"]),
 ("health",["health_check.go"]),("aden_sync",["aden_sync.go","aden_client.go"]),("validation",["agent_validation.go"])],
"internal/llm":[("transport",["transport.go","catalog.go","provider.go"]),("openai",["stream_openai.go"]),
 ("anthropic",["stream_anthropic.go"]),("codex",["codex.go"]),("antigravity",["antigravity.go"]),("keys",["keycheck.go"])]}
db=sqlite3.connect("/Users/mac/hive/go_hive/.hive_go/colonies/go_hive_parity_sweep/tracker/tracker.db")
new=[]
for pkg,groups in LU.items():
    allf=walk(pkg); used=set()
    for name,names in groups:
        fs=[f for f in allf if os.path.basename(f) in names]; used|=set(fs)
        if not fs: print("!! empty",pkg,name); continue
        new.append((f"go:{pkg.replace('/','_')}__{name}",pkg+"/"+name,lc(fs),len(fs)))
    rest=[f for f in allf if f not in used]
    if rest: new.append((f"go:{pkg.replace('/','_')}__rest",pkg+"/rest",lc(rest),len(rest)))
    db.execute("DELETE FROM analysis_units WHERE pkg=? AND side='go' AND COALESCE(status,'pending')!='done'",(pkg,))
for u,sub,l,n in new:
    db.execute("INSERT OR REPLACE INTO analysis_units (unit_id,side,pkg,rel,files,lines,status,updated_at) VALUES (?,?,?,?,?,?,'pending',datetime('now'))",(u,'go',sub,"go-hive/"+sub,n,l))
db.commit()
print(f"新单元 {len(new)}")
for u,sub,l,n in sorted(new,key=lambda x:-x[2]): print(f"  {l:6d} {n:3d}f  {sub}")
print("总单元:",db.execute("SELECT COUNT(*) FROM analysis_units").fetchone()[0])
print("pending:",db.execute("SELECT COUNT(*),SUM(lines) FROM analysis_units WHERE COALESCE(status,'pending')!='done'").fetchone())
